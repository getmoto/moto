import json
from unittest import SkipTest

import boto3
import pytest
from botocore.client import ClientError
from botocore.config import Config
from botocore.exceptions import ParamValidationError
from freezegun import freeze_time

from moto import mock_aws, settings
from moto.moto_api import state_manager

from .helpers import set_transition
from .test_glue import create_glue_client, create_test_job


@mock_aws
def test_start_job_run():
    client = create_glue_client()
    job_name = create_test_job(client)
    response = client.start_job_run(JobName=job_name)
    assert response["JobRunId"]


@mock_aws
def test_start_job_run__multiple_runs_allowed():
    if settings.TEST_SERVER_MODE:
        raise SkipTest("Can't set transition directly in ServerMode")

    state_manager.set_transition(
        model_name="glue::job_run", transition={"progression": "manual", "times": 2}
    )

    glue = create_glue_client()
    glue.create_job(
        Name="somejobname",
        Role="some-role",
        ExecutionProperty={"MaxConcurrentRuns": 5},
        Command={
            "Name": "some-name",
            "ScriptLocation": "some-location",
            "PythonVersion": "some-version",
        },
    )
    for _ in range(5):
        glue.start_job_run(JobName="somejobname")

    # The 6th should fail
    with pytest.raises(ClientError) as exc:
        glue.start_job_run(JobName="somejobname")
    assert exc.value.response["Error"]["Code"] == "ConcurrentRunsExceededException"
    assert (
        exc.value.response["Error"]["Message"]
        == "Job with name somejobname already running"
    )


@mock_aws
def test_start_job_run__single_run_allowed():
    if settings.TEST_SERVER_MODE:
        raise SkipTest("Can't set transition directly in ServerMode")

    state_manager.set_transition(
        model_name="glue::job_run", transition={"progression": "manual", "times": 2}
    )

    client = create_glue_client()
    job_name = create_test_job(client)
    client.start_job_run(JobName=job_name)
    with pytest.raises(ClientError) as exc:
        client.start_job_run(JobName=job_name)
    assert exc.value.response["Error"]["Code"] == "ConcurrentRunsExceededException"
    assert (
        exc.value.response["Error"]["Message"]
        == f"Job with name {job_name} already running"
    )


@mock_aws
def test_get_job_run():
    state_manager.unset_transition("glue::job_run")
    client = create_glue_client()
    job_name = create_test_job(client)
    job_run_id = client.start_job_run(JobName=job_name)["JobRunId"]

    response = client.get_job_run(JobName=job_name, RunId=job_run_id)
    assert response["JobRun"]["Id"] == job_run_id
    assert response["JobRun"]["JobRunState"] == "SUCCEEDED"


@mock_aws
def test_get_job_run_that_doesnt_exist():
    client = create_glue_client()
    job_name = create_test_job(client)
    with pytest.raises(ClientError) as exc:
        client.get_job_run(JobName=job_name, RunId="unknown")
    err = exc.value.response["Error"]
    assert err["Code"] == "EntityNotFoundException"


@mock_aws
def test_get_job_runs():
    client = create_glue_client()
    job_name = create_test_job(client)
    job_run_id = client.start_job_run(JobName=job_name)["JobRunId"]

    response = client.get_job_runs(JobName=job_name)
    assert response["JobRuns"][0]["Id"] == job_run_id
    assert response["JobRuns"][0]["JobName"] == job_name


@mock_aws
def test_get_job_runs_job_not_found():
    client = create_glue_client()
    with pytest.raises(ClientError) as exc:
        client.get_job_runs(JobName="doesnt_exist")
    err = exc.value.response["Error"]
    assert err["Code"] == "EntityNotFoundException"


@mock_aws
def test_get_job_runs_pagination():
    client = create_glue_client()
    job_name = create_test_job(client)
    job_run_ids = []
    job_run_ids.append(client.start_job_run(JobName=job_name)["JobRunId"])
    job_run_ids.append(client.start_job_run(JobName=job_name)["JobRunId"])

    first_response = client.get_job_runs(JobName=job_name, MaxResults=1)
    assert len(first_response["JobRuns"]) == 1
    assert first_response.get("NextToken")
    assert first_response["JobRuns"][0]["Id"] in job_run_ids

    second_response = client.get_job_runs(
        JobName=job_name, NextToken=first_response["NextToken"]
    )
    assert second_response["JobRuns"][0]["Id"] in job_run_ids


