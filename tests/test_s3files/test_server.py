"""Test different server responses."""

import json
from urllib.parse import quote

import pytest

import moto.server as server
from moto.core import DEFAULT_ACCOUNT_ID as ACCOUNT_ID


def test_s3files_list_file_systems():
    backend = server.create_backend_app("s3files")
    test_client = backend.test_client()

    resp = test_client.get("/file-systems?bucket=arn:aws:s3:::unknown")

    assert resp.status_code == 200
    assert json.loads(resp.data) == {"fileSystems": []}


@pytest.mark.parametrize("url_encode", [True, False])
def test_s3files_arn_in_path(url_encode):
    backend = server.create_backend_app("s3files")
    test_client = backend.test_client()
    resp = test_client.put(
        "/file-systems",
        json={
            "bucket": "arn:aws:s3:::my-bucket",
            "roleArn": f"arn:aws:iam::{ACCOUNT_ID}:role/role",
            "tags": [{"key": "Env", "value": "test"}],
        },
    )
    assert resp.status_code == 201
    arn = json.loads(resp.data)["fileSystemArn"]
    path = quote(arn, safe="") if url_encode else arn

    # ARN as the last part of the path
    resp = test_client.get(f"/resource-tags/{path}")
    assert resp.status_code == 200
    assert json.loads(resp.data) == {"tags": [{"key": "Env", "value": "test"}]}

    # ARN in the middle of the path
    resp = test_client.put(f"/file-systems/{path}/policy", json={"policy": "{}"})
    assert resp.status_code == 200
    resp = test_client.get(f"/file-systems/{path}/policy")
    assert resp.status_code == 200
    assert json.loads(resp.data)["policy"] == "{}"
