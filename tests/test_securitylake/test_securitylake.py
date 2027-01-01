"""Unit tests for securitylake-supported APIs."""

import json

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws
from moto.core import DEFAULT_ACCOUNT_ID as ACCOUNT_ID

REGION = "us-east-1"
ROLE_ARN = f"arn:aws:iam::{ACCOUNT_ID}:role/AmazonSecurityLakeMetaStoreManagerV2"
IDENTITY = {"principal": "111122223333", "externalId": "external-id"}
AWS_SOURCE = {"awsLogSource": {"sourceName": "ROUTE53", "sourceVersion": "2.0"}}
CUSTOM_SOURCE_CONFIGURATION = {
    "crawlerConfiguration": {"roleArn": f"arn:aws:iam::{ACCOUNT_ID}:role/crawler"},
    "providerIdentity": IDENTITY,
}


def create_data_lake(client, regions=(REGION,), **kwargs):
    return client.create_data_lake(
        configurations=[{"region": region} for region in regions],
        metaStoreManagerRoleArn=ROLE_ARN,
        **kwargs,
    )["dataLakes"]


def create_subscriber(client, name="subscriber", **kwargs):
    return client.create_subscriber(
        subscriberName=name,
        subscriberIdentity=IDENTITY,
        sources=[AWS_SOURCE],
        **kwargs,
    )["subscriber"]


@mock_aws
def test_create_data_lake():
    client = boto3.client("securitylake", region_name=REGION)

    data_lakes = client.create_data_lake(
        configurations=[
            {"region": "us-east-1"},
            {
                "region": "eu-west-1",
                "encryptionConfiguration": {"kmsKeyId": "my-key"},
                "lifecycleConfiguration": {
                    "expiration": {"days": 365},
                    "transitions": [{"days": 30, "storageClass": "ONEZONE_IA"}],
                },
                "replicationConfiguration": {
                    "regions": ["us-east-1"],
                    "roleArn": f"arn:aws:iam::{ACCOUNT_ID}:role/replication",
                },
            },
        ],
        metaStoreManagerRoleArn=ROLE_ARN,
    )["dataLakes"]

    assert len(data_lakes) == 2
    default, custom = data_lakes
    assert default["region"] == "us-east-1"
    assert (
        default["dataLakeArn"]
        == f"arn:aws:securitylake:us-east-1:{ACCOUNT_ID}:data-lake/default"
    )
    assert default["createStatus"] == "COMPLETED"
    assert default["encryptionConfiguration"] == {"kmsKeyId": "S3_MANAGED_KEY"}
    assert default["s3BucketArn"].startswith(
        "arn:aws:s3:::aws-security-data-lake-us-east-1-"
    )
    assert "lifecycleConfiguration" not in default

    assert custom["region"] == "eu-west-1"
    assert (
        custom["dataLakeArn"]
        == f"arn:aws:securitylake:eu-west-1:{ACCOUNT_ID}:data-lake/default"
    )
    assert custom["encryptionConfiguration"] == {"kmsKeyId": "my-key"}
    assert custom["lifecycleConfiguration"] == {
        "expiration": {"days": 365},
        "transitions": [{"days": 30, "storageClass": "ONEZONE_IA"}],
    }
    assert custom["replicationConfiguration"]["regions"] == ["us-east-1"]


@mock_aws
def test_create_data_lake_already_exists():
    client = boto3.client("securitylake", region_name=REGION)
    existing = create_data_lake(client, tags=[{"key": "Env", "value": "prod"}])[0]

    # Enabled regions are updated, other regions are created
    data_lakes = client.create_data_lake(
        configurations=[
            {"region": "eu-west-1"},
            {"region": REGION, "lifecycleConfiguration": {"expiration": {"days": 7}}},
        ],
        metaStoreManagerRoleArn=ROLE_ARN,
    )["dataLakes"]

    assert [dl["region"] for dl in data_lakes] == ["eu-west-1", REGION]
    updated = data_lakes[1]
    assert updated["dataLakeArn"] == existing["dataLakeArn"]
    assert updated["s3BucketArn"] == existing["s3BucketArn"]
    assert updated["lifecycleConfiguration"] == {"expiration": {"days": 7}}
    assert updated["encryptionConfiguration"] == existing["encryptionConfiguration"]
    assert client.list_tags_for_resource(resourceArn=updated["dataLakeArn"])[
        "tags"
    ] == [{"key": "Env", "value": "prod"}]
    assert len(client.list_data_lakes()["dataLakes"]) == 2


