import json

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws
from moto.core import DEFAULT_ACCOUNT_ID as ACCOUNT_ID

REGION = "us-east-1"
BUCKET = "my-bucket--use1-az4--x-s3"
BUCKET_ARN = f"arn:aws:s3express:{REGION}:{ACCOUNT_ID}:bucket/{BUCKET}"


def create_directory_bucket(client, name=BUCKET):
    zone = name.split("--")[1]
    return client.create_bucket(
        Bucket=name,
        CreateBucketConfiguration={
            "Location": {"Type": "AvailabilityZone", "Name": zone},
            "Bucket": {
                "Type": "Directory",
                "DataRedundancy": "SingleAvailabilityZone",
            },
        },
    )


@mock_aws
def test_create_directory_bucket():
    client = boto3.client("s3", region_name=REGION)

    resp = create_directory_bucket(client)

    assert resp["BucketArn"] == BUCKET_ARN
    assert client.head_bucket(Bucket=BUCKET)["BucketRegion"] == REGION


@mock_aws
def test_list_directory_buckets():
    client = boto3.client("s3", region_name=REGION)
    client.create_bucket(Bucket="general-purpose-bucket")
    assert client.list_directory_buckets()["Buckets"] == []
    create_directory_bucket(client)

    buckets = client.list_directory_buckets()["Buckets"]

    assert len(buckets) == 1
    assert buckets[0]["Name"] == BUCKET
    assert buckets[0]["BucketArn"] == BUCKET_ARN
    assert buckets[0]["CreationDate"]
    # Directory buckets and general purpose buckets are listed separately
    assert [b["Name"] for b in client.list_buckets()["Buckets"]] == [
        "general-purpose-bucket"
    ]


@mock_aws
def test_list_directory_buckets_is_regional():
    client = boto3.client("s3", region_name=REGION)
    other = boto3.client("s3", region_name="eu-west-1")
    other_bucket = "my-bucket--euw1-az1--x-s3"
    create_directory_bucket(client)

    resp = create_directory_bucket(other, name=other_bucket)

    assert (
        resp["BucketArn"]
        == f"arn:aws:s3express:eu-west-1:{ACCOUNT_ID}:bucket/{other_bucket}"
    )
    assert [b["Name"] for b in client.list_directory_buckets()["Buckets"]] == [BUCKET]
    assert [b["Name"] for b in other.list_directory_buckets()["Buckets"]] == [
        other_bucket
    ]


@mock_aws
def test_delete_directory_bucket():
    client = boto3.client("s3", region_name=REGION)
    create_directory_bucket(client)

    client.delete_bucket(Bucket=BUCKET)

    assert client.list_directory_buckets()["Buckets"] == []


@mock_aws
def test_create_session():
    client = boto3.client("s3", region_name=REGION)
    create_directory_bucket(client)

    credentials = client.create_session(Bucket=BUCKET)["Credentials"]

    assert credentials["AccessKeyId"]
    assert credentials["SecretAccessKey"]
    assert credentials["SessionToken"]
    assert credentials["Expiration"]


@mock_aws
def test_directory_bucket_objects():
    client = boto3.client("s3", region_name=REGION)
    create_directory_bucket(client)

    client.put_object(Bucket=BUCKET, Key="folder/key", Body=b"data")

    assert client.get_object(Bucket=BUCKET, Key="folder/key")["Body"].read() == b"data"
    keys = [o["Key"] for o in client.list_objects_v2(Bucket=BUCKET)["Contents"]]
    assert keys == ["folder/key"]

    client.delete_object(Bucket=BUCKET, Key="folder/key")
    assert "Contents" not in client.list_objects_v2(Bucket=BUCKET)


@mock_aws
def test_directory_bucket_policy():
    client = boto3.client("s3", region_name=REGION)
    create_directory_bucket(client)
    policy = json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "DenyNonSecureTransport",
                    "Effect": "Deny",
                    "Principal": "*",
                    "Action": "s3express:*",
                    "Resource": BUCKET_ARN,
                    "Condition": {"Bool": {"aws:SecureTransport": "false"}},
                }
            ],
        }
    )

    with pytest.raises(ClientError) as exc:
        client.get_bucket_policy(Bucket=BUCKET)
    assert exc.value.response["Error"]["Code"] == "NoSuchBucketPolicy"

    client.put_bucket_policy(Bucket=BUCKET, Policy=policy)
    assert client.get_bucket_policy(Bucket=BUCKET)["Policy"] == policy

    client.delete_bucket_policy(Bucket=BUCKET)
    with pytest.raises(ClientError) as exc:
        client.get_bucket_policy(Bucket=BUCKET)
    assert exc.value.response["Error"]["Code"] == "NoSuchBucketPolicy"


@mock_aws
def test_directory_bucket_inventory_configuration():
    client = boto3.client("s3", region_name=REGION)
    create_directory_bucket(client)
    configuration = {
        "Destination": {
            "S3BucketDestination": {"Bucket": "arn:aws:s3:::dest", "Format": "CSV"}
        },
        "IsEnabled": True,
        "Id": "inventory",
        "IncludedObjectVersions": "Current",
        "OptionalFields": ["Size", "LastModifiedDate"],
        "Schedule": {"Frequency": "Daily"},
    }
    resp = client.list_bucket_inventory_configurations(Bucket=BUCKET)
    assert "InventoryConfigurationList" not in resp

    client.put_bucket_inventory_configuration(
        Bucket=BUCKET, Id="inventory", InventoryConfiguration=configuration
    )

    resp = client.list_bucket_inventory_configurations(Bucket=BUCKET)
    assert [c["Id"] for c in resp["InventoryConfigurationList"]] == ["inventory"]
    assert resp["InventoryConfigurationList"][0]["OptionalFields"] == [
        "Size",
        "LastModifiedDate",
    ]

    client.delete_bucket_inventory_configuration(Bucket=BUCKET, Id="inventory")

    resp = client.list_bucket_inventory_configurations(Bucket=BUCKET)
    assert "InventoryConfigurationList" not in resp

    with pytest.raises(ClientError) as exc:
        client.delete_bucket_inventory_configuration(Bucket=BUCKET, Id="inventory")
    assert exc.value.response["Error"]["Code"] == "NoSuchInventoryConfig"