@mock_aws
def test_get_job_runs_job_exists_but_no_runs():
    client = create_glue_client()
    job_name = create_test_job(client)
    response = client.get_job_runs(JobName=job_name)
    assert response["JobRuns"] == []


@mock_aws
def test_job_run_transition():
    if settings.TEST_SERVER_MODE:
        raise SkipTest("Can't set transition directly in ServerMode")

    state_manager.set_transition(
        model_name="glue::job_run", transition={"progression": "manual", "times": 2}
    )

    client = create_glue_client()
    job_name = create_test_job(client)
    # set transition
    run_id = client.start_job_run(JobName=job_name)["JobRunId"]

    # The job should change over time
    expect_job_state(client, job_name, run_id, expected_state="STARTING")
    expect_job_state(client, job_name, run_id, expected_state="RUNNING")
    expect_job_state(client, job_name, run_id, expected_state="RUNNING")
    # But finishes afterwards
    expect_job_state(client, job_name, run_id, expected_state="SUCCEEDED")

    # unset transition
    state_manager.unset_transition("glue::job_run")


@mock_aws
def test_job_run_arguments() -> None:
    client = create_glue_client()
    job_name = create_test_job(client)

    args = {
        "--arg": "value",
    }
    run_id = client.start_job_run(JobName=job_name, Arguments=args)["JobRunId"]
    job_run = client.get_job_run(JobName=job_name, RunId=run_id)["JobRun"]
    assert job_run["Arguments"] == args


@mock_aws
def test_job_default_arguments_go_through_to_job_run() -> None:
    client = create_glue_client()
    default_args = {
        "--default_arg": "default_value",
    }
    job_name = client.create_job(
        Name="job-with-default-args",
        Role="some-role",
        DefaultArguments=default_args,
        Command={
            "Name": "some-name",
            "ScriptLocation": "some-location",
            "PythonVersion": "some-version",
        },
    )["Name"]

    # Start job run without overriding arguments
    run_id = client.start_job_run(JobName=job_name)["JobRunId"]
    job_run = client.get_job_run(JobName=job_name, RunId=run_id)["JobRun"]
    assert job_run["Arguments"] == default_args


@mock_aws
def test_non_overridable_arguments_go_through_to_job_run():
    client = create_glue_client()
    args = {
        "--default_arg": "default_value",
    }
    job_name = client.create_job(
        Name="job-with-default-args",
        Role="some-role",
        NonOverridableArguments=args,
        Command={
            "Name": "some-name",
            "ScriptLocation": "some-location",
            "PythonVersion": "some-version",
        },
    )["Name"]

    # Start job run without overriding arguments
    run_id = client.start_job_run(JobName=job_name)["JobRunId"]
    job_run = client.get_job_run(JobName=job_name, RunId=run_id)["JobRun"]
    assert job_run["Arguments"] == args


@mock_aws
def test_non_overridable_arguments_cant_be_overridden():
    client = create_glue_client()
    args = {
        "--default_arg": "default_value",
    }
    job_name = client.create_job(
        Name="job-with-default-args",
        Role="some-role",
        NonOverridableArguments=args,
        Command={
            "Name": "some-name",
            "ScriptLocation": "some-location",
            "PythonVersion": "some-version",
        },
    )["Name"]

    override_args = {
        "--default_arg": "attempted_override",
    }

    # Start job run without overriding arguments
    run_id = client.start_job_run(JobName=job_name, Arguments=override_args)["JobRunId"]
    job_run = client.get_job_run(JobName=job_name, RunId=run_id)["JobRun"]
    assert job_run["Arguments"] == args


@mock_aws
def test_job_run_id_passed_in_goes_to_previous_run_id_field():
    client = create_glue_client()
    job_name = create_test_job(client)

    run_id = client.start_job_run(JobName=job_name)["JobRunId"]
    job_run = client.get_job_run(JobName=job_name, RunId=run_id)["JobRun"]

    second_run_id = client.start_job_run(JobName=job_name, JobRunId=job_run["Id"])[
        "JobRunId"
    ]
    second_job_run = client.get_job_run(JobName=job_name, RunId=second_run_id)["JobRun"]
    assert second_job_run["PreviousRunId"] == run_id


