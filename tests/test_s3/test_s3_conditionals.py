import datetime
from io import BytesIO

import boto3
import botocore.exceptions
import pytest
from botocore.client import ClientError

from moto import mock_aws
from moto.core.utils import utcnow
from moto.s3.responses import DEFAULT_REGION_NAME
from moto.settings import S3_UPLOAD_PART_MIN_SIZE

from . import s3_aws_verified
from .test_s3 import enable_versioning


@mock_aws
def test_head_object_if_modified_since():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.head_object(
            Bucket=bucket_name,
            Key=key,
            IfModifiedSince=utcnow() + datetime.timedelta(hours=1),
        )
    err_value = err.value
    assert err_value.response["Error"] == {"Code": "304", "Message": "Not Modified"}


@mock_aws
def test_head_object_if_modified_since_refresh():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")

    response = s3_client.head_object(Bucket=bucket_name, Key=key)

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.head_object(
            Bucket=bucket_name,
            Key=key,
            IfModifiedSince=response["LastModified"],
        )
    err_value = err.value
    assert err_value.response["Error"] == {"Code": "304", "Message": "Not Modified"}


@mock_aws
def test_head_object_if_unmodified_since():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.head_object(
            Bucket=bucket_name,
            Key=key,
            IfUnmodifiedSince=utcnow() - datetime.timedelta(hours=1),
        )
    err_value = err.value
    assert err_value.response["Error"] == {
        "Code": "412",
        "Message": "Precondition Failed",
    }


@mock_aws
def test_head_object_if_match():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.head_object(Bucket=bucket_name, Key=key, IfMatch='"hello"')
    err_value = err.value
    assert err_value.response["Error"] == {
        "Code": "412",
        "Message": "Precondition Failed",
    }


@mock_aws
def test_head_object_if_none_match():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    etag = s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")["ETag"]

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.head_object(Bucket=bucket_name, Key=key, IfNoneMatch=etag)
    err_value = err.value
    assert err_value.response["Error"] == {"Code": "304", "Message": "Not Modified"}
    assert err_value.response["ResponseMetadata"]["HTTPHeaders"]["etag"] == etag


@mock_aws
def test_get_object_if_modified_since_refresh():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")

    response = s3_client.get_object(Bucket=bucket_name, Key=key)

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.get_object(
            Bucket=bucket_name,
            Key=key,
            IfModifiedSince=response["LastModified"],
        )
    err_value = err.value
    assert err_value.response["Error"] == {"Code": "304", "Message": "Not Modified"}


@mock_aws
def test_get_object_if_modified_since():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.get_object(
            Bucket=bucket_name,
            Key=key,
            IfModifiedSince=utcnow() + datetime.timedelta(hours=1),
        )
    err_value = err.value
    assert err_value.response["Error"] == {"Code": "304", "Message": "Not Modified"}


@mock_aws
def test_get_object_if_unmodified_since():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.get_object(
            Bucket=bucket_name,
            Key=key,
            IfUnmodifiedSince=utcnow() - datetime.timedelta(hours=1),
        )
    err_value = err.value
    assert err_value.response["Error"]["Code"] == "PreconditionFailed"
    assert err_value.response["Error"]["Condition"] == "If-Unmodified-Since"


@mock_aws
def test_get_object_if_match():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.get_object(Bucket=bucket_name, Key=key, IfMatch='"hello"')
    err_value = err.value
    assert err_value.response["Error"]["Code"] == "PreconditionFailed"
    assert err_value.response["Error"]["Condition"] == "If-Match"


@mock_aws
def test_get_object_if_none_match():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = "blah"
    s3_client.create_bucket(Bucket=bucket_name)

    key = "hello.txt"

    etag = s3_client.put_object(Bucket=bucket_name, Key=key, Body="test")["ETag"]

    with pytest.raises(botocore.exceptions.ClientError) as err:
        s3_client.get_object(Bucket=bucket_name, Key=key, IfNoneMatch=etag)
    err_value = err.value
    assert err_value.response["Error"] == {"Code": "304", "Message": "Not Modified"}
    assert err_value.response["ResponseMetadata"]["HTTPHeaders"]["etag"] == etag


