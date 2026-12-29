from time import sleep
from uuid import uuid4

import boto3
import pytest

from tests import allow_aws_request

from . import lakeformation_aws_verified


def wait_for_lf_tags(client, resource, key, expected):
    # LakeFormation is eventually consistent - changes may not be visible immediately
    for _ in range(15 if allow_aws_request() else 1):
        actual = client.get_resource_lf_tags(Resource=resource).get(key)
        if actual == expected:
            return
        if allow_aws_request():
            sleep(2)
    assert actual == expected


@pytest.mark.aws_verified
@lakeformation_aws_verified
def test_add_unknown_lf_tags(
    bucket_name=None,
    db_name=None,
    table_name=None,
    column_name=None,
):
    client = boto3.client("lakeformation", region_name="eu-west-2")
    sts = boto3.client("sts", "eu-west-2")
    account_id = sts.get_caller_identity()["Account"]

    failures = client.add_lf_tags_to_resource(
        Resource={"Database": {"Name": db_name}},
        LFTags=[{"TagKey": "unknown-tag", "TagValues": ["value"]}],
    )["Failures"]
    assert len(failures) == 1
    assert failures[0]["LFTag"] == {
        "CatalogId": account_id,
        "TagKey": "unknown-tag",
        "TagValues": ["value"],
    }
    assert failures[0]["Error"] == {
        "ErrorCode": "EntityNotFoundException",
        "ErrorMessage": "Tag or tag value does not exist.",
    }


@pytest.mark.aws_verified
@lakeformation_aws_verified
def test_tag_lakeformation_database(
    bucket_name=None,
    db_name=None,
    table_name=None,
    column_name=None,
):
    client = boto3.client("lakeformation", region_name="eu-west-2")
    sts = boto3.client("sts", "eu-west-2")
    account_id = sts.get_caller_identity()["Account"]

    tag_name = str(uuid4())[0:6]
    resource = {"Database": {"Name": db_name}}

    def check_tags(values):
        expected = values and [
            {"CatalogId": account_id, "TagKey": tag_name, "TagValues": values}
        ]
        wait_for_lf_tags(client, resource, "LFTagOnDatabase", expected)

    client.create_lf_tag(TagKey=tag_name, TagValues=["value1"])
    resp = client.add_lf_tags_to_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value1"]}],
    )
    assert resp["Failures"] == []

    check_tags(["value1"])

    client.update_lf_tag(TagKey=tag_name, TagValuesToAdd=["value2"])

    all_tags = client.list_lf_tags()["LFTags"]
    our_tag = next(tag for tag in all_tags if tag["TagKey"] == tag_name)
    assert set(our_tag["TagValues"]) == {"value1", "value2"}

    # The value for this particular resource has not been updated
    check_tags(["value1"])

    # Update the existing tags for this resource
    client.add_lf_tags_to_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value2"]}],
    )

    check_tags(["value2"])

    # Try remove and re-add
    client.remove_lf_tags_from_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value2"]}],
    )

    check_tags(None)

    client.add_lf_tags_to_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value1"]}],
    )

    check_tags(["value1"])

    # Deleting the tag automatically deletes it from any resource
    client.delete_lf_tag(TagKey=tag_name)

    check_tags(None)


@pytest.mark.aws_verified
@lakeformation_aws_verified
def test_tag_lakeformation_table(
    bucket_name=None,
    db_name=None,
    table_name=None,
    column_name=None,
):
    client = boto3.client("lakeformation", region_name="eu-west-2")
    sts = boto3.client("sts", "eu-west-2")
    account_id = sts.get_caller_identity()["Account"]

    tag_name = str(uuid4())[0:6]
    resource = {"Table": {"DatabaseName": db_name, "Name": table_name}}

    def check_tags(values):
        expected = values and [
            {"CatalogId": account_id, "TagKey": tag_name, "TagValues": values}
        ]
        wait_for_lf_tags(client, resource, "LFTagsOnTable", expected)

    client.create_lf_tag(TagKey=tag_name, TagValues=["value1"])
    resp = client.add_lf_tags_to_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value1"]}],
    )
    assert resp["Failures"] == []

    check_tags(["value1"])

    client.update_lf_tag(TagKey=tag_name, TagValuesToAdd=["value2"])

    all_tags = client.list_lf_tags()["LFTags"]
    our_tag = next(tag for tag in all_tags if tag["TagKey"] == tag_name)
    assert set(our_tag["TagValues"]) == {"value1", "value2"}

    # The value for this particular resource has not been updated
    check_tags(["value1"])

    # Update the existing tags for this resource
    client.add_lf_tags_to_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value2"]}],
    )

    check_tags(["value2"])

    # Try remove and re-add
    client.remove_lf_tags_from_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value2"]}],
    )

    check_tags(None)

    client.add_lf_tags_to_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value1"]}],
    )

    check_tags(["value1"])

    # Deleting the tag automatically deletes it from any resource
    client.delete_lf_tag(TagKey=tag_name)

    check_tags(None)


