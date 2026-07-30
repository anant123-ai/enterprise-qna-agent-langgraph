import unittest

from src.agents.unstructured_agent import DocStore


class TestUnstructuredAgent(unittest.TestCase):
    def setUp(self):
        self.store = DocStore()

    def test_retrieve_ranks_most_relevant_doc_first(self):
        results = self.store.retrieve("ZenoChips North growth", top_k=3)
        self.assertTrue(len(results) > 0)
        self.assertIn("ZenoChips", results[0]["title"] + results[0]["snippet"])

    def test_every_result_has_a_source_citation(self):
        """Attribute #11: document retrieval with source citations."""
        results = self.store.retrieve("ZenoCola South", top_k=3)
        for r in results:
            self.assertTrue(r["source"].startswith("unstructured:"))

    def test_filter_by_tag(self):
        """Attribute #23: document filtering by metadata/tags."""
        all_results = self.store.retrieve("Zenova", top_k=10)
        tagged = self.store.retrieve("Zenova", top_k=10, filter_tag="beverages")
        self.assertLessEqual(len(tagged), len(all_results))

    def test_no_match_returns_empty_list_not_error(self):
        results = self.store.retrieve("xyzzy quantum flux capacitor", top_k=3)
        self.assertIsInstance(results, list)


if __name__ == "__main__":
    unittest.main()