@s3_aws_verified
@pytest.mark.aws_verified
@pytest.mark.parametrize("versioned", [True, False], ids=["versioned", "not versioned"])
def test_put_object_if_none_match(versioned, bucket_name=None):
    s3 = boto3.client("s3", region_name="us-east-1")
    if versioned:
        enable_versioning(bucket_name, s3)

    s3.put_object(
        Key="test_object",
        Body="test",
        Bucket=bucket_name,
        IfNoneMatch="*",
    )

    with pytest.raises(ClientError) as exc:
        s3.put_object(
            Key="test_object",
            Body="another_test",
            Bucket=bucket_name,
            IfNoneMatch="*",
        )
    err = exc.value.response["Error"]
    assert err["Code"] == "PreconditionFailed"
    assert (
        err["Message"]
        == "At least one of the pre-conditions you specified did not hold"
    )
    assert err["Condition"] == "If-None-Match"


@s3_aws_verified
@pytest.mark.aws_verified
def test_put_object_if_match(bucket_name=None):
    s3 = boto3.client("s3", region_name="us-east-1")
    etag = s3.put_object(Bucket=bucket_name, Key="test_key", Body=b"test")["ETag"]

    with pytest.raises(ClientError) as exc:
        s3.put_object(Bucket=bucket_name, Key="test_key", Body=b"test2", IfMatch="test")
    err = exc.value.response["Error"]
    assert err["Code"] == "PreconditionFailed"
    assert (
        err["Message"]
        == "At least one of the pre-conditions you specified did not hold"
    )
    assert err["Condition"] == "If-Match"

    # We can if we match the etag
    etag2 = s3.put_object(
        Bucket=bucket_name, Key="test_key", Body=b"test2", IfMatch=etag
    )["ETag"]
    assert etag != etag2

    # S3 is flexible - it will accept ETags without quotes
    etag_without_quotes = etag2.replace('"', "")
    etag3 = s3.put_object(
        Bucket=bucket_name, Key="test_key", Body=b"test3", IfMatch=etag_without_quotes
    )["ETag"]

    # And ETags with one quote removed
    s3.put_object(Bucket=bucket_name, Key="test_key", Body=b"test4", IfMatch=etag3[1:])

    # It will fail when specifying an unknown key though
    with pytest.raises(ClientError) as exc:
        s3.put_object(Bucket=bucket_name, Key="unknown", Body=b"test", IfMatch="test")
    err = exc.value.response["Error"]
    assert err["Code"] == "NoSuchKey"


@pytest.mark.aws_verified
@s3_aws_verified
def test_multipart_upload__if_none_match__put_object(bucket_name=None):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    client.put_object(Bucket=bucket_name, Key="key.txt")

    part1 = b"0" * S3_UPLOAD_PART_MIN_SIZE
    part2 = b"1"
    multipart = client.create_multipart_upload(Bucket=bucket_name, Key="key.txt")
    kwargs = {
        "Bucket": bucket_name,
        "Key": "key.txt",
        "UploadId": multipart["UploadId"],
    }

    up1 = client.upload_part(Body=BytesIO(part1), PartNumber=1, **kwargs)
    up2 = client.upload_part(Body=BytesIO(part2), PartNumber=2, **kwargs)

    parts = {
        "Parts": [
            {"ETag": up1["ETag"], "PartNumber": 1},
            {"ETag": up2["ETag"], "PartNumber": 2},
        ]
    }

    with pytest.raises(ClientError) as exc:
        client.complete_multipart_upload(
            MultipartUpload=parts, IfNoneMatch="*", **kwargs
        )
    err = exc.value.response["Error"]
    assert err["Code"] == "PreconditionFailed"
    assert (
        err["Message"]
        == "At least one of the pre-conditions you specified did not hold"
    )
    assert err["Condition"] == "If-None-Match"


