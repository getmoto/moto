"""Unit tests for fsx-supported APIs."""

import re

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws
from moto.core import DEFAULT_ACCOUNT_ID

# See our Development Tips on writing tests for hints on how to write good tests:
# http://docs.getmoto.org/en/latest/docs/contributing/development_tips/tests.html

TEST_REGION_NAME = "us-east-1"
FAKE_SUBNET_ID = "subnet-012345678"
FAKE_SECURITY_GROUP_IDS = ["sg-0123456789abcdef0", "sg-0123456789abcdef1"]


@pytest.fixture(name="client")
def fixture_fsx_client():
    with mock_aws():
        yield boto3.client("fsx", region_name=TEST_REGION_NAME)


def test_create_filesystem(client):
    resp = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )

    file_system = resp["FileSystem"]

    assert re.match(r"^fs-[0-9a-f]{8,}$", file_system["FileSystemId"])
    assert file_system["FileSystemType"] == "LUSTRE"


@mock_aws
def test_describe_filesystems():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    # Create a LUSTRE file system
    client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )

    # Create another WINDOWS file system
    client.create_file_system(
        FileSystemType="WINDOWS",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )

    resp = client.describe_file_systems()
    file_systems = resp["FileSystems"]

    assert len(file_systems) == 2
    assert file_systems[0]["FileSystemType"] == "LUSTRE"
    assert file_systems[1]["FileSystemType"] == "WINDOWS"


@mock_aws
def test_describe_filesystems_does_not_exist():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    resp = client.describe_file_systems(FileSystemIds=["fs-1234567890"])
    file_systems = resp["FileSystems"]

    assert len(file_systems) == 0


def test_describe_filesystems_pagination(client):
    created_ids = {
        client.create_file_system(
            FileSystemType="LUSTRE",
            StorageCapacity=1200,
            StorageType="SSD",
            SubnetIds=[FAKE_SUBNET_ID],
            SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
        )["FileSystem"]["FileSystemId"]
        for _ in range(51)
    }

    paginator = client.get_paginator("describe_file_systems")
    listed_ids = {
        fs["FileSystemId"]
        for page in paginator.paginate()
        for fs in page["FileSystems"]
    }
    assert created_ids <= listed_ids


@mock_aws
def test_delete_file_system():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    # Create a LUSTRE file system
    fs = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )

    file_system_id = fs["FileSystem"]["FileSystemId"]
    resp = client.delete_file_system(FileSystemId=file_system_id)
    assert resp["FileSystemId"] == file_system_id
    assert resp["Lifecycle"] == "DELETING"
    assert resp["LustreResponse"] is not None


@mock_aws
def test_create_backup():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    tags = [
        {"Key": "Moto", "Value": "Hello"},
        {"Key": "Environment", "Value": "Dev"},
    ]
    fs = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )
    resp = client.create_backup(
        FileSystemId=fs["FileSystem"]["FileSystemId"], Tags=tags
    )

    backup = resp["Backup"]
    assert backup["BackupId"].startswith("backup-")
    assert backup["ResourceARN"].startswith("arn:aws:fsx:")
    assert backup["Tags"] == tags


@mock_aws
def test_nonexistent_file_system():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)

    with pytest.raises(ClientError) as exc:
        client.create_backup(
            FileSystemId="NONEXISTENTFILESYSTEMID",
        )

    err = exc.value.response["Error"]
    assert err["Code"] == "ResourceNotFoundException"
    assert err["Message"] == "FSx resource, NONEXISTENTFILESYSTEMID does not exist"


@mock_aws
def test_delete_nonexistent_file_system():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)

    with pytest.raises(ClientError) as exc:
        client.delete_file_system(FileSystemId="fs-0123456789abcdef0")

    err = exc.value.response["Error"]
    assert err["Code"] == "FileSystemNotFound"
    assert err["Message"] == "File system 'fs-0123456789abcdef0' does not exist."


@mock_aws
def test_delete_backup():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    fs = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )
    resp = client.create_backup(FileSystemId=fs["FileSystem"]["FileSystemId"])

    backup = resp["Backup"]
    assert backup["BackupId"].startswith("backup-")
    assert backup["ResourceARN"].startswith("arn:aws:fsx:")

    resp = client.delete_backup(BackupId=backup["BackupId"])
    assert resp["BackupId"] == backup["BackupId"]
    assert resp["Lifecycle"] == "DELETED"


@mock_aws
def test_backup_not_found():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    with pytest.raises(ClientError) as exc:
        client.delete_backup(BackupId="NONEXISTENTBACKUPID")

    err = exc.value.response["Error"]
    assert err["Code"] == "ResourceNotFoundException"
    assert err["Message"] == "FSx resource, NONEXISTENTBACKUPID does not exist"