@mock_aws
def test_create_data_lake_unknown_region():
    client = boto3.client("securitylake", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        create_data_lake(client, regions=["mars-north-1"])
    err = exc.value.response
    assert err["Error"]["Code"] == "BadRequestException"
    assert err["ResponseMetadata"]["HTTPStatusCode"] == 400


@mock_aws
def test_create_data_lake_creates_bucket():
    client = boto3.client("securitylake", region_name=REGION)
    s3 = boto3.client("s3", region_name=REGION)

    default, encrypted = client.create_data_lake(
        configurations=[
            {"region": "us-east-1"},
            {"region": "eu-west-1", "encryptionConfiguration": {"kmsKeyId": "my-key"}},
        ],
        metaStoreManagerRoleArn=ROLE_ARN,
    )["dataLakes"]
    bucket_arn = default["s3BucketArn"]
    bucket = bucket_arn.split(":::")[1]
    encrypted_bucket = encrypted["s3BucketArn"].split(":::")[1]

    assert {bucket, encrypted_bucket} == {
        b["Name"] for b in s3.list_buckets()["Buckets"]
    }
    assert len(bucket) <= 63
    assert s3.get_bucket_location(Bucket=encrypted_bucket)["LocationConstraint"] == (
        "eu-west-1"
    )

    policy = json.loads(s3.get_bucket_policy(Bucket=bucket)["Policy"])
    deny_insecure, allow_service = policy["Statement"]
    assert deny_insecure["Effect"] == "Deny"
    assert deny_insecure["Condition"] == {"Bool": {"aws:SecureTransport": "false"}}
    assert deny_insecure["Resource"] == [f"{bucket_arn}/*", bucket_arn]
    assert allow_service["Principal"] == {"Service": "securitylake.amazonaws.com"}
    assert allow_service["Action"] == "s3:PutObject"
    assert allow_service["Condition"]["StringEquals"] == {
        "aws:SourceAccount": ACCOUNT_ID,
        "s3:x-amz-acl": "bucket-owner-full-control",
    }

    def default_encryption(name):
        config = s3.get_bucket_encryption(Bucket=name)
        rule = config["ServerSideEncryptionConfiguration"]["Rules"][0]
        return rule["ApplyServerSideEncryptionByDefault"]

    assert default_encryption(bucket) == {"SSEAlgorithm": "AES256"}
    assert default_encryption(encrypted_bucket) == {
        "SSEAlgorithm": "aws:kms",
        "KMSMasterKeyID": "my-key",
    }

    assert s3.get_public_access_block(Bucket=bucket)[
        "PublicAccessBlockConfiguration"
    ] == {
        "BlockPublicAcls": True,
        "IgnorePublicAcls": True,
        "BlockPublicPolicy": True,
        "RestrictPublicBuckets": True,
    }

    # The bucket policy can be replaced like any other
    s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps({"Statement": []}))
    assert json.loads(s3.get_bucket_policy(Bucket=bucket)["Policy"]) == {
        "Statement": []
    }

    # The bucket outlives the data lake
    client.delete_data_lake(regions=["us-east-1"])
    assert bucket in {b["Name"] for b in s3.list_buckets()["Buckets"]}


