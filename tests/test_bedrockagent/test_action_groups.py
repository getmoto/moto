"""Resource lifecycle tests for Amazon Bedrock agent action groups."""

import re
from datetime import datetime
from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws

ROLE = "arn:aws:iam::123456789012:role/AmazonBedrockExecutionRoleForAgents"
EXECUTOR = {"customControl": "RETURN_CONTROL"}
FUNCTIONS = {
    "functions": [
        {
            "name": "getForecast",
            "description": "Look up a weather forecast",
            "parameters": {
                "city": {"type": "string", "required": True, "description": "City"},
                "days": {"type": "integer", "required": False},
            },
            "requireConfirmation": "ENABLED",
        },
        {"name": "listCities"},
    ]
}


@pytest.fixture
def client():
    with mock_aws():
        yield boto3.client("bedrock-agent", region_name="us-east-1")


def create_agent(client):
    response = client.create_agent(
        agentName=f"weather-{str(uuid4())[:8]}", agentResourceRoleArn=ROLE
    )
    return {"agentId": response["agent"]["agentId"], "agentVersion": "DRAFT"}


def functions(name="weather", **overrides):
    return {
        "actionGroupName": name,
        "actionGroupExecutor": EXECUTOR,
        "functionSchema": FUNCTIONS,
        **overrides,
    }


def create_group(client, agent, **overrides):
    response = client.create_agent_action_group(**agent, **functions(**overrides))
    assert response["ResponseMetadata"]["HTTPStatusCode"] == 200
    return response["agentActionGroup"]


def test_create_and_get_function_group(client):
    agent = create_agent(client)
    token = str(uuid4())
    group = create_group(client, agent, clientToken=token, description="Forecasts")
    group_id = group["actionGroupId"]
    assert re.fullmatch("[a-zA-Z0-9]{10}", group_id)
    assert isinstance(group["createdAt"], datetime)
    assert group["createdAt"] == group["updatedAt"]
    assert group == {
        **agent,
        **functions(),
        "clientToken": token,
        "description": "Forecasts",
        "actionGroupId": group_id,
        "actionGroupState": "ENABLED",
        "createdAt": group["createdAt"],
        "updatedAt": group["updatedAt"],
    }

    key = {**agent, "actionGroupId": group_id}
    assert client.get_agent_action_group(**key)["agentActionGroup"] == group


def test_list_returns_only_summary_fields(client):
    agent = create_agent(client)
    group = create_group(client, agent, description="Forecasts")
    group_id = group["actionGroupId"]
    listed = client.list_agent_action_groups(**agent)
    assert listed["actionGroupSummaries"] == [
        {
            "actionGroupId": group_id,
            "actionGroupName": "weather",
            "actionGroupState": "ENABLED",
            "description": "Forecasts",
            "updatedAt": group["updatedAt"],
        }
    ]
    assert "nextToken" not in listed


def test_change_name_and_state(client):
    agent = create_agent(client)
    group = create_group(client, agent, description="Forecasts")
    group_id = group["actionGroupId"]
    key = {**agent, "actionGroupId": group_id}
    changed = client.update_agent_action_group(
        **key, **functions("renamed", actionGroupState="DISABLED")
    )["agentActionGroup"]
    assert changed["actionGroupName"] == "renamed"
    assert changed["actionGroupState"] == "DISABLED"
    assert changed["actionGroupId"] == group_id
    assert changed["createdAt"] == group["createdAt"]
    assert changed["updatedAt"] >= group["updatedAt"]
    assert "description" not in changed
    assert client.get_agent_action_group(**key)["agentActionGroup"] == changed


def test_delete_action_group(client):
    agent = create_agent(client)
    group = create_group(client, agent, actionGroupState="DISABLED")
    key = {**agent, "actionGroupId": group["actionGroupId"]}
    deleted = client.delete_agent_action_group(**key)
    assert deleted["ResponseMetadata"]["HTTPStatusCode"] == 204
    assert set(deleted) == {"ResponseMetadata"}
    assert client.list_agent_action_groups(**agent)["actionGroupSummaries"] == []
    with pytest.raises(client.exceptions.ResourceNotFoundException):
        client.get_agent_action_group(**key)


def assert_error(exc, code, status, message=None):
    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == status
    error = exc.value.response["Error"]
    assert error["Code"] == code
    if message is not None:
        assert error["Message"] == message


