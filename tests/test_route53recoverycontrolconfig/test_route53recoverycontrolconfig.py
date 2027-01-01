"""Unit tests for route53recoverycontrolconfig-supported APIs."""

import re

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws
from moto.core import DEFAULT_ACCOUNT_ID

# See our Development Tips on writing tests for hints on how to write good tests:
# http://docs.getmoto.org/en/latest/docs/contributing/development_tips/tests.html

REGION = "us-west-2"
CLUSTER_ARN_REGEX = (
    rf"^arn:aws:route53-recovery-control::{DEFAULT_ACCOUNT_ID}:cluster/"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
CONTROL_PANEL_ARN_REGEX = (
    rf"^arn:aws:route53-recovery-control::{DEFAULT_ACCOUNT_ID}:controlpanel/"
    r"[0-9a-f]{32}$"
)


def _client():
    return boto3.client("route53-recovery-control-config", region_name=REGION)


def _create_cluster(client, name="test-cluster", **kwargs):
    return client.create_cluster(ClusterName=name, **kwargs)["Cluster"]


# ---------------------------------------------------------------------- clusters


@mock_aws
def test_create_cluster():
    client = _client()

    cluster = _create_cluster(client)

    assert re.match(CLUSTER_ARN_REGEX, cluster["ClusterArn"])
    assert cluster["Name"] == "test-cluster"
    assert cluster["Status"] == "DEPLOYED"
    assert cluster["Owner"] == DEFAULT_ACCOUNT_ID
    assert cluster["NetworkType"] == "IPV4"

    endpoints = cluster["ClusterEndpoints"]
    assert sorted(e["Region"] for e in endpoints) == [
        "ap-northeast-1",
        "ap-southeast-2",
        "eu-west-1",
        "us-east-1",
        "us-west-2",
    ]
    for endpoint in endpoints:
        assert endpoint["Endpoint"].startswith("https://")
        assert f".{endpoint['Region']}." in endpoint["Endpoint"]


@mock_aws
def test_create_cluster_dualstack():
    client = _client()

    cluster = _create_cluster(client, NetworkType="DUALSTACK")

    assert cluster["NetworkType"] == "DUALSTACK"


@mock_aws
def test_create_cluster_with_invalid_network_type():
    client = _client()

    with pytest.raises(ClientError) as exc:
        _create_cluster(client, NetworkType="IPV6_ONLY")

    assert exc.value.response["Error"]["Code"] == "ValidationException"


@mock_aws
def test_create_cluster_is_idempotent_with_client_token():
    client = _client()

    first = _create_cluster(client, ClientToken="token-1")
    second = _create_cluster(client, ClientToken="token-1")
    third = _create_cluster(client, ClientToken="token-2")

    assert first["ClusterArn"] == second["ClusterArn"]
    assert first["ClusterArn"] != third["ClusterArn"]
    assert len(client.list_clusters()["Clusters"]) == 2


@mock_aws
def test_create_cluster_creates_default_control_panel():
    client = _client()
    cluster = _create_cluster(client)

    panels = client.list_control_panels(ClusterArn=cluster["ClusterArn"])[
        "ControlPanels"
    ]

    assert len(panels) == 1
    assert panels[0]["Name"] == "DefaultControlPanel"
    assert panels[0]["DefaultControlPanel"] is True
    assert panels[0]["ClusterArn"] == cluster["ClusterArn"]
    assert panels[0]["RoutingControlCount"] == 0


@mock_aws
def test_describe_cluster():
    client = _client()
    cluster = _create_cluster(client)

    described = client.describe_cluster(ClusterArn=cluster["ClusterArn"])["Cluster"]

    assert described == cluster


@mock_aws
def test_describe_cluster_not_found():
    client = _client()
    arn = (
        f"arn:aws:route53-recovery-control::{DEFAULT_ACCOUNT_ID}:cluster/"
        "00000000-0000-0000-0000-000000000000"
    )

    with pytest.raises(ClientError) as exc:
        client.describe_cluster(ClusterArn=arn)

    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_list_clusters():
    client = _client()
    assert client.list_clusters()["Clusters"] == []

    arns = {_create_cluster(client, name=f"c{i}")["ClusterArn"] for i in range(3)}

    listed = client.list_clusters()["Clusters"]
    assert {c["ClusterArn"] for c in listed} == arns


@mock_aws
def test_list_clusters_pagination():
    client = _client()
    arns = {_create_cluster(client, name=f"c{i}")["ClusterArn"] for i in range(5)}

    page1 = client.list_clusters(MaxResults=2)
    assert len(page1["Clusters"]) == 2
    assert "NextToken" in page1

    page2 = client.list_clusters(MaxResults=2, NextToken=page1["NextToken"])
    assert len(page2["Clusters"]) == 2

    page3 = client.list_clusters(MaxResults=2, NextToken=page2["NextToken"])
    assert len(page3["Clusters"]) == 1
    assert "NextToken" not in page3

    seen = {c["ClusterArn"] for page in (page1, page2, page3) for c in page["Clusters"]}
    assert seen == arns


@mock_aws
def test_delete_cluster_also_deletes_its_control_panels():
    client = _client()
    cluster = _create_cluster(client)
    other = _create_cluster(client, name="other")
    client.create_control_panel(
        ClusterArn=cluster["ClusterArn"], ControlPanelName="panel"
    )

    client.delete_cluster(ClusterArn=cluster["ClusterArn"])

    assert [c["ClusterArn"] for c in client.list_clusters()["Clusters"]] == [
        other["ClusterArn"]
    ]
    remaining = client.list_control_panels()["ControlPanels"]
    assert all(p["ClusterArn"] == other["ClusterArn"] for p in remaining)
    with pytest.raises(ClientError) as exc:
        client.describe_cluster(ClusterArn=cluster["ClusterArn"])
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


# ---------------------------------------------------------------- control panels


@mock_aws
def test_create_control_panel():
    client = _client()
    cluster = _create_cluster(client)

    panel = client.create_control_panel(
        ClusterArn=cluster["ClusterArn"], ControlPanelName="my-panel"
    )["ControlPanel"]

    assert re.match(CONTROL_PANEL_ARN_REGEX, panel["ControlPanelArn"])
    assert panel["Name"] == "my-panel"
    assert panel["ClusterArn"] == cluster["ClusterArn"]
    assert panel["DefaultControlPanel"] is False
    assert panel["RoutingControlCount"] == 0
    assert panel["Status"] == "DEPLOYED"
    assert panel["Owner"] == DEFAULT_ACCOUNT_ID


@mock_aws
def test_create_control_panel_in_unknown_cluster():
    client = _client()
    arn = (
        f"arn:aws:route53-recovery-control::{DEFAULT_ACCOUNT_ID}:cluster/"
        "00000000-0000-0000-0000-000000000000"
    )

    with pytest.raises(ClientError) as exc:
        client.create_control_panel(ClusterArn=arn, ControlPanelName="my-panel")

    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_describe_control_panel():
    client = _client()
    cluster = _create_cluster(client)
    panel = client.create_control_panel(
        ClusterArn=cluster["ClusterArn"], ControlPanelName="my-panel"
    )["ControlPanel"]

    described = client.describe_control_panel(ControlPanelArn=panel["ControlPanelArn"])[
        "ControlPanel"
    ]

    assert described == panel


@mock_aws
def test_describe_control_panel_not_found():
    client = _client()
    arn = (
        f"arn:aws:route53-recovery-control::{DEFAULT_ACCOUNT_ID}:controlpanel/"
        + "0" * 32
    )

    with pytest.raises(ClientError) as exc:
        client.describe_control_panel(ControlPanelArn=arn)

    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_update_control_panel():
    client = _client()
    cluster = _create_cluster(client)
    panel = client.create_control_panel(
        ClusterArn=cluster["ClusterArn"], ControlPanelName="old-name"
    )["ControlPanel"]

    updated = client.update_control_panel(
        ControlPanelArn=panel["ControlPanelArn"], ControlPanelName="new-name"
    )["ControlPanel"]

    assert updated["Name"] == "new-name"
    described = client.describe_control_panel(ControlPanelArn=panel["ControlPanelArn"])[
        "ControlPanel"
    ]
    assert described["Name"] == "new-name"


@mock_aws
def test_delete_control_panel():
    client = _client()
    cluster = _create_cluster(client)
    panel = client.create_control_panel(
        ClusterArn=cluster["ClusterArn"], ControlPanelName="my-panel"
    )["ControlPanel"]

    client.delete_control_panel(ControlPanelArn=panel["ControlPanelArn"])

    with pytest.raises(ClientError) as exc:
        client.describe_control_panel(ControlPanelArn=panel["ControlPanelArn"])
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_delete_default_control_panel_is_not_allowed():
    client = _client()
    cluster = _create_cluster(client)
    default_panel = client.list_control_panels(ClusterArn=cluster["ClusterArn"])[
        "ControlPanels"
    ][0]

    with pytest.raises(ClientError) as exc:
        client.delete_control_panel(ControlPanelArn=default_panel["ControlPanelArn"])

    assert exc.value.response["Error"]["Code"] == "ValidationException"


@mock_aws
def test_list_control_panels_filtered_by_cluster():
    client = _client()
    cluster_a = _create_cluster(client, name="a")
    cluster_b = _create_cluster(client, name="b")
    client.create_control_panel(
        ClusterArn=cluster_a["ClusterArn"], ControlPanelName="a-panel"
    )

    panels_a = client.list_control_panels(ClusterArn=cluster_a["ClusterArn"])[
        "ControlPanels"
    ]
    panels_b = client.list_control_panels(ClusterArn=cluster_b["ClusterArn"])[
        "ControlPanels"
    ]
    all_panels = client.list_control_panels()["ControlPanels"]

    assert sorted(p["Name"] for p in panels_a) == ["DefaultControlPanel", "a-panel"]
    assert [p["Name"] for p in panels_b] == ["DefaultControlPanel"]
    assert len(all_panels) == 3


@mock_aws
def test_list_control_panels_pagination():
    client = _client()
    cluster = _create_cluster(client)
    for i in range(4):
        client.create_control_panel(
            ClusterArn=cluster["ClusterArn"], ControlPanelName=f"panel-{i}"
        )

    page1 = client.list_control_panels(ClusterArn=cluster["ClusterArn"], MaxResults=3)
    page2 = client.list_control_panels(
        ClusterArn=cluster["ClusterArn"], MaxResults=3, NextToken=page1["NextToken"]
    )

    assert len(page1["ControlPanels"]) == 3
    assert len(page2["ControlPanels"]) == 2  # 4 created + the default panel
    assert "NextToken" not in page2


# -------------------------------------------------------------------------- tags


@mock_aws
def test_create_cluster_with_tags():
    client = _client()
    cluster = _create_cluster(client, Tags={"team": "resilience", "env": "test"})

    tags = client.list_tags_for_resource(ResourceArn=cluster["ClusterArn"])["Tags"]

    assert tags == {"team": "resilience", "env": "test"}


@mock_aws
def test_tag_and_untag_control_panel():
    client = _client()
    cluster = _create_cluster(client)
    panel = client.create_control_panel(
        ClusterArn=cluster["ClusterArn"],
        ControlPanelName="my-panel",
        Tags={"a": "1"},
    )["ControlPanel"]
    arn = panel["ControlPanelArn"]

    client.tag_resource(ResourceArn=arn, Tags={"b": "2", "c": "3"})
    assert client.list_tags_for_resource(ResourceArn=arn)["Tags"] == {
        "a": "1",
        "b": "2",
        "c": "3",
    }

    client.untag_resource(ResourceArn=arn, TagKeys=["a", "c"])
    assert client.list_tags_for_resource(ResourceArn=arn)["Tags"] == {"b": "2"}


@mock_aws
def test_list_tags_for_unknown_resource():
    client = _client()
    arn = (
        f"arn:aws:route53-recovery-control::{DEFAULT_ACCOUNT_ID}:cluster/"
        "00000000-0000-0000-0000-000000000000"
    )

    with pytest.raises(ClientError) as exc:
        client.list_tags_for_resource(ResourceArn=arn)

    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"
