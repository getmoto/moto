import os
import re
import tracemalloc
from functools import wraps
from io import BytesIO
from unittest import SkipTest
from uuid import uuid4

import boto3
import pytest
import requests
from botocore.auth import S3SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.client import ClientError
from botocore.config import Config

import moto.s3.models as s3model
from moto import mock_aws, settings
from moto.core.compat import HAS_CRC32C, HAS_CRT
from moto.s3.responses import DEFAULT_REGION_NAME
from moto.s3.utils import compute_checksum
from moto.settings import (
    S3_UPLOAD_PART_MIN_SIZE,
    get_s3_default_key_buffer_size,
    is_test_proxy_mode,
)
from tests import DEFAULT_ACCOUNT_ID

from .test_s3 import add_proxy_details, s3_aws_verified

if settings.TEST_DECORATOR_MODE:
    REDUCED_PART_SIZE = 256
    EXPECTED_ETAG = '"66d1a1a2ed08fd05c137f316af4ff255-2"'
else:
    REDUCED_PART_SIZE = S3_UPLOAD_PART_MIN_SIZE
    EXPECTED_ETAG = '"140f92a6df9f9e415f74a1463bcee9bb-2"'

CHECKSUM_ALGORITHM_AVAILABLE = {
    "CRC32C": False if not settings.TEST_DECORATOR_MODE else HAS_CRC32C,
    "CRC64NVME": False if not settings.TEST_DECORATOR_MODE else HAS_CRT,
}


def reduced_min_part_size(func):
    """Speed up tests by temporarily making multipart min. part size small."""
    orig_size = S3_UPLOAD_PART_MIN_SIZE

    @wraps(func)
    def wrapped(*args, **kwargs):
        try:
            s3model.S3_UPLOAD_PART_MIN_SIZE = REDUCED_PART_SIZE
            return func(*args, **kwargs)
        finally:
            s3model.S3_UPLOAD_PART_MIN_SIZE = orig_size

    return wrapped


@mock_aws
@reduced_min_part_size
def test_completing_large_multipart_upload_uses_bounded_memory():
    if not settings.TEST_DECORATOR_MODE:
        return pytest.skip("Memory usage can only be measured in decorator mode")

    backend = s3model.s3_backends[DEFAULT_ACCOUNT_ID]["global"]
    backend.create_bucket("multipart-memory", "us-east-1")
    multipart = backend.create_multipart_upload(
        bucket_name="multipart-memory",
        key_name="large-object",
        metadata={},
        storage_type="STANDARD",
        tags={},
        acl=None,
        sse_encryption=None,
        kms_key_id=None,
    )
    part_data = b"x" * (1024 * 1024)
    parts = [
        (number, multipart.set_part(number, part_data).etag) for number in range(1, 17)
    ]

    tracemalloc.start()
    try:
        key = backend.complete_multipart_upload("multipart-memory", multipart.id, parts)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert key is not None
    assert key.size == 16 * len(part_data)
    assert peak < 8 * 1024 * 1024


@mock_aws
def test_default_key_buffer_size():
    # save original DEFAULT_KEY_BUFFER_SIZE environment variable content
    original_default_key_buffer_size = os.environ.get(
        "MOTO_S3_DEFAULT_KEY_BUFFER_SIZE", None
    )

    os.environ["MOTO_S3_DEFAULT_KEY_BUFFER_SIZE"] = "2"  # 2 bytes
    assert get_s3_default_key_buffer_size() == 2
    fake_key = s3model.FakeKey(
        "a", os.urandom(1), account_id=DEFAULT_ACCOUNT_ID, region_name="us-east-1"
    )
    assert fake_key._value_buffer._rolled is False

    os.environ["MOTO_S3_DEFAULT_KEY_BUFFER_SIZE"] = "1"  # 1 byte
    assert get_s3_default_key_buffer_size() == 1
    fake_key = s3model.FakeKey(
        "a", os.urandom(3), account_id=DEFAULT_ACCOUNT_ID, region_name="us-east-1"
    )
    assert fake_key._value_buffer._rolled is True

    # if no MOTO_S3_DEFAULT_KEY_BUFFER_SIZE env variable is present the
    # buffer size should be less than S3_UPLOAD_PART_MIN_SIZE to prevent
    # in memory caching of multi part uploads.
    del os.environ["MOTO_S3_DEFAULT_KEY_BUFFER_SIZE"]
    assert get_s3_default_key_buffer_size() < S3_UPLOAD_PART_MIN_SIZE

    # restore original environment variable content
    if original_default_key_buffer_size:
        os.environ["MOTO_S3_DEFAULT_KEY_BUFFER_SIZE"] = original_default_key_buffer_size


@mock_aws
def test_multipart_upload_too_small():
    s3_resource = boto3.resource("s3", region_name=DEFAULT_REGION_NAME)
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket = s3_resource.create_bucket(Bucket=str(uuid4()))

    multipart = client.create_multipart_upload(Bucket=bucket.name, Key="the-key")
    up1 = client.upload_part(
        Body=BytesIO(b"hello"),
        PartNumber=1,
        Bucket=bucket.name,
        Key="the-key",
        UploadId=multipart["UploadId"],
    )
    up2 = client.upload_part(
        Body=BytesIO(b"world"),
        PartNumber=2,
        Bucket=bucket.name,
        Key="the-key",
        UploadId=multipart["UploadId"],
    )
    # Multipart with total size under 5MB is refused
    with pytest.raises(ClientError) as ex:
        client.complete_multipart_upload(
            Bucket=bucket.name,
            Key="the-key",
            MultipartUpload={
                "Parts": [
                    {"ETag": up1["ETag"], "PartNumber": 1},
                    {"ETag": up2["ETag"], "PartNumber": 2},
                ]
            },
            UploadId=multipart["UploadId"],
        )
    assert ex.value.response["Error"]["Code"] == "EntityTooSmall"
    assert ex.value.response["Error"]["Message"] == (
        "Your proposed upload is smaller than the minimum allowed object size."
    )


@pytest.mark.parametrize("key", ["the-key", "the%20key"])
@mock_aws
@reduced_min_part_size
def test_multipart_upload(key: str):
    s3_resource = boto3.resource("s3", region_name=DEFAULT_REGION_NAME)
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket = s3_resource.create_bucket(Bucket=str(uuid4()))

    part1 = b"0" * REDUCED_PART_SIZE
    part2 = b"1"
    multipart = client.create_multipart_upload(Bucket=bucket.name, Key=key)
    up1 = client.upload_part(
        Body=BytesIO(part1),
        PartNumber=1,
        Bucket=bucket.name,
        Key=key,
        UploadId=multipart["UploadId"],
    )
    up2 = client.upload_part(
        Body=BytesIO(part2),
        PartNumber=2,
        Bucket=bucket.name,
        Key=key,
        UploadId=multipart["UploadId"],
    )

    client.complete_multipart_upload(
        Bucket=bucket.name,
        Key=key,
        MultipartUpload={
            "Parts": [
                {"ETag": up1["ETag"], "PartNumber": 1},
                {"ETag": up2["ETag"], "PartNumber": 2},
            ]
        },
        UploadId=multipart["UploadId"],
    )
    # we should get both parts as the key contents
    response = client.get_object(Bucket=bucket.name, Key=key)
    assert response["Body"].read() == part1 + part2


@mock_aws
@reduced_min_part_size
def test_multipart_upload_checksum_has_composite_suffix():
    s3_resource = boto3.resource("s3", region_name=DEFAULT_REGION_NAME)
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket = s3_resource.create_bucket(Bucket=str(uuid4()))

    part1 = b"0" * REDUCED_PART_SIZE
    part2 = b"1"

    multipart = client.create_multipart_upload(
        Bucket=bucket.name,
        Key="the-key",
        ChecksumAlgorithm="SHA256",
    )
    up1 = client.upload_part(
        Body=BytesIO(part1),
        PartNumber=1,
        Bucket=bucket.name,
        Key="the-key",
        UploadId=multipart["UploadId"],
        ChecksumAlgorithm="SHA256",
    )
    up2 = client.upload_part(
        Body=BytesIO(part2),
        PartNumber=2,
        Bucket=bucket.name,
        Key="the-key",
        UploadId=multipart["UploadId"],
        ChecksumAlgorithm="SHA256",
    )

    client.complete_multipart_upload(
        Bucket=bucket.name,
        Key="the-key",
        MultipartUpload={
            "Parts": [
                {"ETag": up1["ETag"], "PartNumber": 1},
                {"ETag": up2["ETag"], "PartNumber": 2},
            ]
        },
        UploadId=multipart["UploadId"],
    )

    response = client.get_object(
        Bucket=bucket.name,
        Key="the-key",
        ChecksumMode="ENABLED",
    )
    checksum = response["ChecksumSHA256"]

    expected_composite = (
        compute_checksum(
            compute_checksum(part1, "SHA256", encode_base64=False)
            + compute_checksum(part2, "SHA256", encode_base64=False),
            "SHA256",
        ).decode("utf-8")
        + "-2"
    )

    assert checksum == expected_composite
    assert checksum.endswith("-2")


