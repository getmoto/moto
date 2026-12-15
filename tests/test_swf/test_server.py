import json

import pytest

import moto.server as server
from moto import mock_aws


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
