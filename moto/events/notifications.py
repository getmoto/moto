import json
from typing import Any

from moto.core.utils import iso_8601_datetime_without_milliseconds, utcnow
from moto.moto_api._internal import mock_random as random
from moto.utilities.utils import get_partition

from .utils import EventMessageType

_EVENT_S3_OBJECT_CREATED: EventMessageType = {
    "version": "0",
    "id": "17793124-05d4-b198-2fde-7ededc63b103",
    "detail-type": "Object Created",
    "source": "aws.s3",
    "account": "123456789012",
    "time": "2021-11-12T00:00:00Z",
    "region": "us-west-2",
    "resources": [],
    "detail": {},
}

# https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/monitoring-instance-state-changes.html
_EVENT_EC2_INSTANCE_STATE_CHANGE: EventMessageType = {
    "version": "0",
    "id": "17793124-05d4-b198-2fde-7ededc63b104",
    "detail-type": "EC2 Instance State-change Notification",
    "source": "aws.ec2",
    "account": "123456789012",
    "time": "2021-11-12T00:00:00Z",
    "region": "us-west-2",
    "resources": [],
    "detail": {},
}


def send_notification(
    source: str, event_name: str, region: str, resources: Any, detail: Any
) -> None:
    try:
        _send_safe_notification(source, event_name, region, resources, detail)
    except:  # noqa
        # If anything goes wrong, we should never fail
        pass


def _send_safe_notification(
    source: str, event_name: str, region: str, resources: Any, detail: Any
) -> None:
    from .models import events_backends

    if source == "aws.s3" and event_name == "DeleteBucket":
        account_id = detail["recipientAccountId"]
        cloudtrail_event: EventMessageType = {
            "version": "0",
            "id": str(random.uuid4()),
            "detail-type": "AWS API Call via CloudTrail",
            "source": source,
            "account": account_id,
            "time": iso_8601_datetime_without_milliseconds(utcnow()),
            "region": region,
            "resources": resources,
            "detail": detail,
        }
        backend = events_backends[account_id][region]
        for rule in backend.event_buses["default"].rules.values():
            if rule.state in (
                "ENABLED",
                "ENABLED_WITH_ALL_CLOUDTRAIL_MANAGEMENT_EVENTS",
            ) and rule.event_pattern.matches_event(cloudtrail_event):
                _send_to_targets(account_id, region, rule.targets, cloudtrail_event)
        return

    event = None
    detail_key = "eventName"
    if source == "aws.s3" and event_name == "CreateBucket":
        event = _EVENT_S3_OBJECT_CREATED.copy()
        event["region"] = region
        event["resources"] = resources
        event["detail"] = detail
    elif source == "aws.ec2" and event_name in (
        "running",
        "stopped",
        "terminated",
    ):
        # EC2 Instance State-change Notification is a native EventBridge
        # event, not a CloudTrail-forwarded API call - it's filtered on
        # detail.state rather than detail.eventName
        event = _EVENT_EC2_INSTANCE_STATE_CHANGE.copy()
        event["region"] = region
        event["resources"] = resources
        event["detail"] = detail
        detail_key = "state"

    if event is None:
        return

    for account_id, account in events_backends.items():
        for backend in account.values():
            applicable_targets = []
            for event_bus in backend.event_buses.values():
                for rule in event_bus.rules.values():
                    if rule.state != "ENABLED":
                        continue
                    pattern = rule.event_pattern.get_pattern()
                    if source in pattern.get("source", []):
                        if event_name in pattern.get("detail", {}).get(detail_key, []):
                            applicable_targets.extend(rule.targets)

            _send_to_targets(account_id, region, applicable_targets, event)


def _send_to_targets(
    account_id: str,
    region: str,
    targets: list[dict[str, Any]],
    event: EventMessageType,
) -> None:
    partition = get_partition(region)
    for target in targets:
        target_arn = target.get("Arn", "")
        if target_arn.startswith(f"arn:{partition}:lambda"):
            _invoke_lambda(account_id, fn_arn=target_arn, event=event)
        if target_arn.startswith(f"arn:{partition}:states"):
            _start_sfn_execution(
                account_id, region=region, sfn_arn=target_arn, event=event
            )


def _invoke_lambda(account_id: str, fn_arn: str, event: Any) -> None:
    from moto.awslambda.utils import get_backend

    lambda_region = fn_arn.split(":")[3]

    body = json.dumps(event)
    get_backend(account_id, lambda_region).invoke(
        function_name=fn_arn,
        qualifier=None,
        body=body,
        headers={},
        response_headers={},
    )


def _start_sfn_execution(
    account_id: str, region: str, sfn_arn: str, event: Any
) -> None:
    from moto.stepfunctions.models import StepFunctionBackend
    from moto.stepfunctions.responses import get_backend

    backend: StepFunctionBackend = get_backend(account_id, region)

    backend.start_execution(
        state_machine_arn=sfn_arn,
        name="",
        execution_input=json.dumps(event),
    )
