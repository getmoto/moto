import json
from datetime import datetime, timedelta, timezone

import boto3
import pytest
from botocore.exceptions import ClientError
from freezegun import freeze_time

from moto import mock_aws, settings


def create_alarm(client, name="alarm1", **kwargs):
    client.put_metric_alarm(
        AlarmName=name,
        MetricName="cpu",
        Namespace="blah",
        Period=10,
        EvaluationPeriods=5,
        Statistic="Average",
        Threshold=2,
        ComparisonOperator="GreaterThanThreshold",
        **kwargs,
    )


def summaries(response):
    return [item["HistorySummary"] for item in response["AlarmHistoryItems"]]


@mock_aws
def test_describe_alarm_history_without_alarms():
    client = boto3.client("cloudwatch", region_name="eu-central-1")

    response = client.describe_alarm_history()

    assert response["AlarmHistoryItems"] == []
    assert "NextToken" not in response


@mock_aws
def test_describe_alarm_history_survives_updates_and_deletion():
    client = boto3.client("cloudwatch", region_name="eu-central-1")
    create_alarm(client)
    client.set_alarm_state(AlarmName="alarm1", StateValue="ALARM", StateReason="test")
    create_alarm(client, AlarmDescription="updated")
    client.delete_alarms(AlarmNames=["alarm1", "unknown"])

    response = client.describe_alarm_history(AlarmName="alarm1")

    # Newest first by default
    assert summaries(response) == [
        'Alarm "alarm1" deleted',
        'Alarm "alarm1" updated',
        "Alarm updated from OK to ALARM",
        'Alarm "alarm1" created',
    ]
    for item in response["AlarmHistoryItems"]:
        assert item["AlarmName"] == "alarm1"
        assert item["AlarmType"] == "MetricAlarm"
        assert isinstance(item["Timestamp"], datetime)

    response = client.describe_alarm_history(
        AlarmName="alarm1", ScanBy="TimestampAscending"
    )
    assert summaries(response) == [
        'Alarm "alarm1" created',
        "Alarm updated from OK to ALARM",
        'Alarm "alarm1" updated',
        'Alarm "alarm1" deleted',
    ]


@mock_aws
def test_describe_alarm_history_state_update_data():
    client = boto3.client("cloudwatch", region_name="eu-central-1")
    create_alarm(client)
    client.set_alarm_state(
        AlarmName="alarm1",
        StateValue="ALARM",
        StateReason="too high",
        StateReasonData='{"threshold": 2.0}',
    )
    # Same state again, so this is not a transition
    client.set_alarm_state(
        AlarmName="alarm1", StateValue="ALARM", StateReason="still too high"
    )
    client.set_alarm_state(AlarmName="alarm1", StateValue="OK", StateReason="fine")

    items = client.describe_alarm_history(HistoryItemType="StateUpdate")[
        "AlarmHistoryItems"
    ]

    assert [item["HistorySummary"] for item in items] == [
        "Alarm updated from ALARM to OK",
        "Alarm updated from OK to ALARM",
    ]
    assert json.loads(items[0]["HistoryData"]) == {
        "version": "1.0",
        "oldState": {"stateValue": "ALARM", "stateReason": "still too high"},
        "newState": {"stateValue": "OK", "stateReason": "fine"},
    }
    assert json.loads(items[1]["HistoryData"])["newState"] == {
        "stateValue": "ALARM",
        "stateReason": "too high",
        "stateReasonData": {"threshold": 2.0},
    }


@mock_aws
def test_describe_alarm_history_filters():
    client = boto3.client("cloudwatch", region_name="eu-central-1")
    create_alarm(client, "alarm1")
    create_alarm(client, "alarm2")
    client.set_alarm_state(AlarmName="alarm1", StateValue="ALARM", StateReason="test")

    response = client.describe_alarm_history(HistoryItemType="ConfigurationUpdate")
    assert summaries(response) == ['Alarm "alarm2" created', 'Alarm "alarm1" created']

    response = client.describe_alarm_history(AlarmTypes=["MetricAlarm"])
    assert len(response["AlarmHistoryItems"]) == 3

    response = client.describe_alarm_history(AlarmTypes=["CompositeAlarm"])
    assert response["AlarmHistoryItems"] == []

    assert summaries(client.describe_alarm_history(AlarmName="alarm2")) == [
        'Alarm "alarm2" created'
    ]


@mock_aws
def test_describe_alarm_history_by_date():
    if not settings.TEST_DECORATOR_MODE:
        pytest.skip("Can't freeze time in ServerMode")
    client = boto3.client("cloudwatch", region_name="eu-central-1")
    start = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    for hour in range(3):
        with freeze_time(start + timedelta(hours=hour)):
            create_alarm(client, f"alarm{hour}")

    response = client.describe_alarm_history(StartDate=start + timedelta(minutes=30))
    assert summaries(response) == ['Alarm "alarm2" created', 'Alarm "alarm1" created']

    response = client.describe_alarm_history(EndDate=start + timedelta(minutes=30))
    assert summaries(response) == ['Alarm "alarm0" created']
    assert response["AlarmHistoryItems"][0]["Timestamp"] == start

    response = client.describe_alarm_history(
        StartDate=start + timedelta(minutes=30), EndDate=start + timedelta(minutes=90)
    )
    assert summaries(response) == ['Alarm "alarm1" created']


@mock_aws
def test_describe_alarm_history_pagination():
    client = boto3.client("cloudwatch", region_name="eu-central-1")
    for idx in range(5):
        create_alarm(client, f"alarm{idx}")

    page1 = client.describe_alarm_history(MaxRecords=2)
    assert summaries(page1) == ['Alarm "alarm4" created', 'Alarm "alarm3" created']

    page2 = client.describe_alarm_history(MaxRecords=2, NextToken=page1["NextToken"])
    assert summaries(page2) == ['Alarm "alarm2" created', 'Alarm "alarm1" created']

    page3 = client.describe_alarm_history(MaxRecords=2, NextToken=page2["NextToken"])
    assert summaries(page3) == ['Alarm "alarm0" created']
    assert "NextToken" not in page3

    paginator = client.get_paginator("describe_alarm_history")
    items = paginator.paginate(PaginationConfig={"PageSize": 2}).build_full_result()
    assert len(items["AlarmHistoryItems"]) == 5

    with pytest.raises(ClientError) as exc:
        client.describe_alarm_history(NextToken="unknown")
    assert exc.value.response["Error"]["Code"] == "InvalidNextToken"