@pytest.mark.aws_verified
@s3_aws_verified
def test_idempotent_multipart_upload(bucket_name=None):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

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

    resp1 = client.complete_multipart_upload(MultipartUpload=parts, **kwargs)
    assert resp1["ResponseMetadata"]["HTTPStatusCode"] == 200

    # We can call this method again
    resp2 = client.complete_multipart_upload(
        MultipartUpload=parts,
        # Even with this parameter supplied
        IfNoneMatch="*",
        **kwargs,
    )
    assert resp2["ResponseMetadata"]["HTTPStatusCode"] == 200
    assert resp1["ETag"] == resp2["ETag"]


@mock_aws
@reduced_min_part_size
def test_multipart_upload_out_of_order():
    s3_resource = boto3.resource("s3", region_name=DEFAULT_REGION_NAME)
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket = s3_resource.create_bucket(Bucket=str(uuid4()))

    part1 = b"0" * REDUCED_PART_SIZE
    part2 = b"1"
    multipart = client.create_multipart_upload(Bucket=bucket.name, Key="the-key")
    up1 = client.upload_part(
        Body=BytesIO(part1),
        PartNumber=4,
        Bucket=bucket.name,
        Key="the-key",
        UploadId=multipart["UploadId"],
    )
    up2 = client.upload_part(
        Body=BytesIO(part2),
        PartNumber=2,
        Bucket=bucket.name,
        Key="the-key",
        UploadId=multipart["UploadId"],
    )

    client.complete_multipart_upload(
        Bucket=bucket.name,
        Key="the-key",
        MultipartUpload={
            "Parts": [
                {"ETag": up1["ETag"], "PartNumber": 4},
                {"ETag": up2["ETag"], "PartNumber": 2},
            ]
        },
        UploadId=multipart["UploadId"],
    )
    # we should get both parts as the key contents
    response = client.get_object(Bucket=bucket.name, Key="the-key")
    assert response["Body"].read() == part1 + part2


@mock_aws
@reduced_min_part_size
def test_multipart_upload_with_headers():
    s3_resource = boto3.resource("s3", region_name=DEFAULT_REGION_NAME)
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    key_name = "the-key"
    s3_resource.create_bucket(Bucket=bucket_name)

    part1 = b"0" * REDUCED_PART_SIZE
    multipart = client.create_multipart_upload(
        Bucket=bucket_name,
        Key=key_name,
        Metadata={"meta": "data"},
        StorageClass="STANDARD_IA",
        ACL="authenticated-read",
    )
    up1 = client.upload_part(
        Body=BytesIO(part1),
        PartNumber=1,
        Bucket=bucket_name,
        Key=key_name,
        UploadId=multipart["UploadId"],
    )

    client.complete_multipart_upload(
        Bucket=bucket_name,
        Key=key_name,
        MultipartUpload={"Parts": [{"ETag": up1["ETag"], "PartNumber": 1}]},
        UploadId=multipart["UploadId"],
    )
    # we should get both parts as the key contents
    response = client.get_object(Bucket=bucket_name, Key=key_name)
    assert response["Metadata"] == {"meta": "data"}
    assert response["StorageClass"] == "STANDARD_IA"

    grants = client.get_object_acl(Bucket=bucket_name, Key=key_name)["Grants"]
    assert len(grants) == 2
    assert {
        "Grantee": {
            "Type": "Group",
            "URI": "http://acs.amazonaws.com/groups/global/AuthenticatedUsers",
        },
        "Permission": "READ",
    } in grants


@pytest.mark.parametrize(
    "original_key_name",
    [
        "original-key",
        "the-unicode-💩-key",
        "key-with?question-mark",
        "key-with%2Fembedded%2Furl%2Fencoding",
    ],
)
@mock_aws
@reduced_min_part_size
def test_multipart_upload_with_copy_key(original_key_name):
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)
    s3_client.put_object(Bucket=bucket_name, Key=original_key_name, Body="key_value")

    mpu = s3_client.create_multipart_upload(Bucket=bucket_name, Key="the-key")
    part1 = b"0" * REDUCED_PART_SIZE
    up1 = s3_client.upload_part(
        Bucket=bucket_name,
        Key="the-key",
        PartNumber=1,
        UploadId=mpu["UploadId"],
        Body=BytesIO(part1),
    )
    up2 = s3_client.upload_part_copy(
        Bucket=bucket_name,
        Key="the-key",
        CopySource={"Bucket": bucket_name, "Key": original_key_name},
        CopySourceRange="0-3",
        PartNumber=2,
        UploadId=mpu["UploadId"],
    )
    s3_client.complete_multipart_upload(
        Bucket=bucket_name,
        Key="the-key",
        MultipartUpload={
            "Parts": [
                {"ETag": up1["ETag"], "PartNumber": 1},
                {"ETag": up2["CopyPartResult"]["ETag"], "PartNumber": 2},
            ]
        },
        UploadId=mpu["UploadId"],
    )
    response = s3_client.get_object(Bucket=bucket_name, Key="the-key")
    assert response["Body"].read() == part1 + b"key_"


@mock_aws
@reduced_min_part_size
def test_multipart_upload_cancel():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    mpu = s3_client.create_multipart_upload(Bucket=bucket_name, Key="the-key")
    part1 = b"0" * REDUCED_PART_SIZE
    s3_client.upload_part(
        Bucket=bucket_name,
        Key="the-key",
        PartNumber=1,
        UploadId=mpu["UploadId"],
        Body=BytesIO(part1),
    )

    uploads = s3_client.list_multipart_uploads(Bucket=bucket_name)["Uploads"]
    assert len(uploads) == 1
    assert uploads[0]["Key"] == "the-key"

    s3_client.abort_multipart_upload(
        Bucket=bucket_name, Key="the-key", UploadId=mpu["UploadId"]
    )

    assert "Uploads" not in s3_client.list_multipart_uploads(Bucket=bucket_name)


@mock_aws
@reduced_min_part_size
def test_multipart_etag_quotes_stripped():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)
    s3_client.put_object(Bucket=bucket_name, Key="original-key", Body="key_value")

    mpu = s3_client.create_multipart_upload(Bucket=bucket_name, Key="the-key")
    part1 = b"0" * REDUCED_PART_SIZE
    up1 = s3_client.upload_part(
        Bucket=bucket_name,
        Key="the-key",
        PartNumber=1,
        UploadId=mpu["UploadId"],
        Body=BytesIO(part1),
    )
    etag1 = up1["ETag"].replace('"', "")
    up2 = s3_client.upload_part_copy(
        Bucket=bucket_name,
        Key="the-key",
        CopySource={"Bucket": bucket_name, "Key": "original-key"},
        CopySourceRange="0-3",
        PartNumber=2,
        UploadId=mpu["UploadId"],
    )
    etag2 = up2["CopyPartResult"]["ETag"].replace('"', "")
    s3_client.complete_multipart_upload(
        Bucket=bucket_name,
        Key="the-key",
        MultipartUpload={
            "Parts": [
                {"ETag": etag1, "PartNumber": 1},
                {"ETag": etag2, "PartNumber": 2},
            ]
        },
        UploadId=mpu["UploadId"],
    )
    response = s3_client.get_object(Bucket=bucket_name, Key="the-key")
    assert response["Body"].read() == part1 + b"key_"