@pytest.mark.parametrize(
    "schema",
    [
        {"payload": '{"openapi":"3.0.0","paths":{}}'},
        {"s3": {"s3BucketName": "api-specs", "s3ObjectKey": "weather/api.yaml"}},
    ],
)
def test_api_group_preserves_schema_and_executor(client, schema):
    agent = create_agent(client)
    executor = {"lambda": "arn:aws:lambda:us-east-1:123456789012:function:weather"}
    group = client.create_agent_action_group(
        **agent,
        actionGroupName="forecasts",
        apiSchema=schema,
        actionGroupExecutor=executor,
        actionGroupState="DISABLED",
    )["agentActionGroup"]

    stored = client.get_agent_action_group(
        **agent, actionGroupId=group["actionGroupId"]
    )["agentActionGroup"]
    assert stored["apiSchema"] == schema
    assert stored["actionGroupExecutor"] == executor
    assert stored["actionGroupState"] == "DISABLED"
    assert "functionSchema" not in stored
    assert "parentActionSignature" not in stored


@pytest.mark.parametrize(
    "signature, params",
    [
        ("AMAZON.UserInput", {}),
        ("AMAZON.CodeInterpreter", {}),
        (
            "ANTHROPIC.Computer",
            {"parentActionGroupSignatureParams": {"displayWidthPx": "1024"}},
        ),
    ],
)
def test_builtin_signature_uses_response_field_name(client, signature, params):
    agent = create_agent(client)
    group = client.create_agent_action_group(
        **agent,
        actionGroupName="builtin",
        parentActionGroupSignature=signature,
        **params,
    )["agentActionGroup"]
    assert group["parentActionSignature"] == signature
    assert "parentActionGroupSignature" not in group
    assert "actionGroupExecutor" not in group
    assert "description" not in group
    assert "apiSchema" not in group
    assert "functionSchema" not in group
    if params:
        assert (
            group["parentActionGroupSignatureParams"]
            == params["parentActionGroupSignatureParams"]
        )
    stored = client.get_agent_action_group(
        **agent, actionGroupId=group["actionGroupId"]
    )["agentActionGroup"]
    assert stored == group


def test_create_replay_is_scoped_to_agent(client):
    left = create_agent(client)
    right = create_agent(client)
    token = str(uuid4())
    original = create_group(client, left, clientToken=token)
    replay = create_group(client, left, clientToken=token)
    assert replay == original
    assert len(client.list_agent_action_groups(**left)["actionGroupSummaries"]) == 1

    other = create_group(client, right, clientToken=token)
    assert other["agentId"] == right["agentId"]
    assert other["actionGroupId"] != original["actionGroupId"]


def test_duplicate_name_with_new_token_conflicts(client):
    agent = create_agent(client)
    create_group(client, agent, clientToken=str(uuid4()))
    with pytest.raises(ClientError) as exc:
        create_group(client, agent, clientToken=str(uuid4()))
    assert_error(exc, "ConflictException", 409, "Action group weather already exists")
    assert len(client.list_agent_action_groups(**agent)["actionGroupSummaries"]) == 1


def test_update_changes_schema_without_retaining_previous_parameters(client):
    agent = create_agent(client)
    original = create_group(
        client, agent, description="Old", actionGroupState="DISABLED"
    )
    key = {**agent, "actionGroupId": original["actionGroupId"]}
    updated = client.update_agent_action_group(
        **key,
        actionGroupName=original["actionGroupName"],
        actionGroupExecutor=EXECUTOR,
        apiSchema={"s3": {"s3BucketName": "schemas", "s3ObjectKey": "api.json"}},
    )["agentActionGroup"]
    assert updated["apiSchema"]["s3"]["s3BucketName"] == "schemas"
    assert "functionSchema" not in updated
    assert "description" not in updated
    assert updated["createdAt"] == original["createdAt"]
    assert updated["actionGroupId"] == original["actionGroupId"]
    assert client.get_agent_action_group(**key)["agentActionGroup"] == updated


def test_update_replays_original_token_without_undoing_the_update(client):
    agent = create_agent(client)
    token = str(uuid4())
    original = create_group(client, agent, clientToken=token)
    updated = client.update_agent_action_group(
        **agent,
        actionGroupId=original["actionGroupId"],
        **functions("expanded", description="New description"),
    )["agentActionGroup"]
    replay = create_group(client, agent, clientToken=token)
    assert replay == updated
    assert replay["actionGroupName"] == "expanded"
    assert replay["description"] == "New description"
    assert create_group(client, agent)["actionGroupId"] != original["actionGroupId"]


