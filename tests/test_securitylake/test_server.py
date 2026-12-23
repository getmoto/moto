"""Test different server responses."""

import json
from urllib.parse import quote

import pytest

import moto.server as server
from moto.core import DEFAULT_ACCOUNT_ID as ACCOUNT_ID


def test_securitylake_list_data_lakes():
    backend = server.create_backend_app("securitylake")
    test_client = backend.test_client()

    resp = test_client.get("/v1/datalakes")

    assert resp.status_code == 200
    assert json.loads(resp.data) == {"dataLakes": []}


@pytest.mark.parametrize("url_encode", [True, False])
def test_securitylake_tags_with_arn_in_path(url_encode):
    backend = server.create_backend_app("securitylake")
    test_client = backend.test_client()
    # In ServerMode the backend is shared between tests, so use a region per test
    region = "eu-west-1" if url_encode else "eu-west-2"
    resp = test_client.post(
        "/v1/datalake",
        json={
            "configurations": [{"region": region}],
            "metaStoreManagerRoleArn": f"arn:aws:iam::{ACCOUNT_ID}:role/role",
            "tags": [{"key": "env", "value": "test"}],
        },
    )
    assert resp.status_code == 200
    arn = json.loads(resp.data)["dataLakes"][0]["dataLakeArn"]
    path = quote(arn, safe="") if url_encode else arn

    resp = test_client.get(f"/v1/tags/{path}")

    assert resp.status_code == 200
    assert json.loads(resp.data) == {"tags": [{"key": "env", "value": "test"}]}