@pytest.mark.parametrize(
    "part_count,expected_composite_checksum,expected_checksum_qualified",
    [
        (1, "rfOveQ==", "rfOveQ==-1"),
        (2, "/hY3GQ==", "/hY3GQ==-2"),
        (3, "51sutQ==", "51sutQ==-3"),
    ],
)
@mock_aws
@reduced_min_part_size
def test_multipart_composite_checksum_reports_parts_correctly(
    part_count, expected_composite_checksum, expected_checksum_qualified
):
    if not settings.TEST_DECORATOR_MODE:
        return pytest.skip(
            "Can't use @reduced_min_part_size in server mode. Checksums won't match."
        )
    s3_resource = boto3.resource("s3", region_name=DEFAULT_REGION_NAME)
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    bucketName, keyName = "foobar", "the-key"
    s3_resource.create_bucket(Bucket=bucketName)

    individual_part = b"0" * REDUCED_PART_SIZE
    individual_part_checksum = "iInetw=="

    multipart = client.create_multipart_upload(
        Bucket=bucketName, Key=keyName, ChecksumAlgorithm="CRC32"
    )

    part_etags = []
    for part_number in range(1, part_count + 1):
        part_upload = client.upload_part(
            Body=BytesIO(individual_part),
            PartNumber=part_number,
            Bucket=bucketName,
            Key=keyName,
            UploadId=multipart["UploadId"],
            ChecksumCRC32=individual_part_checksum,
        )
        part_etags.append(part_upload["ETag"])

    client.complete_multipart_upload(
        Bucket=bucketName,
        Key=keyName,
        MultipartUpload={
            "Parts": [
                {
                    "ETag": etag,
                    "PartNumber": part_number,
                    "ChecksumCRC32": individual_part_checksum,
                }
                for part_number, etag in enumerate(part_etags, 1)
            ]
        },
        UploadId=multipart["UploadId"],
    )

    # assert object attributes response contains composite checksum *without* the -2 suffix
    object_attributes_response = client.get_object_attributes(
        Bucket=bucketName, Key=keyName, ObjectAttributes=["Checksum"]
    )
    object_attributes_response.pop("ResponseMetadata")
    assert set(object_attributes_response.keys()) == {"Checksum", "LastModified"}
    assert object_attributes_response["Checksum"] == {
        "ChecksumCRC32": expected_composite_checksum,
        "ChecksumType": "COMPOSITE",
    }

    # assert get object response contains composite checksum *with* the -2 suffix
    get_response = client.get_object(Bucket=bucketName, Key=keyName)
    assert get_response["ChecksumCRC32"] == expected_checksum_qualified
    assert get_response["ChecksumType"] == "COMPOSITE"


@pytest.mark.parametrize(
    "checksum_algorithm,specified_type,part_1_checksum,part_2_checksum,expected_type,expected_checksum",
    [
        # Supported algorithm/type combinations
        (
            "CRC64NVME",
            "FULL_OBJECT",
            "l+nsUz+JdBU=",
            "1IPF/IUZMyE=",
            "FULL_OBJECT",
            "mLdfdoVqOdc=",
        ),
        ("CRC32", "FULL_OBJECT", "iInetw==", "5C3cKQ==", "FULL_OBJECT", "41QssQ=="),
        ("CRC32C", "FULL_OBJECT", "28Pd1A==", "GlgJUw==", "FULL_OBJECT", "uWOykg=="),
        ("CRC32", "COMPOSITE", "iInetw==", "5C3cKQ==", "COMPOSITE", "dBZW3w=="),
        ("CRC32C", "COMPOSITE", "28Pd1A==", "GlgJUw==", "COMPOSITE", "srmhyg=="),
        (
            "SHA1",
            "COMPOSITE",
            "gKlj5QPp7UeMLMUo/TRNWBIpKcI=",
            "gHy7IBulcKWy1ATTkN0us7h1YN8=",
            "COMPOSITE",
            "HUqZLNrCAxluMr1cDKkpDBqddm8=",
        ),
        (
            "SHA256",
            "COMPOSITE",
            "Z/AiGV7kBRQpaMobU64lE6i6sEBNcFd3hTFvqVIY6Lo=",
            "vZO0pjho+MYCjT+jC9tPLBW5bi7GrIWs+nusS0DExoM=",
            "COMPOSITE",
            "MqMbB6X1huNJv/uQ4l7nbOaIL66KWXpqHM3df+4dVCI=",
        ),
        # Defaults
        (
            "CRC64NVME",
            None,
            "l+nsUz+JdBU=",
            "1IPF/IUZMyE=",
            "FULL_OBJECT",
            "mLdfdoVqOdc=",
        ),
        ("CRC32", None, "iInetw==", "5C3cKQ==", "COMPOSITE", "dBZW3w=="),
        ("CRC32C", None, "28Pd1A==", "GlgJUw==", "COMPOSITE", "srmhyg=="),
        (
            "SHA1",
            None,
            "gKlj5QPp7UeMLMUo/TRNWBIpKcI=",
            "gHy7IBulcKWy1ATTkN0us7h1YN8=",
            "COMPOSITE",
            "HUqZLNrCAxluMr1cDKkpDBqddm8=",
        ),
        (
            "SHA256",
            None,
            "Z/AiGV7kBRQpaMobU64lE6i6sEBNcFd3hTFvqVIY6Lo=",
            "vZO0pjho+MYCjT+jC9tPLBW5bi7GrIWs+nusS0DExoM=",
            "COMPOSITE",
            "MqMbB6X1huNJv/uQ4l7nbOaIL66KWXpqHM3df+4dVCI=",
        ),
    ],
)
@mock_aws
@reduced_min_part_size
def test_multipart_checksums(
    checksum_algorithm,
    specified_type,
    part_1_checksum,
    part_2_checksum,
    expected_type,
    expected_checksum,
):
    if not settings.TEST_DECORATOR_MODE:
        return pytest.skip(
            "Can't use @reduced_min_part_size in server mode. Checksums won't match."
        )
    can_check = CHECKSUM_ALGORITHM_AVAILABLE.get(checksum_algorithm, True)
    if not can_check:
        return pytest.skip(f"Checksum algorithm {checksum_algorithm} is not available")
    s3_resource = boto3.resource("s3", region_name=DEFAULT_REGION_NAME)
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    bucketName, keyName = "foobar", "the-key"
    s3_resource.create_bucket(Bucket=bucketName)

    part1 = b"0" * REDUCED_PART_SIZE
    part2 = b"1" * REDUCED_PART_SIZE

    part1_checksum_args = {f"Checksum{checksum_algorithm}": part_1_checksum}
    part2_checksum_args = {f"Checksum{checksum_algorithm}": part_2_checksum}

    checksum_type_arg = {"ChecksumType": specified_type} if specified_type else {}
    multipart = client.create_multipart_upload(
        Bucket=bucketName,
        Key=keyName,
        ChecksumAlgorithm=checksum_algorithm,
        **checksum_type_arg,
    )

    up1 = client.upload_part(
        Body=BytesIO(part1),
        PartNumber=1,
        Bucket=bucketName,
        Key=keyName,
        UploadId=multipart["UploadId"],
        ChecksumAlgorithm=checksum_algorithm,
        **part1_checksum_args,
    )
    up2 = client.upload_part(
        Body=BytesIO(part2),
        PartNumber=2,
        Bucket=bucketName,
        Key=keyName,
        UploadId=multipart["UploadId"],
        ChecksumAlgorithm=checksum_algorithm,
        **part2_checksum_args,
    )

    resp = client.list_parts(
        Bucket=bucketName, Key=keyName, UploadId=multipart["UploadId"]
    )
    parts = resp["Parts"]
    assert parts[0]["ETag"] == up1["ETag"]
    assert parts[0][f"Checksum{checksum_algorithm}"] == part_1_checksum
    assert parts[1]["ETag"] == up2["ETag"]
    assert parts[1][f"Checksum{checksum_algorithm}"] == part_2_checksum

    client.complete_multipart_upload(
        Bucket=bucketName,
        Key=keyName,
        MultipartUpload={
            "Parts": [
                {"ETag": up1["ETag"], "PartNumber": 1} | part1_checksum_args,
                {"ETag": up2["ETag"], "PartNumber": 2} | part2_checksum_args,
            ]
        },
        UploadId=multipart["UploadId"],
    )

    # assert object attributes response contains composite checksum *without* the -2 suffix
    object_attributes_response = client.get_object_attributes(
        Bucket=bucketName, Key=keyName, ObjectAttributes=["Checksum"]
    )
    object_attributes_response.pop("ResponseMetadata")
    assert set(object_attributes_response.keys()) == {"Checksum", "LastModified"}
    assert object_attributes_response["Checksum"] == {
        f"Checksum{checksum_algorithm}": expected_checksum,
        "ChecksumType": expected_type,
    }

    # assert get object response contains composite checksum *with* the -2 suffix
    get_response = client.get_object(Bucket=bucketName, Key=keyName)
    expected_checksum_qualified = (
        f"{expected_checksum}-2" if expected_type == "COMPOSITE" else expected_checksum
    )
    assert get_response[f"Checksum{checksum_algorithm}"] == expected_checksum_qualified
    assert get_response["ChecksumType"] == expected_type