def test_update_name_conflict_is_atomic(client):
    agent = create_agent(client)
    original = create_group(client, agent)
    create_group(client, agent, name="other")
    key = {**agent, "actionGroupId": original["actionGroupId"]}
    with pytest.raises(ClientError) as exc:
        client.update_agent_action_group(**key, **functions("other"))
    assert_error(exc, "ConflictException", 409)
    assert client.get_agent_action_group(**key)["agentActionGroup"] == original


@pytest.mark.parametrize(
    "invalid",
    [
        {"actionGroupName": "bad name"},
        {"actionGroupState": "UNKNOWN"},
        {"actionGroupExecutor": {"customControl": "UNKNOWN"}},
        {"apiSchema": {"payload": "{}"}},
        {"functionSchema": {"functions": []}},
        {"functionSchema": {"functions": [{"name": "same"}, {"name": "same"}]}},
        {"parentActionGroupSignature": "AMAZON.UserInput"},
        {"parentActionGroupSignatureParams": {"key": "value"}},
    ],
)
def test_invalid_configuration_cannot_replace_an_existing_group(client, invalid):
    agent = create_agent(client)
    group = create_group(client, agent)
    key = {**agent, "actionGroupId": group["actionGroupId"]}
    with pytest.raises(ClientError) as exc:
        client.update_agent_action_group(**key, **functions(**invalid))
    assert_error(exc, "ValidationException", 400)
    assert client.get_agent_action_group(**key)["agentActionGroup"] == group


@pytest.mark.parametrize(
    "body",
    [
        {"actionGroupExecutor": EXECUTOR},
        {"functionSchema": FUNCTIONS},
        {"parentActionGroupSignature": "UNKNOWN"},
        {"parentActionGroupSignature": "AMAZON.UserInput", "description": "invalid"},
        {
            "parentActionGroupSignature": "AMAZON.UserInput",
            "apiSchema": {"payload": "{}"},
        },
        {
            "parentActionGroupSignature": "AMAZON.UserInput",
            "actionGroupExecutor": EXECUTOR,
        },
    ],
)
def test_invalid_configuration_does_not_reserve_a_name(client, body):
    agent = create_agent(client)
    with pytest.raises(ClientError) as exc:
        client.create_agent_action_group(**agent, actionGroupName="weather", **body)
    assert_error(exc, "ValidationException", 400)
    assert client.list_agent_action_groups(**agent)["actionGroupSummaries"] == []
    assert create_group(client, agent)["actionGroupName"] == "weather"


def test_list_paginates_summaries_per_agent(client):
    agent = create_agent(client)
    other = create_agent(client)
    created = []
    for name in ("rain", "wind", "clouds", "sun", "storms"):
        created.append(create_group(client, agent, name=name)["actionGroupId"])
        create_group(client, other, name=name)

    paginator = client.get_paginator("list_agent_action_groups")
    pages = list(paginator.paginate(**agent, PaginationConfig={"PageSize": 2}))
    assert [len(page["actionGroupSummaries"]) for page in pages] == [2, 2, 1]
    assert pages[0]["nextToken"] != pages[1]["nextToken"]
    assert "nextToken" not in pages[-1]
    assert [
        item["actionGroupId"] for page in pages for item in page["actionGroupSummaries"]
    ] == created

    with pytest.raises(ClientError) as exc:
        client.list_agent_action_groups(**other, nextToken=pages[0]["nextToken"])
    assert_error(exc, "ValidationException", 400)


@pytest.mark.parametrize(
    "options", [{"maxResults": 1001}, {"nextToken": "not-a-token"}]
)
def test_list_rejects_invalid_page_parameters(client, options):
    agent = create_agent(client)
    with pytest.raises(ClientError) as exc:
        client.list_agent_action_groups(**agent, **options)
    assert_error(exc, "ValidationException", 400)