@mock_aws
def test_list_data_lakes_across_regions():
    client = boto3.client("securitylake", region_name=REGION)
    assert client.list_data_lakes()["dataLakes"] == []

    create_data_lake(client, regions=["us-east-1", "eu-west-1", "ap-southeast-2"])

    # Data lakes in every region are returned, regardless of the client region
    other_region = boto3.client("securitylake", region_name="us-west-2")
    for securitylake in (client, other_region):
        data_lakes = securitylake.list_data_lakes()["dataLakes"]
        assert [dl["region"] for dl in data_lakes] == [
            "ap-southeast-2",
            "eu-west-1",
            "us-east-1",
        ]

    data_lakes = other_region.list_data_lakes(regions=["eu-west-1", "us-west-2"])
    assert [dl["region"] for dl in data_lakes["dataLakes"]] == ["eu-west-1"]

    # Check whether Security Lake is enabled in every region
    all_regions = boto3.session.Session().get_available_regions("securitylake")
    enabled = {dl["region"] for dl in client.list_data_lakes()["dataLakes"]}
    assert set(all_regions) - enabled
    create_data_lake(client, regions=sorted(set(all_regions) - enabled))
    enabled = {dl["region"] for dl in client.list_data_lakes()["dataLakes"]}
    assert enabled == set(all_regions)


@mock_aws
def test_update_data_lake():
    client = boto3.client("securitylake", region_name=REGION)
    s3 = boto3.client("s3", region_name=REGION)
    create_data_lake(client, regions=["us-east-1", "eu-west-1"])

    updated = client.update_data_lake(
        configurations=[
            {
                "region": "eu-west-1",
                "encryptionConfiguration": {"kmsKeyId": "my-key"},
                "lifecycleConfiguration": {"expiration": {"days": 7}},
            }
        ]
    )["dataLakes"]

    assert len(updated) == 1
    assert updated[0]["region"] == "eu-west-1"
    assert updated[0]["encryptionConfiguration"] == {"kmsKeyId": "my-key"}
    assert updated[0]["lifecycleConfiguration"] == {"expiration": {"days": 7}}
    assert updated[0]["updateStatus"]["status"] == "COMPLETED"
    assert updated[0]["updateStatus"]["requestId"]

    by_region = {dl["region"]: dl for dl in client.list_data_lakes()["dataLakes"]}
    assert by_region["eu-west-1"]["lifecycleConfiguration"] == {
        "expiration": {"days": 7}
    }
    assert by_region["us-east-1"]["encryptionConfiguration"] == {
        "kmsKeyId": "S3_MANAGED_KEY"
    }
    assert "updateStatus" not in by_region["us-east-1"]

    bucket = updated[0]["s3BucketArn"].split(":::")[1]
    rule = s3.get_bucket_encryption(Bucket=bucket)["ServerSideEncryptionConfiguration"][
        "Rules"
    ][0]
    assert rule["ApplyServerSideEncryptionByDefault"]["KMSMasterKeyID"] == "my-key"


@mock_aws
def test_update_data_lake_unknown():
    client = boto3.client("securitylake", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        client.update_data_lake(configurations=[{"region": REGION}])
    err = exc.value.response
    assert err["Error"]["Code"] == "ResourceNotFoundException"
    assert err["ResponseMetadata"]["HTTPStatusCode"] == 404


@mock_aws
def test_delete_data_lake():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client, regions=["us-east-1", "eu-west-1"])

    client.delete_data_lake(regions=["eu-west-1"])

    assert [dl["region"] for dl in client.list_data_lakes()["dataLakes"]] == [REGION]

    with pytest.raises(ClientError) as exc:
        client.delete_data_lake(regions=["eu-west-1"])
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"

    # A data lake can be created again
    create_data_lake(client, regions=["eu-west-1"])
    assert len(client.list_data_lakes()["dataLakes"]) == 2