@mock_aws
@reduced_min_part_size
def test_multipart_duplicate_upload():
    s3_resource = boto3.resource("s3", region_name=DEFAULT_REGION_NAME)
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket = s3_resource.create_bucket(Bucket=str(uuid4()))

    part1 = b"0" * REDUCED_PART_SIZE
    part2 = b"1"
    multipart = client.create_multipart_upload(Bucket=bucket.name, Key="the-key")
    client.upload_part(
        Body=BytesIO(part1),
        PartNumber=1,
        Bucket=bucket.name,
        Key="the-key",
        UploadId=multipart["UploadId"],
    )
    # same part again
    up1 = client.upload_part(
        Body=BytesIO(part1),
        PartNumber=1,
        Bucket=bucket.name,
        Key="the-key",
        UploadId=multipart["UploadId"],
    )
    up2 = client.upload_part(
        Body=BytesIO(part2),
        PartNumber=2,
        Bucket=bucket.name,
        Key="the-key",
        UploadId=multipart["UploadId"],
    )

    client.complete_multipart_upload(
        Bucket=bucket.name,
        Key="the-key",
        MultipartUpload={
            "Parts": [
                {"ETag": up1["ETag"], "PartNumber": 1},
                {"ETag": up2["ETag"], "PartNumber": 2},
            ]
        },
        UploadId=multipart["UploadId"],
    )
    # we should get both parts as the key contents
    response = client.get_object(Bucket=bucket.name, Key="the-key")
    assert response["Body"].read() == part1 + part2


@mock_aws
def test_list_multiparts():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    mpu1 = s3_client.create_multipart_upload(Bucket=bucket_name, Key="one-key")
    mpu2 = s3_client.create_multipart_upload(Bucket=bucket_name, Key="two-key")

    uploads = s3_client.list_multipart_uploads(Bucket=bucket_name)["Uploads"]
    assert len(uploads) == 2
    assert {u["Key"]: u["UploadId"] for u in uploads} == (
        {"one-key": mpu1["UploadId"], "two-key": mpu2["UploadId"]}
    )

    s3_client.abort_multipart_upload(
        Bucket=bucket_name, Key="the-key", UploadId=mpu2["UploadId"]
    )

    uploads = s3_client.list_multipart_uploads(Bucket=bucket_name)["Uploads"]
    assert len(uploads) == 1
    assert uploads[0]["Key"] == "one-key"

    s3_client.abort_multipart_upload(
        Bucket=bucket_name, Key="the-key", UploadId=mpu1["UploadId"]
    )

    res = s3_client.list_multipart_uploads(Bucket=bucket_name)
    assert "Uploads" not in res


@mock_aws
def test_multipart_should_throw_nosuchupload_if_there_are_no_parts():
    resource = boto3.resource("s3", region_name=DEFAULT_REGION_NAME)
    bucket = resource.Bucket(str(uuid4()))
    bucket.create()
    s3_object = bucket.Object("my/test2")

    multipart_upload = s3_object.initiate_multipart_upload()
    multipart_upload.abort()

    with pytest.raises(ClientError) as ex:
        list(multipart_upload.parts.all())
    err = ex.value.response["Error"]
    assert err["Code"] == "NoSuchUpload"
    assert err["Message"] == (
        "The specified upload does not exist. The upload ID may be invalid, "
        "or the upload may have been aborted or completed."
    )
    assert err["UploadId"] == multipart_upload.id


@mock_aws
def test_multipart_wrong_partnumber():
    bucket_name = str(uuid4())
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    s3_client.create_bucket(Bucket=bucket_name)

    mpu = s3_client.create_multipart_upload(Bucket=bucket_name, Key="the-key")
    mpu_id = mpu["UploadId"]

    body = b"111"
    with pytest.raises(ClientError) as ex:
        s3_client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            PartNumber=-1,
            UploadId=mpu_id,
            Body=body,
            ContentLength=len(body),
        )
    err = ex.value.response["Error"]
    assert err["Code"] == "NoSuchUpload"
    assert err["Message"] == (
        "The specified upload does not exist. The upload ID may be invalid, "
        "or the upload may have been aborted or completed."
    )


@mock_aws
def test_multipart_upload_with_tags():
    bucket = str(uuid4())
    key = "test/multipartuploadtag/file.txt"
    tags = "a=b"

    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket=bucket)

    response = client.create_multipart_upload(Bucket=bucket, Key=key, Tagging=tags)
    upload = boto3.resource("s3").MultipartUpload(bucket, key, response["UploadId"])
    parts = [
        {
            "ETag": upload.Part(i).upload(Body=os.urandom(5 * (2**20)))["ETag"],
            "PartNumber": i,
        }
        for i in range(1, 3)
    ]

    upload.complete(MultipartUpload={"Parts": parts})

    # check tags
    response = client.get_object_tagging(Bucket=bucket, Key=key)
    actual = {t["Key"]: t["Value"] for t in response.get("TagSet", [])}
    assert actual == {"a": "b"}


@mock_aws
def test_multipart_upload_should_return_part_10000():
    bucket = str(uuid4())
    s3_client = boto3.client("s3", "us-east-1")

    key = "test_file"
    s3_client.create_bucket(Bucket=bucket)

    mpu = s3_client.create_multipart_upload(Bucket=bucket, Key=key)
    mpu_id = mpu["UploadId"]
    s3_client.upload_part(
        Bucket=bucket, Key=key, PartNumber=1, UploadId=mpu_id, Body="data"
    )
    s3_client.upload_part(
        Bucket=bucket, Key=key, PartNumber=2, UploadId=mpu_id, Body="data"
    )
    s3_client.upload_part(
        Bucket=bucket, Key=key, PartNumber=10000, UploadId=mpu_id, Body="data"
    )

    all_parts = s3_client.list_parts(Bucket=bucket, Key=key, UploadId=mpu_id)["Parts"]
    part_nrs = [part["PartNumber"] for part in all_parts]
    assert part_nrs == [1, 2, 10000]


@mock_aws
def test_multipart_upload_without_parts():
    bucket = str(uuid4())
    s3_client = boto3.client("s3", "us-east-1")

    key = "test_file"
    s3_client.create_bucket(Bucket=bucket)

    mpu = s3_client.create_multipart_upload(Bucket=bucket, Key=key)
    mpu_id = mpu["UploadId"]

    list_parts_result = s3_client.list_parts(Bucket=bucket, Key=key, UploadId=mpu_id)
    assert list_parts_result["IsTruncated"] is False


@mock_aws
@pytest.mark.parametrize("part_nr", [10001, 10002, 20000])
def test_s3_multipart_upload_cannot_upload_part_over_10000(part_nr):
    bucket = str(uuid4())
    s3_client = boto3.client("s3", "us-east-1")

    key = "test_file"
    s3_client.create_bucket(Bucket=bucket)

    mpu = s3_client.create_multipart_upload(Bucket=bucket, Key=key)
    mpu_id = mpu["UploadId"]

    with pytest.raises(ClientError) as exc:
        s3_client.upload_part(
            Bucket=bucket, Key=key, PartNumber=part_nr, UploadId=mpu_id, Body="data"
        )
    err = exc.value.response["Error"]
    assert err["Code"] == "InvalidArgument"
    assert err["Message"] == (
        "Part number must be an integer between 1 and 10000, inclusive"
    )
    assert err["ArgumentName"] == "partNumber"
    assert err["ArgumentValue"] == f"{part_nr}"


@mock_aws
def test_s3_abort_multipart_data_with_invalid_upload_and_key():
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())

    client.create_bucket(Bucket=bucket_name)

    with pytest.raises(ClientError) as exc:
        client.abort_multipart_upload(
            Bucket=bucket_name, Key="foobar", UploadId="dummy_upload_id"
        )
    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 404
    err = exc.value.response["Error"]
    assert err["Code"] == "NoSuchUpload"
    assert err["Message"] == (
        "The specified upload does not exist. The upload ID may be invalid, "
        "or the upload may have been aborted or completed."
    )
    assert err["UploadId"] == "dummy_upload_id"