@pytest.mark.parametrize("operation", ["get", "update", "delete"])
def test_group_cannot_be_addressed_through_a_different_agent(client, operation):
    agent = create_agent(client)
    other = create_agent(client)
    group = create_group(client, agent)
    group_id = group["actionGroupId"]
    other_key = {**other, "actionGroupId": group_id}
    with pytest.raises(ClientError) as exc:
        if operation == "get":
            client.get_agent_action_group(**other_key)
        elif operation == "update":
            client.update_agent_action_group(**other_key, **functions("other"))
        else:
            client.delete_agent_action_group(**other_key, skipResourceInUseCheck=True)
    assert_error(
        exc, "ResourceNotFoundException", 404, f"Action group {group_id} not found"
    )
    assert (
        client.get_agent_action_group(**agent, actionGroupId=group_id)[
            "agentActionGroup"
        ]
        == group
    )


def test_published_version_does_not_resolve_to_the_draft(client):
    agent = create_agent(client)
    group = create_group(client, agent)
    version = {**agent, "agentVersion": "1"}
    with pytest.raises(ClientError) as exc:
        client.list_agent_action_groups(**version)
    assert_error(exc, "ResourceNotFoundException", 404)
    with pytest.raises(ClientError) as exc:
        client.get_agent_action_group(**version, actionGroupId=group["actionGroupId"])
    assert_error(exc, "ResourceNotFoundException", 404)


@pytest.mark.parametrize("operation", ["create", "update", "delete"])
def test_only_the_draft_is_writable(client, operation):
    agent = create_agent(client)
    group = create_group(client, agent)
    version = {**agent, "agentVersion": "10000"}
    key = {**version, "actionGroupId": group["actionGroupId"]}
    with pytest.raises(ClientError) as exc:
        if operation == "create":
            create_group(client, version, name="other")
        elif operation == "update":
            client.update_agent_action_group(**key, **functions("other"))
        else:
            client.delete_agent_action_group(**key)
    assert_error(exc, "ValidationException", 400)
    assert len(client.list_agent_action_groups(**agent)["actionGroupSummaries"]) == 1


def test_deleting_a_parent_removes_its_action_groups(client):
    agent = create_agent(client)
    group = create_group(client, agent)
    client.delete_agent(agentId=agent["agentId"])
    with pytest.raises(ClientError) as exc:
        client.get_agent_action_group(**agent, actionGroupId=group["actionGroupId"])
    assert_error(
        exc, "ResourceNotFoundException", 404, f"Agent {agent['agentId']} not found"
    )
    with pytest.raises(ClientError) as exc:
        client.list_agent_action_groups(**agent)
    assert_error(exc, "ResourceNotFoundException", 404)
    with pytest.raises(ClientError) as exc:
        create_group(client, agent)
    assert_error(exc, "ResourceNotFoundException", 404)


def test_delete_releases_name_and_leaves_siblings_intact(client):
    agent = create_agent(client)
    group = create_group(client, agent)
    sibling = create_group(client, agent, name="other")
    key = {**agent, "actionGroupId": group["actionGroupId"]}
    client.delete_agent_action_group(**key, skipResourceInUseCheck=True)
    with pytest.raises(ClientError) as exc:
        client.delete_agent_action_group(**key)
    assert_error(exc, "ResourceNotFoundException", 404)
    assert create_group(client, agent)["actionGroupId"] != group["actionGroupId"]
    stored = client.get_agent_action_group(
        **agent, actionGroupId=sibling["actionGroupId"]
    )
    assert stored["agentActionGroup"] == sibling


def test_agent_from_another_region_is_not_visible(client):
    agent = create_agent(client)
    group = create_group(client, agent)
    other = boto3.client("bedrock-agent", region_name="us-west-2")
    with pytest.raises(ClientError) as exc:
        other.get_agent_action_group(**agent, actionGroupId=group["actionGroupId"])
    assert_error(exc, "ResourceNotFoundException", 404)
    with pytest.raises(ClientError) as exc:
        other.list_agent_action_groups(**agent)
    assert_error(exc, "ResourceNotFoundException", 404)


def test_replacing_a_schema_with_an_empty_payload_fails(client):
    agent = create_agent(client)
    group = create_group(client, agent)
    key = {**agent, "actionGroupId": group["actionGroupId"]}
    with pytest.raises(ClientError) as exc:
        client.update_agent_action_group(
            **key,
            actionGroupName=group["actionGroupName"],
            actionGroupExecutor=EXECUTOR,
            apiSchema={"payload": ""},
        )
    assert_error(exc, "ValidationException", 400)
    assert client.get_agent_action_group(**key)["agentActionGroup"] == group
