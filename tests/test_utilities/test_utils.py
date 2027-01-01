import hashlib
import re
from unittest import mock

import pytest

from moto.utilities.utils import ARN_PARTITION_REGEX, get_partition, md5_hash


def test_get_partition():
    assert get_partition(None) == "aws"
    assert get_partition("unknown") == "aws"
    assert get_partition("cn-north-1") == "aws-cn"


def test_partition_regex():
    assert re.match(ARN_PARTITION_REGEX, "arn:aws:someservice")
    assert re.match(ARN_PARTITION_REGEX, "arn:aws-cn:someservice")
    assert not re.match(ARN_PARTITION_REGEX, "arn:partition:someservice")
    assert not re.match(ARN_PARTITION_REGEX, "someservice")


def test_md5_hash_default():
    h = md5_hash(b"moto")
    assert h.hexdigest() == hashlib.md5(b"moto").hexdigest()


@pytest.mark.parametrize(
    "exc",
    [
        AttributeError("module 'hashlib' has no attribute 'md5'"),
        ValueError("unsupported hash type md5"),
    ],
)
def test_md5_hash_fips_fallback(exc: Exception):
    with mock.patch("moto.utilities.utils.hashlib.md5", side_effect=exc):
        with pytest.warns(UserWarning, match="hashlib.md5 is unavailable"):
            first = md5_hash(b"hello ")
        first.update(b"world")

        with pytest.warns(UserWarning, match="hashlib.md5 is unavailable"):
            second = md5_hash()
        second.update(b"hello world")

        assert len(first.digest()) == 16
        assert len(first.hexdigest()) == 32
        assert first.hexdigest() == second.hexdigest()

        cloned = first.copy()
        cloned.update(b"!")
        assert cloned.hexdigest() != first.hexdigest()


def test_glue_put_resource_policy_uses_md5_fallback():
    import boto3

    from moto import mock_aws

    with (
        mock_aws(),
        mock.patch(
            "moto.utilities.utils.hashlib.md5",
            side_effect=AttributeError("module 'hashlib' has no attribute 'md5'"),
        ),
    ):
        glue = boto3.client("glue", region_name="us-east-1")
        with pytest.warns(UserWarning, match="hashlib.md5 is unavailable"):
            resp = glue.put_resource_policy(
                PolicyInJson='{"Version":"2012-10-17","Statement":[]}'
            )
        assert len(resp["PolicyHash"]) == 32
        assert glue.get_resource_policy()["PolicyHash"] == resp["PolicyHash"]


def test_stepfunctions_hash_md5_uses_md5_fallback():
    from moto.stepfunctions.parser.asl.component.intrinsic.function.statesfunction.hash_calculations.hash_algorithm import (
        HashAlgorithm,
    )
    from moto.stepfunctions.parser.asl.component.intrinsic.function.statesfunction.hash_calculations.hash_func import (
        HashFunc,
    )

    with mock.patch(
        "moto.utilities.utils.hashlib.md5",
        side_effect=ValueError("unsupported hash type md5"),
    ):
        with pytest.warns(UserWarning, match="hashlib.md5 is unavailable"):
            digest = HashFunc._hash_inp_with_alg("payload", HashAlgorithm.MD5)
        assert len(digest) == 32