@s3_aws_verified
@pytest.mark.aws_verified
def test_multipart_upload__if_none_match__another_multipart(bucket_name=None):
    client = boto3.client("s3", region_name="us-east-1")

    key = "test-key"

    # Step 1: Create object via multipart upload
    content = b"a" * S3_UPLOAD_PART_MIN_SIZE
    multipart1 = client.create_multipart_upload(Bucket=bucket_name, Key=key)
    kwargs1 = {"Bucket": bucket_name, "Key": key, "UploadId": multipart1["UploadId"]}
    up1 = client.upload_part(Body=BytesIO(content), PartNumber=1, **kwargs1)
    parts1 = {"Parts": [{"ETag": up1["ETag"], "PartNumber": 1}]}
    client.complete_multipart_upload(MultipartUpload=parts1, **kwargs1)

    # Second multipart upload with IfNoneMatch="*"
    multipart2 = client.create_multipart_upload(Bucket=bucket_name, Key=key)
    kwargs2 = {"Bucket": bucket_name, "Key": key, "UploadId": multipart2["UploadId"]}
    up2 = client.upload_part(Body=BytesIO(content), PartNumber=1, **kwargs2)
    parts2 = {"Parts": [{"ETag": up2["ETag"], "PartNumber": 1}]}

    # This should raise ClientError with PreconditionFailed, but it doesn't
    with pytest.raises(ClientError) as exc:
        client.complete_multipart_upload(
            MultipartUpload=parts2, IfNoneMatch="*", **kwargs2
        )
    err = exc.value.response["Error"]
    assert err["Code"] == "PreconditionFailed"
    assert (
        err["Message"]
        == "At least one of the pre-conditions you specified did not hold"
    )
    assert err["Condition"] == "If-None-Match"


@s3_aws_verified
@pytest.mark.aws_verified
def test_delete_object_if_match(bucket_name=None):
    s3 = boto3.client("s3", region_name="us-east-1")
    etag = s3.put_object(Bucket=bucket_name, Key="test_key", Body=b"test")["ETag"]

    with pytest.raises(ClientError) as exc:
        s3.delete_object(Bucket=bucket_name, Key="test_key", IfMatch="test")
    err = exc.value.response["Error"]
    assert err["Code"] == "PreconditionFailed"
    assert (
        err["Message"]
        == "At least one of the pre-conditions you specified did not hold"
    )
    assert err["Condition"] == "If-Match"

    # We can if we match the etag
    s3.delete_object(Bucket=bucket_name, Key="test_key", IfMatch=etag)

    # It will fail when specifying an unknown key though
    with pytest.raises(ClientError) as exc:
        s3.delete_object(Bucket=bucket_name, Key="unknown", IfMatch="test")
    err = exc.value.response["Error"]
    assert err["Code"] == "NoSuchKey"


@s3_aws_verified
@pytest.mark.aws_verified
def test_delete_objects_if_match_etag(bucket_name=None):
    s3 = boto3.client("s3", region_name="us-east-1")
    etag = s3.put_object(Bucket=bucket_name, Key="test_key", Body=b"test")["ETag"]

    # First attempt deletions that should fail due to the ETag.
    response = s3.delete_objects(
        Bucket=bucket_name,
        Delete={
            "Objects": [
                # This should fail due to ETag mismatch.
                {"Key": "test_key", "ETag": "test"},
                # This should fail since deletions of non-existent objecs are idempotent
                # only when the ETag is unspecified; with a specified ETag, the deletion
                # should fail with NoSuchKey.
                {"Key": "test_key_nonexistent", "ETag": "nonexistent"},
            ]
        },
    )
    errors = response.get("Errors", [])
    assert len(errors) == 2
    # We can't assume the order of the errors, so we need to analyze each of them
    # by its key.
    error_by_key = {error["Key"]: error for error in errors}

    bad_etag_error = error_by_key.get("test_key")
    assert bad_etag_error is not None
    assert bad_etag_error["Code"] == "PreconditionFailed"
    assert (
        bad_etag_error["Message"]
        == "At least one of the pre-conditions you specified did not hold"
    )

    nonexistent_error = error_by_key.get("test_key_nonexistent")
    assert nonexistent_error is not None
    assert nonexistent_error["Code"] == "NoSuchKey"
    assert nonexistent_error["Message"] == "The specified key does not exist."

    # Now attempt the same deletions again with the "right" ETag
    response = s3.delete_objects(
        Bucket=bucket_name,
        Delete={
            "Objects": [
                # This should succeed since the ETag matches.
                {"Key": "test_key", "ETag": etag},
                # This should succeed since deletions are idempotent for non-existent objects
                # when the ETag is unspecified.
                {"Key": "test_key_nonexistent"},
            ]
        },
    )
    errors = response.get("Errors", [])
    assert len(errors) == 0
    deleted = response.get("Deleted", [])
    assert len(deleted) == 2
    # We can't assume the order of the deleted objects, so we need to compare the keys
    # through an order-independent collection (a set).
    deleted_keys_set = {item["Key"] for item in deleted}
    assert deleted_keys_set == {"test_key", "test_key_nonexistent"}


