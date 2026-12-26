"""AWS returns timestamps in UTC, regardless of the timezone of the machine that runs Moto."""

import gzip
import time
from datetime import datetime, timedelta, timezone
from unittest import SkipTest

import boto3
import pytest

from moto import mock_aws, settings
from moto.core.utils import unix_time_millis
from tests.test_awslambda.utilities import get_role_name, get_test_zip_file1


@pytest.fixture(autouse=True)
def _non_utc_timezone(monkeypatch):
    if not settings.TEST_DECORATOR_MODE:
        raise SkipTest("Cannot change the timezone of the server")
    # Not available on Windows, where the tests use the timezone of the machine
    if not hasattr(time, "tzset"):
        yield
        return
    with monkeypatch.context() as m:
        m.setenv("TZ", "Asia/Tokyo")
        time.tzset()
        yield
    time.tzset()


def assert_is_now(value: datetime | str) -> None:
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    age = datetime.now(timezone.utc) - value
    assert timedelta(seconds=-1) < age < timedelta(minutes=1)


@mock_aws
def test_forecast_dataset_group():
    client = boto3.client("forecast", region_name="us-east-1")
    arn = client.create_dataset_group(DatasetGroupName="name", Domain="CUSTOM")[
        "DatasetGroupArn"
    ]

    group = client.describe_dataset_group(DatasetGroupArn=arn)
    assert_is_now(group["CreationTime"])


@mock_aws
def test_glacier_vault_archive_and_job():
    client = boto3.client("glacier", region_name="us-west-2")
    client.create_vault(vaultName="myname")
    archive = client.upload_archive(vaultName="myname", body=b"body of archive")
    job = client.initiate_job(
        vaultName="myname",
        jobParameters={"ArchiveId": archive["archiveId"], "Type": "archive-retrieval"},
    )

    vault = client.describe_vault(vaultName="myname")
    assert_is_now(vault["CreationDate"])
    job = client.describe_job(vaultName="myname", jobId=job["jobId"])
    assert_is_now(job["CreationDate"])


@mock_aws
def test_lambda_event_source_mapping():
    sqs = boto3.client("sqs", region_name="us-east-1")
    queue_url = sqs.create_queue(QueueName="queue")["QueueUrl"]
    queue = sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["QueueArn"])
    client = boto3.client("lambda", region_name="us-east-1")
    client.create_function(
        FunctionName="function",
        Runtime="python3.11",
        Role=get_role_name(),
        Handler="lambda_function.lambda_handler",
        Code={"ZipFile": get_test_zip_file1()},
    )

    mapping = client.create_event_source_mapping(
        EventSourceArn=queue["Attributes"]["QueueArn"], FunctionName="function"
    )
    assert_is_now(mapping["LastModified"])
    mapping = client.update_event_source_mapping(UUID=mapping["UUID"], BatchSize=5)
    assert_is_now(mapping["LastModified"])


@mock_aws
def test_logs_export():
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="mybucket")
    logs = boto3.client("logs", region_name="us-east-1")
    logs.create_log_group(logGroupName="group")
    logs.create_log_stream(logGroupName="group", logStreamName="stream")
    now = int(unix_time_millis())
    logs.put_log_events(
        logGroupName="group",
        logStreamName="stream",
        logEvents=[{"timestamp": now, "message": "hello"}],
    )

    logs.create_export_task(
        logGroupName="group", fromTime=now, to=now, destination="mybucket"
    )

    keys = [obj["Key"] for obj in s3.list_objects(Bucket="mybucket")["Contents"]]
    key = next(key for key in keys if key.endswith(".gz"))
    body = s3.get_object(Bucket="mybucket", Key=key)["Body"].read()
    timestamp, message = gzip.decompress(body).decode("utf-8").split(" ")
    assert_is_now(timestamp)
    assert message == "hello"


@mock_aws
def test_opensearch_domain():
    client = boto3.client("opensearch", region_name="eu-west-1")
    client.create_domain(DomainName="testdn")

    config = client.describe_domain_config(DomainName="testdn")["DomainConfig"]
    assert_is_now(config["EngineVersion"]["Status"]["CreationDate"])

    client.update_domain_config(DomainName="testdn", AccessPolicies="{}")
    config = client.describe_domain_config(DomainName="testdn")["DomainConfig"]
    assert_is_now(config["EngineVersion"]["Status"]["UpdateDate"])


@mock_aws
def test_pinpoint_application_settings():
    client = boto3.client("pinpoint", region_name="us-east-1")
    app = client.create_app(CreateApplicationRequest={"Name": "myfirstapp"})
    app_id = app["ApplicationResponse"]["Id"]

    resp = client.get_application_settings(ApplicationId=app_id)
    assert_is_now(resp["ApplicationSettingsResource"]["LastModifiedDate"])


@mock_aws
def test_polly_lexicon():
    client = boto3.client("polly", region_name="us-east-1")
    lexicon = '<lexicon alphabet="ipa" xml:lang="en-US"></lexicon>'
    client.put_lexicon(Name="test", Content=lexicon)

    resp = client.get_lexicon(Name="test")
    assert_is_now(resp["LexiconAttributes"]["LastModified"])