@mock_aws
@reduced_min_part_size
def test_multipart_etag():
    # Create Bucket so that test can run
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    upload_id = s3_client.create_multipart_upload(Bucket=bucket_name, Key="the-key")[
        "UploadId"
    ]
    part1 = b"0" * REDUCED_PART_SIZE
    etags = []
    etags.append(
        s3_client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            PartNumber=1,
            UploadId=upload_id,
            Body=part1,
        )["ETag"]
    )
    # last part, can be less than 5 MB
    part2 = b"1"
    etags.append(
        s3_client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            PartNumber=2,
            UploadId=upload_id,
            Body=part2,
        )["ETag"]
    )

    s3_client.complete_multipart_upload(
        Bucket=bucket_name,
        Key="the-key",
        UploadId=upload_id,
        MultipartUpload={
            "Parts": [
                {"ETag": etag, "PartNumber": i} for i, etag in enumerate(etags, 1)
            ]
        },
    )
    # we should get both parts as the key contents
    resp = s3_client.get_object(Bucket=bucket_name, Key="the-key")
    assert resp["ETag"] == EXPECTED_ETAG


@mock_aws
@reduced_min_part_size
def test_multipart_version():
    # Create Bucket so that test can run
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    s3_client.put_bucket_versioning(
        Bucket=bucket_name, VersioningConfiguration={"Status": "Enabled"}
    )

    upload_id = s3_client.create_multipart_upload(Bucket=bucket_name, Key="the-key")[
        "UploadId"
    ]
    part1 = b"0" * REDUCED_PART_SIZE
    etags = []
    etags.append(
        s3_client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            PartNumber=1,
            UploadId=upload_id,
            Body=part1,
        )["ETag"]
    )
    # last part, can be less than 5 MB
    part2 = b"1"
    etags.append(
        s3_client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            PartNumber=2,
            UploadId=upload_id,
            Body=part2,
        )["ETag"]
    )
    response = s3_client.complete_multipart_upload(
        Bucket=bucket_name,
        Key="the-key",
        UploadId=upload_id,
        MultipartUpload={
            "Parts": [
                {"ETag": etag, "PartNumber": i} for i, etag in enumerate(etags, 1)
            ]
        },
    )

    assert re.match("[-a-z0-9]+", response["VersionId"])


@mock_aws
@pytest.mark.parametrize(
    "part_nr,msg,msg2",
    [
        (
            -42,
            "Argument max-parts must be an integer between 0 and 2147483647",
            "Argument part-number-marker must be an integer between 0 and 2147483647",
        ),
        (
            2147483647 + 42,
            "Provided max-parts not an integer or within integer range",
            "Provided part-number-marker not an integer or within integer range",
        ),
    ],
)
def test_multipart_list_parts_invalid_argument(part_nr, msg, msg2):
    s3_client = boto3.client("s3", region_name="us-east-1")
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    mpu = s3_client.create_multipart_upload(Bucket=bucket_name, Key="the-key")
    mpu_id = mpu["UploadId"]

    def get_parts(**kwarg):
        s3_client.list_parts(
            Bucket=bucket_name, Key="the-key", UploadId=mpu_id, **kwarg
        )

    with pytest.raises(ClientError) as err:
        get_parts(**{"MaxParts": part_nr})
    err_rsp = err.value.response["Error"]
    assert err_rsp["Code"] == "InvalidArgument"
    assert err_rsp["Message"] == msg

    with pytest.raises(ClientError) as err:
        get_parts(**{"PartNumberMarker": part_nr})
    err_rsp = err.value.response["Error"]
    assert err_rsp["Code"] == "InvalidArgument"
    assert err_rsp["Message"] == msg2


@mock_aws
@reduced_min_part_size
def test_multipart_list_parts():
    s3_client = boto3.client("s3", region_name="us-east-1")
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    mpu = s3_client.create_multipart_upload(Bucket=bucket_name, Key="the-key")
    mpu_id = mpu["UploadId"]

    parts = []
    n_parts = 10

    def get_parts_all(i):
        # Get uploaded parts using default values
        uploaded_parts = []

        uploaded = s3_client.list_parts(
            Bucket=bucket_name, Key="the-key", UploadId=mpu_id
        )

        assert uploaded["PartNumberMarker"] == 0

        # Parts content check
        if i > 0:
            for part in uploaded["Parts"]:
                uploaded_parts.append(
                    {"ETag": part["ETag"], "PartNumber": part["PartNumber"]}
                )
            assert uploaded_parts == parts

            next_part_number_marker = uploaded["Parts"][-1]["PartNumber"]
        else:
            next_part_number_marker = 0

        assert uploaded["NextPartNumberMarker"] == next_part_number_marker

        assert not uploaded["IsTruncated"]

    def get_parts_by_batch(i):
        # Get uploaded parts by batch of 2
        part_number_marker = 0
        uploaded_parts = []

        while "there are parts":
            uploaded = s3_client.list_parts(
                Bucket=bucket_name,
                Key="the-key",
                UploadId=mpu_id,
                PartNumberMarker=part_number_marker,
                MaxParts=2,
            )

            assert uploaded["PartNumberMarker"] == part_number_marker

            if i > 0:
                # We should received maximum 2 parts
                assert len(uploaded["Parts"]) <= 2

                # Store parts content for the final check
                for part in uploaded["Parts"]:
                    uploaded_parts.append(
                        {"ETag": part["ETag"], "PartNumber": part["PartNumber"]}
                    )

            # No more parts, get out the loop
            if not uploaded["IsTruncated"]:
                break

            # Next parts batch will start with that number
            part_number_marker = uploaded["NextPartNumberMarker"]
            assert part_number_marker == i + 1 if len(parts) > i else i

        # Final check: we received all uploaded parts
        assert uploaded_parts == parts

    # Check ListParts API parameters when no part was uploaded
    get_parts_all(0)
    get_parts_by_batch(0)

    for i in range(1, n_parts + 1):
        part_size = REDUCED_PART_SIZE + i
        body = b"1" * part_size
        part = s3_client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            PartNumber=i,
            UploadId=mpu_id,
            Body=body,
            ContentLength=len(body),
        )
        parts.append({"PartNumber": i, "ETag": part["ETag"]})

        # Check ListParts API parameters while there are uploaded parts
        get_parts_all(i)
        get_parts_by_batch(i)

    # Check ListParts API parameters when all parts were uploaded
    get_parts_all(11)
    get_parts_by_batch(11)

    s3_client.complete_multipart_upload(
        Bucket=bucket_name,
        Key="the-key",
        UploadId=mpu_id,
        MultipartUpload={"Parts": parts},
    )


@mock_aws
@reduced_min_part_size
def test_multipart_part_size():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    mpu = s3_client.create_multipart_upload(Bucket=bucket_name, Key="the-key")
    mpu_id = mpu["UploadId"]

    parts = []
    n_parts = 10
    for i in range(1, n_parts + 1):
        part_size = REDUCED_PART_SIZE + i
        body = b"1" * part_size
        part = s3_client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            PartNumber=i,
            UploadId=mpu_id,
            Body=body,
            ContentLength=len(body),
        )
        parts.append({"PartNumber": i, "ETag": part["ETag"]})

    s3_client.complete_multipart_upload(
        Bucket=bucket_name,
        Key="the-key",
        UploadId=mpu_id,
        MultipartUpload={"Parts": parts},
    )

    for i in range(1, n_parts + 1):
        obj = s3_client.head_object(Bucket=bucket_name, Key="the-key", PartNumber=i)
        assert obj["ContentLength"] == REDUCED_PART_SIZE + i


@mock_aws
def test_complete_multipart_with_empty_partlist():
    """Verify InvalidXML-error sent for MultipartUpload with empty part list."""
    bucket = str(uuid4())
    key = "test-multi-empty"

    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    client.create_bucket(Bucket=bucket)

    response = client.create_multipart_upload(Bucket=bucket, Key=key)
    uid = response["UploadId"]

    upload = boto3.resource("s3").MultipartUpload(bucket, key, uid)

    with pytest.raises(ClientError) as exc:
        upload.complete(MultipartUpload={"Parts": []})
    err = exc.value.response["Error"]
    assert err["Code"] == "MalformedXML"
    assert err["Message"] == (
        "The XML you provided was not well-formed or did not validate "
        "against our published schema"
    )


