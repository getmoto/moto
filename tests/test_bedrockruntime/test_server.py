from botocore.eventstream import EventStreamBuffer

import moto.server as server
from moto import mock_aws


@mock_aws
def test_invoke_model():
    backend = server.create_backend_app("bedrock-runtime")
    test_client = backend.test_client()
    headers = {
        "X-Amzn-Bedrock-PerformanceConfig-Latency": "optimized",
        "X-Amzn-Bedrock-Service-Tier": "flex",
    }
    resp = test_client.post("/model/test-model-id/invoke", headers=headers, json={})
    assert resp.status_code == 200
    for header, value in resp.headers.items():
        assert resp.headers[header] == value


@mock_aws
def test_converse():
    backend = server.create_backend_app("bedrock-runtime")
    test_client = backend.test_client()
    body = {"messages": [{"role": "user", "content": [{"text": "Hello"}]}]}
    resp = test_client.post("/model/test-model-id/converse", json=body)
    assert resp.status_code == 200
    assert resp.json == {
        "output": {
            "message": {
                "role": "assistant",
                "content": [{"text": "This is a mocked response from Moto."}],
            }
        },
        "stopReason": "end_turn",
        "usage": {"inputTokens": 0, "outputTokens": 0, "totalTokens": 0},
        "metrics": {"latencyMs": 0},
    }


@mock_aws
def test_converse_stream():
    backend = server.create_backend_app("bedrock-runtime")
    test_client = backend.test_client()
    body = {"messages": [{"role": "user", "content": [{"text": "Hello"}]}]}
    resp = test_client.post("/model/test-model-id/converse-stream", json=body)
    assert resp.status_code == 200
    assert resp.headers["Content-Type"] == "application/vnd.amazon.eventstream"
    buffer = EventStreamBuffer()
    buffer.add_data(resp.data)
    assert [event.headers[":event-type"] for event in buffer] == [
        "messageStart",
        "contentBlockDelta",
        "contentBlockStop",
        "messageStop",
        "metadata",
    ]
