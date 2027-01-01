from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws, settings
from moto.s3.responses import DEFAULT_REGION_NAME
from tests import DEFAULT_ACCOUNT_ID

from . import s3_aws_verified


@s3_aws_verified
def test_get_bucket_request_payment_defaults_to_bucket_owner(bucket_name=None):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    resp = client.get_bucket_request_payment(Bucket=bucket_name)

    assert resp["Payer"] == "BucketOwner"


@s3_aws_verified
def test_put_bucket_request_payment(bucket_name=None):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    client.put_bucket_request_payment(
        Bucket=bucket_name, RequestPaymentConfiguration={"Payer": "Requester"}
    )
    assert client.get_bucket_request_payment(Bucket=bucket_name)["Payer"] == (
        "Requester"
    )

    client.put_bucket_request_payment(
        Bucket=bucket_name, RequestPaymentConfiguration={"Payer": "BucketOwner"}
    )
    assert client.get_bucket_request_payment(Bucket=bucket_name)["Payer"] == (
        "BucketOwner"
    )


@s3_aws_verified
def test_put_bucket_request_payment_with_invalid_payer(bucket_name=None):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    with pytest.raises(ClientError) as exc:
        client.put_bucket_request_payment(
            Bucket=bucket_name, RequestPaymentConfiguration={"Payer": "Somebody"}
        )
    assert exc.value.response["Error"]["Code"] == "MalformedXML"

    # The existing configuration is left untouched
    assert client.get_bucket_request_payment(Bucket=bucket_name)["Payer"] == (
        "BucketOwner"
    )


@mock_aws
def test_put_bucket_request_payment_outside_us_east_1():
    # Previously this request fell through to CreateBucket,
    # which fails for an existing bucket outside of us-east-1
    region = "eu-west-1"
    client = boto3.client("s3", region_name=region)
    bucket_name = str(uuid4())
    client.create_bucket(
        Bucket=bucket_name, CreateBucketConfiguration={"LocationConstraint": region}
    )

    client.put_bucket_request_payment(
        Bucket=bucket_name, RequestPaymentConfiguration={"Payer": "Requester"}
    )

    assert client.get_bucket_request_payment(Bucket=bucket_name)["Payer"] == (
        "Requester"
    )


@mock_aws
def test_bucket_request_payment_for_unknown_bucket():
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    with pytest.raises(ClientError) as exc:
        client.get_bucket_request_payment(Bucket="unknown-bucket")
    assert exc.value.response["Error"]["Code"] == "NoSuchBucket"

    with pytest.raises(ClientError) as exc:
        client.put_bucket_request_payment(
            Bucket="unknown-bucket", RequestPaymentConfiguration={"Payer": "Requester"}
        )
    assert exc.value.response["Error"]["Code"] == "NoSuchBucket"


@mock_aws
def test_bucket_request_payment_is_reflected_in_config():
    if not settings.TEST_DECORATOR_MODE:
        pytest.skip("Verifies the backend directly")
    from moto.s3.config import s3_config_query

    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    client.create_bucket(Bucket=bucket_name)

    def is_requester_pays_enabled():
        config = s3_config_query.get_config_resource(
            DEFAULT_ACCOUNT_ID, "aws", bucket_name
        )
        return config["supplementaryConfiguration"]["IsRequesterPaysEnabled"]

    assert is_requester_pays_enabled() == "false"

    client.put_bucket_request_payment(
        Bucket=bucket_name, RequestPaymentConfiguration={"Payer": "Requester"}
    )

    assert is_requester_pays_enabled() == "true"