@mock_aws
def test_ssm_key_headers_in_create_multipart():
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    bucket_name = str(uuid4())
    s3_client.create_bucket(Bucket=bucket_name)

    kms_key_id = "random-id"
    key_name = "test-file.txt"

    create_multipart_response = s3_client.create_multipart_upload(
        Bucket=bucket_name,
        Key=key_name,
        ServerSideEncryption="aws:kms",
        SSEKMSKeyId=kms_key_id,
    )
    assert create_multipart_response["ServerSideEncryption"] == "aws:kms"
    assert create_multipart_response["SSEKMSKeyId"] == kms_key_id

    upload_part_response = s3_client.upload_part(
        Body=b"bytes",
        Bucket=bucket_name,
        Key=key_name,
        PartNumber=1,
        UploadId=create_multipart_response["UploadId"],
    )
    assert upload_part_response["ServerSideEncryption"] == "aws:kms"
    assert upload_part_response["SSEKMSKeyId"] == kms_key_id

    parts = {"Parts": [{"PartNumber": 1, "ETag": upload_part_response["ETag"]}]}
    complete_multipart_response = s3_client.complete_multipart_upload(
        Bucket=bucket_name,
        Key=key_name,
        UploadId=create_multipart_response["UploadId"],
        MultipartUpload=parts,
    )
    assert complete_multipart_response["ServerSideEncryption"] == "aws:kms"
    assert complete_multipart_response["SSEKMSKeyId"] == kms_key_id


@mock_aws
@reduced_min_part_size
def test_generate_presigned_url_on_multipart_upload_without_acl():
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    bucket_name = str(uuid4())
    client.create_bucket(Bucket=bucket_name)

    object_key = "test_multipart_object"
    multipart_response = client.create_multipart_upload(
        Bucket=bucket_name, Key=object_key
    )
    upload_id = multipart_response["UploadId"]

    parts = []
    n_parts = 10
    for i in range(1, n_parts + 1):
        part_size = REDUCED_PART_SIZE + i
        body = b"1" * part_size
        part = client.upload_part(
            Bucket=bucket_name,
            Key=object_key,
            PartNumber=i,
            UploadId=upload_id,
            Body=body,
            ContentLength=len(body),
        )
        parts.append({"PartNumber": i, "ETag": part["ETag"]})

    client.complete_multipart_upload(
        Bucket=bucket_name,
        Key=object_key,
        UploadId=upload_id,
        MultipartUpload={"Parts": parts},
    )

    url = client.generate_presigned_url(
        "head_object", Params={"Bucket": bucket_name, "Key": object_key}
    )
    kwargs = {}
    if is_test_proxy_mode():
        add_proxy_details(kwargs)
    res = requests.get(url, **kwargs)
    assert res.status_code == 200


@mock_aws
@reduced_min_part_size
def test_head_object_returns_part_count():
    bucket = str(uuid4())
    key = "test-single-multi-part"

    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    client.create_bucket(Bucket=bucket)

    mp_id = client.create_multipart_upload(Bucket=bucket, Key=key)["UploadId"]

    num_parts = 2
    parts = []

    for part in range(1, num_parts + 1):
        response = client.upload_part(
            Body=b"x" * (REDUCED_PART_SIZE + part),
            Bucket=bucket,
            Key=key,
            PartNumber=part,
            UploadId=mp_id,
        )

        parts.append({"ETag": response["ETag"], "PartNumber": part})

    client.complete_multipart_upload(
        Bucket=bucket,
        Key=key,
        MultipartUpload={"Parts": parts},
        UploadId=mp_id,
    )

    resp = client.head_object(Bucket=bucket, Key=key, PartNumber=1)
    assert resp["PartsCount"] == num_parts

    # Header is not returned when we do not pass PartNumber
    resp = client.head_object(Bucket=bucket, Key=key)
    assert "PartsCount" not in resp


@pytest.mark.aws_verified
@s3_aws_verified
def test_get_and_head_object_by_part_number(bucket_name=None):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    key = "mp"

    part1 = b"1" * S3_UPLOAD_PART_MIN_SIZE
    part2 = b"2" * 1024
    total_size = len(part1) + len(part2)

    mp_id = client.create_multipart_upload(Bucket=bucket_name, Key=key)["UploadId"]
    parts = []
    for part_number, body in enumerate([part1, part2], start=1):
        resp = client.upload_part(
            Bucket=bucket_name,
            Key=key,
            PartNumber=part_number,
            UploadId=mp_id,
            Body=body,
        )
        parts.append({"ETag": resp["ETag"], "PartNumber": part_number})
    etag = client.complete_multipart_upload(
        Bucket=bucket_name, Key=key, UploadId=mp_id, MultipartUpload={"Parts": parts}
    )["ETag"]

    expected = [
        (1, part1, f"bytes 0-{len(part1) - 1}/{total_size}"),
        (2, part2, f"bytes {len(part1)}-{total_size - 1}/{total_size}"),
    ]
    for part_number, body, content_range in expected:
        resp = client.get_object(Bucket=bucket_name, Key=key, PartNumber=part_number)
        assert resp["ResponseMetadata"]["HTTPStatusCode"] == 206
        assert resp["ContentRange"] == content_range
        assert resp["ContentLength"] == len(body)
        assert resp["PartsCount"] == 2
        assert resp["ETag"] == etag
        assert resp["Body"].read() == body

        resp = client.head_object(Bucket=bucket_name, Key=key, PartNumber=part_number)
        assert resp["ResponseMetadata"]["HTTPStatusCode"] == 206
        assert resp["ContentRange"] == content_range
        assert resp["ContentLength"] == len(body)
        assert resp["PartsCount"] == 2
        assert resp["ETag"] == etag

    with pytest.raises(ClientError) as exc:
        client.get_object(Bucket=bucket_name, Key=key, PartNumber=3)
    err = exc.value.response["Error"]
    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 416
    assert err["Code"] == "InvalidPartNumber"
    assert err["Message"] == "The requested partnumber is not satisfiable"
    assert err["PartNumberRequested"] == "3"
    assert err["ActualPartCount"] == "2"

    with pytest.raises(ClientError) as exc:
        client.head_object(Bucket=bucket_name, Key=key, PartNumber=3)
    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 416

    # Upload three parts, but only complete with parts 1 and 3
    key = "mp-sparse"
    part3 = b"3" * 512
    mp_id = client.create_multipart_upload(Bucket=bucket_name, Key=key)["UploadId"]
    etags = {}
    for part_number, body in enumerate([part1, part2, part3], start=1):
        etags[part_number] = client.upload_part(
            Bucket=bucket_name,
            Key=key,
            PartNumber=part_number,
            UploadId=mp_id,
            Body=body,
        )["ETag"]
    client.complete_multipart_upload(
        Bucket=bucket_name,
        Key=key,
        UploadId=mp_id,
        MultipartUpload={
            "Parts": [
                {"ETag": etags[1], "PartNumber": 1},
                {"ETag": etags[3], "PartNumber": 3},
            ]
        },
    )
    total_size = len(part1) + len(part3)

    resp = client.head_object(Bucket=bucket_name, Key=key, PartNumber=1)
    assert resp["PartsCount"] == 2

    resp = client.get_object(Bucket=bucket_name, Key=key, PartNumber=2)
    assert resp["ResponseMetadata"]["HTTPStatusCode"] == 206
    assert resp["ContentRange"] == f"bytes {len(part1)}-{total_size - 1}/{total_size}"
    assert resp["PartsCount"] == 2
    assert resp["Body"].read() == part3


@pytest.mark.aws_verified
@pytest.mark.parametrize("checksum_type", ["COMPOSITE", "FULL_OBJECT"])
@s3_aws_verified
def test_get_and_head_object_by_part_number_with_checksum(
    checksum_type, bucket_name=None
):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    key = "mp"

    part_bodies = [b"1" * S3_UPLOAD_PART_MIN_SIZE, b"2" * 1024]
    mp_id = client.create_multipart_upload(
        Bucket=bucket_name,
        Key=key,
        ChecksumAlgorithm="CRC32",
        ChecksumType=checksum_type,
    )["UploadId"]
    parts = []
    for part_number, body in enumerate(part_bodies, start=1):
        resp = client.upload_part(
            Bucket=bucket_name,
            Key=key,
            PartNumber=part_number,
            UploadId=mp_id,
            Body=body,
            ChecksumAlgorithm="CRC32",
        )
        parts.append(
            {
                "ETag": resp["ETag"],
                "PartNumber": part_number,
                "ChecksumCRC32": resp["ChecksumCRC32"],
            }
        )
    client.complete_multipart_upload(
        Bucket=bucket_name, Key=key, UploadId=mp_id, MultipartUpload={"Parts": parts}
    )

    for part_number, body in enumerate(part_bodies, start=1):
        part_checksum = parts[part_number - 1]["ChecksumCRC32"]
        get_resp = client.get_object(
            Bucket=bucket_name, Key=key, PartNumber=part_number, ChecksumMode="ENABLED"
        )
        # botocore validates the returned checksum against the body
        assert get_resp["Body"].read() == body
        head_resp = client.head_object(
            Bucket=bucket_name, Key=key, PartNumber=part_number, ChecksumMode="ENABLED"
        )
        for resp in [get_resp, head_resp]:
            if checksum_type == "COMPOSITE":
                # The checksum of the requested part
                assert resp["ChecksumCRC32"] == part_checksum
                assert resp["ChecksumType"] == "COMPOSITE"
            else:
                # The full-object checksum does not apply to a part, so it is omitted
                assert "ChecksumCRC32" not in resp
                assert "ChecksumType" not in resp


