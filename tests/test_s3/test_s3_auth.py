import json
from unittest import SkipTest
from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws, settings
from moto.core import DEFAULT_ACCOUNT_ID as ACCOUNT_ID
from moto.core import enable_iam_authentication, set_initial_no_auth_action_count

DEFAULT_REGION_NAME = "us-east-1"


@mock_aws
@set_initial_no_auth_action_count(0)
@pytest.mark.requires_clean_slate
def test_load_unexisting_object_without_auth_should_return_403():
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("Auth decorator does not work in server mode")

    # Head an S3 object we should have no access to.
    resource = boto3.resource("s3", region_name="us-east-1")

    obj = resource.Object(str(uuid4()), "myfakekey")
    with pytest.raises(ClientError) as ex:
        obj.load()
    # Responses to HEAD requests never contain a body, even for errors,
    # so Botocore uses the status code as the error code.
    err = ex.value.response["Error"]
    assert err["Code"] == "403"
    assert err["Message"] == "Forbidden"

    # The same request as a GET returns the error details.
    with pytest.raises(ClientError) as ex:
        obj.get()
    err = ex.value.response["Error"]
    assert err["Code"] == "InvalidAccessKeyId"
    assert err["Message"] == (
        "The AWS Access Key Id you provided does not exist in our records."
    )


@set_initial_no_auth_action_count(4)
@mock_aws
@pytest.mark.requires_clean_slate
def test_head_bucket_with_correct_credentials():
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("Auth decorator does not work in server mode")

    # These calls are all unauthenticated
    iam_keys = create_user_with_access_key_and_policy()

    # This S3-client has correct credentials
    s3_client = boto3.client(
        "s3",
        aws_access_key_id=iam_keys["AccessKeyId"],
        aws_secret_access_key=iam_keys["SecretAccessKey"],
        region_name=DEFAULT_REGION_NAME,
    )
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    # Calling head_bucket with the correct credentials works
    my_head_bucket(
        bucket_name,
        aws_access_key_id=iam_keys["AccessKeyId"],
        aws_secret_access_key=iam_keys["SecretAccessKey"],
    )

    # Verify we can make calls that contain a querystring.  Specifically,
    # verify that we are able to build/match the AWS signature for a URL
    # with a querystring.
    s3_client.get_bucket_location(Bucket=bucket_name)
    s3_client.list_objects_v2(Bucket=bucket_name)


@set_initial_no_auth_action_count(4)
@mock_aws
@pytest.mark.requires_clean_slate
def test_head_bucket_with_incorrect_credentials():
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("Auth decorator does not work in server mode")

    # These calls are all authenticated
    iam_keys = create_user_with_access_key_and_policy()

    # Create the bucket with correct credentials
    s3_client = boto3.client(
        "s3",
        aws_access_key_id=iam_keys["AccessKeyId"],
        aws_secret_access_key=iam_keys["SecretAccessKey"],
        region_name=DEFAULT_REGION_NAME,
    )
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    # Call head_bucket with incorrect credentials
    with pytest.raises(ClientError) as ex:
        my_head_bucket(
            bucket_name,
            aws_access_key_id=iam_keys["AccessKeyId"],
            aws_secret_access_key="invalid",
        )
    # Responses to HEAD requests never contain a body, even for errors,
    # so Botocore uses the status code as the error code.
    err = ex.value.response["Error"]
    assert err["Code"] == "403"
    assert err["Message"] == "Forbidden"

    # A request with a body in its response returns the error details.
    s3_client = boto3.client(
        "s3",
        aws_access_key_id=iam_keys["AccessKeyId"],
        aws_secret_access_key="invalid",
        region_name=DEFAULT_REGION_NAME,
    )
    with pytest.raises(ClientError) as ex:
        s3_client.list_objects_v2(Bucket=bucket_name)
    err = ex.value.response["Error"]
    assert err["Code"] == "SignatureDoesNotMatch"
    assert err["Message"] == (
        "The request signature we calculated does not match the signature you provided. "
        "Check your key and signing method."
    )


def my_head_bucket(bucket, aws_access_key_id, aws_secret_access_key):
    s3_client = boto3.client(
        "s3",
        aws_access_key_id=aws_access_key_id,
        aws_secret_access_key=aws_secret_access_key,
    )
    s3_client.head_bucket(Bucket=bucket)


def create_user_with_access_key_and_policy(user_name="test-user"):
    """
    Should create a user with attached policy allowing read/write operations on S3.
    """
    policy_document = {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Action": "s3:*", "Resource": "*"}],
    }

    # Create client and user
    client = boto3.client("iam", region_name="us-east-1")
    client.create_user(UserName=user_name)

    # Create and attach the policy
    policy_arn = client.create_policy(
        PolicyName="policy1", PolicyDocument=json.dumps(policy_document)
    )["Policy"]["Arn"]
    client.attach_user_policy(UserName=user_name, PolicyArn=policy_arn)

    # Return the access keys
    return client.create_access_key(UserName=user_name)["AccessKey"]


def create_role_with_attached_policy_and_assume_it(
    role_name,
    trust_policy_document,
    policy_document,
    session_name="session1",
    policy_name="policy1",
):
    iam_client = boto3.client("iam", region_name="us-east-1")
    sts_client = boto3.client("sts", region_name="us-east-1")
    role_arn = iam_client.create_role(
        RoleName=role_name, AssumeRolePolicyDocument=json.dumps(trust_policy_document)
    )["Role"]["Arn"]
    policy_arn = iam_client.create_policy(
        PolicyName=policy_name, PolicyDocument=json.dumps(policy_document)
    )["Policy"]["Arn"]
    iam_client.attach_role_policy(RoleName=role_name, PolicyArn=policy_arn)
    return sts_client.assume_role(RoleArn=role_arn, RoleSessionName=session_name)[
        "Credentials"
    ]