@mock_aws
def test_describe_backups():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    # Create a LUSTRE file system
    fs = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )
    client.create_backup(FileSystemId=fs["FileSystem"]["FileSystemId"])
    client.create_backup(FileSystemId=fs["FileSystem"]["FileSystemId"])

    resp = client.describe_backups()
    backups = resp["Backups"]

    assert len(backups) == 2
    assert "BackupId" in backups[0]
    assert ":backup/" in backups[0]["ResourceARN"]


def test_describe_backups_pagination(client):
    fs_id = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )["FileSystem"]["FileSystemId"]
    created_ids = {
        client.create_backup(FileSystemId=fs_id)["Backup"]["BackupId"]
        for _ in range(51)
    }

    paginator = client.get_paginator("describe_backups")
    listed_ids = {
        b["BackupId"] for page in paginator.paginate() for b in page["Backups"]
    }
    assert created_ids <= listed_ids


@mock_aws
def test_describe_backups_with_id():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    # Create a LUSTRE file system
    fs = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )
    resp = client.create_backup(FileSystemId=fs["FileSystem"]["FileSystemId"])

    resp = client.describe_backups(BackupIds=[resp["Backup"]["BackupId"]])
    backups = resp["Backups"]

    assert len(backups) == 1
    assert "BackupId" in backups[0]
    assert ":backup/" in backups[0]["ResourceARN"]


@mock_aws
def test_describe_backups_filters():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    # Create a LUSTRE file system
    fs = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )
    fs_id = fs["FileSystem"]["FileSystemId"]

    resp = client.create_backup(FileSystemId=fs["FileSystem"]["FileSystemId"])
    backup_id = resp["Backup"]["BackupId"]

    filters = [
        {
            "Name": "file-system-id",
            "Values": [fs_id],
        }
    ]

    resp = client.describe_backups(Filters=filters)
    backups = resp["Backups"]

    assert len(backups) == 1
    assert backups[0]["BackupId"] == backup_id


@mock_aws
def test_describe_backups_does_not_exist():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    resp = client.describe_backups(BackupIds=["NONEXISTENTBACKUPID"])
    backups = resp["Backups"]

    assert len(backups) == 0


@mock_aws
def test_tag_resource():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    fs = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )
    file_system_id = fs["FileSystem"]["FileSystemId"]

    resp = client.describe_file_systems(FileSystemIds=[file_system_id])
    resource_arn = resp["FileSystems"][0]["ResourceARN"]
    tags = [
        {"Key": "Moto", "Value": "Hello"},
        {"Key": "Environment", "Value": "Dev"},
    ]

    client.tag_resource(ResourceARN=resource_arn, Tags=tags)

    resp = client.describe_file_systems(FileSystemIds=[file_system_id])
    assert resp["FileSystems"][0]["Tags"] == tags


@mock_aws
def test_untag_resource():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    fs = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
        Tags=[
            {"Key": "Moto", "Value": "Hello"},
            {"Key": "Environment", "Value": "Dev"},
        ],
    )
    file_system_id = fs["FileSystem"]["FileSystemId"]

    resp = client.describe_file_systems(FileSystemIds=[file_system_id])
    resource_arn = resp["FileSystems"][0]["ResourceARN"]

    tag_keys = ["Moto"]

    client.untag_resource(ResourceARN=resource_arn, TagKeys=tag_keys)

    resp = client.describe_file_systems(FileSystemIds=[file_system_id])
    assert len(resp["FileSystems"][0]["Tags"]) == 1
    assert resp["FileSystems"][0]["Tags"] == [{"Key": "Environment", "Value": "Dev"}]


@mock_aws
def test_list_tags_for_resource():
    client = boto3.client("fsx", region_name=TEST_REGION_NAME)
    fs = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )

    tags = [
        {"Key": "Moto", "Value": "Hello"},
        {"Key": "Environment", "Value": "Dev"},
    ]
    resource_arn = fs["FileSystem"]["ResourceARN"]
    client.tag_resource(ResourceARN=resource_arn, Tags=tags)
    resp = client.list_tags_for_resource(ResourceARN=resource_arn)
    assert len(resp["Tags"]) == 2
    assert resp["Tags"] == tags


@pytest.fixture(name="ontap_file_system_id")
def fixture_ontap_file_system_id(client):
    return client.create_file_system(
        FileSystemType="ONTAP",
        StorageCapacity=1024,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
        OntapConfiguration={
            "DeploymentType": "SINGLE_AZ_1",
            "ThroughputCapacity": 128,
        },
    )["FileSystem"]["FileSystemId"]


