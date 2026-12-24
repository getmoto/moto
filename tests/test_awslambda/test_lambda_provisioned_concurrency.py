from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws

from .utilities import PYTHON_VERSION, get_role_name, get_test_zip_file1

REGION = "us-west-2"


def create_function(client):
    """Create a function with one published version, and an alias that points to it"""
    name = str(uuid4())[0:6]
    function = client.create_function(
        FunctionName=name,
        Runtime=PYTHON_VERSION,
        Role=get_role_name(),
        Handler="lambda_function.handler",
        Code={"ZipFile": get_test_zip_file1()},
        Publish=True,
    )
    client.create_alias(FunctionName=name, Name="live", FunctionVersion="1")
    return name, function["FunctionArn"].removesuffix(":1")


def put_config(client, name, qualifier, executions=5):
    return client.put_provisioned_concurrency_config(
        FunctionName=name,
        Qualifier=qualifier,
        ProvisionedConcurrentExecutions=executions,
    )


@pytest.mark.parametrize("qualifier", ["1", "live"])
@pytest.mark.parametrize("use_arn", [True, False])
@mock_aws
def test_put_and_get_provisioned_concurrency_config(use_arn, qualifier):
    client = boto3.client("lambda", REGION)
    name, arn = create_function(client)
    name = arn if use_arn else name

    response = put_config(client, name, qualifier)
    assert response["ResponseMetadata"]["HTTPStatusCode"] == 202
    assert response["RequestedProvisionedConcurrentExecutions"] == 5
    assert response["AllocatedProvisionedConcurrentExecutions"] == 0
    assert response["Status"] == "IN_PROGRESS"
    assert response["LastModified"]

    config = client.get_provisioned_concurrency_config(
        FunctionName=name, Qualifier=qualifier
    )
    assert config["RequestedProvisionedConcurrentExecutions"] == 5
    assert config["AvailableProvisionedConcurrentExecutions"] == 5
    assert config["AllocatedProvisionedConcurrentExecutions"] == 5
    assert config["Status"] == "READY"

    put_config(client, name, qualifier, executions=7)
    config = client.get_provisioned_concurrency_config(
        FunctionName=name, Qualifier=qualifier
    )
    assert config["RequestedProvisionedConcurrentExecutions"] == 7


@mock_aws
def test_put_provisioned_concurrency_config_for_unpublished_version():
    client = boto3.client("lambda", REGION)
    name, _ = create_function(client)
    client.create_alias(FunctionName=name, Name="dev", FunctionVersion="$LATEST")

    for qualifier in ["$LATEST", "dev"]:
        with pytest.raises(ClientError) as exc:
            put_config(client, name, qualifier)
        assert exc.value.response["Error"]["Code"] == "InvalidParameterValueException"


@mock_aws
def test_get_provisioned_concurrency_config_errors():
    client = boto3.client("lambda", REGION)
    name, _ = create_function(client)
    # The config of an alias does not apply to the version it points to
    put_config(client, name, "live")

    with pytest.raises(ClientError) as exc:
        client.get_provisioned_concurrency_config(FunctionName=name, Qualifier="1")
    assert (
        exc.value.response["Error"]["Code"]
        == "ProvisionedConcurrencyConfigNotFoundException"
    )
    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 404

    for function_name, qualifier in [(name, "2"), ("unknown", "1")]:
        with pytest.raises(ClientError) as exc:
            put_config(client, function_name, qualifier)
        assert exc.value.response["Error"]["Code"] == "ResourceNotFoundException"


@mock_aws
def test_delete_provisioned_concurrency_config():
    client = boto3.client("lambda", REGION)
    name, _ = create_function(client)
    put_config(client, name, "1")
    put_config(client, name, "live")

    response = client.delete_provisioned_concurrency_config(
        FunctionName=name, Qualifier="1"
    )
    assert response["ResponseMetadata"]["HTTPStatusCode"] == 204

    with pytest.raises(ClientError) as exc:
        client.get_provisioned_concurrency_config(FunctionName=name, Qualifier="1")
    assert (
        exc.value.response["Error"]["Code"]
        == "ProvisionedConcurrencyConfigNotFoundException"
    )
    assert client.get_provisioned_concurrency_config(
        FunctionName=name, Qualifier="live"
    )


@mock_aws
def test_list_provisioned_concurrency_configs():
    client = boto3.client("lambda", REGION)
    name, arn = create_function(client)
    response = client.list_provisioned_concurrency_configs(FunctionName=name)
    assert response["ProvisionedConcurrencyConfigs"] == []

    put_config(client, name, "1", executions=2)
    put_config(client, name, "live", executions=3)

    response = client.list_provisioned_concurrency_configs(FunctionName=name)
    assert "NextMarker" not in response
    assert [
        (c["FunctionArn"], c["RequestedProvisionedConcurrentExecutions"], c["Status"])
        for c in response["ProvisionedConcurrencyConfigs"]
    ] == [(f"{arn}:1", 2, "READY"), (f"{arn}:live", 3, "READY")]

    page1 = client.list_provisioned_concurrency_configs(FunctionName=name, MaxItems=1)
    assert len(page1["ProvisionedConcurrencyConfigs"]) == 1
    page2 = client.list_provisioned_concurrency_configs(
        FunctionName=name, MaxItems=1, Marker=page1["NextMarker"]
    )
    assert page2["ProvisionedConcurrencyConfigs"][0]["FunctionArn"] == f"{arn}:live"
    assert "NextMarker" not in page2


@mock_aws
def test_config_is_deleted_with_the_alias():
    client = boto3.client("lambda", REGION)
    name, _ = create_function(client)
    put_config(client, name, "live")

    client.delete_alias(FunctionName=name, Name="live")

    response = client.list_provisioned_concurrency_configs(FunctionName=name)
    assert response["ProvisionedConcurrencyConfigs"] == []
