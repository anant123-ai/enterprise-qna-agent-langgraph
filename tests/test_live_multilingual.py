"""Opt-in live verification for Groq multilingual extraction and synthesis.

Run explicitly with ``RUN_LIVE_LLM_TESTS=true`` and a valid GROQ_API_KEY.
Normal CI remains offline and deterministic.
"""
import os

import pytest

from src import config
from src.orchestrator import Orchestrator


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_LLM_TESTS", "").lower() != "true" or not config.LLM_ENABLED,
    reason="requires RUN_LIVE_LLM_TESTS=true and GROQ_API_KEY",
)


def test_hinglish_query_returns_grounded_sales_answer():
    result = Orchestrator(thread_id="live-hinglish-test").handle(
        "North mein ZenoChips ka revenue dikhao aur business context batao"
    )
    assert result["intent"] == "lookup"
    assert "ZenoChips" in result["answer"]
    assert "North" in result["answer"]
    assert "structured:sales_fact" in result["sub_agent_sources"]