def test_create_storage_virtual_machine(client, ontap_file_system_id):
    svm = client.create_storage_virtual_machine(
        FileSystemId=ontap_file_system_id,
        Name="svm1",
        Tags=[{"Key": "Moto", "Value": "Hello"}],
    )["StorageVirtualMachine"]

    svm_id = svm["StorageVirtualMachineId"]
    assert re.match(r"^svm-[0-9a-f]{17}$", svm_id)
    assert svm["Name"] == "svm1"
    assert svm["FileSystemId"] == ontap_file_system_id
    assert svm["Lifecycle"] == "CREATING"
    assert svm["Subtype"] == "DEFAULT"
    assert svm["RootVolumeSecurityStyle"] == "UNIX"
    assert svm["ResourceARN"] == (
        f"arn:aws:fsx:{TEST_REGION_NAME}:{DEFAULT_ACCOUNT_ID}:storage-virtual-machine/"
        f"{ontap_file_system_id}/{svm_id}"
    )
    assert svm["UUID"]
    assert svm["CreationTime"]
    assert svm["Tags"] == [{"Key": "Moto", "Value": "Hello"}]
    assert set(svm["Endpoints"]) == {"Iscsi", "Management", "Nfs"}
    assert svm["Endpoints"]["Nfs"]["DNSName"] == (
        f"{svm_id}.{ontap_file_system_id}.fsx.{TEST_REGION_NAME}.amazonaws.com"
    )
    assert svm["Endpoints"]["Iscsi"]["DNSName"].startswith(f"iscsi.{svm_id}.")
    assert len(svm["Endpoints"]["Management"]["IpAddresses"]) == 1
    assert "ActiveDirectoryConfiguration" not in svm


def test_create_storage_virtual_machine_with_active_directory(
    client, ontap_file_system_id
):
    svm = client.create_storage_virtual_machine(
        FileSystemId=ontap_file_system_id,
        Name="svm1",
        RootVolumeSecurityStyle="NTFS",
        ActiveDirectoryConfiguration={
            "NetBiosName": "SVM1",
            "SelfManagedActiveDirectoryConfiguration": {
                "DomainName": "corp.example.com",
                "UserName": "admin",
                "Password": "sup3rs3cret",
                "DnsIps": ["10.0.0.2"],
            },
        },
    )["StorageVirtualMachine"]

    assert svm["RootVolumeSecurityStyle"] == "NTFS"
    assert svm["ActiveDirectoryConfiguration"] == {
        "NetBiosName": "SVM1",
        "SelfManagedActiveDirectoryConfiguration": {
            "DomainName": "corp.example.com",
            "UserName": "admin",
            "DnsIps": ["10.0.0.2"],
        },
    }
    assert "Smb" in svm["Endpoints"]


def test_create_storage_virtual_machine_unknown_file_system(client):
    with pytest.raises(ClientError) as exc:
        client.create_storage_virtual_machine(
            FileSystemId="fs-0123456789abcdef0", Name="svm1"
        )
    assert exc.value.response["Error"]["Code"] == "FileSystemNotFound"


def test_create_storage_virtual_machine_non_ontap_file_system(client):
    fs_id = client.create_file_system(
        FileSystemType="LUSTRE",
        StorageCapacity=1200,
        StorageType="SSD",
        SubnetIds=[FAKE_SUBNET_ID],
        SecurityGroupIds=FAKE_SECURITY_GROUP_IDS,
    )["FileSystem"]["FileSystemId"]

    with pytest.raises(ClientError) as exc:
        client.create_storage_virtual_machine(FileSystemId=fs_id, Name="svm1")
    assert exc.value.response["Error"]["Code"] == "BadRequest"


def test_describe_storage_virtual_machines(client, ontap_file_system_id):
    other_fs_id = client.create_file_system(
        FileSystemType="ONTAP",
        StorageCapacity=1024,
        SubnetIds=[FAKE_SUBNET_ID],
    )["FileSystem"]["FileSystemId"]
    svm1 = client.create_storage_virtual_machine(
        FileSystemId=ontap_file_system_id, Name="svm1"
    )["StorageVirtualMachine"]
    svm2 = client.create_storage_virtual_machine(FileSystemId=other_fs_id, Name="svm2")[
        "StorageVirtualMachine"
    ]

    svms = client.describe_storage_virtual_machines()["StorageVirtualMachines"]
    assert [s["Name"] for s in svms] == ["svm1", "svm2"]
    assert {s["Lifecycle"] for s in svms} == {"CREATED"}

    svms = client.describe_storage_virtual_machines(
        StorageVirtualMachineIds=[svm2["StorageVirtualMachineId"]]
    )["StorageVirtualMachines"]
    assert [s["StorageVirtualMachineId"] for s in svms] == [
        svm2["StorageVirtualMachineId"]
    ]

    svms = client.describe_storage_virtual_machines(
        Filters=[{"Name": "file-system-id", "Values": [ontap_file_system_id]}]
    )["StorageVirtualMachines"]
    assert [s["StorageVirtualMachineId"] for s in svms] == [
        svm1["StorageVirtualMachineId"]
    ]


