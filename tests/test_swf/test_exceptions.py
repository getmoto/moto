import json
import re

import pytest

import moto.server as server
from moto import mock_aws
from moto.swf.exceptions import (
    SWFClientError,
    SWFDecisionValidationException,
    SWFDefaultUndefinedFault,
    SWFDomainAlreadyExistsFault,
    SWFDomainDeprecatedFault,
    SWFSerializationException,
    SWFTypeAlreadyExistsFault,
    SWFTypeDeprecatedFault,
    SWFUnknownResourceFault,
    SWFValidationException,
    SWFWorkflowExecutionAlreadyStartedFault,
)
from moto.swf.models import WorkflowType


def test_swf_client_error():
    ex = SWFClientError("ASpecificType", "error message")

    assert ex.code == "ASpecificType"
    assert ex.message == "error message"


def test_swf_unknown_resource_fault():
    ex = SWFUnknownResourceFault("type", "detail")

    assert ex.code == "UnknownResourceFault"
    assert ex.message == "Unknown type: detail"


def test_swf_unknown_resource_fault_with_only_one_parameter():
    ex = SWFUnknownResourceFault("foo bar baz")

    assert ex.code == "UnknownResourceFault"
    assert ex.message == "Unknown foo bar baz"


def test_swf_domain_already_exists_fault():
    ex = SWFDomainAlreadyExistsFault("domain-name")

    assert ex.code == "DomainAlreadyExistsFault"
    assert ex.message == "domain-name"


def test_swf_domain_deprecated_fault():
    ex = SWFDomainDeprecatedFault("domain-name")

    assert ex.code == "DomainDeprecatedFault"
    assert ex.message == "domain-name"


def test_swf_serialization_exception():
    ex = SWFSerializationException("value")

    assert ex.code == "SerializationException"
    assert ex.message == (
        "class java.lang.Foo can not be converted to an String  (not "
        "a real SWF exception ; happened on: value)"
    )


def test_swf_type_already_exists_fault():
    wft = WorkflowType("wf-name", "wf-version")
    ex = SWFTypeAlreadyExistsFault(wft)

    assert ex.code == "TypeAlreadyExistsFault"
    assert ex.message == "WorkflowType=[name=wf-name, version=wf-version]"


def test_swf_type_deprecated_fault():
    wft = WorkflowType("wf-name", "wf-version")
    ex = SWFTypeDeprecatedFault(wft)

    assert ex.code == "TypeDeprecatedFault"
    assert ex.message == "WorkflowType=[name=wf-name, version=wf-version]"


def test_swf_workflow_execution_already_started_fault():
    ex = SWFWorkflowExecutionAlreadyStartedFault()

    assert ex.code == "WorkflowExecutionAlreadyStartedFault"
    assert ex.message == "Already Started"


def test_swf_default_undefined_fault():
    ex = SWFDefaultUndefinedFault("execution_start_to_close_timeout")

    assert ex.code == "DefaultUndefinedFault"
    assert ex.message == "executionStartToCloseTimeout"


def test_swf_validation_exception():
    ex = SWFValidationException("Invalid token")

    assert ex.code == "ValidationException"
    assert ex.message == "Invalid token"


def test_swf_decision_validation_error():
    ex = SWFDecisionValidationException(
        [
            {
                "type": "null_value",
                "where": "decisions.1.member.startTimerDecisionAttributes.startToFireTimeout",
            },
            {
                "type": "bad_decision_type",
                "value": "FooBar",
                "where": "decisions.1.member.decisionType",
                "possible_values": "Foo, Bar, Baz",
            },
        ]
    )

    assert ex.code == "ValidationException"

    msg = ex.message
    assert re.search(r"2 validation errors detected:", msg)
    assert re.search(
        r"Value null at 'decisions.1.member.startTimerDecisionAttributes.startToFireTimeout' "
        r"failed to satisfy constraint: Member must not be null;",
        msg,
    )
    assert re.search(
        r"Value 'FooBar' at 'decisions.1.member.decisionType' failed to satisfy constraint: "
        r"Member must satisfy enum value set: \[Foo, Bar, Baz\]",
        msg,
    )


@pytest.mark.parametrize(
    "operation,body,error_type",
    [
        (
            "DescribeDomain",
            {"name": "unknown"},
            "com.amazonaws.swf.base.model#UnknownResourceFault",
        ),
        (
            "DescribeDomain",
            {"name": 123},
            "com.amazonaws.swf.base.model#SerializationException",
        ),
        (
            "RespondActivityTaskCompleted",
            {"taskToken": "invalid"},
            "com.amazon.coral.validate#ValidationException",
        ),
    ],
)
@mock_aws
def test_swf_error_type_is_namespaced(operation, body, error_type):
    client = server.create_backend_app("swf").test_client()
    resp = client.post(
        "/",
        json=body,
        headers={
            "X-Amz-Target": f"SimpleWorkflowService.{operation}",
            "Content-Type": "application/x-amz-json-1.0",
        },
    )

    assert resp.status_code == 400
    assert json.loads(resp.data)["__type"] == error_type
