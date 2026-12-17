"""Unit tests for S3 Storage Lens configurations."""

import boto3
import pytest
from botocore.session import get_session

from moto import mock_aws

if (
    "PutStorageLensConfiguration"
    not in get_session().get_service_model("s3tables").operation_names
):
    pytest.skip(
        "The installed version of botocore does not support S3 Storage Lens for S3 Tables",
        allow_module_level=True,
    )

REGION = "us-east-1"
CONFIGURATION = {
    "id": "lens",
    "advancedMetricsCategories": ["ActivityMetrics"],
    "include": {"regions": [REGION]},
    "isEnabled": True,
}


@mock_aws
def test_storage_lens_configuration():
    client = boto3.client("s3tables", region_name=REGION)
    arn = client.put_storage_lens_configuration(
        storageLensId="lens", storageLensConfiguration=CONFIGURATION
    )["arn"]
    assert arn == f"arn:aws:s3tables:{REGION}:123456789012:storage-lens/lens"

    resp = client.get_storage_lens_configuration(storageLensId="lens")
    assert resp["storageLensConfiguration"] == {**CONFIGURATION, "storageLensArn": arn}

    resp = client.list_storage_lens_configurations()
    assert resp["storageLensConfigurations"] == [
        {
            "homeRegion": REGION,
            "id": "lens",
            "storageLensArn": arn,
            "isEnabled": True,
        }
    ]

    client.delete_storage_lens_configuration(storageLensId="lens")
    assert client.list_storage_lens_configurations()["storageLensConfigurations"] == []
    with pytest.raises(client.exceptions.NotFoundException):
        client.get_storage_lens_configuration(storageLensId="lens")
    with pytest.raises(client.exceptions.NotFoundException):
        client.delete_storage_lens_configuration(storageLensId="lens")


@mock_aws
def test_storage_lens_configuration_tags():
    client = boto3.client("s3tables", region_name=REGION)
    tagging = boto3.client("resourcegroupstaggingapi", region_name=REGION)
    params = {"storageLensId": "lens", "storageLensConfiguration": CONFIGURATION}
    arn = client.put_storage_lens_configuration(**params, tags={"Env": "test"})["arn"]

    client.tag_resource(resourceArn=arn, tags={"Team": "storage"})
    tags = {"Env": "test", "Team": "storage"}
    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == tags
    resp = tagging.get_resources(ResourceTypeFilters=["s3tables:storage-lens"])
    assert [r["ResourceARN"] for r in resp["ResourceTagMappingList"]] == [arn]

    # Existing tags are only replaced if tags are specified
    client.put_storage_lens_configuration(**params)
    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == tags
    client.put_storage_lens_configuration(**params, tags={})
    assert client.list_tags_for_resource(resourceArn=arn)["tags"] == {}