@s3_aws_verified
@pytest.mark.aws_verified
@pytest.mark.parametrize("operation", ["copy_object", "put_object"])
def test_destination_conditions(operation, bucket_name=None):
    client = boto3.client("s3", region_name="us-east-1")
    # Enable this before reading any object: AWS can return a NoSuchKey for new
    # objects if the bucket was read from shortly before versioning was enabled
    enable_versioning(bucket_name, client)
    client.put_object(Bucket=bucket_name, Key="src", Body=b"new")
    etag = client.put_object(Bucket=bucket_name, Key="dst", Body=b"old")["ETag"]
    unknown = '"d41d8cd98f00b204e9800998ecf8427e"'

    if operation == "copy_object":
        content = {"CopySource": {"Bucket": bucket_name, "Key": "src"}}
    else:
        content = {"Body": b"new"}

    def write(key="dst", **conditions):
        getattr(client, operation)(
            Bucket=bucket_name, Key=key, **{**content, **conditions}
        )

    def write_error(status, key="dst", **conditions):
        with pytest.raises(ClientError) as exc:
            write(key, **conditions)
        resp = exc.value.response
        assert resp["ResponseMetadata"]["HTTPStatusCode"] == status
        return resp["Error"]

    def read(key="dst"):
        return client.get_object(Bucket=bucket_name, Key=key)["Body"].read()

    # The destination does not meet the condition
    for conditions, header in [
        ({"IfMatch": unknown}, "If-Match"),
        ({"IfNoneMatch": "*"}, "If-None-Match"),
    ]:
        assert write_error(412, **conditions) == {
            "Code": "PreconditionFailed",
            "Message": "At least one of the pre-conditions you specified did not hold",
            "Condition": header,
        }

    # Unsupported values are rejected, whether or not the destination exists
    unsupported = "We don't accept the provided value of {} header for this API"
    multiple = "Multiple conditional request headers present in the request"
    for conditions, header, message in [
        ({"IfMatch": "*"}, "If-Match", unsupported.format("If-Match")),
        ({"IfNoneMatch": etag}, "If-None-Match", unsupported.format("If-None-Match")),
        ({"IfMatch": etag, "IfNoneMatch": "*"}, "If-Match,If-None-Match", multiple),
    ]:
        for key in ["dst", "unknown"]:
            assert write_error(501, key, **conditions) == {
                "Code": "NotImplemented",
                "Message": "A header you provided implies functionality that is not implemented",
                "Header": header,
                "additionalMessage": message,
            }
    assert read() == b"old"

    if operation == "copy_object":
        # Unsupported values, then the source, then the destination
        source_condition = {"CopySourceIfMatch": unknown}
        err = write_error(501, IfMatch="*", **source_condition)
        assert err["Code"] == "NotImplemented"
        err = write_error(412, IfMatch=unknown, **source_condition)
        assert err["Condition"] == "x-amz-copy-source-If-Match"
        missing_source = {"CopySource": {"Bucket": bucket_name, "Key": "gone"}}
        err = write_error(404, IfMatch=unknown, **missing_source)
        assert err["Key"] == "gone"

    # The ETag can be given with or without the surrounding quotes
    write(IfMatch=etag)
    assert read() == b"new"
    etag = client.put_object(Bucket=bucket_name, Key="dst", Body=b"old")["ETag"]
    write(IfMatch=etag.strip('"'))
    assert read() == b"new"

    # The destination does not exist, or its current version is a delete marker
    client.delete_object(Bucket=bucket_name, Key="dst")
    for key in ["unknown", "dst"]:
        assert write_error(404, key, IfMatch=etag) == {
            "Code": "NoSuchKey",
            "Message": "The specified key does not exist.",
            "Key": key,
        }
        write(key, IfNoneMatch="*")
        assert read(key) == b"new"
