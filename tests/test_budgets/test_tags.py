import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws
from moto.core import DEFAULT_ACCOUNT_ID as ACCOUNT_ID

BUDGET = {
    "BudgetLimit": {"Amount": "10", "Unit": "USD"},
    "BudgetName": "testbudget",
    "TimeUnit": "MONTHLY",
    "BudgetType": "COST",
}
BUDGET_ARN = f"arn:aws:budgets::{ACCOUNT_ID}:budget/testbudget"


@mock_aws
def test_create_budget_with_tags():
    client = boto3.client("budgets", region_name="us-east-1")
    client.create_budget(
        AccountId=ACCOUNT_ID,
        Budget=BUDGET,
        ResourceTags=[{"Key": "team", "Value": "a"}],
    )

    res = client.list_tags_for_resource(ResourceARN=BUDGET_ARN)
    assert res["ResourceTags"] == [{"Key": "team", "Value": "a"}]


@mock_aws
def test_tag_and_untag_resource():
    client = boto3.client("budgets", region_name="us-east-1")
    client.create_budget(AccountId=ACCOUNT_ID, Budget=BUDGET)
    assert client.list_tags_for_resource(ResourceARN=BUDGET_ARN)["ResourceTags"] == []

    client.tag_resource(
        ResourceARN=BUDGET_ARN,
        ResourceTags=[{"Key": "k1", "Value": "v1"}, {"Key": "k2", "Value": "v2"}],
    )
    client.tag_resource(
        ResourceARN=BUDGET_ARN, ResourceTags=[{"Key": "k2", "Value": "updated"}]
    )
    res = client.list_tags_for_resource(ResourceARN=BUDGET_ARN)
    assert res["ResourceTags"] == [
        {"Key": "k1", "Value": "v1"},
        {"Key": "k2", "Value": "updated"},
    ]

    client.untag_resource(ResourceARN=BUDGET_ARN, ResourceTagKeys=["k1"])
    res = client.list_tags_for_resource(ResourceARN=BUDGET_ARN)
    assert res["ResourceTags"] == [{"Key": "k2", "Value": "updated"}]


@mock_aws
def test_tags_are_removed_with_budget():
    client = boto3.client("budgets", region_name="us-east-1")
    client.create_budget(
        AccountId=ACCOUNT_ID,
        Budget=BUDGET,
        ResourceTags=[{"Key": "team", "Value": "a"}],
    )
    client.delete_budget(AccountId=ACCOUNT_ID, BudgetName="testbudget")
    client.create_budget(AccountId=ACCOUNT_ID, Budget=BUDGET)

    assert client.list_tags_for_resource(ResourceARN=BUDGET_ARN)["ResourceTags"] == []


@mock_aws
@pytest.mark.parametrize(
    "operation,kwargs",
    [
        ("list_tags_for_resource", {}),
        ("tag_resource", {"ResourceTags": [{"Key": "k", "Value": "v"}]}),
        ("untag_resource", {"ResourceTagKeys": ["k"]}),
    ],
)
def test_tag_operations_unknown_budget(operation, kwargs):
    client = boto3.client("budgets", region_name="us-east-1")

    with pytest.raises(ClientError) as exc:
        getattr(client, operation)(ResourceARN=BUDGET_ARN, **kwargs)
    assert exc.value.response["Error"]["Code"] == "NotFoundException"