def test_describe_storage_virtual_machines_does_not_exist(client):
    with pytest.raises(ClientError) as exc:
        client.describe_storage_virtual_machines(
            StorageVirtualMachineIds=["svm-0123456789abcdef0"]
        )
    assert exc.value.response["Error"]["Code"] == "StorageVirtualMachineNotFound"


def test_describe_storage_virtual_machines_pagination(client, ontap_file_system_id):
    created_ids = {
        client.create_storage_virtual_machine(
            FileSystemId=ontap_file_system_id, Name=f"svm{i}"
        )["StorageVirtualMachine"]["StorageVirtualMachineId"]
        for i in range(3)
    }

    page1 = client.describe_storage_virtual_machines(MaxResults=2)
    assert len(page1["StorageVirtualMachines"]) == 2
    page2 = client.describe_storage_virtual_machines(
        MaxResults=2, NextToken=page1["NextToken"]
    )
    assert len(page2["StorageVirtualMachines"]) == 1
    assert "NextToken" not in page2

    seen = page1["StorageVirtualMachines"] + page2["StorageVirtualMachines"]
    assert {s["StorageVirtualMachineId"] for s in seen} == created_ids


def test_update_storage_virtual_machine(client, ontap_file_system_id):
    svm_id = client.create_storage_virtual_machine(
        FileSystemId=ontap_file_system_id,
        Name="svm1",
        ActiveDirectoryConfiguration={
            "NetBiosName": "SVM1",
            "SelfManagedActiveDirectoryConfiguration": {
                "DomainName": "corp.example.com",
                "UserName": "admin",
                "Password": "sup3rs3cret",
                "DnsIps": ["10.0.0.2"],
            },
        },
    )["StorageVirtualMachine"]["StorageVirtualMachineId"]

    svm = client.update_storage_virtual_machine(
        StorageVirtualMachineId=svm_id,
        SvmAdminPassword="n3wpassw0rd",
        ActiveDirectoryConfiguration={
            "SelfManagedActiveDirectoryConfiguration": {
                "UserName": "svc-fsx",
                "Password": "0th3rs3cret",
                "DnsIps": ["10.0.0.3", "10.0.0.4"],
            },
        },
    )["StorageVirtualMachine"]

    expected = {
        "NetBiosName": "SVM1",
        "SelfManagedActiveDirectoryConfiguration": {
            "DomainName": "corp.example.com",
            "UserName": "svc-fsx",
            "DnsIps": ["10.0.0.3", "10.0.0.4"],
        },
    }
    assert svm["ActiveDirectoryConfiguration"] == expected

    described = client.describe_storage_virtual_machines(
        StorageVirtualMachineIds=[svm_id]
    )["StorageVirtualMachines"][0]
    assert described["ActiveDirectoryConfiguration"] == expected


def test_update_storage_virtual_machine_does_not_exist(client):
    with pytest.raises(ClientError) as exc:
        client.update_storage_virtual_machine(
            StorageVirtualMachineId="svm-0123456789abcdef0",
            SvmAdminPassword="n3wpassw0rd",
        )
    assert exc.value.response["Error"]["Code"] == "StorageVirtualMachineNotFound"


def test_delete_storage_virtual_machine(client, ontap_file_system_id):
    svm_id = client.create_storage_virtual_machine(
        FileSystemId=ontap_file_system_id, Name="svm1"
    )["StorageVirtualMachine"]["StorageVirtualMachineId"]

    resp = client.delete_storage_virtual_machine(StorageVirtualMachineId=svm_id)
    assert resp["StorageVirtualMachineId"] == svm_id
    assert resp["Lifecycle"] == "DELETING"

    assert client.describe_storage_virtual_machines()["StorageVirtualMachines"] == []

    with pytest.raises(ClientError) as exc:
        client.delete_storage_virtual_machine(StorageVirtualMachineId=svm_id)
    assert exc.value.response["Error"]["Code"] == "StorageVirtualMachineNotFound"


def test_delete_file_system_with_storage_virtual_machines(client, ontap_file_system_id):
    svm_id = client.create_storage_virtual_machine(
        FileSystemId=ontap_file_system_id, Name="svm1"
    )["StorageVirtualMachine"]["StorageVirtualMachineId"]

    with pytest.raises(ClientError) as exc:
        client.delete_file_system(FileSystemId=ontap_file_system_id)
    assert exc.value.response["Error"]["Code"] == "BadRequest"

    client.delete_storage_virtual_machine(StorageVirtualMachineId=svm_id)
    client.delete_file_system(FileSystemId=ontap_file_system_id)
    assert client.describe_file_systems()["FileSystems"] == []