@mock_aws
def test_aws_log_sources():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client, regions=["us-east-1", "eu-west-1"])
    assert client.list_log_sources()["sources"] == []

    resp = client.create_aws_log_source(
        sources=[
            {"regions": ["us-east-1", "eu-west-1"], "sourceName": "ROUTE53"},
            {
                "regions": ["us-east-1"],
                "sourceName": "VPC_FLOW",
                "sourceVersion": "1.0",
                "accounts": [ACCOUNT_ID, "111122223333"],
            },
        ]
    )
    assert resp["failed"] == []

    route53 = {"awsLogSource": {"sourceName": "ROUTE53", "sourceVersion": "2.0"}}
    vpc_flow = {"awsLogSource": {"sourceName": "VPC_FLOW", "sourceVersion": "1.0"}}
    assert client.list_log_sources()["sources"] == [
        {"account": ACCOUNT_ID, "region": "eu-west-1", "sources": [route53]},
        {"account": "111122223333", "region": "us-east-1", "sources": [vpc_flow]},
        {"account": ACCOUNT_ID, "region": "us-east-1", "sources": [route53, vpc_flow]},
    ]

    # Filters
    assert client.list_log_sources(regions=["eu-west-1"])["sources"] == [
        {"account": ACCOUNT_ID, "region": "eu-west-1", "sources": [route53]}
    ]
    assert client.list_log_sources(accounts=["111122223333"])["sources"] == [
        {"account": "111122223333", "region": "us-east-1", "sources": [vpc_flow]}
    ]
    sources = client.list_log_sources(
        sources=[{"awsLogSource": {"sourceName": "VPC_FLOW"}}]
    )["sources"]
    assert [(s["account"], s["sources"]) for s in sources] == [
        ("111122223333", [vpc_flow]),
        (ACCOUNT_ID, [vpc_flow]),
    ]

    # Pagination
    page = client.list_log_sources(maxResults=2)
    assert len(page["sources"]) == 2
    page = client.list_log_sources(maxResults=2, nextToken=page["nextToken"])
    assert len(page["sources"]) == 1
    assert "nextToken" not in page

    resp = client.delete_aws_log_source(
        sources=[{"regions": ["us-east-1", "eu-west-1"], "sourceName": "ROUTE53"}]
    )
    assert resp["failed"] == []
    assert client.list_log_sources()["sources"] == [
        {"account": "111122223333", "region": "us-east-1", "sources": [vpc_flow]},
        {"account": ACCOUNT_ID, "region": "us-east-1", "sources": [vpc_flow]},
    ]


@mock_aws
def test_create_aws_log_source_without_data_lake():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client)

    with pytest.raises(ClientError) as exc:
        client.create_aws_log_source(
            sources=[{"regions": ["us-east-1", "eu-west-1"], "sourceName": "ROUTE53"}]
        )
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"
    assert client.list_log_sources()["sources"] == []


