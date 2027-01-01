import boto3

from moto import mock_aws
from tests.test_securitylake.test_securitylake import (
    REGION,
    create_data_lake,
    create_subscriber,
)


@mock_aws
def test_resourcegroupstaggingapi_get_securitylake_resources():
    client = boto3.client("securitylake", region_name=REGION)
    tagging = boto3.client("resourcegroupstaggingapi", region_name=REGION)
    data_lake, other_region = create_data_lake(
        client, regions=[REGION, "eu-west-1"], tags=[{"key": "env", "value": "test"}]
    )
    subscriber = create_subscriber(client, tags=[{"key": "team", "value": "security"}])
    untagged = create_subscriber(client, name="untagged")

    resources = tagging.get_resources()["ResourceTagMappingList"]
    arns = {r["ResourceARN"] for r in resources}
    assert arns == {data_lake["dataLakeArn"], subscriber["subscriberArn"]}
    assert untagged["subscriberArn"] not in arns
    assert other_region["dataLakeArn"] not in arns

    # Filter by type
    assert [
        r["ResourceARN"]
        for r in tagging.get_resources(ResourceTypeFilters=["securitylake:data-lake"])[
            "ResourceTagMappingList"
        ]
    ] == [data_lake["dataLakeArn"]]
    assert [
        r["ResourceARN"]
        for r in tagging.get_resources(ResourceTypeFilters=["securitylake:subscriber"])[
            "ResourceTagMappingList"
        ]
    ] == [subscriber["subscriberArn"]]

    # Filter by tag
    resources = tagging.get_resources(
        TagFilters=[{"Key": "team", "Values": ["security"]}]
    )["ResourceTagMappingList"]
    assert resources == [
        {
            "ResourceARN": subscriber["subscriberArn"],
            "Tags": [{"Key": "team", "Value": "security"}],
        }
    ]

    # Data lakes are reported in their own region
    tagging_eu = boto3.client("resourcegroupstaggingapi", region_name="eu-west-1")
    assert [
        r["ResourceARN"] for r in tagging_eu.get_resources()["ResourceTagMappingList"]
    ] == [other_region["dataLakeArn"]]


@mock_aws
def test_resourcegroupstaggingapi_tag_securitylake_resources():
    client = boto3.client("securitylake", region_name=REGION)
    tagging = boto3.client("resourcegroupstaggingapi", region_name=REGION)
    arn = create_data_lake(client)[0]["dataLakeArn"]

    tagging.tag_resources(ResourceARNList=[arn], Tags={"env": "test", "team": "sec"})
    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == [
        {"key": "env", "value": "test"},
        {"key": "team", "value": "sec"},
    ]

    tagging.untag_resources(ResourceARNList=[arn], TagKeys=["env"])
    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == [
        {"key": "team", "value": "sec"}
    ]
