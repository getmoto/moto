"""Unit tests for s3files-supported APIs."""

import json

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws
from moto.core import DEFAULT_ACCOUNT_ID as ACCOUNT_ID

REGION = "us-east-1"
BUCKET_ARN = "arn:aws:s3:::my-bucket"
ROLE_ARN = f"arn:aws:iam::{ACCOUNT_ID}:role/s3files-role"
UNKNOWN_FILE_SYSTEM = "fs-00000000000000000"
POLICY = json.dumps(
    {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"AWS": "*"},
                "Action": "s3files:ClientMount",
                "Resource": "*",
            }
        ],
    }
)


def create_file_system(client, **kwargs):
    return client.create_file_system(bucket=BUCKET_ARN, roleArn=ROLE_ARN, **kwargs)


def create_subnet(ec2, vpc_id=None, cidr="10.0.0.0/24", az="us-east-1a"):
    if vpc_id is None:
        vpc_id = ec2.create_vpc(CidrBlock="10.0.0.0/16")["Vpc"]["VpcId"]
    return ec2.create_subnet(VpcId=vpc_id, CidrBlock=cidr, AvailabilityZone=az)[
        "Subnet"
    ]


def default_security_group(ec2, vpc_id):
    return ec2.describe_security_groups(
        Filters=[
            {"Name": "vpc-id", "Values": [vpc_id]},
            {"Name": "group-name", "Values": ["default"]},
        ]
    )["SecurityGroups"][0]["GroupId"]


def assert_error(exc, code, status_code):
    err = exc.value.response
    assert err["Error"]["Code"] == code
    assert err["errorCode"] == code
    assert err["ResponseMetadata"]["HTTPStatusCode"] == status_code


@mock_aws
def test_create_file_system():
    client = boto3.client("s3files", region_name=REGION)

    resp = client.create_file_system(
        bucket=BUCKET_ARN,
        prefix="data/",
        roleArn=ROLE_ARN,
        kmsKeyId="alias/my-key",
        clientToken="token",
        tags=[{"key": "Name", "value": "my-fs"}, {"key": "Env", "value": "test"}],
    )

    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 201
    fs_id = resp["fileSystemId"]
    assert fs_id.startswith("fs-")
    assert (
        resp["fileSystemArn"]
        == f"arn:aws:s3files:{REGION}:{ACCOUNT_ID}:file-system/{fs_id}"
    )
    assert resp["bucket"] == BUCKET_ARN
    assert resp["prefix"] == "data/"
    assert resp["roleArn"] == ROLE_ARN
    assert resp["kmsKeyId"] == "alias/my-key"
    assert resp["clientToken"] == "token"
    assert resp["status"] == "available"
    assert resp["ownerId"] == ACCOUNT_ID
    assert resp["name"] == "my-fs"
    assert resp["tags"] == [
        {"key": "Name", "value": "my-fs"},
        {"key": "Env", "value": "test"},
    ]
    assert resp["creationTime"]


@mock_aws
def test_create_file_system_is_idempotent():
    client = boto3.client("s3files", region_name=REGION)

    first = create_file_system(client, clientToken="token")
    second = create_file_system(client, clientToken="token")
    other = create_file_system(client, clientToken="other-token")

    assert first["fileSystemId"] == second["fileSystemId"]
    assert first["fileSystemId"] != other["fileSystemId"]
    assert len(client.list_file_systems()["fileSystems"]) == 2


@mock_aws
def test_get_file_system():
    client = boto3.client("s3files", region_name=REGION)
    created = create_file_system(client)

    by_id = client.get_file_system(fileSystemId=created["fileSystemId"])
    by_arn = client.get_file_system(fileSystemId=created["fileSystemArn"])

    for resp in (by_id, by_arn):
        assert resp["fileSystemId"] == created["fileSystemId"]
        assert resp["fileSystemArn"] == created["fileSystemArn"]
        assert resp["prefix"] == ""
        assert resp["tags"] == []
        assert "name" not in resp