@mock_aws
def test_custom_log_sources():
    client = boto3.client("securitylake", region_name=REGION)
    data_lake = create_data_lake(client)[0]
    bucket = data_lake["s3BucketArn"].split(":::")[1]

    source = client.create_custom_log_source(
        sourceName="my-source",
        eventClasses=["DNS_ACTIVITY"],
        configuration=CUSTOM_SOURCE_CONFIGURATION,
    )["source"]

    assert source["sourceName"] == "my-source"
    assert source["sourceVersion"] == "1.0"
    assert source["provider"]["location"] == f"s3://{bucket}/ext/my-source/"
    assert source["provider"]["roleArn"].startswith(f"arn:aws:iam::{ACCOUNT_ID}:role/")
    assert set(source["attributes"]) == {"crawlerArn", "databaseArn", "tableArn"}

    assert client.list_log_sources()["sources"] == [
        {
            "account": ACCOUNT_ID,
            "region": REGION,
            "sources": [{"customLogSource": source}],
        }
    ]

    with pytest.raises(ClientError) as exc:
        client.create_custom_log_source(
            sourceName="my-source", configuration=CUSTOM_SOURCE_CONFIGURATION
        )
    assert exc.value.response["Error"]["Code"] == "ConflictException"

    client.delete_custom_log_source(sourceName="my-source")
    assert client.list_log_sources()["sources"] == []

    with pytest.raises(ClientError) as exc:
        client.delete_custom_log_source(sourceName="my-source")
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_create_custom_log_source_without_data_lake():
    client = boto3.client("securitylake", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        client.create_custom_log_source(
            sourceName="my-source", configuration=CUSTOM_SOURCE_CONFIGURATION
        )
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_get_data_lake_sources():
    client = boto3.client("securitylake", region_name=REGION)
    assert client.get_data_lake_sources()["dataLakeSources"] == []

    data_lake = create_data_lake(client)[0]
    client.create_aws_log_source(
        sources=[
            {
                "regions": [REGION],
                "sourceName": "ROUTE53",
                "accounts": [ACCOUNT_ID, "111122223333"],
            }
        ]
    )
    client.create_custom_log_source(
        sourceName="my-source",
        eventClasses=["DNS_ACTIVITY"],
        configuration=CUSTOM_SOURCE_CONFIGURATION,
    )

    resp = client.get_data_lake_sources()
    statuses = [{"resource": data_lake["dataLakeArn"], "status": "COLLECTING"}]
    assert resp["dataLakeArn"] == data_lake["dataLakeArn"]
    assert resp["dataLakeSources"] == [
        {
            "account": "111122223333",
            "sourceName": "ROUTE53",
            "sourceStatuses": statuses,
        },
        {"account": ACCOUNT_ID, "sourceName": "ROUTE53", "sourceStatuses": statuses},
        {
            "account": ACCOUNT_ID,
            "sourceName": "my-source",
            "eventClasses": ["DNS_ACTIVITY"],
            "sourceStatuses": statuses,
        },
    ]

    resp = client.get_data_lake_sources(accounts=["111122223333"])
    assert [s["account"] for s in resp["dataLakeSources"]] == ["111122223333"]

    page = client.get_data_lake_sources(maxResults=2)
    assert len(page["dataLakeSources"]) == 2
    page = client.get_data_lake_sources(maxResults=2, nextToken=page["nextToken"])
    assert [s["sourceName"] for s in page["dataLakeSources"]] == ["my-source"]
    assert "nextToken" not in page


@mock_aws
def test_data_lake_organization_configuration():
    client = boto3.client("securitylake", region_name=REGION)
    assert (
        client.get_data_lake_organization_configuration()["autoEnableNewAccount"] == []
    )

    route53 = {"sourceName": "ROUTE53", "sourceVersion": "2.0"}
    vpc_flow = {"sourceName": "VPC_FLOW", "sourceVersion": "2.0"}
    client.create_data_lake_organization_configuration(
        autoEnableNewAccount=[
            {"region": "us-east-1", "sources": [route53, vpc_flow]},
            {"region": "eu-west-1", "sources": [route53]},
        ]
    )

    # The configuration applies to the organization, not a region
    other_region = boto3.client("securitylake", region_name="eu-west-1")
    assert other_region.get_data_lake_organization_configuration()[
        "autoEnableNewAccount"
    ] == [
        {"region": "eu-west-1", "sources": [route53]},
        {"region": "us-east-1", "sources": [route53, vpc_flow]},
    ]

    other_region.delete_data_lake_organization_configuration(
        autoEnableNewAccount=[
            {"region": "us-east-1", "sources": [vpc_flow]},
            {"region": "eu-west-1", "sources": [route53]},
        ]
    )
    assert client.get_data_lake_organization_configuration()[
        "autoEnableNewAccount"
    ] == [{"region": "us-east-1", "sources": [route53]}]


@mock_aws
def test_data_lake_delegated_administrator():
    client = boto3.client("securitylake", region_name=REGION)
    organizations = boto3.client("organizations", region_name=REGION)
    organizations.create_organization(FeatureSet="ALL")
    account_id = organizations.create_account(
        AccountName="security", Email="security@example.com"
    )["CreateAccountStatus"]["AccountId"]

    client.register_data_lake_delegated_administrator(accountId=account_id)

    admins = organizations.list_delegated_administrators(
        ServicePrincipal="securitylake.amazonaws.com"
    )["DelegatedAdministrators"]
    assert [admin["Id"] for admin in admins] == [account_id]

    client.deregister_data_lake_delegated_administrator()

    admins = organizations.list_delegated_administrators(
        ServicePrincipal="securitylake.amazonaws.com"
    )["DelegatedAdministrators"]
    assert admins == []


@mock_aws
def test_register_data_lake_delegated_administrator_errors():
    client = boto3.client("securitylake", region_name=REGION)
    organizations = boto3.client("organizations", region_name=REGION)
    organizations.create_organization(FeatureSet="ALL")
    account_id = organizations.create_account(
        AccountName="security", Email="security@example.com"
    )["CreateAccountStatus"]["AccountId"]

    # Neither the management account nor an unknown account can be registered
    for invalid in (ACCOUNT_ID, "999988887777"):
        with pytest.raises(ClientError) as exc:
            client.register_data_lake_delegated_administrator(accountId=invalid)
        err = exc.value.response
        assert err["Error"]["Code"] == "BadRequestException"
        assert err["ResponseMetadata"]["HTTPStatusCode"] == 400

    # An account that is already a delegated administrator in Organizations
    organizations.enable_aws_service_access(
        ServicePrincipal="securitylake.amazonaws.com"
    )
    organizations.register_delegated_administrator(
        AccountId=account_id, ServicePrincipal="securitylake.amazonaws.com"
    )
    client.register_data_lake_delegated_administrator(accountId=account_id)

    with pytest.raises(ClientError) as exc:
        client.register_data_lake_delegated_administrator(accountId=account_id)
    err = exc.value.response
    assert err["Error"]["Code"] == "ConflictException"
    assert err["resourceName"] == account_id

    # Deregistering works if the account was already removed in Organizations
    organizations.deregister_delegated_administrator(
        AccountId=account_id, ServicePrincipal="securitylake.amazonaws.com"
    )
    client.deregister_data_lake_delegated_administrator()
    client.register_data_lake_delegated_administrator(accountId=account_id)


@mock_aws
def test_data_lake_delegated_administrator_without_organization():
    client = boto3.client("securitylake", region_name=REGION)

    client.register_data_lake_delegated_administrator(accountId="111122223333")
    client.deregister_data_lake_delegated_administrator()
    client.deregister_data_lake_delegated_administrator()


@mock_aws
def test_data_lake_exception_subscription():
    client = boto3.client("securitylake", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        client.get_data_lake_exception_subscription()
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"

    client.create_data_lake_exception_subscription(
        subscriptionProtocol="email",
        notificationEndpoint="security@example.com",
        exceptionTimeToLive=30,
    )
    resp = client.get_data_lake_exception_subscription()
    assert resp["subscriptionProtocol"] == "email"
    assert resp["notificationEndpoint"] == "security@example.com"
    assert resp["exceptionTimeToLive"] == 30

    with pytest.raises(ClientError) as exc:
        client.create_data_lake_exception_subscription(
            subscriptionProtocol="email", notificationEndpoint="other@example.com"
        )
    assert exc.value.response["Error"]["Code"] == "ConflictException"

    client.update_data_lake_exception_subscription(
        subscriptionProtocol="sms", notificationEndpoint="+15555550100"
    )
    resp = client.get_data_lake_exception_subscription()
    assert resp["subscriptionProtocol"] == "sms"
    assert resp["notificationEndpoint"] == "+15555550100"
    assert resp["exceptionTimeToLive"] == 30

    client.delete_data_lake_exception_subscription()
    with pytest.raises(ClientError) as exc:
        client.delete_data_lake_exception_subscription()
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_list_data_lake_exceptions():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client)

    assert client.list_data_lake_exceptions()["exceptions"] == []
    assert client.list_data_lake_exceptions(regions=[REGION])["exceptions"] == []


@mock_aws
def test_create_subscriber():
    client = boto3.client("securitylake", region_name=REGION)
    data_lake = create_data_lake(client)[0]

    subscriber = create_subscriber(
        client, subscriberDescription="my subscriber", accessTypes=["S3"]
    )

    subscriber_id = subscriber["subscriberId"]
    assert (
        subscriber["subscriberArn"]
        == f"arn:aws:securitylake:{REGION}:{ACCOUNT_ID}:subscriber/{subscriber_id}"
    )
    assert subscriber["subscriberName"] == "subscriber"
    assert subscriber["subscriberDescription"] == "my subscriber"
    assert subscriber["subscriberIdentity"] == IDENTITY
    assert subscriber["subscriberStatus"] == "ACTIVE"
    assert subscriber["sources"] == [AWS_SOURCE]
    assert subscriber["accessTypes"] == ["S3"]
    assert subscriber["s3BucketArn"] == data_lake["s3BucketArn"]
    assert subscriber["roleArn"].startswith(f"arn:aws:iam::{ACCOUNT_ID}:role/")
    assert "resourceShareArn" not in subscriber
    assert subscriber["createdAt"] == subscriber["updatedAt"]

    assert client.get_subscriber(subscriberId=subscriber_id)["subscriber"] == subscriber


@mock_aws
def test_create_subscriber_lakeformation():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client)

    subscriber = create_subscriber(client, accessTypes=["LAKEFORMATION"])

    assert subscriber["accessTypes"] == ["LAKEFORMATION"]
    assert subscriber["resourceShareArn"].startswith(
        f"arn:aws:ram:{REGION}:{ACCOUNT_ID}:resource-share/"
    )
    assert subscriber["resourceShareName"]
    assert "roleArn" not in subscriber
    assert "s3BucketArn" not in subscriber


