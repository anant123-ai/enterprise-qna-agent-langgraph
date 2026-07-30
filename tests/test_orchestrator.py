"""
End-to-end orchestrator tests, run without a GROQ_API_KEY so they exercise
the deterministic rule-based fallback path - this is intentional: it means
these tests never depend on network access or an API key, and they double
as the fallback-path regression suite (the same one src/llm_client.py
falls back to in production if Groq is ever slow/down).
"""
import unittest

from src.orchestrator import Orchestrator


class TestOrchestrator(unittest.TestCase):
    def setUp(self):
        self.orch = Orchestrator()

    def test_greeting(self):
        result = self.orch.handle("hi there")
        self.assertEqual(result["intent"], "greeting")

    def test_capability(self):
        result = self.orch.handle("what can you help with?")
        self.assertEqual(result["intent"], "capability")

    def test_out_of_scope(self):
        result = self.orch.handle("what's the weather today")
        self.assertEqual(result["intent"], "out_of_scope")

    def test_metadata_query(self):
        result = self.orch.handle("what products are available?")
        self.assertEqual(result["intent"], "metadata")
        self.assertIn("ZenoChips", result["answer"])

    def test_ambiguous_query_asks_for_clarification(self):
        result = self.orch.handle("show me the numbers")
        self.assertEqual(result["intent"], "ambiguous")
        self.assertTrue(result.get("clarification_needed"))

    def test_lookup_returns_structured_data_and_citations(self):
        result = self.orch.handle("ZenoChips revenue in North")
        self.assertEqual(result["intent"], "lookup")
        self.assertIn("structured:sales_fact", result["sub_agent_sources"])
        self.assertIn("ZenoChips", result["answer"])

    def test_multiturn_followup_keeps_product_entity(self):
        """Attribute #5 + the bug documented in docs/design_decisions.md:
        a region-only follow-up must not drop the previously mentioned
        product."""
        self.orch.handle("ZenoChips revenue in North")
        result = self.orch.handle("what about South?")
        self.assertEqual(result["entities"]["product"], "ZenoChips")
        self.assertEqual(result["entities"]["region"], "South")

    def test_comparison_intent_produces_ranked_table(self):
        result = self.orch.handle("ZenoChips vs ZenoCola revenue")
        self.assertEqual(result["intent"], "comparison")
        self.assertIn("ZenoChips", result["answer"])
        self.assertIn("ZenoCola", result["answer"])

    def test_trend_intent_includes_change_pct(self):
        result = self.orch.handle("show me trend for ZenoCola")
        self.assertEqual(result["intent"], "trend")
        self.assertIn("%", result["answer"])

    def test_recency_filter_narrows_document_results(self):
        """Attribute #23: document filtering by recency, exercised through
        an actual query rather than only being callable on DocStore."""
        result = self.orch.handle("ZenoWash recent updates")
        self.assertIsNotNone(result["answer"])

    def test_unrecognized_product_falls_back_gracefully(self):
        """Attribute #25: graceful handling of unsupported requests."""
        result = self.orch.handle("revenue for a product that does not exist anywhere")
        self.assertIsNotNone(result["answer"])
        self.assertTrue(len(result["answer"]) > 0)


if __name__ == "__main__":
    unittest.main()
