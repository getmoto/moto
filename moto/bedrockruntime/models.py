"""BedrockRuntimeBackend class with methods for supported APIs."""

from typing import Any

from moto.core.base_backend import BackendDict, BaseBackend


class BedrockRuntimeBackend(BaseBackend):
    """Implementation of BedrockRuntime APIs."""

    def __init__(self, region_name: str, account_id: str) -> None:
        super().__init__(region_name, account_id)

    def invoke_model(
        self,
        payload: dict[str, Any],
        model_id: str,
    ) -> dict[str, Any]:
        assert payload is not None
        assert model_id is not None
        inference_result: dict[str, Any] = {}
        return inference_result

    def converse(
        self,
        model_id: str,
        messages: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """
        Moto does not run a model, so this always returns the same static response.
        """
        assert model_id is not None
        assert messages is not None
        return {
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

    def converse_stream(
        self,
        model_id: str,
        messages: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """
        Moto does not run a model, so this always returns the same static events.
        """
        response = self.converse(model_id=model_id, messages=messages)
        message = response["output"]["message"]
        return [
            {"messageStart": {"role": message["role"]}},
            {
                "contentBlockDelta": {
                    "delta": message["content"][0],
                    "contentBlockIndex": 0,
                }
            },
            {"contentBlockStop": {"contentBlockIndex": 0}},
            {"messageStop": {"stopReason": response["stopReason"]}},
            {
                "metadata": {
                    "usage": response["usage"],
                    "metrics": response["metrics"],
                }
            },
        ]


# Using `ec2` for the service name to work around lack of regions for bedrock-runtime in Botocore.
# https://github.com/getmoto/moto/issues/7745
bedrockruntime_backends = BackendDict(BedrockRuntimeBackend, "ec2")