@mock_aws
def test_start_job_run_allocated_capacity_and_max_capacity_mutually_exclusive():
    client = create_glue_client()
    job_name = create_test_job(client)

    with pytest.raises(ClientError) as exc:
        client.start_job_run(JobName=job_name, AllocatedCapacity=2, MaxCapacity=5.0)
    err = exc.value.response["Error"]
    assert err["Code"] == "InvalidInputException"
    assert err["Message"] == "Please set only Allocated Capacity or Max Capacity"


parameters_and_values = [
    ("AllocatedCapacity", 5),
    ("MaxCapacity", 5.0),
    ("NumberOfWorkers", 3),
    ("SecurityConfiguration", "my-security-config"),
    ("Timeout", 60),
    ("WorkerType", "G.1X"),
]


@mock_aws
@pytest.mark.parametrize("parameter,value", parameters_and_values)
def test_start_job_run_setting_is_set(parameter, value):
    client = create_glue_client()
    job_name = create_test_job(client)

    start_kwargs = {parameter: value}
    run_id = client.start_job_run(JobName=job_name, **start_kwargs)["JobRunId"]
    job_run = client.get_job_run(JobName=job_name, RunId=run_id)["JobRun"]

    assert job_run[parameter] == value


@pytest.fixture
def manual_job_runs():
    set_transition("glue::job_run", {"progression": "manual", "times": 2})
    yield
    set_transition("glue::job_run")


@mock_aws
def test_batch_stop_job_run(manual_job_runs):
    client = create_glue_client()
    job_name = create_test_job(client)
    run_id = client.start_job_run(JobName=job_name)["JobRunId"]
    expect_job_state(client, job_name, run_id, "STARTING")
    expect_job_state(client, job_name, run_id, "RUNNING")

    response = client.batch_stop_job_run(JobName=job_name, JobRunIds=[run_id])

    assert response["SuccessfulSubmissions"] == [
        {"JobName": job_name, "JobRunId": run_id}
    ]
    assert response["Errors"] == []
    expect_job_state(client, job_name, run_id, "STOPPING")
    expect_job_state(client, job_name, run_id, "STOPPED")
    assert (
        client.get_job_runs(JobName=job_name)["JobRuns"][0]["JobRunState"] == "STOPPED"
    )


@mock_aws
def test_batch_stop_job_run_mixed_ids(manual_job_runs):
    client = create_glue_client()
    job = client.create_job(
        Name="test-job",
        Role="role",
        Command={"Name": "glueetl"},
        ExecutionProperty={"MaxConcurrentRuns": 3},
    )["Name"]
    first, second, other = [
        client.start_job_run(JobName=job)["JobRunId"] for _ in range(3)
    ]
    foreign_job = create_test_job(client)
    foreign_id = client.start_job_run(JobName=foreign_job)["JobRunId"]

    response = client.batch_stop_job_run(
        JobName=job, JobRunIds=[foreign_id, first, "unknown", second]
    )

    assert response["SuccessfulSubmissions"] == [
        {"JobName": job, "JobRunId": first},
        {"JobName": job, "JobRunId": second},
    ]
    assert response["Errors"] == [
        {
            "JobName": job,
            "JobRunId": run_id,
            "ErrorDetail": {
                "ErrorCode": "EntityNotFoundException",
                "ErrorMessage": "Job Run not found.",
            },
        }
        for run_id in (foreign_id, "unknown")
    ]
    expect_job_state(client, foreign_job, foreign_id, "STARTING")
    for expected, untouched in [("STOPPING", "STARTING"), ("STOPPED", "RUNNING")]:
        runs = client.get_job_runs(JobName=job)["JobRuns"]
        assert {run["Id"]: run["JobRunState"] for run in runs} == {
            first: expected,
            second: expected,
            other: untouched,
        }


