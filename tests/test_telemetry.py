"""Regression tests for privacy-safe request measurement."""
from types import SimpleNamespace

from src import telemetry


def test_provider_usage_is_aggregated_into_the_active_request():
    metrics, token = telemetry.begin_request("telemetry-test")
    try:
        response = SimpleNamespace(
            usage_metadata={"input_tokens": 12, "output_tokens": 7, "total_tokens": 19},
            response_metadata={},
        )
        telemetry.record_llm_call("test-model", "entity_extraction", 4.5, response)
    finally:
        telemetry.end_request(token)

    result = metrics.public(intent="lookup", sources=["structured:sales_fact"])
    assert result["token_usage"] == {
        "prompt_tokens": 12,
        "completion_tokens": 7,
        "total_tokens": 19,
    }
    assert result["llm_calls"][0]["model"] == "test-model"
    assert result["llm_calls"][0]["latency_ms"] == 4.5
    assert result["sources"] == ["structured:sales_fact"]