@pytest.mark.aws_verified
@lakeformation_aws_verified
def test_tag_lakeformation_columns(
    bucket_name=None,
    db_name=None,
    table_name=None,
    column_name=None,
):
    client = boto3.client("lakeformation", region_name="eu-west-2")
    sts = boto3.client("sts", "eu-west-2")
    account_id = sts.get_caller_identity()["Account"]

    tag_name = str(uuid4())[0:6]
    resource = {
        "TableWithColumns": {
            "DatabaseName": db_name,
            "Name": table_name,
            "ColumnNames": [column_name],
        }
    }

    def check_tags(values):
        tag = {"CatalogId": account_id, "TagKey": tag_name, "TagValues": values}
        expected = values and [{"Name": column_name, "LFTags": [tag]}]
        wait_for_lf_tags(client, resource, "LFTagsOnColumns", expected)

    client.create_lf_tag(TagKey=tag_name, TagValues=["value1"])
    resp = client.add_lf_tags_to_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value1"]}],
    )
    assert resp["Failures"] == []

    check_tags(["value1"])

    client.update_lf_tag(TagKey=tag_name, TagValuesToAdd=["value2"])

    all_tags = client.list_lf_tags()["LFTags"]
    our_tag = next(tag for tag in all_tags if tag["TagKey"] == tag_name)
    assert set(our_tag["TagValues"]) == {"value1", "value2"}

    # The value for this particular resource has not been updated
    check_tags(["value1"])

    # Update the existing tags for this resource
    client.add_lf_tags_to_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value2"]}],
    )

    check_tags(["value2"])

    # Try remove and re-add
    client.remove_lf_tags_from_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value2"]}],
    )

    check_tags(None)

    client.add_lf_tags_to_resource(
        Resource=resource,
        LFTags=[{"TagKey": tag_name, "TagValues": ["value1"]}],
    )

    check_tags(["value1"])

    # Deleting the tag automatically deletes it from any resource
    client.delete_lf_tag(TagKey=tag_name)

    check_tags(None)


@pytest.mark.aws_verified
@lakeformation_aws_verified
def test_lf_tags(bucket_name=None, db_name=None, table_name=None, column_name=None):
    client = boto3.client("lakeformation", region_name="eu-west-2")
    sts = boto3.client("sts", "eu-west-2")
    account_id = sts.get_caller_identity()["Account"]

    client.create_lf_tag(TagKey="tag1", TagValues=["1a", "1b", "1c"])
    client.create_lf_tag(TagKey="tag2", TagValues=["2a", "2b"])
    client.create_lf_tag(TagKey="tag3", TagValues=["3a", "3b"])

    resp = client.get_lf_tag(TagKey="tag1")
    assert resp["CatalogId"] == account_id
    assert resp["TagKey"] == "tag1"
    assert resp["TagValues"] == ["1a", "1b", "1c"]

    client.update_lf_tag(TagKey="tag1", TagValuesToDelete=["1a", "1c"])

    tags = client.list_lf_tags()["LFTags"]
    assert {x["CatalogId"] for x in tags} == {account_id}
    tag_keys = [x["TagKey"] for x in tags]
    assert "tag1" in tag_keys
    assert "tag2" in tag_keys
    assert "tag3" in tag_keys

    assert [x for x in tags if x["TagKey"] == "tag1"][0]["TagValues"] == ["1b"]
    assert set([x for x in tags if x["TagKey"] == "tag2"][0]["TagValues"]) == {
        "2a",
        "2b",
    }
    assert set([x for x in tags if x["TagKey"] == "tag3"][0]["TagValues"]) == {
        "3a",
        "3b",
    }

    client.delete_lf_tag(TagKey="tag2")

    tags = client.list_lf_tags()["LFTags"]
    tag_keys = [x["TagKey"] for x in tags]
    assert "tag1" in tag_keys
    assert "tag3" in tag_keys
    assert "tag2" not in tag_keys

    client.delete_lf_tag(TagKey="tag1")
    client.delete_lf_tag(TagKey="tag3")