@mock_aws
def test_batch_stop_job_run_unknown_job():
    client = create_glue_client()
    run_ids = [f"jr_{i}" for i in range(25)]
    response = client.batch_stop_job_run(JobName="missing", JobRunIds=run_ids)

    assert response["ResponseMetadata"]["HTTPStatusCode"] == 200
    assert response["SuccessfulSubmissions"] == []
    assert [error["JobRunId"] for error in response["Errors"]] == run_ids
    for error in response["Errors"]:
        assert error["JobName"] == "missing"
        assert error["ErrorDetail"]["ErrorCode"] == "EntityNotFoundException"


@mock_aws
def test_batch_stop_job_run_succeeded():
    set_transition("glue::job_run", {"progression": "immediate"})
    client = create_glue_client()
    job = create_test_job(client)
    run_id = client.start_job_run(JobName=job)["JobRunId"]
    expect_job_state(client, job, run_id, "SUCCEEDED")

    response = client.batch_stop_job_run(JobName=job, JobRunIds=[run_id])

    assert response["SuccessfulSubmissions"] == []
    assert response["Errors"] == [
        {
            "JobName": job,
            "JobRunId": run_id,
            "ErrorDetail": {
                "ErrorCode": "JobRunCannotBeStoppedException",
                "ErrorMessage": "Job Run cannot be stopped in current state.",
            },
        }
    ]
    expect_job_state(client, job, run_id, "SUCCEEDED")


@mock_aws
def test_batch_stop_job_run_retry(manual_job_runs):
    client = create_glue_client()
    job = create_test_job(client)
    run_id = client.start_job_run(JobName=job)["JobRunId"]
    submission = {"JobName": job, "JobRunId": run_id}
    expect_job_state(client, job, run_id, "STARTING")

    response = client.batch_stop_job_run(JobName=job, JobRunIds=[run_id, run_id])
    assert response["SuccessfulSubmissions"] == [submission, submission]
    expect_job_state(client, job, run_id, "STOPPING")

    retry = client.batch_stop_job_run(JobName=job, JobRunIds=[run_id])
    assert retry["SuccessfulSubmissions"] == [submission]
    expect_job_state(client, job, run_id, "STOPPED")

    stopped = client.batch_stop_job_run(JobName=job, JobRunIds=[run_id])
    assert stopped["SuccessfulSubmissions"] == []
    assert (
        stopped["Errors"][0]["ErrorDetail"]["ErrorCode"]
        == "JobRunCannotBeStoppedException"
    )
    expect_job_state(client, job, run_id, "STOPPED")


@mock_aws
def test_batch_stop_job_run_concurrency(manual_job_runs):
    client = create_glue_client()
    job = create_test_job(client)
    run_id = client.start_job_run(JobName=job)["JobRunId"]
    client.batch_stop_job_run(JobName=job, JobRunIds=[run_id])
    expect_job_state(client, job, run_id, "STOPPING")

    with pytest.raises(ClientError) as exc:
        client.start_job_run(JobName=job)
    assert exc.value.response["Error"]["Code"] == "ConcurrentRunsExceededException"

    expect_job_state(client, job, run_id, "STOPPED")
    assert client.start_job_run(JobName=job)["JobRunId"] != run_id


@pytest.mark.skipif(not settings.TEST_DECORATOR_MODE, reason="Requires a local clock")
@mock_aws
def test_batch_stop_job_run_time_progression(manual_job_runs):
    set_transition("glue::job_run", {"progression": "time", "seconds": 10})
    client = create_glue_client()
    job = create_test_job(client)
    with freeze_time() as clock:
        run_id = client.start_job_run(JobName=job)["JobRunId"]
        clock.tick(8)
        client.batch_stop_job_run(JobName=job, JobRunIds=[run_id])
        clock.tick(5)
        expect_job_state(client, job, run_id, "STOPPING")
        clock.tick(6)
        expect_job_state(client, job, run_id, "STOPPED")


