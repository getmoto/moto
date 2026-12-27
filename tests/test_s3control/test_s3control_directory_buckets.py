import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws
from moto.core import DEFAULT_ACCOUNT_ID as ACCOUNT_ID
from tests.test_s3.test_s3_directory_buckets import (
    BUCKET,
    BUCKET_ARN,
    REGION,
    create_directory_bucket,
)

ACCESS_POINT = "my-ap--use1-az4--xa-s3"
ACCESS_POINT_ARN = f"arn:aws:s3express:{REGION}:{ACCOUNT_ID}:accesspoint/{ACCESS_POINT}"


@mock_aws
def test_directory_bucket_tagging():
    s3 = boto3.client("s3", region_name=REGION)
    client = boto3.client("s3control", region_name=REGION)
    create_directory_bucket(s3)

    client.tag_resource(
        AccountId=ACCOUNT_ID,
        ResourceArn=BUCKET_ARN,
        Tags=[{"Key": "k1", "Value": "v1"}, {"Key": "k2", "Value": "v2"}],
    )

    tags = client.list_tags_for_resource(AccountId=ACCOUNT_ID, ResourceArn=BUCKET_ARN)
    assert tags["Tags"] == [{"Key": "k1", "Value": "v1"}, {"Key": "k2", "Value": "v2"}]

    client.untag_resource(AccountId=ACCOUNT_ID, ResourceArn=BUCKET_ARN, TagKeys=["k1"])

    tags = client.list_tags_for_resource(AccountId=ACCOUNT_ID, ResourceArn=BUCKET_ARN)
    assert tags["Tags"] == [{"Key": "k2", "Value": "v2"}]


@mock_aws
def test_create_access_point_for_directory_bucket():
    s3 = boto3.client("s3", region_name=REGION)
    client = boto3.client("s3control", region_name=REGION)
    create_directory_bucket(s3)

    resp = client.create_access_point(
        AccountId=ACCOUNT_ID, Name=ACCESS_POINT, Bucket=BUCKET
    )

    assert resp["AccessPointArn"] == ACCESS_POINT_ARN
    assert resp["Alias"] == ACCESS_POINT

    resp = client.get_access_point(AccountId=ACCOUNT_ID, Name=ACCESS_POINT)
    assert resp["Name"] == ACCESS_POINT
    assert resp["Bucket"] == BUCKET
    assert resp["AccessPointArn"] == ACCESS_POINT_ARN


@mock_aws
def test_list_access_points_for_directory_buckets():
    s3 = boto3.client("s3", region_name=REGION)
    client = boto3.client("s3control", region_name=REGION)
    other_bucket = "other-bucket--use1-az4--x-s3"
    other_access_point = "other-ap--use1-az4--xa-s3"
    create_directory_bucket(s3)
    create_directory_bucket(s3, name=other_bucket)
    s3.create_bucket(Bucket="general-purpose-bucket")
    client.create_access_point(AccountId=ACCOUNT_ID, Name=ACCESS_POINT, Bucket=BUCKET)
    client.create_access_point(
        AccountId=ACCOUNT_ID, Name=other_access_point, Bucket=other_bucket
    )
    client.create_access_point(
        AccountId=ACCOUNT_ID, Name="general-ap", Bucket="general-purpose-bucket"
    )

    access_points = client.list_access_points_for_directory_buckets(
        AccountId=ACCOUNT_ID
    )["AccessPointList"]

    assert access_points == [
        {
            "Name": ACCESS_POINT,
            "NetworkOrigin": "Internet",
            "Bucket": BUCKET,
            "AccessPointArn": ACCESS_POINT_ARN,
            "Alias": ACCESS_POINT,
            "BucketAccountId": ACCOUNT_ID,
        },
        {
            "Name": other_access_point,
            "NetworkOrigin": "Internet",
            "Bucket": other_bucket,
            "AccessPointArn": f"arn:aws:s3express:{REGION}:{ACCOUNT_ID}:accesspoint/{other_access_point}",
            "Alias": other_access_point,
            "BucketAccountId": ACCOUNT_ID,
        },
    ]

    filtered = client.list_access_points_for_directory_buckets(
        AccountId=ACCOUNT_ID, DirectoryBucket=other_bucket
    )["AccessPointList"]
    assert [ap["Name"] for ap in filtered] == [other_access_point]

    page = client.list_access_points_for_directory_buckets(
        AccountId=ACCOUNT_ID, MaxResults=1
    )
    assert [ap["Name"] for ap in page["AccessPointList"]] == [ACCESS_POINT]
    page = client.list_access_points_for_directory_buckets(
        AccountId=ACCOUNT_ID, NextToken=page["NextToken"]
    )
    assert [ap["Name"] for ap in page["AccessPointList"]] == [other_access_point]
    assert "NextToken" not in page

    # Access points for general purpose buckets are listed separately
    general = client.list_access_points(AccountId=ACCOUNT_ID)["AccessPointList"]
    assert [ap["Name"] for ap in general] == ["general-ap"]

    # Access points are only listed in their own region
    other_region = boto3.client("s3control", region_name="eu-west-1")
    assert (
        other_region.list_access_points_for_directory_buckets(AccountId=ACCOUNT_ID)[
            "AccessPointList"
        ]
        == []
    )


@mock_aws
def test_access_point_policy_for_directory_bucket():
    s3 = boto3.client("s3", region_name=REGION)
    client = boto3.client("s3control", region_name=REGION)
    create_directory_bucket(s3)
    client.create_access_point(AccountId=ACCOUNT_ID, Name=ACCESS_POINT, Bucket=BUCKET)

    with pytest.raises(ClientError) as exc:
        client.get_access_point_policy(AccountId=ACCOUNT_ID, Name=ACCESS_POINT)
    assert exc.value.response["Error"]["Code"] == "NoSuchAccessPointPolicy"

    client.put_access_point_policy(
        AccountId=ACCOUNT_ID, Name=ACCESS_POINT, Policy='{"Version": "2012-10-17"}'
    )

    resp = client.get_access_point_policy(AccountId=ACCOUNT_ID, Name=ACCESS_POINT)
    assert resp["Policy"] == '{"Version": "2012-10-17"}'

    client.delete_access_point(AccountId=ACCOUNT_ID, Name=ACCESS_POINT)
    assert (
        client.list_access_points_for_directory_buckets(AccountId=ACCOUNT_ID)[
            "AccessPointList"
        ]
        == []
    )