@mock_aws
def test_create_subscriber_errors():
    client = boto3.client("securitylake", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        create_subscriber(client)
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"

    create_data_lake(client)
    create_subscriber(client)
    with pytest.raises(ClientError) as exc:
        create_subscriber(client)
    err = exc.value.response
    assert err["Error"]["Code"] == "ConflictException"
    assert err["resourceName"] == "subscriber"


@mock_aws
def test_list_subscribers():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client, regions=[REGION, "eu-west-1"])
    assert client.list_subscribers()["subscribers"] == []

    ids = [create_subscriber(client, name=f"s{i}")["subscriberId"] for i in range(3)]

    subscribers = client.list_subscribers()["subscribers"]
    assert [s["subscriberId"] for s in subscribers] == ids

    page = client.list_subscribers(maxResults=2)
    assert [s["subscriberId"] for s in page["subscribers"]] == ids[:2]
    page = client.list_subscribers(maxResults=2, nextToken=page["nextToken"])
    assert [s["subscriberId"] for s in page["subscribers"]] == ids[2:]
    assert "nextToken" not in page

    # Subscribers are regional
    other_region = boto3.client("securitylake", region_name="eu-west-1")
    assert other_region.list_subscribers()["subscribers"] == []


@mock_aws
def test_update_subscriber():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client)
    subscriber = create_subscriber(client, subscriberDescription="before")
    new_source = {"awsLogSource": {"sourceName": "VPC_FLOW", "sourceVersion": "2.0"}}

    updated = client.update_subscriber(
        subscriberId=subscriber["subscriberId"],
        subscriberName="renamed",
        subscriberDescription="after",
        sources=[new_source],
    )["subscriber"]

    assert updated["subscriberName"] == "renamed"
    assert updated["subscriberDescription"] == "after"
    assert updated["sources"] == [new_source]
    assert updated["subscriberIdentity"] == IDENTITY
    assert updated["updatedAt"] >= subscriber["createdAt"]
    assert (
        client.get_subscriber(subscriberId=subscriber["subscriberId"])["subscriber"]
        == updated
    )


