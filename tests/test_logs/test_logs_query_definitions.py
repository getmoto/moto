import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws

QUERY = "fields @timestamp, @message | limit 20"


@mock_aws
def test_put_query_definition():
    client = boto3.client("logs", region_name="us-east-1")

    query_id = client.put_query_definition(
        name="errors",
        queryString=QUERY,
        logGroupNames=["/aws/lambda/one", "/aws/lambda/two"],
    )["queryDefinitionId"]

    definitions = client.describe_query_definitions()["queryDefinitions"]
    assert len(definitions) == 1
    assert definitions[0].pop("lastModified") > 0
    assert definitions[0] == {
        "queryLanguage": "CWLI",
        "queryDefinitionId": query_id,
        "name": "errors",
        "queryString": QUERY,
        "logGroupNames": ["/aws/lambda/one", "/aws/lambda/two"],
    }


@mock_aws
def test_put_query_definition_with_parameters():
    client = boto3.client("logs", region_name="us-east-1")
    parameters = [{"name": "level", "defaultValue": "ERROR", "description": "Level"}]

    client.put_query_definition(
        name="by-level",
        queryString="filter @message like {{level}}",
        parameters=parameters,
    )

    definitions = client.describe_query_definitions()["queryDefinitions"]
    assert definitions[0]["parameters"] == parameters


@mock_aws
def test_update_query_definition_does_not_retain_existing_values():
    client = boto3.client("logs", region_name="us-east-1")
    query_id = client.put_query_definition(
        name="old", queryString=QUERY, logGroupNames=["group"]
    )["queryDefinitionId"]

    updated_id = client.put_query_definition(
        queryDefinitionId=query_id, name="new", queryString="fields @message"
    )["queryDefinitionId"]

    assert updated_id == query_id
    definitions = client.describe_query_definitions()["queryDefinitions"]
    assert len(definitions) == 1
    assert definitions[0]["name"] == "new"
    assert definitions[0]["queryString"] == "fields @message"
    assert definitions[0]["logGroupNames"] == []


@mock_aws
def test_describe_query_definitions_filters():
    client = boto3.client("logs", region_name="us-east-1")
    client.put_query_definition(name="app/errors", queryString=QUERY)
    client.put_query_definition(name="app/slow", queryString=QUERY)
    client.put_query_definition(
        name="db/slow", queryString="SELECT * FROM `group`", queryLanguage="SQL"
    )

    def names(**kwargs):
        response = client.describe_query_definitions(**kwargs)
        return [definition["name"] for definition in response["queryDefinitions"]]

    assert names() == ["app/errors", "app/slow", "db/slow"]
    assert names(queryDefinitionNamePrefix="app/") == ["app/errors", "app/slow"]
    assert names(queryDefinitionNamePrefix="unknown") == []
    assert names(queryLanguage="SQL") == ["db/slow"]
    assert names(queryLanguage="CWLI") == ["app/errors", "app/slow"]


@mock_aws
def test_describe_query_definitions_pagination():
    client = boto3.client("logs", region_name="us-east-1")
    for idx in range(3):
        client.put_query_definition(name=f"query{idx}", queryString=QUERY)

    page1 = client.describe_query_definitions(maxResults=2)
    assert [q["name"] for q in page1["queryDefinitions"]] == ["query0", "query1"]

    page2 = client.describe_query_definitions(
        maxResults=2, nextToken=page1["nextToken"]
    )
    assert [q["name"] for q in page2["queryDefinitions"]] == ["query2"]
    assert "nextToken" not in page2


@mock_aws
def test_delete_query_definition():
    client = boto3.client("logs", region_name="us-east-1")
    keep = client.put_query_definition(name="keep", queryString=QUERY)
    remove = client.put_query_definition(name="remove", queryString=QUERY)

    response = client.delete_query_definition(
        queryDefinitionId=remove["queryDefinitionId"]
    )

    assert response["success"] is True
    definitions = client.describe_query_definitions()["queryDefinitions"]
    assert [q["queryDefinitionId"] for q in definitions] == [keep["queryDefinitionId"]]


@mock_aws
def test_unknown_query_definition():
    client = boto3.client("logs", region_name="us-east-1")

    with pytest.raises(ClientError) as exc:
        client.delete_query_definition(queryDefinitionId="unknown")
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"

    with pytest.raises(ClientError) as exc:
        client.put_query_definition(
            queryDefinitionId="unknown", name="name", queryString=QUERY
        )
    assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"
    assert client.describe_query_definitions()["queryDefinitions"] == []
