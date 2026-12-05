"""Test different server responses."""

import json
from urllib.parse import quote

import pytest

import moto.server as server
from moto import mock_aws


def test_docdbelastic_list():
    backend = server.create_backend_app("docdb-elastic")
    test_client = backend.test_client()

    resp = test_client.get("/clusters")

    assert resp.status_code == 200
    assert resp.json == {"clusters": []}


@pytest.mark.parametrize(
    "url_encode_arn",
    [
        pytest.param(True, id="Cluster Arn in Path is URL encoded"),
        pytest.param(False, id="Cluster Arn in Path is *not* URL encoded"),
    ],
)
@mock_aws
def test_get_cluster_by_arn(url_encode_arn):
    backend = server.create_backend_app("docdb-elastic")
    test_client = backend.test_client()
    headers = {"Content-Type": "application/json"}
    # The in-process backend is shared between the parametrized runs
    suffix = "encoded" if url_encode_arn else "raw"

    result = test_client.post(
        "/cluster",
        json={
            "clusterName": f"my-cluster-{suffix}",
            "adminUserName": "admin",
            "adminUserPassword": "hunter2000",
            "authType": "PLAIN_TEXT",
            "shardCapacity": 2,
            "shardCount": 1,
        },
        headers=headers,
    )
    assert result.status_code == 200
    cluster_arn = json.loads(result.data.decode("utf-8"))["cluster"]["clusterArn"]

    path_arn = quote(cluster_arn, safe="") if url_encode_arn else cluster_arn

    result = test_client.get(f"/cluster/{path_arn}", headers=headers)
    assert result.status_code == 200
    assert (
        json.loads(result.data.decode("utf-8"))["cluster"]["clusterArn"] == cluster_arn
    )

    result = test_client.post(f"/cluster/{path_arn}/stop", headers=headers)
    assert result.status_code == 200
    assert json.loads(result.data.decode("utf-8"))["cluster"]["status"] == "STOPPED"

    result = test_client.get(f"/tags/{path_arn}", headers=headers)
    assert result.status_code == 200
    assert json.loads(result.data.decode("utf-8")) == {"tags": {}}

    result = test_client.post(
        "/cluster-snapshot",
        json={"clusterArn": cluster_arn, "snapshotName": f"snap-{suffix}"},
        headers=headers,
    )
    snapshot_arn = json.loads(result.data.decode("utf-8"))["snapshot"]["snapshotArn"]
    path_arn = quote(snapshot_arn, safe="") if url_encode_arn else snapshot_arn

    result = test_client.post(
        f"/cluster-snapshot/{path_arn}/copy",
        json={"targetSnapshotName": f"snap-copy-{suffix}"},
        headers=headers,
    )
    assert result.status_code == 200
    assert (
        json.loads(result.data.decode("utf-8"))["snapshot"]["snapshotName"]
        == f"snap-copy-{suffix}"
    )
