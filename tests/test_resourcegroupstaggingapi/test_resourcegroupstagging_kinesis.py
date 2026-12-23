import boto3

from moto import mock_aws


def _create_stream(client, name, tags=None):
    client.create_stream(StreamName=name, ShardCount=1)
    if tags:
        client.add_tags_to_stream(StreamName=name, Tags=tags)
    summary = client.describe_stream_summary(StreamName=name)
    return summary["StreamDescriptionSummary"]["StreamARN"]


@mock_aws
def test_get_resources_kinesis():
    kinesis = boto3.client("kinesis", region_name="us-east-2")
    rtapi = boto3.client("resourcegroupstaggingapi", region_name="us-east-2")
    arn = _create_stream(kinesis, "my-stream", {"key1": "val1"})

    for resource_type in ["kinesis", "kinesis:stream"]:
        resp = rtapi.get_resources(ResourceTypeFilters=[resource_type])
        assert resp["ResourceTagMappingList"] == [
            {"ResourceARN": arn, "Tags": [{"Key": "key1", "Value": "val1"}]}
        ]


@mock_aws
def test_get_resources_kinesis_filters():
    kinesis = boto3.client("kinesis", region_name="us-east-2")
    rtapi = boto3.client("resourcegroupstaggingapi", region_name="us-east-2")
    prod_arn = _create_stream(kinesis, "prod-stream", {"env": "prod"})
    dev_arn = _create_stream(kinesis, "dev-stream", {"env": "dev"})
    _create_stream(kinesis, "untagged-stream")

    resp = rtapi.get_resources(TagFilters=[{"Key": "env", "Values": ["prod"]}])
    assert [r["ResourceARN"] for r in resp["ResourceTagMappingList"]] == [prod_arn]

    resp = rtapi.get_resources(ResourceARNList=[dev_arn])
    assert resp["ResourceTagMappingList"] == [
        {"ResourceARN": dev_arn, "Tags": [{"Key": "env", "Value": "dev"}]}
    ]

    resp = rtapi.get_resources(ResourceTypeFilters=["kinesis:stream"])
    arns = [r["ResourceARN"] for r in resp["ResourceTagMappingList"]]
    assert sorted(arns) == sorted([prod_arn, dev_arn])

    resp = rtapi.get_resources(ResourceTypeFilters=["firehose"])
    assert resp["ResourceTagMappingList"] == []


@mock_aws
def test_tag_and_untag_resources_kinesis():
    kinesis = boto3.client("kinesis", region_name="us-east-2")
    rtapi = boto3.client("resourcegroupstaggingapi", region_name="us-east-2")
    arn = _create_stream(kinesis, "my-stream")

    resp = rtapi.tag_resources(
        ResourceARNList=[arn], Tags={"key1": "val1", "key2": "val2"}
    )
    assert resp["FailedResourcesMap"] == {}
    tags = kinesis.list_tags_for_stream(StreamName="my-stream")["Tags"]
    assert tags == [
        {"Key": "key1", "Value": "val1"},
        {"Key": "key2", "Value": "val2"},
    ]

    resp = rtapi.untag_resources(ResourceARNList=[arn], TagKeys=["key1"])
    assert resp["FailedResourcesMap"] == {}
    tags = kinesis.list_tags_for_stream(StreamName="my-stream")["Tags"]
    assert tags == [{"Key": "key2", "Value": "val2"}]