@mock_aws
def test_delete_subscriber():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client)
    subscriber_id = create_subscriber(client)["subscriberId"]

    client.delete_subscriber(subscriberId=subscriber_id)

    assert client.list_subscribers()["subscribers"] == []
    for operation in (client.get_subscriber, client.delete_subscriber):
        with pytest.raises(ClientError) as exc:
            operation(subscriberId=subscriber_id)
        err = exc.value.response
        assert err["Error"]["Code"] == "ResourceNotFoundException"
        assert err["resourceName"] == subscriber_id
    with pytest.raises(ClientError) as exc:
        client.update_subscriber(subscriberId=subscriber_id, subscriberName="x")
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_subscriber_notification():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client)
    subscriber_id = create_subscriber(client)["subscriberId"]

    endpoint = client.create_subscriber_notification(
        subscriberId=subscriber_id,
        configuration={"sqsNotificationConfiguration": {}},
    )["subscriberEndpoint"]
    assert endpoint.startswith(f"arn:aws:sqs:{REGION}:{ACCOUNT_ID}:AmazonSecurityLake-")
    subscriber = client.get_subscriber(subscriberId=subscriber_id)["subscriber"]
    assert subscriber["subscriberEndpoint"] == endpoint

    with pytest.raises(ClientError) as exc:
        client.create_subscriber_notification(
            subscriberId=subscriber_id,
            configuration={"sqsNotificationConfiguration": {}},
        )
    assert exc.value.response["Error"]["Code"] == "ConflictException"

    endpoint = client.update_subscriber_notification(
        subscriberId=subscriber_id,
        configuration={
            "httpsNotificationConfiguration": {
                "endpoint": "https://example.com/security-lake",
                "targetRoleArn": f"arn:aws:iam::{ACCOUNT_ID}:role/events",
            }
        },
    )["subscriberEndpoint"]
    assert endpoint == "https://example.com/security-lake"
    subscriber = client.get_subscriber(subscriberId=subscriber_id)["subscriber"]
    assert subscriber["subscriberEndpoint"] == endpoint

    client.delete_subscriber_notification(subscriberId=subscriber_id)
    subscriber = client.get_subscriber(subscriberId=subscriber_id)["subscriber"]
    assert "subscriberEndpoint" not in subscriber

    with pytest.raises(ClientError) as exc:
        client.delete_subscriber_notification(subscriberId=subscriber_id)
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_tag_data_lake():
    client = boto3.client("securitylake", region_name=REGION)
    tags = [{"key": "Env", "value": "prod"}]
    data_lakes = create_data_lake(client, regions=[REGION, "eu-west-1"], tags=tags)
    arn, other_arn = (dl["dataLakeArn"] for dl in data_lakes)

    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == tags
    assert client.list_tags_for_resource(resourceArn=other_arn)["tags"] == tags

    client.tag_resource(
        resourceArn=arn,
        tags=[{"key": "Env", "value": "dev"}, {"key": "owner", "value": "security"}],
    )
    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == [
        {"key": "Env", "value": "dev"},
        {"key": "owner", "value": "security"},
    ]
    # Every regional data lake has its own tags
    assert client.list_tags_for_resource(resourceArn=other_arn)["tags"] == tags

    client.untag_resource(resourceArn=arn, tagKeys=["Env", "unknown"])
    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == [
        {"key": "owner", "value": "security"}
    ]