@mock_aws
def test_batch_stop_job_run_over_limit(manual_job_runs):
    client = create_glue_client()
    job = create_test_job(client)
    run_id = client.start_job_run(JobName=job)["JobRunId"]
    run_ids = [run_id] + [f"jr_{i}" for i in range(25)]

    with pytest.raises(ClientError) as exc:
        client.batch_stop_job_run(JobName=job, JobRunIds=run_ids)

    error = exc.value.response["Error"]
    assert error["Code"] == "ValidationException"
    assert error["Message"] == (
        f"1 validation error detected: Value '[{', '.join(run_ids)}]' at 'jobRunIds' "
        "failed to satisfy constraint: Member must have length less than or equal to 25"
    )
    expect_job_state(client, job, run_id, "STARTING")


@mock_aws
@pytest.mark.parametrize(
    "job, ids, code",
    [
        ("", ["jr_1"], "InvalidInputException"),
        (0, ["jr_1"], "SerializationException"),
        (["job"], ["jr_1"], "SerializationException"),
        ({"name": "job"}, ["jr_1"], "SerializationException"),
        ("job", [], "ValidationException"),
        ("job\nname", ["jr_1"], "ValidationException"),
        ("job\x01name", ["jr_1"], "ValidationException"),
        ("j" * 256, ["jr_1"], "ValidationException"),
        ("job", ["r" * 256], "ValidationException"),
        ("job", ["bad\nid"], "ValidationException"),
        ("job", [""], "ValidationException"),
    ],
)
def test_batch_stop_job_run_validation(job, ids, code):
    # Send even below-minimum values through to Moto.
    client = boto3.client(
        "glue", region_name="us-east-1", config=Config(parameter_validation=False)
    )
    with pytest.raises(ClientError) as exc:
        client.batch_stop_job_run(JobName=job, JobRunIds=ids)
    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 400
    assert exc.value.response["Error"]["Code"] == code


@mock_aws
@pytest.mark.parametrize(
    "bad_id, token",
    [(123, "NUMBER"), (1.5, "DECIMAL"), (True, "TRUE"), (False, "FALSE"), (None, None)],
)
def test_batch_stop_job_run_invalid_member_type(manual_job_runs, bad_id, token):
    client = boto3.client(
        "glue", region_name="us-east-1", config=Config(parameter_validation=False)
    )
    job = create_test_job(client)
    run_id = client.start_job_run(JobName=job)["JobRunId"]

    with pytest.raises(ClientError) as exc:
        client.batch_stop_job_run(JobName=job, JobRunIds=[run_id, bad_id])

    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 400
    if token:
        error = exc.value.response["Error"]
        assert error["Code"] == "SerializationException"
        assert error["Message"] == f"{token}_VALUE cannot be converted to String"
    expect_job_state(client, job, run_id, "STARTING")


@mock_aws
@pytest.mark.parametrize("bad_ids", ["abc", 123, {"jr_1": "value"}])
def test_batch_stop_job_run_non_list(bad_ids):
    client = create_glue_client()

    def replace_body(params, **kwargs):
        # Even with validation disabled, botocore serializes "abc" as ["a", "b", "c"].
        params["body"] = json.dumps({"JobName": "job", "JobRunIds": bad_ids}).encode()

    client.meta.events.register("before-call.glue.BatchStopJobRun", replace_body)
    with pytest.raises(ClientError) as exc:
        client.batch_stop_job_run(JobName="job", JobRunIds=["jr_1"])

    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 400
    assert exc.value.response["Error"]["Code"] == "SerializationException"


@mock_aws
def test_batch_stop_job_run_valid_names():
    client = create_glue_client()
    job = "j" * 254 + "\t"
    run_id = "r" * 255
    response = client.batch_stop_job_run(JobName=job, JobRunIds=[run_id])
    assert response["Errors"][0]["JobName"] == job
    assert response["Errors"][0]["JobRunId"] == run_id


@mock_aws
@pytest.mark.parametrize(
    "params",
    [{"JobName": "job"}, {"JobRunIds": ["jr_1"]}, {"JobName": "job", "JobRunIds": []}],
)
def test_batch_stop_job_run_client_validation(params):
    client = create_glue_client()
    with pytest.raises(ParamValidationError):
        client.batch_stop_job_run(**params)


def expect_job_state(client, job_name, run_id, expected_state):
    assert (
        client.get_job_run(JobName=job_name, RunId=run_id)["JobRun"]["JobRunState"]
        == expected_state
    )
