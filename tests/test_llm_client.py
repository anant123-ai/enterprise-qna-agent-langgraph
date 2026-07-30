"""
Tests that the LLM client fails closed (returns None) rather than raising,
whenever GROQ_API_KEY isn't set. This is the property the whole graceful-
degradation design in src/graph.py depends on.
"""
import unittest

from src import config, llm_client


class TestLLMClientFallback(unittest.TestCase):
    def test_llm_disabled_when_no_key(self):
        if not config.GROQ_API_KEY:
            self.assertFalse(config.LLM_ENABLED)

    def test_complete_returns_none_without_key(self):
        if config.LLM_ENABLED:
            self.skipTest("GROQ_API_KEY is set in this environment - skipping no-key test")
        result = llm_client.complete("system", "user")
        self.assertIsNone(result)

    def test_complete_json_returns_none_without_key(self):
        if config.LLM_ENABLED:
            self.skipTest("GROQ_API_KEY is set in this environment - skipping no-key test")
        result = llm_client.complete_json("system", "user")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