@mock_aws
def test_tag_subscriber():
    client = boto3.client("securitylake", region_name=REGION)
    create_data_lake(client)
    tags = [{"key": "Env", "value": "prod"}]
    arn = create_subscriber(client, tags=tags)["subscriberArn"]
    untagged_arn = create_subscriber(client, name="untagged")["subscriberArn"]

    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == tags
    assert client.list_tags_for_resource(resourceArn=untagged_arn)["tags"] == []

    client.tag_resource(resourceArn=arn, tags=[{"key": "owner", "value": "security"}])
    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == [
        {"key": "Env", "value": "prod"},
        {"key": "owner", "value": "security"},
    ]

    client.untag_resource(resourceArn=arn, tagKeys=["Env"])
    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == [
        {"key": "owner", "value": "security"}
    ]


@mock_aws
@pytest.mark.parametrize(
    "resource",
    ["data-lake/default", "subscriber/unknown", "something/else"],
)
def test_tag_unknown_resource(resource):
    client = boto3.client("securitylake", region_name=REGION)
    arn = f"arn:aws:securitylake:{REGION}:{ACCOUNT_ID}:{resource}"

    for operation, kwargs in (
        (client.list_tags_for_resource, {}),
        (client.tag_resource, {"tags": [{"key": "k", "value": "v"}]}),
        (client.untag_resource, {"tagKeys": ["k"]}),
    ):
        with pytest.raises(ClientError) as exc:
            operation(resourceArn=arn, **kwargs)
        err = exc.value.response
        assert err["Error"]["Code"] == "ResourceNotFoundException"
        assert err["ResponseMetadata"]["HTTPStatusCode"] == 404