def test_tag_storage_virtual_machine(client, ontap_file_system_id):
    arn = client.create_storage_virtual_machine(
        FileSystemId=ontap_file_system_id,
        Name="svm1",
        Tags=[{"Key": "Moto", "Value": "Hello"}],
    )["StorageVirtualMachine"]["ResourceARN"]

    client.tag_resource(ResourceARN=arn, Tags=[{"Key": "Environment", "Value": "Dev"}])
    assert client.list_tags_for_resource(ResourceARN=arn)["Tags"] == [
        {"Key": "Moto", "Value": "Hello"},
        {"Key": "Environment", "Value": "Dev"},
    ]

    client.untag_resource(ResourceARN=arn, TagKeys=["Moto"])
    svm = client.describe_storage_virtual_machines()["StorageVirtualMachines"][0]
    assert svm["Tags"] == [{"Key": "Environment", "Value": "Dev"}]


@pytest.fixture(name="svm_id")
def fixture_svm_id(client, ontap_file_system_id):
    return client.create_storage_virtual_machine(
        FileSystemId=ontap_file_system_id, Name="svm1"
    )["StorageVirtualMachine"]["StorageVirtualMachineId"]


@pytest.fixture(name="openzfs_file_system")
def fixture_openzfs_file_system(client):
    return client.create_file_system(
        FileSystemType="OPENZFS",
        StorageCapacity=64,
        SubnetIds=[FAKE_SUBNET_ID],
        OpenZFSConfiguration={
            "DeploymentType": "SINGLE_AZ_1",
            "ThroughputCapacity": 64,
        },
    )["FileSystem"]


def test_storage_virtual_machine_has_root_volume(client, ontap_file_system_id, svm_id):
    volumes = client.describe_volumes()["Volumes"]
    assert len(volumes) == 1
    root = volumes[0]
    assert root["Name"] == "svm1_root"
    assert root["VolumeType"] == "ONTAP"
    assert root["Lifecycle"] == "CREATED"
    assert root["FileSystemId"] == ontap_file_system_id
    assert root["OntapConfiguration"]["StorageVirtualMachineId"] == svm_id
    assert root["OntapConfiguration"]["StorageVirtualMachineRoot"] is True
    assert root["OntapConfiguration"]["JunctionPath"] == "/"

    with pytest.raises(ClientError) as exc:
        client.delete_volume(VolumeId=root["VolumeId"])
    assert exc.value.response["Error"]["Code"] == "BadRequest"


def test_create_ontap_volume(client, ontap_file_system_id, svm_id):
    volume = client.create_volume(
        VolumeType="ONTAP",
        Name="vol1",
        OntapConfiguration={
            "StorageVirtualMachineId": svm_id,
            "JunctionPath": "/vol1",
            "SizeInMegabytes": 2048,
            "StorageEfficiencyEnabled": True,
            "SecurityStyle": "NTFS",
        },
        Tags=[{"Key": "Moto", "Value": "Hello"}],
    )["Volume"]

    volume_id = volume["VolumeId"]
    assert re.match(r"^fsvol-[0-9a-f]{17}$", volume_id)
    assert volume["Name"] == "vol1"
    assert volume["VolumeType"] == "ONTAP"
    assert volume["Lifecycle"] == "CREATING"
    assert volume["FileSystemId"] == ontap_file_system_id
    assert volume["ResourceARN"] == (
        f"arn:aws:fsx:{TEST_REGION_NAME}:{DEFAULT_ACCOUNT_ID}:volume/"
        f"{ontap_file_system_id}/{volume_id}"
    )
    assert volume["CreationTime"]
    assert volume["Tags"] == [{"Key": "Moto", "Value": "Hello"}]
    config = volume["OntapConfiguration"]
    assert config["StorageVirtualMachineId"] == svm_id
    assert config["StorageVirtualMachineRoot"] is False
    assert config["JunctionPath"] == "/vol1"
    assert config["SizeInMegabytes"] == 2048
    assert config["SizeInBytes"] == 2048 * 1024 * 1024
    assert config["StorageEfficiencyEnabled"] is True
    assert config["SecurityStyle"] == "NTFS"
    assert config["OntapVolumeType"] == "RW"
    assert config["VolumeStyle"] == "FLEXVOL"
    assert config["UUID"]
    assert "OpenZFSConfiguration" not in volume


