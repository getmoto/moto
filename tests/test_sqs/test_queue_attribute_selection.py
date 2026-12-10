from contextlib import ExitStack
from unittest.mock import PropertyMock, patch

import boto3
import pytest

from moto import mock_aws, settings
from moto.sqs.models import Queue

COUNTERS = {
    "ApproximateNumberOfMessages": "approximate_number_of_messages",
    "ApproximateNumberOfMessagesDelayed": "approximate_number_of_messages_delayed",
    "ApproximateNumberOfMessagesNotVisible": "approximate_number_of_messages_not_visible",
}


@mock_aws
@pytest.mark.skipif(
    settings.TEST_SERVER_MODE, reason="Patches queue properties in the local backend"
)
@pytest.mark.parametrize(
    "requested, expected",
    [
        ("VisibilityTimeout", "30"),
        ("ApproximateNumberOfMessages", "1"),
        ("ApproximateNumberOfMessagesDelayed", "1"),
        ("ApproximateNumberOfMessagesNotVisible", "0"),
    ],
)
def test_get_queue_attributes_evaluates_only_requested_counters(requested, expected):
    sqs = boto3.client("sqs", region_name="us-east-1")
    url = sqs.create_queue(QueueName="queue")["QueueUrl"]
    sqs.send_message(QueueUrl=url, MessageBody="visible")
    sqs.send_message(QueueUrl=url, MessageBody="delayed", DelaySeconds=900)
    with ExitStack() as patches:
        # Each counter walks every message in the queue.
        for attribute, name in COUNTERS.items():
            if attribute != requested:
                counter = patches.enter_context(
                    patch.object(Queue, name, new_callable=PropertyMock)
                )
                counter.side_effect = AssertionError(f"{attribute} was evaluated")
        response = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=[requested])
    assert response["Attributes"] == {requested: expected}