@mock_aws
def test_get_file_system_unknown():
    client = boto3.client("s3files", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        client.get_file_system(fileSystemId=UNKNOWN_FILE_SYSTEM)

    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_list_file_systems():
    client = boto3.client("s3files", region_name=REGION)
    assert client.list_file_systems()["fileSystems"] == []
    first = create_file_system(client, tags=[{"key": "Name", "value": "first"}])
    second = client.create_file_system(bucket="arn:aws:s3:::other", roleArn=ROLE_ARN)

    file_systems = client.list_file_systems()["fileSystems"]

    assert [fs["fileSystemId"] for fs in file_systems] == [
        first["fileSystemId"],
        second["fileSystemId"],
    ]
    # The summary does not contain all details
    assert file_systems[0] == {
        "creationTime": first["creationTime"],
        "fileSystemArn": first["fileSystemArn"],
        "fileSystemId": first["fileSystemId"],
        "name": "first",
        "bucket": BUCKET_ARN,
        "status": "available",
        "roleArn": ROLE_ARN,
        "ownerId": ACCOUNT_ID,
    }

    filtered = client.list_file_systems(bucket="arn:aws:s3:::other")["fileSystems"]
    assert [fs["fileSystemId"] for fs in filtered] == [second["fileSystemId"]]


@mock_aws
def test_list_file_systems_pagination():
    client = boto3.client("s3files", region_name=REGION)
    ids = [create_file_system(client)["fileSystemId"] for _ in range(5)]

    page = client.list_file_systems(maxResults=2)
    assert [fs["fileSystemId"] for fs in page["fileSystems"]] == ids[:2]
    page = client.list_file_systems(maxResults=2, nextToken=page["nextToken"])
    assert [fs["fileSystemId"] for fs in page["fileSystems"]] == ids[2:4]

    paginator = client.get_paginator("list_file_systems")
    pages = paginator.paginate(PaginationConfig={"PageSize": 2})
    assert [fs["fileSystemId"] for p in pages for fs in p["fileSystems"]] == ids


@mock_aws
def test_delete_file_system():
    client = boto3.client("s3files", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    client.create_access_point(fileSystemId=fs_id)

    resp = client.delete_file_system(fileSystemId=fs_id)

    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 204
    assert client.list_file_systems()["fileSystems"] == []
    with pytest.raises(ClientError) as exc:
        client.delete_file_system(fileSystemId=fs_id)
    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_delete_file_system_with_mount_target():
    client = boto3.client("s3files", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    mount_target = client.create_mount_target(
        fileSystemId=fs_id, subnetId=create_subnet(ec2)["SubnetId"]
    )

    with pytest.raises(ClientError) as exc:
        client.delete_file_system(fileSystemId=fs_id)

    assert_error(exc, "ConflictException", 409)
    assert exc.value.response["resourceId"] == fs_id

    client.delete_mount_target(mountTargetId=mount_target["mountTargetId"])
    client.delete_file_system(fileSystemId=fs_id)
    assert client.list_file_systems()["fileSystems"] == []


@mock_aws
def test_file_system_policy():
    client = boto3.client("s3files", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]

    with pytest.raises(ClientError) as exc:
        client.get_file_system_policy(fileSystemId=fs_id)
    assert_error(exc, "ResourceNotFoundException", 404)
    assert exc.value.response["Error"]["Message"] == (
        "File system policy does not exist."
    )

    client.put_file_system_policy(fileSystemId=fs_id, policy=POLICY)

    resp = client.get_file_system_policy(fileSystemId=fs_id)
    assert resp["fileSystemId"] == fs_id
    assert resp["policy"] == POLICY

    resp = client.delete_file_system_policy(fileSystemId=fs_id)
    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 204
    with pytest.raises(ClientError) as exc:
        client.get_file_system_policy(fileSystemId=fs_id)
    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_file_system_policy_unknown_file_system():
    client = boto3.client("s3files", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        client.put_file_system_policy(fileSystemId=UNKNOWN_FILE_SYSTEM, policy=POLICY)

    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_synchronization_configuration():
    client = boto3.client("s3files", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    import_rules = [
        {
            "prefix": "",
            "trigger": "ON_DIRECTORY_FIRST_ACCESS",
            "sizeLessThan": 131072,
        }
    ]

    with pytest.raises(ClientError) as exc:
        client.get_synchronization_configuration(fileSystemId=fs_id)
    assert_error(exc, "ResourceNotFoundException", 404)

    client.put_synchronization_configuration(
        fileSystemId=fs_id,
        importDataRules=import_rules,
        expirationDataRules=[{"daysAfterLastAccess": 30}],
    )

    resp = client.get_synchronization_configuration(fileSystemId=fs_id)
    assert resp["latestVersionNumber"] == 1
    assert resp["importDataRules"] == import_rules
    assert resp["expirationDataRules"] == [{"daysAfterLastAccess": 30}]

    client.put_synchronization_configuration(
        fileSystemId=fs_id,
        latestVersionNumber=1,
        importDataRules=import_rules,
        expirationDataRules=[{"daysAfterLastAccess": 60}],
    )

    resp = client.get_synchronization_configuration(fileSystemId=fs_id)
    assert resp["latestVersionNumber"] == 2
    assert resp["expirationDataRules"] == [{"daysAfterLastAccess": 60}]

    # Updating an outdated version is not possible
    with pytest.raises(ClientError) as exc:
        client.put_synchronization_configuration(
            fileSystemId=fs_id,
            latestVersionNumber=1,
            importDataRules=import_rules,
            expirationDataRules=[{"daysAfterLastAccess": 90}],
        )
    assert_error(exc, "ConflictException", 409)


@mock_aws
def test_create_mount_target():
    client = boto3.client("s3files", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    subnet = create_subnet(ec2)

    resp = client.create_mount_target(fileSystemId=fs_id, subnetId=subnet["SubnetId"])

    assert resp["mountTargetId"].startswith("fsmt-")
    assert resp["fileSystemId"] == fs_id
    assert resp["subnetId"] == subnet["SubnetId"]
    assert resp["vpcId"] == subnet["VpcId"]
    assert resp["availabilityZoneId"] == subnet["AvailabilityZoneId"]
    assert resp["ownerId"] == ACCOUNT_ID
    assert resp["status"] == "available"
    assert resp["ipv4Address"].startswith("10.0.0.")
    # The default security group of the VPC is used
    assert resp["securityGroups"] == [default_security_group(ec2, subnet["VpcId"])]

    eni = ec2.describe_network_interfaces(
        NetworkInterfaceIds=[resp["networkInterfaceId"]]
    )["NetworkInterfaces"][0]
    assert eni["SubnetId"] == subnet["SubnetId"]
    assert eni["PrivateIpAddress"] == resp["ipv4Address"]
    assert [g["GroupId"] for g in eni["Groups"]] == resp["securityGroups"]


@mock_aws
def test_create_mount_target_with_ip_and_security_groups():
    client = boto3.client("s3files", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    fs = create_file_system(client)
    subnet = create_subnet(ec2)
    sg_id = ec2.create_security_group(
        GroupName="nfs", Description="nfs", VpcId=subnet["VpcId"]
    )["GroupId"]

    resp = client.create_mount_target(
        fileSystemId=fs["fileSystemArn"],
        subnetId=subnet["SubnetId"],
        ipv4Address="10.0.0.100",
        securityGroups=[sg_id],
    )

    assert resp["fileSystemId"] == fs["fileSystemId"]
    assert resp["ipv4Address"] == "10.0.0.100"
    assert resp["securityGroups"] == [sg_id]


@mock_aws
def test_create_mount_target_validation():
    client = boto3.client("s3files", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    subnet = create_subnet(ec2)
    subnet_id = subnet["SubnetId"]
    other_vpc_subnet = create_subnet(ec2, az="us-east-1b")
    other_vpc_sg = default_security_group(ec2, other_vpc_subnet["VpcId"])

    with pytest.raises(ClientError) as exc:
        client.create_mount_target(fileSystemId=UNKNOWN_FILE_SYSTEM, subnetId=subnet_id)
    assert_error(exc, "ResourceNotFoundException", 404)

    with pytest.raises(ClientError) as exc:
        client.create_mount_target(fileSystemId=fs_id, subnetId="subnet-00000000")
    assert_error(exc, "ValidationException", 400)

    # Security groups have to belong to the VPC of the subnet
    for sg_id in ("sg-00000000", other_vpc_sg):
        with pytest.raises(ClientError) as exc:
            client.create_mount_target(
                fileSystemId=fs_id, subnetId=subnet_id, securityGroups=[sg_id]
            )
        assert_error(exc, "ValidationException", 400)

    assert client.list_mount_targets(fileSystemId=fs_id)["mountTargets"] == []


@mock_aws
def test_create_mount_target_one_per_availability_zone():
    client = boto3.client("s3files", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    vpc_id = ec2.create_vpc(CidrBlock="10.0.0.0/16")["Vpc"]["VpcId"]
    subnet_a = create_subnet(ec2, vpc_id, "10.0.0.0/24", "us-east-1a")["SubnetId"]
    subnet_a2 = create_subnet(ec2, vpc_id, "10.0.1.0/24", "us-east-1a")["SubnetId"]
    subnet_b = create_subnet(ec2, vpc_id, "10.0.2.0/24", "us-east-1b")["SubnetId"]
    first = client.create_mount_target(fileSystemId=fs_id, subnetId=subnet_a)

    with pytest.raises(ClientError) as exc:
        client.create_mount_target(fileSystemId=fs_id, subnetId=subnet_a2)
    assert_error(exc, "ConflictException", 409)
    assert exc.value.response["resourceId"] == first["mountTargetId"]

    client.create_mount_target(fileSystemId=fs_id, subnetId=subnet_b)
    assert len(client.list_mount_targets(fileSystemId=fs_id)["mountTargets"]) == 2


@mock_aws
def test_get_mount_target():
    client = boto3.client("s3files", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    created = client.create_mount_target(
        fileSystemId=fs_id, subnetId=create_subnet(ec2)["SubnetId"]
    )
    created.pop("ResponseMetadata")

    resp = client.get_mount_target(mountTargetId=created["mountTargetId"])
    resp.pop("ResponseMetadata")

    assert resp == created

    with pytest.raises(ClientError) as exc:
        client.get_mount_target(mountTargetId="fsmt-00000000000000000")
    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_list_mount_targets():
    client = boto3.client("s3files", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    other_fs_id = create_file_system(client)["fileSystemId"]
    access_point_id = client.create_access_point(fileSystemId=fs_id)["accessPointId"]
    subnet_id = create_subnet(ec2)["SubnetId"]
    mount_target = client.create_mount_target(fileSystemId=fs_id, subnetId=subnet_id)
    other = client.create_mount_target(fileSystemId=other_fs_id, subnetId=subnet_id)

    by_file_system = client.list_mount_targets(fileSystemId=fs_id)["mountTargets"]
    by_access_point = client.list_mount_targets(accessPointId=access_point_id)[
        "mountTargets"
    ]

    # The summary does not contain the security groups
    assert by_file_system == [
        {
            "availabilityZoneId": mount_target["availabilityZoneId"],
            "fileSystemId": fs_id,
            "ipv4Address": mount_target["ipv4Address"],
            "status": "available",
            "mountTargetId": mount_target["mountTargetId"],
            "networkInterfaceId": mount_target["networkInterfaceId"],
            "ownerId": ACCOUNT_ID,
            "subnetId": subnet_id,
            "vpcId": mount_target["vpcId"],
        }
    ]
    assert by_access_point == by_file_system
    assert {
        mt["mountTargetId"] for mt in client.list_mount_targets()["mountTargets"]
    } == {mount_target["mountTargetId"], other["mountTargetId"]}

    with pytest.raises(ClientError) as exc:
        client.list_mount_targets(fileSystemId=UNKNOWN_FILE_SYSTEM)
    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_update_mount_target():
    client = boto3.client("s3files", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    subnet = create_subnet(ec2)
    mount_target = client.create_mount_target(
        fileSystemId=fs_id, subnetId=subnet["SubnetId"]
    )
    mt_id = mount_target["mountTargetId"]
    sg_id = ec2.create_security_group(
        GroupName="nfs", Description="nfs", VpcId=subnet["VpcId"]
    )["GroupId"]

    resp = client.update_mount_target(mountTargetId=mt_id, securityGroups=[sg_id])

    assert resp["mountTargetId"] == mt_id
    assert resp["securityGroups"] == [sg_id]
    assert client.get_mount_target(mountTargetId=mt_id)["securityGroups"] == [sg_id]
    eni = ec2.describe_network_interfaces(
        NetworkInterfaceIds=[mount_target["networkInterfaceId"]]
    )["NetworkInterfaces"][0]
    assert [g["GroupId"] for g in eni["Groups"]] == [sg_id]

    with pytest.raises(ClientError) as exc:
        client.update_mount_target(mountTargetId=mt_id, securityGroups=["sg-00000000"])
    assert_error(exc, "ValidationException", 400)


@mock_aws
def test_delete_mount_target():
    client = boto3.client("s3files", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    subnet_id = create_subnet(ec2)["SubnetId"]
    mount_target = client.create_mount_target(fileSystemId=fs_id, subnetId=subnet_id)

    resp = client.delete_mount_target(mountTargetId=mount_target["mountTargetId"])

    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 204
    assert client.list_mount_targets(fileSystemId=fs_id)["mountTargets"] == []
    enis = ec2.describe_network_interfaces(
        Filters=[{"Name": "subnet-id", "Values": [subnet_id]}]
    )["NetworkInterfaces"]
    assert enis == []
    with pytest.raises(ClientError) as exc:
        client.delete_mount_target(mountTargetId=mount_target["mountTargetId"])
    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_create_access_point():
    client = boto3.client("s3files", region_name=REGION)
    fs = create_file_system(client)
    posix_user = {"uid": 1000, "gid": 1000, "secondaryGids": [1001]}
    root_directory = {
        "path": "/data",
        "creationPermissions": {
            "ownerUid": 1000,
            "ownerGid": 1000,
            "permissions": "0755",
        },
    }

    resp = client.create_access_point(
        fileSystemId=fs["fileSystemId"],
        clientToken="token",
        posixUser=posix_user,
        rootDirectory=root_directory,
        tags=[{"key": "Name", "value": "my-ap"}],
    )

    ap_id = resp["accessPointId"]
    assert ap_id.startswith("fsap-")
    assert resp["accessPointArn"] == f"{fs['fileSystemArn']}/access-point/{ap_id}"
    assert resp["fileSystemId"] == fs["fileSystemId"]
    assert resp["clientToken"] == "token"
    assert resp["status"] == "available"
    assert resp["ownerId"] == ACCOUNT_ID
    assert resp["posixUser"] == posix_user
    assert resp["rootDirectory"] == root_directory
    assert resp["tags"] == [{"key": "Name", "value": "my-ap"}]
    assert resp["name"] == "my-ap"

    # Using the same token returns the existing access point
    again = client.create_access_point(
        fileSystemId=fs["fileSystemId"], clientToken="token"
    )
    assert again["accessPointId"] == ap_id


@mock_aws
def test_create_access_point_unknown_file_system():
    client = boto3.client("s3files", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        client.create_access_point(fileSystemId=UNKNOWN_FILE_SYSTEM)

    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_get_access_point():
    client = boto3.client("s3files", region_name=REGION)
    fs = create_file_system(client)
    created = client.create_access_point(fileSystemId=fs["fileSystemArn"])

    by_id = client.get_access_point(accessPointId=created["accessPointId"])
    by_arn = client.get_access_point(accessPointId=created["accessPointArn"])

    for resp in (by_id, by_arn):
        assert resp["accessPointId"] == created["accessPointId"]
        assert resp["fileSystemId"] == fs["fileSystemId"]
        assert resp["rootDirectory"] == {"path": "/"}
        assert resp["tags"] == []
        assert "posixUser" not in resp
        assert "name" not in resp

    with pytest.raises(ClientError) as exc:
        client.get_access_point(accessPointId="fsap-00000000000000000")
    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_list_access_points():
    client = boto3.client("s3files", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    other_fs_id = create_file_system(client)["fileSystemId"]
    ids = [
        client.create_access_point(
            fileSystemId=fs_id, tags=[{"key": "Env", "value": "test"}]
        )["accessPointId"]
        for _ in range(3)
    ]
    client.create_access_point(fileSystemId=other_fs_id)

    access_points = client.list_access_points(fileSystemId=fs_id)["accessPoints"]

    assert [ap["accessPointId"] for ap in access_points] == ids
    # The summary does not contain the tags
    assert "tags" not in access_points[0]

    page = client.list_access_points(fileSystemId=fs_id, maxResults=2)
    assert [ap["accessPointId"] for ap in page["accessPoints"]] == ids[:2]
    page = client.list_access_points(fileSystemId=fs_id, nextToken=page["nextToken"])
    assert [ap["accessPointId"] for ap in page["accessPoints"]] == ids[2:]

    with pytest.raises(ClientError) as exc:
        client.list_access_points(fileSystemId=UNKNOWN_FILE_SYSTEM)
    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_delete_access_point():
    client = boto3.client("s3files", region_name=REGION)
    fs_id = create_file_system(client)["fileSystemId"]
    ap_id = client.create_access_point(fileSystemId=fs_id)["accessPointId"]

    resp = client.delete_access_point(accessPointId=ap_id)

    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 204
    assert client.list_access_points(fileSystemId=fs_id)["accessPoints"] == []
    with pytest.raises(ClientError) as exc:
        client.delete_access_point(accessPointId=ap_id)
    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
@pytest.mark.parametrize("resource", ["file-system", "access-point"])
@pytest.mark.parametrize("identifier", ["id", "arn"])
def test_tagging(resource, identifier):
    client = boto3.client("s3files", region_name=REGION)
    fs = create_file_system(client, tags=[{"key": "Env", "value": "test"}])
    if resource == "file-system":
        resource_id = fs["fileSystemId" if identifier == "id" else "fileSystemArn"]
    else:
        ap = client.create_access_point(
            fileSystemId=fs["fileSystemId"], tags=[{"key": "Env", "value": "test"}]
        )
        resource_id = ap["accessPointId" if identifier == "id" else "accessPointArn"]

    client.tag_resource(
        resourceId=resource_id,
        tags=[{"key": "Env", "value": "prod"}, {"key": "Name", "value": "named"}],
    )

    assert client.list_tags_for_resource(resourceId=resource_id)["tags"] == [
        {"key": "Env", "value": "prod"},
        {"key": "Name", "value": "named"},
    ]
    if resource == "file-system":
        described = client.get_file_system(fileSystemId=resource_id)
    else:
        described = client.get_access_point(accessPointId=resource_id)
    assert described["name"] == "named"
    assert len(described["tags"]) == 2

    client.untag_resource(resourceId=resource_id, tagKeys=["Env", "Unknown"])

    assert client.list_tags_for_resource(resourceId=resource_id)["tags"] == [
        {"key": "Name", "value": "named"}
    ]


@mock_aws
def test_list_tags_for_resource_pagination():
    client = boto3.client("s3files", region_name=REGION)
    tags = [{"key": f"key{i}", "value": f"value{i}"} for i in range(5)]
    fs_id = create_file_system(client, tags=tags)["fileSystemId"]

    page = client.list_tags_for_resource(resourceId=fs_id, maxResults=3)
    assert page["tags"] == tags[:3]
    page = client.list_tags_for_resource(resourceId=fs_id, nextToken=page["nextToken"])
    assert page["tags"] == tags[3:]
    assert "nextToken" not in page


@mock_aws
@pytest.mark.parametrize("resource_id", [UNKNOWN_FILE_SYSTEM, "fsap-00000000000000000"])
def test_tagging_unknown_resource(resource_id):
    client = boto3.client("s3files", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        client.list_tags_for_resource(resourceId=resource_id)
    assert_error(exc, "ResourceNotFoundException", 404)

    with pytest.raises(ClientError) as exc:
        client.tag_resource(resourceId=resource_id, tags=[{"key": "k", "value": "v"}])
    assert_error(exc, "ResourceNotFoundException", 404)

    with pytest.raises(ClientError) as exc:
        client.untag_resource(resourceId=resource_id, tagKeys=["k"])
    assert_error(exc, "ResourceNotFoundException", 404)


@mock_aws
def test_resources_are_regional():
    client = boto3.client("s3files", region_name=REGION)
    other = boto3.client("s3files", region_name="eu-west-1")
    create_file_system(client)

    fs = create_file_system(other)

    assert fs["fileSystemArn"].startswith(f"arn:aws:s3files:eu-west-1:{ACCOUNT_ID}:")
    assert len(client.list_file_systems()["fileSystems"]) == 1
    assert len(other.list_file_systems()["fileSystems"]) == 1