def test_create_volume_errors(client):
    with pytest.raises(ClientError) as exc:
        client.create_volume(VolumeType="ONTAP", Name="vol1")
    assert exc.value.response["Error"]["Code"] == "MissingVolumeConfiguration"

    with pytest.raises(ClientError) as exc:
        client.create_volume(VolumeType="OPENZFS", Name="vol1")
    assert exc.value.response["Error"]["Code"] == "MissingVolumeConfiguration"

    with pytest.raises(ClientError) as exc:
        client.create_volume(
            VolumeType="ONTAP",
            Name="vol1",
            OntapConfiguration={"StorageVirtualMachineId": "svm-0123456789abcdef0"},
        )
    assert exc.value.response["Error"]["Code"] == "StorageVirtualMachineNotFound"

    with pytest.raises(ClientError) as exc:
        client.create_volume(
            VolumeType="OPENZFS",
            Name="vol1",
            OpenZFSConfiguration={"ParentVolumeId": "fsvol-0123456789abcdef0"},
        )
    assert exc.value.response["Error"]["Code"] == "VolumeNotFound"


def test_openzfs_file_system_has_root_volume(client, openzfs_file_system):
    root_volume_id = openzfs_file_system["OpenZFSConfiguration"]["RootVolumeId"]

    volumes = client.describe_volumes()["Volumes"]
    assert len(volumes) == 1
    root = volumes[0]
    assert root["VolumeId"] == root_volume_id
    assert root["VolumeType"] == "OPENZFS"
    assert root["Lifecycle"] == "AVAILABLE"
    assert root["FileSystemId"] == openzfs_file_system["FileSystemId"]
    assert root["OpenZFSConfiguration"]["VolumePath"] == "/fsx"

    described = client.describe_file_systems()["FileSystems"][0]
    assert described["OpenZFSConfiguration"]["RootVolumeId"] == root_volume_id
    assert described["OpenZFSConfiguration"]["ThroughputCapacity"] == 64

    with pytest.raises(ClientError) as exc:
        client.delete_volume(VolumeId=root_volume_id)
    assert exc.value.response["Error"]["Code"] == "BadRequest"


def test_create_and_delete_openzfs_volumes(client, openzfs_file_system):
    root_volume_id = openzfs_file_system["OpenZFSConfiguration"]["RootVolumeId"]
    parent = client.create_volume(
        VolumeType="OPENZFS",
        Name="data",
        OpenZFSConfiguration={
            "ParentVolumeId": root_volume_id,
            "DataCompressionType": "ZSTD",
        },
    )["Volume"]
    assert parent["Lifecycle"] == "CREATING"
    assert parent["FileSystemId"] == openzfs_file_system["FileSystemId"]
    assert parent["OpenZFSConfiguration"]["ParentVolumeId"] == root_volume_id
    assert parent["OpenZFSConfiguration"]["VolumePath"] == "/fsx/data"
    assert parent["OpenZFSConfiguration"]["DataCompressionType"] == "ZSTD"
    assert parent["OpenZFSConfiguration"]["ReadOnly"] is False
    assert "OntapConfiguration" not in parent

    child = client.create_volume(
        VolumeType="OPENZFS",
        Name="nested",
        OpenZFSConfiguration={"ParentVolumeId": parent["VolumeId"]},
    )["Volume"]
    assert child["OpenZFSConfiguration"]["VolumePath"] == "/fsx/data/nested"

    with pytest.raises(ClientError) as exc:
        client.delete_volume(VolumeId=parent["VolumeId"])
    assert exc.value.response["Error"]["Code"] == "BadRequest"

    resp = client.delete_volume(
        VolumeId=parent["VolumeId"],
        OpenZFSConfiguration={"Options": ["DELETE_CHILD_VOLUMES_AND_SNAPSHOTS"]},
    )
    assert resp["VolumeId"] == parent["VolumeId"]
    assert resp["Lifecycle"] == "DELETING"
    assert "OntapResponse" not in resp

    volumes = client.describe_volumes()["Volumes"]
    assert [v["VolumeId"] for v in volumes] == [root_volume_id]


def test_delete_openzfs_file_system_with_volumes(client, openzfs_file_system):
    fs_id = openzfs_file_system["FileSystemId"]
    client.create_volume(
        VolumeType="OPENZFS",
        Name="data",
        OpenZFSConfiguration={
            "ParentVolumeId": openzfs_file_system["OpenZFSConfiguration"][
                "RootVolumeId"
            ]
        },
    )

    with pytest.raises(ClientError) as exc:
        client.delete_file_system(FileSystemId=fs_id)
    assert exc.value.response["Error"]["Code"] == "BadRequest"

    client.delete_file_system(
        FileSystemId=fs_id,
        OpenZFSConfiguration={"Options": ["DELETE_CHILD_VOLUMES_AND_SNAPSHOTS"]},
    )
    assert client.describe_file_systems()["FileSystems"] == []
    assert client.describe_volumes()["Volumes"] == []


