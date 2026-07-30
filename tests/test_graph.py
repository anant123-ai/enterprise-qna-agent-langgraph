"""
Tests targeting the LangGraph state machine itself (src/graph.py), as
opposed to tests/test_orchestrator.py which tests it through the
compatibility wrapper. These check the things that are specific to the
graph implementation: thread-scoped memory via the checkpointer, the
parallel structured+unstructured fan-out, and the validate/retry loop.
"""
import unittest
from unittest.mock import patch

from src.graph import GRAPH, _classify_intent, _validate_answer_rule_based


class TestGraphMemory(unittest.TestCase):
    def test_separate_threads_do_not_share_memory(self):
        cfg_a = {"configurable": {"thread_id": "graph-test-a"}}
        cfg_b = {"configurable": {"thread_id": "graph-test-b"}}

        GRAPH.invoke({"query": "ZenoChips revenue in North"}, cfg_a)
        # thread B never mentioned a product, region, or anything else
        # resolvable, so this must be ambiguous rather than inheriting
        # thread A's ZenoChips/North context.
        result_b = GRAPH.invoke({"query": "can you tell me more"}, cfg_b)
        self.assertEqual(result_b["intent"], "ambiguous")

    def test_same_thread_resolves_followup(self):
        cfg = {"configurable": {"thread_id": "graph-test-followup"}}
        GRAPH.invoke({"query": "ZenoChips revenue in North"}, cfg)
        result = GRAPH.invoke({"query": "what about South?"}, cfg)
        self.assertEqual(result["entities"]["product"], "ZenoChips")
        self.assertEqual(result["entities"]["region"], "South")


class TestGraphRetrieval(unittest.TestCase):
    def test_structured_and_unstructured_both_populate_sub_results(self):
        """Confirms the parallel retrieve_structured / retrieve_unstructured
        fan-out both actually land in the joined sub_results dict."""
        cfg = {"configurable": {"thread_id": "graph-test-parallel"}}
        result = GRAPH.invoke({"query": "ZenoChips revenue in North"}, cfg)
        sources = result["sources"]
        self.assertTrue(any(s.startswith("structured:") for s in sources))
        self.assertTrue(any(s.startswith("unstructured:") for s in sources))

    def test_web_search_fallback_only_when_internal_sources_empty(self):
        from src.graph import route_after_retrieval

        empty_state = {"sub_results": {"structured": {}, "unstructured": []}}
        self.assertEqual(route_after_retrieval(empty_state), "retrieve_web")

        populated_state = {
            "sub_results": {
                "structured": {"rows": [("ZenoChips", "North", "2024-Q1", 145.43)]},
                "unstructured": [],
            }
        }
        self.assertEqual(route_after_retrieval(populated_state), "maybe_coding_gate")


class TestValidationRuleBased(unittest.TestCase):
    def test_empty_answer_is_invalid(self):
        valid, reason = _validate_answer_rule_based("", {})
        self.assertFalse(valid)

    def test_missing_structured_value_is_invalid(self):
        valid, reason = _validate_answer_rule_based(
            "some answer with no numbers",
            {"structured": {"rows": [("ZenoChips", "North", "2024-Q1", 145.43)]}},
        )
        self.assertFalse(valid)

    def test_present_structured_value_is_valid(self):
        valid, reason = _validate_answer_rule_based(
            "Revenue was 145.43 in 2024-Q1",
            {"structured": {"rows": [("ZenoChips", "North", "2024-Q1", 145.43)]}},
        )
        self.assertTrue(valid)


class TestIntentGuards(unittest.TestCase):
    def test_named_entity_lookup_overrides_spurious_metadata_label(self):
        entities = {"product": "ZenoChips", "region": "North", "quarter": None, "kpi": "revenue"}
        with patch("src.graph.config.LLM_ENABLED", True), patch(
            "src.graph.llm_client.complete_json", return_value={"intent": "metadata"}
        ):
            intent = _classify_intent("What was ZenoChips revenue in North?", entities)
        self.assertEqual(intent, "lookup")

    def test_llm_cannot_invent_a_quarter_filter(self):
        from src.graph import _extract_entities

        with patch("src.graph.llm_client.complete_json", return_value={
            "product": "ZenoChips", "region": "North", "quarter": "Q1", "kpi": "revenue"
        }):
            entities = _extract_entities("What was ZenoChips revenue in North?")
        self.assertIsNone(entities["quarter"])

    def test_model_assisted_mixed_language_entity_extraction(self):
        from src.graph import _extract_entities

        with patch("src.graph.llm_client.complete_json", return_value={
            "product": "ZenoChips", "region": "North", "category": "Snacks", "kpi": "revenue"
        }):
            entities = _extract_entities("North mein ZenoChips ka revenue dikhao")
        self.assertEqual(entities["product"], "ZenoChips")
        self.assertEqual(entities["region"], "North")


if __name__ == "__main__":
    unittest.main()
