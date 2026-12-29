import re
from datetime import datetime, timezone
from time import sleep
from unittest import SkipTest
from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws, settings
from moto.moto_api import state_manager
from moto.s3.responses import DEFAULT_REGION_NAME

from . import s3_aws_verified


@mock_aws
def test_s3_storage_class_standard():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    # add an object to the bucket with standard storage
    s3_client.put_object(Bucket=bucket_name, Key="my_key", Body="my_value")

    list_of_objects = s3_client.list_objects(Bucket=bucket_name)

    assert list_of_objects["Contents"][0]["StorageClass"] == "STANDARD"


@mock_aws
def test_s3_storage_class_infrequent_access():
    s3_client = boto3.client("s3", DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    # add an object to the bucket with standard storage

    s3_client.put_object(
        Bucket=bucket_name,
        Key="my_key_infrequent",
        Body="my_value_infrequent",
        StorageClass="STANDARD_IA",
    )

    objs = s3_client.list_objects(Bucket=bucket_name)
    assert objs["Contents"][0]["StorageClass"] == "STANDARD_IA"


@mock_aws
def test_s3_storage_class_intelligent_tiering():
    s3_client = boto3.client("s3", DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())

    s3_client.create_bucket(Bucket=bucket_name)
    s3_client.put_object(
        Bucket=bucket_name,
        Key="my_key_infrequent",
        Body="my_value_infrequent",
        StorageClass="INTELLIGENT_TIERING",
    )

    objects = s3_client.list_objects(Bucket=bucket_name)

    assert objects["Contents"][0]["StorageClass"] == "INTELLIGENT_TIERING"


@mock_aws
def test_s3_storage_class_copy():
    s3_client = boto3.client("s3", region_name="us-east-1")
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)
    s3_client.put_object(
        Bucket=bucket_name, Key="First_Object", Body="Body", StorageClass="STANDARD"
    )

    bucket_name2 = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name2)
    # second object is originally of storage class REDUCED_REDUNDANCY
    s3_client.put_object(Bucket=bucket_name2, Key="Second_Object", Body="Body2")

    s3_client.copy_object(
        CopySource={"Bucket": bucket_name, "Key": "First_Object"},
        Bucket=bucket_name2,
        Key="Second_Object",
        StorageClass="ONEZONE_IA",
    )

    list_of_copied_objects = s3_client.list_objects(Bucket=bucket_name2)

    # checks that a copied object can be properly copied
    assert list_of_copied_objects["Contents"][0]["StorageClass"] == "ONEZONE_IA"


@mock_aws
def test_s3_invalid_copied_storage_class():
    s3_client = boto3.client("s3", region_name="us-east-1")
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)
    s3_client.put_object(
        Bucket=bucket_name, Key="First_Object", Body="Body", StorageClass="STANDARD"
    )

    bucket_name2 = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name2)
    s3_client.put_object(
        Bucket=bucket_name2,
        Key="Second_Object",
        Body="Body2",
        StorageClass="REDUCED_REDUNDANCY",
    )

    # Try to copy an object with an invalid storage class
    with pytest.raises(ClientError) as err:
        s3_client.copy_object(
            CopySource={"Bucket": bucket_name, "Key": "First_Object"},
            Bucket=bucket_name2,
            Key="Second_Object",
            StorageClass="STANDARD2",
        )

    err = err.value.response["Error"]
    assert err["Code"] == "InvalidStorageClass"
    assert err["Message"] == "The storage class you specified is not valid"