def test_describe_volumes(client, ontap_file_system_id, svm_id, openzfs_file_system):
    other_svm_id = client.create_storage_virtual_machine(
        FileSystemId=ontap_file_system_id, Name="svm2"
    )["StorageVirtualMachine"]["StorageVirtualMachineId"]
    vol1 = client.create_volume(
        VolumeType="ONTAP",
        Name="vol1",
        OntapConfiguration={"StorageVirtualMachineId": svm_id, "SizeInMegabytes": 20},
    )["Volume"]["VolumeId"]
    vol2 = client.create_volume(
        VolumeType="ONTAP",
        Name="vol2",
        OntapConfiguration={
            "StorageVirtualMachineId": other_svm_id,
            "SizeInMegabytes": 20,
        },
    )["Volume"]["VolumeId"]

    volumes = client.describe_volumes()["Volumes"]
    # OpenZFS root volume, two SVM root volumes and the two volumes created above
    assert len(volumes) == 5
    assert {v["Lifecycle"] for v in volumes} == {"CREATED", "AVAILABLE"}

    volumes = client.describe_volumes(VolumeIds=[vol2])["Volumes"]
    assert [v["VolumeId"] for v in volumes] == [vol2]

    volumes = client.describe_volumes(
        Filters=[{"Name": "file-system-id", "Values": [ontap_file_system_id]}]
    )["Volumes"]
    assert {v["Name"] for v in volumes} == {"svm1_root", "svm2_root", "vol1", "vol2"}

    volumes = client.describe_volumes(
        Filters=[{"Name": "storage-virtual-machine-id", "Values": [svm_id]}]
    )["Volumes"]
    assert {v["Name"] for v in volumes} == {"svm1_root", "vol1"}
    assert vol1 in [v["VolumeId"] for v in volumes]


def test_describe_volumes_does_not_exist(client):
    with pytest.raises(ClientError) as exc:
        client.describe_volumes(VolumeIds=["fsvol-0123456789abcdef0"])
    assert exc.value.response["Error"]["Code"] == "VolumeNotFound"


def test_describe_volumes_pagination(client, svm_id):
    for i in range(2):
        client.create_volume(
            VolumeType="ONTAP",
            Name=f"vol{i}",
            OntapConfiguration={
                "StorageVirtualMachineId": svm_id,
                "SizeInMegabytes": 20,
            },
        )

    page1 = client.describe_volumes(MaxResults=2)
    assert len(page1["Volumes"]) == 2
    page2 = client.describe_volumes(MaxResults=2, NextToken=page1["NextToken"])
    assert len(page2["Volumes"]) == 1
    assert "NextToken" not in page2


def test_update_volume(client, svm_id):
    volume_id = client.create_volume(
        VolumeType="ONTAP",
        Name="vol1",
        OntapConfiguration={
            "StorageVirtualMachineId": svm_id,
            "JunctionPath": "/vol1",
            "SizeInMegabytes": 20,
        },
    )["Volume"]["VolumeId"]

    volume = client.update_volume(
        VolumeId=volume_id,
        Name="renamed",
        OntapConfiguration={
            "SizeInMegabytes": 40,
            "TieringPolicy": {"Name": "ALL"},
        },
    )["Volume"]

    assert volume["Name"] == "renamed"
    config = volume["OntapConfiguration"]
    assert config["SizeInMegabytes"] == 40
    assert config["SizeInBytes"] == 40 * 1024 * 1024
    assert config["TieringPolicy"] == {"Name": "ALL"}
    assert config["JunctionPath"] == "/vol1"
    assert config["StorageVirtualMachineId"] == svm_id

    described = client.describe_volumes(VolumeIds=[volume_id])["Volumes"][0]
    assert described["Name"] == "renamed"
    assert described["OntapConfiguration"]["SizeInMegabytes"] == 40

    with pytest.raises(ClientError) as exc:
        client.update_volume(VolumeId="fsvol-0123456789abcdef0", Name="renamed")
    assert exc.value.response["Error"]["Code"] == "VolumeNotFound"


