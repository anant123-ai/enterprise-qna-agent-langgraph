"""
Run with: python3 -m pytest tests/ -v
(or: python3 -m unittest discover tests -v, no pytest required either way
since these use plain assert / unittest.TestCase)
"""
import unittest

from src.agents import structured_agent


class TestStructuredAgent(unittest.TestCase):
    def test_list_metadata_returns_expected_dimensions(self):
        meta = structured_agent.list_metadata()
        self.assertIn("ZenoChips", meta["products"])
        self.assertEqual(set(meta["regions"]), {"North", "South", "East", "West"})
        self.assertEqual(set(meta["kpis"]), {"revenue", "volume", "market share"})
        self.assertIn("Snacks", meta["categories"])

    def test_category_query_provides_hierarchy_fallback(self):
        res = structured_agent.query_sales(category="Snacks", region="North", kpi="revenue")
        self.assertNotIn("error", res)
        self.assertTrue(all(row[0] in {"ZenoChips", "ZenoBar"} for row in res["rows"]))

    def test_query_sales_exact_match(self):
        res = structured_agent.query_sales(product="ZenoChips", region="North", kpi="revenue")
        self.assertNotIn("error", res)
        self.assertTrue(len(res["rows"]) > 0)
        self.assertEqual(res["kpi"], "revenue")

    def test_query_sales_typo_correction(self):
        """Attribute #6: aliases/abbreviations/typo correction."""
        exact = structured_agent.query_sales(product="ZenoChips", region="North", kpi="revenue")
        typo = structured_agent.query_sales(product="Zenochip", region="nort", kpi="revenu")
        self.assertNotIn("error", typo)
        self.assertEqual(exact["rows"], typo["rows"])

    def test_query_sales_rejects_unknown_product(self):
        """Attribute #21: hierarchy-aware fallback for unsupported entities."""
        res = structured_agent.query_sales(product="TotallyMadeUpProduct")
        self.assertIn("error", res)

    def test_query_sales_never_uses_string_interpolated_values(self):
        """SQL safety: a product name containing a SQL-injection attempt
        must be rejected (won't fuzzy-match any known product), not
        executed."""
        res = structured_agent.query_sales(product="ZenoChips'; DROP TABLE sales_fact; --")
        self.assertIn("error", res)
        # sanity: table still exists and still has rows afterwards
        meta = structured_agent.list_metadata()
        self.assertTrue(len(meta["products"]) > 0)


if __name__ == "__main__":
    unittest.main()
