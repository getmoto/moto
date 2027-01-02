import boto3
import pytest
import requests
from botocore.exceptions import ClientError

from moto import mock_aws, settings


def _config_url() -> str:
    base_url = (
        "localhost:5000" if settings.TEST_SERVER_MODE else "motoapi.amazonaws.com"
    )
    return f"http://{base_url}/moto-api/config"


@mock_aws
def test_unpaginated_list_buckets_rejected_when_quota_is_raised() -> None:
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="mybucket")

    # The default quota of 10,000 still allows an unpaginated request
    assert len(s3.list_buckets()["Buckets"]) == 1

    requests.post(_config_url(), json={"s3": {"bucket_quota": 15000}})
    try:
        with pytest.raises(ClientError) as exc:
            s3.list_buckets()

        assert exc.value.response["Error"]["Code"] == "InvalidArgument"
        assert "max-buckets" in exc.value.response["Error"]["Message"]
    finally:
        requests.post(_config_url(), json={"s3": {"bucket_quota": 10000}})


@mock_aws(config={"s3": {"bucket_quota": 15000}})
def test_paginated_list_buckets_still_works_when_quota_is_raised() -> None:
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="mybucket")

    assert len(s3.list_buckets(MaxBuckets=10)["Buckets"]) == 1