def test_delete_ontap_volume(client, svm_id):
    def create(name):
        return client.create_volume(
            VolumeType="ONTAP",
            Name=name,
            OntapConfiguration={
                "StorageVirtualMachineId": svm_id,
                "SizeInMegabytes": 20,
            },
        )["Volume"]["VolumeId"]

    vol1, vol2 = create("vol1"), create("vol2")

    resp = client.delete_volume(
        VolumeId=vol1, OntapConfiguration={"SkipFinalBackup": True}
    )
    assert resp["VolumeId"] == vol1
    assert resp["Lifecycle"] == "DELETING"
    assert "OntapResponse" not in resp
    assert client.describe_backups()["Backups"] == []

    final_backup_tags = [{"Key": "Moto", "Value": "Hello"}]
    resp = client.delete_volume(
        VolumeId=vol2, OntapConfiguration={"FinalBackupTags": final_backup_tags}
    )
    assert resp["OntapResponse"]["FinalBackupTags"] == final_backup_tags
    backups = client.describe_backups(
        Filters=[{"Name": "volume-id", "Values": [vol2]}]
    )["Backups"]
    assert [b["BackupId"] for b in backups] == [resp["OntapResponse"]["FinalBackupId"]]
    assert backups[0]["Tags"] == final_backup_tags

    with pytest.raises(ClientError) as exc:
        client.delete_volume(VolumeId=vol2)
    assert exc.value.response["Error"]["Code"] == "VolumeNotFound"


def test_delete_storage_virtual_machine_with_volumes(client, svm_id):
    volume_id = client.create_volume(
        VolumeType="ONTAP",
        Name="vol1",
        OntapConfiguration={"StorageVirtualMachineId": svm_id, "SizeInMegabytes": 20},
    )["Volume"]["VolumeId"]

    with pytest.raises(ClientError) as exc:
        client.delete_storage_virtual_machine(StorageVirtualMachineId=svm_id)
    assert exc.value.response["Error"]["Code"] == "BadRequest"

    client.delete_volume(
        VolumeId=volume_id, OntapConfiguration={"SkipFinalBackup": True}
    )
    client.delete_storage_virtual_machine(StorageVirtualMachineId=svm_id)
    # The root volume is deleted together with its SVM
    assert client.describe_volumes()["Volumes"] == []


def test_tag_volume(client, svm_id):
    arn = client.create_volume(
        VolumeType="ONTAP",
        Name="vol1",
        OntapConfiguration={"StorageVirtualMachineId": svm_id, "SizeInMegabytes": 20},
        Tags=[{"Key": "Moto", "Value": "Hello"}],
    )["Volume"]["ResourceARN"]

    client.tag_resource(ResourceARN=arn, Tags=[{"Key": "Environment", "Value": "Dev"}])
    client.untag_resource(ResourceARN=arn, TagKeys=["Moto"])
    assert client.list_tags_for_resource(ResourceARN=arn)["Tags"] == [
        {"Key": "Environment", "Value": "Dev"}
    ]


@pytest.mark.parametrize(
    "file_system_type,configuration_key,response_key",
    [
        ("WINDOWS", "WindowsConfiguration", "WindowsResponse"),
        ("LUSTRE", "LustreConfiguration", "LustreResponse"),
        ("OPENZFS", "OpenZFSConfiguration", "OpenZFSResponse"),
    ],
)
def test_delete_file_system_final_backup_response(
    client, file_system_type, configuration_key, response_key
):
    fs_id = client.create_file_system(
        FileSystemType=file_system_type,
        StorageCapacity=1200,
        SubnetIds=[FAKE_SUBNET_ID],
    )["FileSystem"]["FileSystemId"]
    final_backup_tags = [{"Key": "Moto", "Value": "Hello"}]

    resp = client.delete_file_system(
        FileSystemId=fs_id,
        **{configuration_key: {"FinalBackupTags": final_backup_tags}},
    )

    assert resp["FileSystemId"] == fs_id
    assert resp["Lifecycle"] == "DELETING"
    assert resp[response_key] == {"FinalBackupTags": final_backup_tags}
    other_keys = {"WindowsResponse", "LustreResponse", "OpenZFSResponse"}
    assert not (other_keys - {response_key}) & set(resp)


def test_create_volume_backup(client, ontap_file_system_id, svm_id):
    volume_id = client.create_volume(
        VolumeType="ONTAP",
        Name="vol1",
        OntapConfiguration={"StorageVirtualMachineId": svm_id, "SizeInMegabytes": 20},
    )["Volume"]["VolumeId"]

    backup = client.create_backup(VolumeId=volume_id)["Backup"]
    assert backup["BackupId"].startswith("backup-")

    backups = client.describe_backups(
        Filters=[{"Name": "volume-id", "Values": [volume_id]}]
    )["Backups"]
    assert [b["BackupId"] for b in backups] == [backup["BackupId"]]
    backups = client.describe_backups(
        Filters=[{"Name": "file-system-id", "Values": [ontap_file_system_id]}]
    )["Backups"]
    assert [b["BackupId"] for b in backups] == [backup["BackupId"]]


def test_create_volume_backup_unknown_volume(client):
    with pytest.raises(ClientError) as exc:
        client.create_backup(VolumeId="fsvol-0123456789abcdef0")
    assert exc.value.response["Error"]["Code"] == "VolumeNotFound"
