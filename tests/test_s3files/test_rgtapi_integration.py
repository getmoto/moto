import boto3

from moto import mock_aws
from tests.test_s3files.test_s3files import REGION, create_file_system


@mock_aws
def test_resourcegroupstaggingapi_get_s3files_resources():
    client = boto3.client("s3files", region_name=REGION)
    tagging = boto3.client("resourcegroupstaggingapi", region_name=REGION)
    fs = create_file_system(client, tags=[{"key": "Env", "value": "test"}])
    untagged = create_file_system(client)
    ap = client.create_access_point(
        fileSystemId=fs["fileSystemId"], tags=[{"key": "Team", "value": "storage"}]
    )

    resources = tagging.get_resources()["ResourceTagMappingList"]
    arns = {r["ResourceARN"] for r in resources}
    assert arns == {fs["fileSystemArn"], ap["accessPointArn"]}
    assert untagged["fileSystemArn"] not in arns

    # Filter by type
    assert [
        r["ResourceARN"]
        for r in tagging.get_resources(ResourceTypeFilters=["s3files:file-system"])[
            "ResourceTagMappingList"
        ]
    ] == [fs["fileSystemArn"]]
    assert [
        r["ResourceARN"]
        for r in tagging.get_resources(ResourceTypeFilters=["s3files:access-point"])[
            "ResourceTagMappingList"
        ]
    ] == [ap["accessPointArn"]]
    assert (
        len(
            tagging.get_resources(ResourceTypeFilters=["s3files"])[
                "ResourceTagMappingList"
            ]
        )
        == 2
    )

    # Filter by tag
    resources = tagging.get_resources(
        TagFilters=[{"Key": "Team", "Values": ["storage"]}]
    )["ResourceTagMappingList"]
    assert resources == [
        {
            "ResourceARN": ap["accessPointArn"],
            "Tags": [{"Key": "Team", "Value": "storage"}],
        }
    ]

    # Resources are reported in their own region
    tagging_eu = boto3.client("resourcegroupstaggingapi", region_name="eu-west-1")
    assert tagging_eu.get_resources()["ResourceTagMappingList"] == []


@mock_aws
def test_resourcegroupstaggingapi_tag_s3files_resources():
    client = boto3.client("s3files", region_name=REGION)
    tagging = boto3.client("resourcegroupstaggingapi", region_name=REGION)
    fs = create_file_system(client)
    ap = client.create_access_point(fileSystemId=fs["fileSystemId"])
    arns = [fs["fileSystemArn"], ap["accessPointArn"]]

    resp = tagging.tag_resources(
        ResourceARNList=arns, Tags={"Env": "test", "Owner": "me"}
    )
    assert resp["FailedResourcesMap"] == {}
    for resource_id in (fs["fileSystemId"], ap["accessPointId"]):
        assert client.list_tags_for_resource(resourceId=resource_id)["tags"] == [
            {"key": "Env", "value": "test"},
            {"key": "Owner", "value": "me"},
        ]

    tagging.untag_resources(ResourceARNList=arns, TagKeys=["Env"])
    for resource_id in (fs["fileSystemId"], ap["accessPointId"]):
        assert client.list_tags_for_resource(resourceId=resource_id)["tags"] == [
            {"key": "Owner", "value": "me"}
        ]