@mock_aws
@reduced_min_part_size
def test_generate_presigned_url_for_multipart_upload():
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("No point in testing this outside decorator mode")
    bucket_name = str(uuid4())
    file_name = "mock-file"
    s3_client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    s3_client.create_bucket(Bucket=bucket_name)

    mpu = s3_client.create_multipart_upload(
        Bucket=bucket_name,
        Key=file_name,
    )
    upload_id = mpu["UploadId"]

    url = s3_client.generate_presigned_url(
        "upload_part",
        Params={
            "Bucket": bucket_name,
            "Key": file_name,
            "PartNumber": 1,
            "UploadId": upload_id,
        },
    )
    data = b"0" * REDUCED_PART_SIZE

    resp = requests.put(url, data=data)
    assert resp.status_code == 200


@s3_aws_verified
@pytest.mark.aws_verified()
def test_multipart_upload_overwrites(bucket_name=None):
    s3_client = boto3.client("s3", "us-east-1")
    key = "mykey.txt"

    upload_id = s3_client.create_multipart_upload(Bucket=bucket_name, Key=key)[
        "UploadId"
    ]

    part_data = b"First part data"
    response = s3_client.upload_part(
        Bucket=bucket_name,
        Key=key,
        PartNumber=1,
        UploadId=upload_id,
        Body=part_data,
    )

    s3_client.complete_multipart_upload(
        Bucket=bucket_name,
        Key=key,
        UploadId=upload_id,
        MultipartUpload={"Parts": [{"PartNumber": 1, "ETag": response["ETag"]}]},
    )

    upload_id = s3_client.create_multipart_upload(Bucket=bucket_name, Key=key)[
        "UploadId"
    ]

    new_data = b"New data that should overwrite"
    response = s3_client.upload_part(
        Bucket=bucket_name,
        Key=key,
        PartNumber=1,
        UploadId=upload_id,
        Body=new_data,
    )

    s3_client.complete_multipart_upload(
        Bucket=bucket_name,
        Key=key,
        UploadId=upload_id,
        MultipartUpload={"Parts": [{"PartNumber": 1, "ETag": response["ETag"]}]},
    )

    result = s3_client.get_object(Bucket=bucket_name, Key=key)
    content = result["Body"].read()

    assert content == new_data


@mock_aws
def test_multipart_response_contains_checksum_attributes():
    s3 = boto3.resource("s3", region_name="us-east-1")
    bucket = s3.create_bucket(Bucket="bucket")
    s3.Object("bucket", "key").initiate_multipart_upload(
        ChecksumAlgorithm="SHA256",
        ChecksumType="COMPOSITE",
    )
    (upload,) = bucket.multipart_uploads.all()
    assert upload.checksum_algorithm == "SHA256"
    assert upload.checksum_type == "COMPOSITE"


@s3_aws_verified
@pytest.mark.aws_verified()
def test_create_multipart_upload_with_content_type(bucket_name=None):
    # Regression test for https://github.com/getmoto/moto/issues/10010
    s3_client = boto3.client("s3", "us-east-1")
    s3_client.create_bucket(Bucket=bucket_name)
    key = "my-key"
    resp = s3_client.create_multipart_upload(
        Bucket=bucket_name,
        Key=key,
        ContentType="application/json",
    )
    assert resp["Bucket"] == bucket_name
    assert resp["Key"] == key
    assert resp["UploadId"]


@pytest.mark.aws_verified
@pytest.mark.parametrize(
    "checksum_algorithm", ["CRC32", "CRC32C", "CRC64NVME", "SHA1", "SHA256"]
)
@s3_aws_verified
def test_list_parts_returns_part_checksums(checksum_algorithm, bucket_name=None):
    if not CHECKSUM_ALGORITHM_AVAILABLE.get(checksum_algorithm, True):
        raise SkipTest(f"Checksum algorithm {checksum_algorithm} is not available")
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)

    upload_id = client.create_multipart_upload(
        Bucket=bucket_name, Key="the-key", ChecksumAlgorithm=checksum_algorithm
    )["UploadId"]
    bodies = [b"0" * 1024, b"1" * 1024]
    uploaded = [
        client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            UploadId=upload_id,
            PartNumber=part_number,
            Body=body,
            ChecksumAlgorithm=checksum_algorithm,
        )
        for part_number, body in enumerate(bodies, start=1)
    ]

    resp = client.list_parts(Bucket=bucket_name, Key="the-key", UploadId=upload_id)

    assert resp["ChecksumAlgorithm"] == checksum_algorithm
    assert len(resp["Parts"]) == 2
    for part, body, upload in zip(resp["Parts"], bodies, uploaded, strict=True):
        expected = compute_checksum(body, checksum_algorithm).decode()
        assert upload[f"Checksum{checksum_algorithm}"] == expected
        assert part[f"Checksum{checksum_algorithm}"] == expected
        assert not [
            k
            for k in part
            if k.startswith("Checksum") and k != f"Checksum{checksum_algorithm}"
        ]


@pytest.mark.aws_verified
@s3_aws_verified
def test_list_parts_computes_a_full_object_checksum_the_part_did_not_supply(
    bucket_name=None,
):
    # A FULL_OBJECT upload computes the checksum of a part that sent none
    client = boto3.client(
        "s3",
        region_name=DEFAULT_REGION_NAME,
        config=Config(request_checksum_calculation="when_required"),
    )
    upload_id = client.create_multipart_upload(
        Bucket=bucket_name,
        Key="the-key",
        ChecksumAlgorithm="CRC32",
        ChecksumType="FULL_OBJECT",
    )["UploadId"]
    body = b"0" * 1024
    expected = compute_checksum(body, "CRC32").decode()
    upload = client.upload_part(
        Bucket=bucket_name, Key="the-key", UploadId=upload_id, PartNumber=1, Body=body
    )
    assert upload["ChecksumCRC32"] == expected

    (part,) = client.list_parts(Bucket=bucket_name, Key="the-key", UploadId=upload_id)[
        "Parts"
    ]

    assert part["ChecksumCRC32"] == expected


@pytest.mark.aws_verified
@pytest.mark.parametrize(
    "part_algorithm,actual", [(None, "null"), ("CRC32", "crc32")], ids=["none", "other"]
)
@s3_aws_verified
def test_upload_part_to_a_composite_upload_needs_the_upload_checksum_algorithm(
    part_algorithm, actual, bucket_name=None
):
    client = boto3.client(
        "s3",
        region_name=DEFAULT_REGION_NAME,
        config=Config(request_checksum_calculation="when_required"),
    )
    upload_id = client.create_multipart_upload(
        Bucket=bucket_name, Key="the-key", ChecksumAlgorithm="SHA256"
    )["UploadId"]
    kwargs = {"ChecksumAlgorithm": part_algorithm} if part_algorithm else {}

    with pytest.raises(ClientError) as exc:
        client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            UploadId=upload_id,
            PartNumber=1,
            Body=b"0" * 1024,
            **kwargs,
        )

    err = exc.value.response["Error"]
    assert err["Code"] == "InvalidRequest"
    assert err["Message"] == (
        "Checksum Type mismatch occurred, expected checksum Type: sha256, "
        f"actual checksum Type: {actual}"
    )
    resp = client.list_parts(Bucket=bucket_name, Key="the-key", UploadId=upload_id)
    assert "Parts" not in resp


@pytest.mark.aws_verified
@s3_aws_verified
def test_list_parts_has_no_checksum_when_the_upload_has_no_algorithm(bucket_name=None):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    upload_id = client.create_multipart_upload(Bucket=bucket_name, Key="the-key")[
        "UploadId"
    ]
    client.upload_part(
        Bucket=bucket_name,
        Key="the-key",
        UploadId=upload_id,
        PartNumber=1,
        Body=b"0" * 1024,
    )

    resp = client.list_parts(Bucket=bucket_name, Key="the-key", UploadId=upload_id)

    assert "ChecksumAlgorithm" not in resp
    (part,) = resp["Parts"]
    assert not [k for k in part if k.startswith("Checksum")]


