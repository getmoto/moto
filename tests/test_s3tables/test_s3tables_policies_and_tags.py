"""Unit tests for the policies, replication and tags of table buckets and tables."""

import json

import boto3
import pytest

from moto import mock_aws

REGION = "us-east-1"
POLICY = json.dumps({"Version": "2012-10-17", "Statement": []})


def create_table(client, **kwargs):
    """Create a table in a new table bucket, and return the parameters to identify it."""
    bucket_arn = client.create_table_bucket(name="foo")["arn"]
    client.create_namespace(tableBucketARN=bucket_arn, namespace=["bar"])
    table = {"tableBucketARN": bucket_arn, "namespace": "bar", "name": "baz"}
    table_arn = client.create_table(**table, format="ICEBERG", **kwargs)["tableARN"]
    return table, table_arn


@mock_aws
def test_table_bucket_policy():
    client = boto3.client("s3tables", region_name=REGION)
    arn = client.create_table_bucket(name="foo")["arn"]

    with pytest.raises(client.exceptions.NotFoundException) as exc:
        client.get_table_bucket_policy(tableBucketARN=arn)
    assert exc.match("The specified bucket policy does not exist.")

    client.put_table_bucket_policy(tableBucketARN=arn, resourcePolicy=POLICY)
    resp = client.get_table_bucket_policy(tableBucketARN=arn)
    assert resp["resourcePolicy"] == POLICY

    client.delete_table_bucket_policy(tableBucketARN=arn)
    with pytest.raises(client.exceptions.NotFoundException):
        client.get_table_bucket_policy(tableBucketARN=arn)


@mock_aws
def test_table_policy():
    client = boto3.client("s3tables", region_name=REGION)
    table, _ = create_table(client)

    with pytest.raises(client.exceptions.NotFoundException) as exc:
        client.get_table_policy(**table)
    assert exc.match("The specified table policy does not exist.")

    client.put_table_policy(**table, resourcePolicy=POLICY)
    assert client.get_table_policy(**table)["resourcePolicy"] == POLICY

    client.delete_table_policy(**table)
    with pytest.raises(client.exceptions.NotFoundException):
        client.get_table_policy(**table)


@mock_aws
def test_table_bucket_replication_to_another_account():
    client = boto3.client("s3tables", region_name=REGION)
    arn = client.create_table_bucket(name="foo")["arn"]
    destination = "arn:aws:s3tables:us-east-1:111122223333:bucket/external"
    configuration = {
        "role": "arn:aws:iam::123456789012:role/replication",
        "rules": [{"destinations": [{"destinationTableBucketARN": destination}]}],
    }

    with pytest.raises(client.exceptions.NotFoundException) as exc:
        client.get_table_bucket_replication(tableBucketARN=arn)
    assert exc.match("The specified replication configuration does not exist.")

    token = client.put_table_bucket_replication(
        tableBucketARN=arn, configuration=configuration
    )["versionToken"]
    resp = client.get_table_bucket_replication(tableBucketARN=arn)
    assert resp["versionToken"] == token
    assert resp["configuration"] == configuration

    # Every update returns a new token
    new_token = client.put_table_bucket_replication(
        tableBucketARN=arn, configuration=configuration, versionToken=token
    )["versionToken"]
    with pytest.raises(client.exceptions.ConflictException):
        client.put_table_bucket_replication(
            tableBucketARN=arn, configuration=configuration, versionToken=token
        )
    with pytest.raises(client.exceptions.ConflictException):
        client.delete_table_bucket_replication(tableBucketARN=arn, versionToken=token)

    client.delete_table_bucket_replication(tableBucketARN=arn, versionToken=new_token)
    with pytest.raises(client.exceptions.NotFoundException):
        client.get_table_bucket_replication(tableBucketARN=arn)


@pytest.mark.parametrize("resource", ["table_bucket", "table"])
@mock_aws
def test_tagging(resource):
    client = boto3.client("s3tables", region_name=REGION)
    table, table_arn = create_table(client, tags={"Created": "with-tags"})
    arn = table_arn
    if resource == "table_bucket":
        arn = client.create_table_bucket(name="tagged", tags={"Created": "with-tags"})[
            "arn"
        ]

    client.tag_resource(resourceArn=arn, tags={"Env": "test", "Team": "storage"})
    client.tag_resource(resourceArn=arn, tags={"Env": "prod"})
    tags = client.list_tags_for_resource(resourceArn=arn)["tags"]
    assert tags == {"Created": "with-tags", "Env": "prod", "Team": "storage"}

    client.untag_resource(resourceArn=arn, tagKeys=["Created", "Env"])
    tags = client.list_tags_for_resource(resourceArn=arn)["tags"]
    assert tags == {"Team": "storage"}

    with pytest.raises(client.exceptions.NotFoundException):
        client.tag_resource(resourceArn=f"{arn}-unknown", tags={"Env": "test"})


@mock_aws
def test_resourcegroupstaggingapi():
    client = boto3.client("s3tables", region_name=REGION)
    tagging = boto3.client("resourcegroupstaggingapi", region_name=REGION)
    table, table_arn = create_table(client)
    bucket_arn = table["tableBucketARN"]

    def get_arns(resource_type):
        resp = tagging.get_resources(ResourceTypeFilters=[resource_type])
        return [r["ResourceARN"] for r in resp["ResourceTagMappingList"]]

    tagging.tag_resources(ResourceARNList=[bucket_arn, table_arn], Tags={"Env": "test"})
    assert get_arns("s3tables:bucket") == [bucket_arn]
    assert get_arns("s3tables:table") == [table_arn]

    tagging.untag_resources(ResourceARNList=[table_arn], TagKeys=["Env"])
    assert get_arns("s3tables") == [bucket_arn]


@mock_aws
def test_tables_with_the_same_name_have_different_arns():
    client = boto3.client("s3tables", region_name=REGION)
    table, table_arn = create_table(client)
    client.create_namespace(tableBucketARN=table["tableBucketARN"], namespace=["other"])
    other_arn = client.create_table(
        **{**table, "namespace": "other"}, format="ICEBERG"
    )["tableARN"]

    assert table_arn != other_arn
    tables = client.list_tables(tableBucketARN=table["tableBucketARN"])["tables"]
    assert [t["tableARN"] for t in tables] == [table_arn, other_arn]