@set_initial_no_auth_action_count(7)
@mock_aws
@pytest.mark.requires_clean_slate
def test_delete_objects_without_access_throws_custom_error():
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("Auth decorator does not work in server mode")

    role_name = "some-test-role"
    bucket_name = str(uuid4())

    # Setup Bucket
    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket=bucket_name)
    client.put_object(Bucket=bucket_name, Key="some/prefix/test_file.txt")

    trust_policy_document = {
        "Version": "2012-10-17",
        "Statement": {
            "Effect": "Allow",
            "Principal": {"AWS": f"arn:aws:iam::{ACCOUNT_ID}:root"},
            "Action": "sts:AssumeRole",
        },
    }

    # Setup User with the correct access
    policy_document = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["s3:ListBucket", "s3:GetBucketLocation"],
                "Resource": f"arn:aws:s3:::{bucket_name}",
            },
            {
                "Effect": "Allow",
                "Action": ["s3:PutObject", "s3:GetObject"],
                "Resource": f"arn:aws:s3:::{bucket_name}/*",
            },
        ],
    }
    credentials = create_role_with_attached_policy_and_assume_it(
        role_name, trust_policy_document, policy_document
    )

    session = boto3.session.Session(region_name="us-east-1")
    s3_resource = session.resource(
        "s3",
        aws_access_key_id=credentials["AccessKeyId"],
        aws_secret_access_key=credentials["SecretAccessKey"],
        aws_session_token=credentials["SessionToken"],
    )
    bucket = s3_resource.Bucket(bucket_name)

    # This action is not allowed.
    # It should return a 200-response, with the body indicating that we
    # do not have access.
    response = bucket.objects.filter(Prefix="some/prefix").delete()[0]
    assert len(response["Errors"]) == 1

    error = response["Errors"][0]
    assert error["Key"] == "some/prefix/test_file.txt"
    assert error["Code"] == "AccessDenied"
    assert error["Message"] == "Access Denied"


@mock_aws
def test_api_methods_whose_iam_action_name_differs():
    bucket_name = str(uuid4())
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=bucket_name)
    iam = boto3.client("iam", region_name="us-east-1")
    iam.create_user(UserName="user")
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["s3:GetObject", "s3:PutObject", "s3:ListBucket"],
                "Resource": [
                    f"arn:aws:s3:::{bucket_name}",
                    f"arn:aws:s3:::{bucket_name}/*",
                ],
            }
        ],
    }
    iam.put_user_policy(
        UserName="user", PolicyName="s3", PolicyDocument=json.dumps(policy)
    )
    key = iam.create_access_key(UserName="user")["AccessKey"]
    s3 = boto3.client(
        "s3",
        region_name="us-east-1",
        aws_access_key_id=key["AccessKeyId"],
        aws_secret_access_key=key["SecretAccessKey"],
    )
    obj_key = str(uuid4())
    with enable_iam_authentication():
        # IAM Action: s3:PutObject
        s3.put_object(Bucket=bucket_name, Key=obj_key, Body=b"x")
        # IAM Action: s3:PutObject
        s3.create_multipart_upload(Bucket=bucket_name, Key="multipart/upload")
        # IAM Action: s3:GetObject
        s3.head_object(Bucket=bucket_name, Key=obj_key)
        # IAM Action: s3:ListBucket
        s3.list_objects_v2(Bucket=bucket_name)


@mock_aws
@pytest.mark.parametrize(
    "allowed_actions,is_allowed",
    [
        (["s3:GetBucketRequestPayment", "s3:PutBucketRequestPayment"], True),
        (["s3:ListBucket", "s3:CreateBucket"], False),
    ],
)
def test_bucket_request_payment_requires_request_payment_permissions(
    allowed_actions, is_allowed
):
    bucket_name = str(uuid4())
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=bucket_name)
    iam = boto3.client("iam", region_name="us-east-1")
    iam.create_user(UserName="user")
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": allowed_actions,
                "Resource": f"arn:aws:s3:::{bucket_name}",
            }
        ],
    }
    iam.put_user_policy(
        UserName="user", PolicyName="s3", PolicyDocument=json.dumps(policy)
    )
    key = iam.create_access_key(UserName="user")["AccessKey"]
    s3 = boto3.client(
        "s3",
        region_name="us-east-1",
        aws_access_key_id=key["AccessKeyId"],
        aws_secret_access_key=key["SecretAccessKey"],
    )
    with enable_iam_authentication():
        if is_allowed:
            s3.put_bucket_request_payment(
                Bucket=bucket_name, RequestPaymentConfiguration={"Payer": "Requester"}
            )
            assert s3.get_bucket_request_payment(Bucket=bucket_name)["Payer"] == (
                "Requester"
            )
        else:
            for call in [
                lambda: s3.get_bucket_request_payment(Bucket=bucket_name),
                lambda: s3.put_bucket_request_payment(
                    Bucket=bucket_name,
                    RequestPaymentConfiguration={"Payer": "Requester"},
                ),
            ]:
                with pytest.raises(ClientError) as exc:
                    call()
                assert exc.value.response["Error"]["Code"] == "AccessDenied"
