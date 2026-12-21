import json
from time import sleep
from unittest import SkipTest
from uuid import uuid4

import boto3

from moto import mock_aws, settings
from tests import DEFAULT_ACCOUNT_ID as ACCOUNT_ID


def _await_execution(sfn, execution_arn):
    for _ in range(50):
        result = sfn.describe_execution(executionArn=execution_arn)
        if result["status"] != "RUNNING":
            return result
        sleep(0.2)
    return result


@mock_aws(config={"stepfunctions": {"execute_state_machine": True}})
def test_state_machine_calling_sfn_sync2():
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("No point in testing this in ServerMode")
    sfn = boto3.client("stepfunctions", "us-east-1")
    role = f"arn:aws:iam::{ACCOUNT_ID}:role/sfn"

    child = sfn.create_state_machine(
        name=f"child_{uuid4()}",
        roleArn=role,
        definition=json.dumps(
            {"StartAt": "P", "States": {"P": {"Type": "Pass", "End": True}}}
        ),
    )["stateMachineArn"]
    parent_definition = {
        "StartAt": "CallChild",
        "States": {
            "CallChild": {
                "Type": "Task",
                "Resource": "arn:aws:states:::states:startExecution.sync:2",
                "Parameters": {
                    "StateMachineArn": child,
                    "Input": {"hello": "world"},
                },
                "End": True,
            }
        },
    }
    parent = sfn.create_state_machine(
        name=f"parent_{uuid4()}",
        roleArn=role,
        definition=json.dumps(parent_definition),
    )["stateMachineArn"]

    execution_arn = sfn.start_execution(stateMachineArn=parent, name="exec1")[
        "executionArn"
    ]
    result = _await_execution(sfn, execution_arn)

    assert result["status"] == "SUCCEEDED"
    output = json.loads(result["output"])
    assert output["StateMachineArn"] == child
    assert output["Input"] == {"hello": "world"}


@mock_aws(config={"stepfunctions": {"execute_state_machine": True}})
def test_state_machine_calling_sqs_with_system_attributes():
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("No point in testing this in ServerMode")
    sqs = boto3.client("sqs", "us-east-1")
    sfn = boto3.client("stepfunctions", "us-east-1")
    queue_url = sqs.create_queue(
        QueueName=f"queue{uuid4()}.fifo",
        Attributes={"FifoQueue": "true", "ContentBasedDeduplication": "true"},
    )["QueueUrl"]
    role = f"arn:aws:iam::{ACCOUNT_ID}:role/sfn"

    definition = {
        "StartAt": "Send",
        "States": {
            "Send": {
                "Type": "Task",
                "Resource": "arn:aws:states:::sqs:sendMessage",
                "Parameters": {
                    "QueueUrl": queue_url,
                    "MessageBody": "hello",
                    "MessageGroupId": "g1",
                    "MessageSystemAttributes": {
                        "AWSDedup": {"DataType": "String", "StringValue": "dedup-1"}
                    },
                },
                "End": True,
            }
        },
    }
    state_machine = sfn.create_state_machine(
        name=f"sender_{uuid4()}",
        roleArn=role,
        definition=json.dumps(definition),
    )["stateMachineArn"]

    execution_arn = sfn.start_execution(stateMachineArn=state_machine, name="e1")[
        "executionArn"
    ]
    result = _await_execution(sfn, execution_arn)

    assert result["status"] == "SUCCEEDED"
    messages = sqs.receive_message(QueueUrl=queue_url).get("Messages", [])
    assert len(messages) == 1
    assert messages[0]["Body"] == "hello"
