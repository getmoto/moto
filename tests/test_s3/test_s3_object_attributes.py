import base64
import hashlib
import zlib
from datetime import datetime
from unittest.mock import PropertyMock, patch
from uuid import uuid4

import boto3
import pytest
from werkzeug.http import parse_date as parse_rfc2822_date

from moto import mock_aws
from moto.s3.models import FakeKey


@mock_aws
class TestS3ObjectAttributes:
    def setup_method(self, *args) -> None:
        self.bucket_name = str(uuid4())
        self.s3_resource = boto3.resource("s3", region_name="us-east-1")
        self.client = boto3.client("s3", region_name="us-east-1")
        self.bucket = self.s3_resource.Bucket(self.bucket_name)
        self.bucket.create()

        self.key = self.bucket.put_object(Key="mykey", Body=b"somedata")

    def test_get_etag(self):
        actual_etag = self.key.e_tag[1:-1]  # etag comes with quotes originally
        resp = self.client.get_object_attributes(
            Bucket=self.bucket_name, Key="mykey", ObjectAttributes=["ETag"]
        )

        headers = set(resp["ResponseMetadata"]["HTTPHeaders"].keys())
        assert "x-amz-version-id" not in headers
        assert "last-modified" in headers

        resp.pop("ResponseMetadata")

        assert set(resp.keys()) == {"ETag", "LastModified"}
        assert resp["ETag"] == actual_etag

    def test_get_attributes_storageclass(self):
        resp = self.client.get_object_attributes(
            Bucket=self.bucket_name, Key="mykey", ObjectAttributes=["StorageClass"]
        )

        resp.pop("ResponseMetadata")
        assert set(resp.keys()) == {"StorageClass", "LastModified"}
        assert resp["StorageClass"] == "STANDARD"

    def test_get_attributes_size(self):
        resp = self.client.get_object_attributes(
            Bucket=self.bucket_name, Key="mykey", ObjectAttributes=["ObjectSize"]
        )

        resp.pop("ResponseMetadata")
        assert set(resp.keys()) == {"ObjectSize", "LastModified"}
        assert resp["ObjectSize"] == 8

    @pytest.mark.parametrize(
        "algo_val",
        [
            ("CRC32", "6Le+Qw=="),
            ("SHA1", "hvfkN/qlp/zhXR3cuerq6jd2Z7g="),
            ("SHA256", "ypeBEsobvcr6wjGzmiPcTaeG7/gUfE5yuYB3ha/uSLs="),
        ],
    )
    def test_get_attributes_checksum(self, algo_val):
        algo, value = algo_val
        self.client.put_object(
            Bucket=self.bucket_name, Key="cs", Body="a", ChecksumAlgorithm=algo
        )

        resp = self.client.get_object_attributes(
            Bucket=self.bucket_name, Key="mykey", ObjectAttributes=["Checksum"]
        )
        resp.pop("ResponseMetadata")

        # Retrieve checksum from key that was created with CRC32
        resp = self.client.get_object_attributes(
            Bucket=self.bucket_name, Key="cs", ObjectAttributes=["Checksum"]
        )

        resp.pop("ResponseMetadata")
        assert set(resp.keys()) == {"Checksum", "LastModified"}
        assert resp["Checksum"] == {f"Checksum{algo}": value}

    def test_get_attributes_last_modified(self):
        resp = self.client.get_object_attributes(
            Bucket=self.bucket_name, Key="mykey", ObjectAttributes=[]
        )
        # Botocore will coerce the date string to a Python datetime object.
        assert isinstance(resp["LastModified"], datetime)
        # Check that the raw header has the correct format (Botocore doesn't care but other SDKs do).
        headers = resp["ResponseMetadata"]["HTTPHeaders"]
        last_modified = headers["last-modified"]
        assert isinstance(parse_rfc2822_date(last_modified), datetime)

    def test_get_attributes_multiple(self):
        resp = self.client.get_object_attributes(
            Bucket=self.bucket_name,
            Key="mykey",
            ObjectAttributes=["ObjectSize", "StorageClass"],
        )

        headers = set(resp["ResponseMetadata"]["HTTPHeaders"].keys())
        assert "x-amz-version-id" not in headers

        resp.pop("ResponseMetadata")
        assert set(resp.keys()) == {"ObjectSize", "LastModified", "StorageClass"}
        assert resp["ObjectSize"] == 8
        assert resp["StorageClass"] == "STANDARD"

    def test_get_versioned_object(self):
        self.bucket.Versioning().enable()
        key2 = self.bucket.put_object(Key="mykey", Body=b"moredata")

        resp = self.client.get_object_attributes(
            Bucket=self.bucket_name, Key="mykey", ObjectAttributes=["ETag"]
        )

        headers = resp["ResponseMetadata"]["HTTPHeaders"]
        header_keys = set(headers.keys())
        assert "x-amz-version-id" in header_keys
        assert headers["x-amz-version-id"] == key2.version_id

        resp.pop("ResponseMetadata")

        assert set(resp.keys()) == {"ETag", "LastModified", "VersionId"}
        assert resp["VersionId"] == key2.version_id

    def _complete_multipart(self, checksum_algorithm=None, checksum_type=None):
        body1, body2 = b"a" * (5 * 1024 * 1024), b"b" * 1024
        options = (
            {"ChecksumAlgorithm": checksum_algorithm} if checksum_algorithm else {}
        )
        create_options = options | (
            {"ChecksumType": checksum_type} if checksum_type else {}
        )
        upload = self.client.create_multipart_upload(
            Bucket=self.bucket_name, Key="multipart", **create_options
        )
        parts = []
        for number, body in enumerate((body1, body2, b"unused"), 1):
            result = self.client.upload_part(
                Bucket=self.bucket_name,
                Key="multipart",
                UploadId=upload["UploadId"],
                PartNumber=number,
                Body=body,
                **options,
            )
            if number < 3:
                parts.append({"PartNumber": number, "ETag": result["ETag"]})
        completed = self.client.complete_multipart_upload(
            Bucket=self.bucket_name,
            Key="multipart",
            UploadId=upload["UploadId"],
            MultipartUpload={"Parts": parts},
        )
        return completed, (body1, body2)

    def test_get_completed_object_parts_with_checksums_and_pagination(self):
        self.bucket.Versioning().enable()
        completed, bodies = self._complete_multipart("SHA256")
        self.bucket.put_object(Key="multipart", Body=b"new version")

        expected_checksums = [
            base64.b64encode(hashlib.sha256(body).digest()).decode() for body in bodies
        ]
        marker = 0
        for number, body in enumerate(bodies, 1):
            with patch.object(FakeKey, "value", new_callable=PropertyMock) as value:
                value.side_effect = AssertionError(
                    "GetObjectAttributes read object data"
                )
                result = self.client.get_object_attributes(
                    Bucket=self.bucket_name,
                    Key="multipart",
                    VersionId=completed["VersionId"],
                    ObjectAttributes=["ObjectParts", "ObjectSize", "Checksum"],
                    PartNumberMarker=marker,
                    MaxParts=1,
                )
            assert result["ObjectSize"] == sum(map(len, bodies))
            assert result["Checksum"]["ChecksumType"] == "COMPOSITE"
            page = result["ObjectParts"]
            assert page["TotalPartsCount"] == 2
            assert page["PartNumberMarker"] == marker
            assert page["MaxParts"] == 1
            assert page["IsTruncated"] is (number == 1)
            assert page["Parts"] == [
                {
                    "PartNumber": number,
                    "Size": len(body),
                    "ChecksumSHA256": expected_checksums[number - 1],
                }
            ]
            if number == 1:
                assert page["NextPartNumberMarker"] == 1
                marker = page["NextPartNumberMarker"]
            else:
                assert "NextPartNumberMarker" not in page

    def test_get_completed_object_parts_without_additional_checksum(self):
        self._complete_multipart()
        result = self.client.get_object_attributes(
            Bucket=self.bucket_name,
            Key="multipart",
            ObjectAttributes=["ObjectParts"],
            MaxParts=1,
        )
        assert result["ObjectParts"]["TotalPartsCount"] == 2
        assert "Parts" not in result["ObjectParts"]

    def test_get_completed_object_parts_with_full_object_checksum(self):
        _, bodies = self._complete_multipart("CRC32", "FULL_OBJECT")
        result = self.client.get_object_attributes(
            Bucket=self.bucket_name, Key="multipart", ObjectAttributes=["ObjectParts"]
        )
        assert result["ObjectParts"]["Parts"] == [
            {
                "PartNumber": number,
                "Size": len(body),
                "ChecksumCRC32": base64.b64encode(
                    zlib.crc32(body).to_bytes(4, "big")
                ).decode(),
            }
            for number, body in enumerate(bodies, 1)
        ]

    def test_get_object_parts_for_single_put(self):
        result = self.client.get_object_attributes(
            Bucket=self.bucket_name, Key="mykey", ObjectAttributes=["ObjectParts"]
        )
        assert "ObjectParts" not in result
