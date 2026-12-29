from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import ClientError

from moto import mock_aws

REGION = "us-east-1"


OUT_OF_RANGE_ATTRIBUTE_VALUES = [
    ("DelaySeconds", "-1"),
    ("DelaySeconds", "901"),
    ("KmsDataKeyReusePeriodSeconds", "59"),
    ("KmsDataKeyReusePeriodSeconds", "86401"),
    ("MaximumMessageSize", "1023"),
    ("MaximumMessageSize", "1048577"),
    ("ReceiveMessageWaitTimeSeconds", "-1"),
    ("ReceiveMessageWaitTimeSeconds", "21"),
    ("VisibilityTimeout", "-1"),
    ("VisibilityTimeout", "43201"),
]


@mock_aws
@pytest.mark.parametrize("attribute,value", OUT_OF_RANGE_ATTRIBUTE_VALUES)
def test_create_queue_fails_for_out_of_range_attribute_values(attribute, value):
    sqs = boto3.client("sqs", region_name=REGION)

    with pytest.raises(ClientError) as exc:
        sqs.create_queue(QueueName=str(uuid4())[0:6], Attributes={attribute: value})

    assert exc.value.response["Error"]["Code"] == "InvalidAttributeValue"
    assert (
        exc.value.response["Error"]["Message"]
        == f"Invalid value for the parameter {attribute}."
    )


@mock_aws
@pytest.mark.parametrize("attribute,value", OUT_OF_RANGE_ATTRIBUTE_VALUES)
def test_set_queue_attributes_fails_for_out_of_range_values(attribute, value):
    sqs = boto3.client("sqs", region_name=REGION)
    queue_url = sqs.create_queue(QueueName=str(uuid4())[0:6])["QueueUrl"]
    before = sqs.get_queue_attributes(
        QueueUrl=queue_url, AttributeNames=[attribute]
    ).get("Attributes", {})

    with pytest.raises(ClientError) as exc:
        sqs.set_queue_attributes(QueueUrl=queue_url, Attributes={attribute: value})

    assert exc.value.response["Error"]["Code"] == "InvalidAttributeValue"

    # The rejected value is not applied, so the queue is still usable. Before
    # this was validated an out of range DelaySeconds made every SendMessage
    # fail with an error about a parameter the caller never set.
    sqs.send_message(QueueUrl=queue_url, MessageBody="hello")
    after = sqs.get_queue_attributes(
        QueueUrl=queue_url, AttributeNames=[attribute]
    ).get("Attributes", {})
    assert after == before


@mock_aws
def test_queue_attributes_accept_boundary_values():
    sqs = boto3.client("sqs", region_name=REGION)
    attributes = {
        "DelaySeconds": "900",
        "KmsDataKeyReusePeriodSeconds": "86400",
        "MaximumMessageSize": "1048576",
        "ReceiveMessageWaitTimeSeconds": "20",
        "VisibilityTimeout": "43200",
    }

    queue_url = sqs.create_queue(
        QueueName=str(uuid4())[0:6], Attributes=attributes
    )["QueueUrl"]
    assert (
        sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["All"])[
            "Attributes"
        ]["DelaySeconds"]
        == "900"
    )

    sqs.set_queue_attributes(
        QueueUrl=queue_url,
        Attributes={
            "DelaySeconds": "0",
            "KmsDataKeyReusePeriodSeconds": "60",
            "MaximumMessageSize": "1024",
            "ReceiveMessageWaitTimeSeconds": "0",
            "VisibilityTimeout": "0",
        },
    )
    assert (
        sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["All"])[
            "Attributes"
        ]["VisibilityTimeout"]
        == "0"
    )