@pytest.mark.aws_verified
@s3_aws_verified
def test_list_parts_returns_the_checksum_signed_into_a_presigned_upload_part(
    bucket_name=None,
):
    # A presigned UploadPart carries the checksum as a signed x-amz-checksum-* header,
    # without x-amz-sdk-checksum-algorithm
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    upload_id = client.create_multipart_upload(
        Bucket=bucket_name, Key="the-key", ChecksumAlgorithm="SHA256"
    )["UploadId"]
    body = b"0" * 1024
    checksum = compute_checksum(body, "SHA256").decode()
    url = client.generate_presigned_url(
        "upload_part",
        Params={
            "Bucket": bucket_name,
            "Key": "the-key",
            "UploadId": upload_id,
            "PartNumber": 1,
            "ChecksumSHA256": checksum,
        },
    )
    kwargs = {"data": body}
    if is_test_proxy_mode():
        add_proxy_details(kwargs)
    resp = requests.put(url, headers={"x-amz-checksum-sha256": checksum}, **kwargs)
    assert resp.status_code == 200
    assert resp.headers["x-amz-checksum-sha256"] == checksum

    (part,) = client.list_parts(Bucket=bucket_name, Key="the-key", UploadId=upload_id)[
        "Parts"
    ]
    assert part["ChecksumSHA256"] == checksum


@pytest.mark.aws_verified
@s3_aws_verified
def test_upload_part_with_the_checksum_only_in_the_trailer(bucket_name=None):
    # The AWS CRT (used by e.g. the Java S3TransferManager) names the checksum
    # in x-amz-trailer, without sending x-amz-sdk-checksum-algorithm
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    upload_id = client.create_multipart_upload(
        Bucket=bucket_name, Key="the-key", ChecksumAlgorithm="CRC32"
    )["UploadId"]
    body = b"test-content"
    checksum = compute_checksum(body, "CRC32").decode()
    chunked_body = (
        f"{len(body):x}\r\n".encode()
        + body
        + f"\r\n0\r\nx-amz-checksum-crc32:{checksum}\r\n\r\n".encode()
    )
    request = AWSRequest(
        method="PUT",
        url=f"{client.meta.endpoint_url}/{bucket_name}/the-key",
        params={"partNumber": "1", "uploadId": upload_id},
        data=chunked_body,
        headers={
            "Content-Encoding": "aws-chunked",
            "X-Amz-Decoded-Content-Length": str(len(body)),
            "X-Amz-Trailer": "x-amz-checksum-crc32",
        },
    )
    request.context["checksum"] = {"request_algorithm": {"in": "trailer"}}
    credentials = boto3.Session().get_credentials().get_frozen_credentials()
    S3SigV4Auth(credentials, "s3", DEFAULT_REGION_NAME).add_auth(request)
    prepared = request.prepare()
    kwargs = {"data": prepared.body, "headers": dict(prepared.headers)}
    if is_test_proxy_mode():
        add_proxy_details(kwargs)

    resp = requests.put(prepared.url, **kwargs)

    assert resp.status_code == 200, resp.text
    assert resp.headers["x-amz-checksum-crc32"] == checksum
    (part,) = client.list_parts(Bucket=bucket_name, Key="the-key", UploadId=upload_id)[
        "Parts"
    ]
    assert part["ChecksumCRC32"] == checksum
    assert part["Size"] == len(body)


@pytest.mark.aws_verified
@s3_aws_verified
def test_list_parts_pagination(bucket_name=None):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    upload_id = client.create_multipart_upload(Bucket=bucket_name, Key="the-key")[
        "UploadId"
    ]
    for part_number in (1, 3, 5, 8, 10):
        client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            UploadId=upload_id,
            PartNumber=part_number,
            Body=f"part-{part_number}".encode(),
        )

    def list_parts(marker, **kwargs):
        return client.list_parts(
            Bucket=bucket_name,
            Key="the-key",
            UploadId=upload_id,
            PartNumberMarker=marker,
            **kwargs,
        )

    page1 = list_parts(0, MaxParts=2)
    assert [p["PartNumber"] for p in page1["Parts"]] == [1, 3]
    assert page1["MaxParts"] == 2
    assert page1["IsTruncated"] is True
    assert page1["PartNumberMarker"] == 0
    assert page1["NextPartNumberMarker"] == 3

    page2 = list_parts(page1["NextPartNumberMarker"], MaxParts=2)
    assert [p["PartNumber"] for p in page2["Parts"]] == [5, 8]
    assert page2["MaxParts"] == 2
    assert page2["IsTruncated"] is True
    assert page2["PartNumberMarker"] == 3
    assert page2["NextPartNumberMarker"] == 8

    page3 = list_parts(page2["NextPartNumberMarker"], MaxParts=2)
    assert [p["PartNumber"] for p in page3["Parts"]] == [10]
    assert page3["MaxParts"] == 2
    assert page3["IsTruncated"] is False
    assert page3["PartNumberMarker"] == 8
    assert page3["NextPartNumberMarker"] == 10

    # A marker at the last part returns an empty, untruncated page
    past_end = list_parts(page3["NextPartNumberMarker"], MaxParts=2)
    assert "Parts" not in past_end
    assert past_end["MaxParts"] == 2
    assert past_end["IsTruncated"] is False
    assert past_end["PartNumberMarker"] == 10
    assert past_end["NextPartNumberMarker"] == 0

    # A marker between part numbers lists the parts after it
    between = list_parts(4, MaxParts=2)
    assert [p["PartNumber"] for p in between["Parts"]] == [5, 8]
    assert between["IsTruncated"] is True
    assert between["PartNumberMarker"] == 4
    assert between["NextPartNumberMarker"] == 8

    # Without MaxParts, every part after the marker is listed
    rest = list_parts(2)
    assert [p["PartNumber"] for p in rest["Parts"]] == [3, 5, 8, 10]
    assert rest["MaxParts"] == 1000
    assert rest["IsTruncated"] is False
    assert rest["PartNumberMarker"] == 2
    assert rest["NextPartNumberMarker"] == 10

    # The boto3 paginator follows the same markers
    pages = client.get_paginator("list_parts").paginate(
        Bucket=bucket_name,
        Key="the-key",
        UploadId=upload_id,
        PaginationConfig={"PageSize": 2},
    )
    assert [[p["PartNumber"] for p in page["Parts"]] for page in pages] == [
        [1, 3],
        [5, 8],
        [10],
    ]


@pytest.mark.aws_verified
@s3_aws_verified
def test_multipart_round_trip_with_listed_part_checksums(bucket_name=None):
    client = boto3.client("s3", region_name=DEFAULT_REGION_NAME)
    upload_id = client.create_multipart_upload(
        Bucket=bucket_name, Key="the-key", ChecksumAlgorithm="SHA256"
    )["UploadId"]
    bodies = [b"0" * S3_UPLOAD_PART_MIN_SIZE, b"1" * S3_UPLOAD_PART_MIN_SIZE, b"2"]
    for part_number, body in enumerate(bodies, start=1):
        client.upload_part(
            Bucket=bucket_name,
            Key="the-key",
            UploadId=upload_id,
            PartNumber=part_number,
            Body=body,
            ChecksumAlgorithm="SHA256",
        )

    # Resume as a client would: read back what arrived, one page at a time
    listed = []
    marker = 0
    while True:
        page = client.list_parts(
            Bucket=bucket_name,
            Key="the-key",
            UploadId=upload_id,
            PartNumberMarker=marker,
            MaxParts=1,
        )
        listed.extend(page["Parts"])
        if not page["IsTruncated"]:
            break
        marker = page["NextPartNumberMarker"]
    assert [p["ChecksumSHA256"] for p in listed] == [
        compute_checksum(body, "SHA256").decode() for body in bodies
    ]

    resp = client.complete_multipart_upload(
        Bucket=bucket_name,
        Key="the-key",
        UploadId=upload_id,
        MultipartUpload={
            "Parts": [
                {
                    "PartNumber": p["PartNumber"],
                    "ETag": p["ETag"],
                    "ChecksumSHA256": p["ChecksumSHA256"],
                }
                for p in listed
            ]
        },
    )
    assert resp["ChecksumType"] == "COMPOSITE"
    assert resp["ChecksumSHA256"].endswith("-3")

    obj = client.get_object(Bucket=bucket_name, Key="the-key", ChecksumMode="ENABLED")
    assert obj["ChecksumSHA256"] == resp["ChecksumSHA256"]
    assert obj["Body"].read() == b"".join(bodies)