@mock_aws
def test_s3_invalid_storage_class():
    s3_client = boto3.client("s3", DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    # Try to add an object with an invalid storage class
    with pytest.raises(ClientError) as err:
        s3_client.put_object(
            Bucket=bucket_name,
            Key="First_Object",
            Body="Body",
            StorageClass="STANDARDD",
        )

    err = err.value.response["Error"]
    assert err["Code"] == "InvalidStorageClass"
    assert err["Message"] == "The storage class you specified is not valid"


@mock_aws
def test_s3_default_storage_class():
    s3_client = boto3.client("s3", DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    s3_client.put_object(Bucket=bucket_name, Key="First_Object", Body="Body")

    list_of_objects = s3_client.list_objects(Bucket=bucket_name)

    # tests that the default storage class is still STANDARD
    assert list_of_objects["Contents"][0]["StorageClass"] == "STANDARD"


@mock_aws
def test_s3_copy_object_error_for_glacier_storage_class_not_restored():
    s3_client = boto3.client("s3", DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    s3_client.put_object(
        Bucket=bucket_name, Key="First_Object", Body="Body", StorageClass="GLACIER"
    )

    with pytest.raises(ClientError) as exc:
        s3_client.copy_object(
            CopySource={"Bucket": bucket_name, "Key": "First_Object"},
            Bucket=bucket_name,
            Key="Second_Object",
        )

    assert exc.value.response["Error"]["Code"] == "ObjectNotInActiveTierError"


@mock_aws
def test_s3_copy_object_error_for_deep_archive_storage_class_not_restored():
    s3_client = boto3.client("s3", DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    s3_client.put_object(
        Bucket=bucket_name, Key="First_Object", Body="Body", StorageClass="DEEP_ARCHIVE"
    )

    with pytest.raises(ClientError) as exc:
        s3_client.copy_object(
            CopySource={"Bucket": bucket_name, "Key": "First_Object"},
            Bucket=bucket_name,
            Key="Second_Object",
        )

    assert exc.value.response["Error"]["Code"] == "ObjectNotInActiveTierError"


@mock_aws
def test_s3_copy_object_for_glacier_storage_class_restored():
    s3_client = boto3.client("s3", region_name="us-east-1")
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    s3_client.put_object(
        Bucket=bucket_name, Key="First_Object", Body="Body", StorageClass="GLACIER"
    )

    bucket_name2 = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name2)
    resp = s3_client.restore_object(
        Bucket=bucket_name, Key="First_Object", RestoreRequest={"Days": 123}
    )
    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 202

    s3_client.copy_object(
        CopySource={"Bucket": bucket_name, "Key": "First_Object"},
        Bucket=bucket_name2,
        Key="Second_Object",
    )

    list_of_copied_objects = s3_client.list_objects(Bucket=bucket_name2)
    # checks that copy of restored Glacier object has STANDARD storage class
    assert list_of_copied_objects["Contents"][0]["StorageClass"] == "STANDARD"
    # checks that metadata of copy has no Restore property
    assert not hasattr(
        s3_client.head_object(Bucket=bucket_name2, Key="Second_Object"), "Restore"
    )


@mock_aws
def test_s3_copy_object_for_deep_archive_storage_class_restored():
    s3_client = boto3.client("s3", region_name="us-east-1")
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    s3_client.put_object(
        Bucket=bucket_name, Key="First_Object", Body="Body", StorageClass="DEEP_ARCHIVE"
    )

    with pytest.raises(ClientError) as exc:
        s3_client.get_object(Bucket=bucket_name, Key="First_Object")
    err = exc.value.response["Error"]
    assert err["Code"] == "InvalidObjectState"
    assert err["Message"] == (
        "The operation is not valid for the object's storage class"
    )
    assert err["StorageClass"] == "DEEP_ARCHIVE"

    bucket_name2 = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name2)
    resp = s3_client.restore_object(
        Bucket=bucket_name, Key="First_Object", RestoreRequest={"Days": 123}
    )
    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 202
    s3_client.get_object(Bucket=bucket_name, Key="First_Object")

    s3_client.copy_object(
        CopySource={"Bucket": bucket_name, "Key": "First_Object"},
        Bucket=bucket_name2,
        Key="Second_Object",
    )

    list_of_copied_objects = s3_client.list_objects(Bucket=bucket_name2)
    # checks that copy of restored Glacier object has STANDARD storage class
    assert list_of_copied_objects["Contents"][0]["StorageClass"] == "STANDARD"
    # checks that metadata of copy has no Restore property
    assert not hasattr(
        s3_client.head_object(Bucket=bucket_name2, Key="Second_Object"), "Restore"
    )


@mock_aws
def test_s3_get_object_from_glacier():
    s3_client = boto3.client("s3", region_name="us-east-1")
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    s3_client.put_object(
        Bucket=bucket_name, Key="test.txt", Body="contents", StorageClass="GLACIER"
    )
    with pytest.raises(ClientError) as exc:
        s3_client.get_object(Bucket=bucket_name, Key="test.txt")
    err = exc.value.response["Error"]
    assert err["Code"] == "InvalidObjectState"
    assert err["Message"] == (
        "The operation is not valid for the object's storage class"
    )
    assert err["StorageClass"] == "GLACIER"

    # Note that get_object_attributes should work
    resp = s3_client.get_object_attributes(
        Bucket=bucket_name, Key="test.txt", ObjectAttributes=["StorageClass"]
    )
    assert resp["StorageClass"] == "GLACIER"


@mock_aws
def test_s3_get_object_from_glacierir():
    s3_client = boto3.client("s3", region_name="us-east-1")
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    s3_client.put_object(
        Bucket=bucket_name, Key="test.txt", Body="contents", StorageClass="GLACIER_IR"
    )

    resp = s3_client.get_object(Bucket=bucket_name, Key="test.txt")

    assert resp["StorageClass"] == "GLACIER_IR"


def _call(client, operation, **kwargs):
    """Return the status code, error code and x-amz-restore header of a request."""
    try:
        resp = getattr(client, operation)(**kwargs)
    except ClientError as exc:
        resp = exc.response
    metadata = resp["ResponseMetadata"]
    return (
        metadata["HTTPStatusCode"],
        resp.get("Error", {}).get("Code"),
        metadata["HTTPHeaders"].get("x-amz-restore"),
    )


def _verify_restore_header(client, obj, etag, header, is_readable):
    """
    Verify the x-amz-restore header of every kind of GetObject/HeadObject response.
    `is_readable` indicates whether the content of the archived object is available.
    """
    not_readable = (403, "InvalidObjectState", None)
    for kwargs, status in [
        ({}, 200),
        ({"PartNumber": 1}, 206),
        ({"Range": "bytes=0-1"}, 206),
    ]:
        assert _call(client, "head_object", **obj, **kwargs) == (status, None, header)
        assert _call(client, "get_object", **obj, **kwargs) == (
            (status, None, header) if is_readable else not_readable
        )

    # Conditional headers are evaluated before the storage class,
    # so GetObject does not fail for objects that are not readable
    for operation in ["head_object", "get_object"]:
        assert _call(client, operation, **obj, IfNoneMatch=etag) == (304, "304", header)

        # The header is not part of an error response
        error_code = "412" if operation == "head_object" else "PreconditionFailed"
        for kwargs in [
            {"IfMatch": '"unknown"'},
            {"IfUnmodifiedSince": datetime(2020, 1, 1, tzinfo=timezone.utc)},
        ]:
            assert _call(client, operation, **obj, **kwargs) == (412, error_code, None)


RESTORE_REQUEST = {"Days": 1, "GlacierJobParameters": {"Tier": "Expedited"}}


@pytest.mark.aws_verified
@s3_aws_verified
def test_restore_header_in_get_and_head_object(bucket_name=None):
    # Against AWS, an expedited restore typically takes 1-5 minutes
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    obj = {"Bucket": bucket_name, "Key": "archived"}
    etag = client.put_object(**obj, Body=b"data", StorageClass="GLACIER")["ETag"]

    # No header if a restore was never requested
    _verify_restore_header(client, obj, etag, header=None, is_readable=False)

    resp = client.restore_object(**obj, RestoreRequest=RESTORE_REQUEST)
    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 202

    # By default, a restore completes immediately in Moto:
    # see test_restore_header_while_restore_is_in_progress
    in_progress = 'ongoing-request="true"'
    header = client.head_object(**obj)["Restore"]
    if header == in_progress:
        _verify_restore_header(client, obj, etag, in_progress, is_readable=False)
        _verify_restore_already_in_progress(client, obj)

    for _ in range(60):
        header = client.head_object(**obj)["Restore"]
        if header != in_progress:
            break
        sleep(10)

    # The expiry date is included once the restore is finished, and is always at midnight
    assert re.fullmatch(
        r'ongoing-request="false", '
        r'expiry-date="\w{3}, \d{2} \w{3} \d{4} 00:00:00 GMT"',
        header,
    )
    _verify_restore_header(client, obj, etag, header, is_readable=True)

    # Restoring the object again only extends the expiry date
    resp = client.restore_object(**obj, RestoreRequest={**RESTORE_REQUEST, "Days": 3})
    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 200
    extended = client.head_object(**obj)["Restore"]
    assert extended.startswith('ongoing-request="false"')
    assert extended != header


def _verify_restore_already_in_progress(client, obj):
    with pytest.raises(ClientError) as exc:
        client.restore_object(**obj, RestoreRequest=RESTORE_REQUEST)
    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 409
    err = exc.value.response["Error"]
    assert err["Code"] == "RestoreAlreadyInProgress"
    assert err["Message"] == "Object restore is already in progress"


@mock_aws
def test_restore_header_while_restore_is_in_progress():
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("Can't set transition directly in ServerMode")

    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    obj = {"Bucket": str(uuid4()), "Key": "archived"}
    client.create_bucket(Bucket=obj["Bucket"])
    etag = client.put_object(**obj, Body=b"data", StorageClass="GLACIER")["ETag"]

    state_manager.set_transition(
        model_name="s3::keyrestore", transition={"progression": "manual", "times": 100}
    )
    try:
        client.restore_object(**obj, RestoreRequest=RESTORE_REQUEST)
        _verify_restore_header(
            client, obj, etag, header='ongoing-request="true"', is_readable=False
        )
        _verify_restore_already_in_progress(client, obj)
    finally:
        state_manager.unset_transition(model_name="s3::keyrestore")
