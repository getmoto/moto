import json

import boto3

from moto import mock_aws


@mock_aws
def test_invoke_model():
    client = boto3.client("bedrock-runtime", region_name="us-east-1")
    inference_parameters = {}
    resp = client.invoke_model(
        modelId="test-model-id",
        body=json.dumps(inference_parameters),
        performanceConfigLatency="optimized",
        serviceTier="flex",
    )
    assert resp["performanceConfigLatency"] == "optimized"
    assert resp["serviceTier"] == "flex"


@mock_aws
def test_converse():
    client = boto3.client("bedrock-runtime", region_name="us-east-1")
    resp = client.converse(
        modelId="test-model-id",
        messages=[{"role": "user", "content": [{"text": "Hello"}]}],
    )
    assert resp["output"]["message"] == {
        "role": "assistant",
        "content": [{"text": "This is a mocked response from Moto."}],
    }
    assert resp["stopReason"] == "end_turn"
    assert resp["usage"] == {"inputTokens": 0, "outputTokens": 0, "totalTokens": 0}
    assert resp["metrics"] == {"latencyMs": 0}
    assert "performanceConfig" not in resp
    assert "serviceTier" not in resp


@mock_aws
def test_converse_performance_config_and_service_tier():
    client = boto3.client("bedrock-runtime", region_name="us-east-1")
    resp = client.converse(
        modelId="test-model-id",
        messages=[{"role": "user", "content": [{"text": "Hello"}]}],
        performanceConfig={"latency": "optimized"},
        serviceTier={"type": "flex"},
    )
    assert resp["performanceConfig"] == {"latency": "optimized"}
    assert resp["serviceTier"] == {"type": "flex"}


@mock_aws
def test_converse_inference_profile_arn():
    client = boto3.client("bedrock-runtime", region_name="us-east-1")
    resp = client.converse(
        modelId="arn:aws:bedrock:us-east-1:123456789012:inference-profile/us.anthropic.claude-3-haiku-20240307-v1:0",
        messages=[{"role": "user", "content": [{"text": "Hello"}]}],
    )
    assert resp["stopReason"] == "end_turn"


@mock_aws
def test_converse_stream():
    client = boto3.client("bedrock-runtime", region_name="us-east-1")
    resp = client.converse_stream(
        modelId="test-model-id",
        messages=[{"role": "user", "content": [{"text": "Hello"}]}],
    )
    events = list(resp["stream"])
    assert events == [
        {"messageStart": {"role": "assistant"}},
        {
            "contentBlockDelta": {
                "delta": {"text": "This is a mocked response from Moto."},
                "contentBlockIndex": 0,
            }
        },
        {"contentBlockStop": {"contentBlockIndex": 0}},
        {"messageStop": {"stopReason": "end_turn"}},
        {
            "metadata": {
                "usage": {"inputTokens": 0, "outputTokens": 0, "totalTokens": 0},
                "metrics": {"latencyMs": 0},
            }
        },
    ]


@mock_aws
def test_converse_stream_performance_config_and_service_tier():
    client = boto3.client("bedrock-runtime", region_name="us-east-1")
    resp = client.converse_stream(
        modelId="test-model-id",
        messages=[{"role": "user", "content": [{"text": "Hello"}]}],
        performanceConfig={"latency": "optimized"},
        serviceTier={"type": "flex"},
    )
    metadata = list(resp["stream"])[-1]["metadata"]
    assert metadata["performanceConfig"] == {"latency": "optimized"}
    assert metadata["serviceTier"] == {"type": "flex"}
