import unittest

from src.agents import coding_agent


class TestCodingAgent(unittest.TestCase):
    def test_pct_change_basic(self):
        self.assertEqual(coding_agent.pct_change(100, 150), 50.0)
        self.assertEqual(coding_agent.pct_change(100, 50), -50.0)

    def test_pct_change_handles_zero_baseline(self):
        self.assertIsNone(coding_agent.pct_change(0, 100))

    def test_compare_series_needs_two_points(self):
        result = coding_agent.compare_series([("A", "N", "2024-Q1", 100)])
        self.assertIn("error", result)

    def test_compare_series_computes_overall_change(self):
        rows = [
            ("ZenoChips", "North", "2024-Q1", 100),
            ("ZenoChips", "North", "2024-Q2", 120),
            ("ZenoChips", "North", "2024-Q3", 150),
        ]
        result = coding_agent.compare_series(rows)
        self.assertEqual(result["overall_change_pct"], 50.0)
        self.assertEqual(len(result["quarterly_changes"]), 2)

    def test_compare_series_aggregates_same_period_before_comparing(self):
        rows = [
            ("ZenoChips", "North", "2024-Q1", 100),
            ("ZenoChips", "South", "2024-Q1", 50),
            ("ZenoChips", "North", "2024-Q2", 120),
            ("ZenoChips", "South", "2024-Q2", 60),
        ]
        result = coding_agent.compare_series(rows)
        self.assertEqual(result["overall_change_pct"], 20.0)
        self.assertEqual(len(result["quarterly_changes"]), 1)

    def test_rank_entities_descending_by_default(self):
        ranked = coding_agent.rank_entities([("A", 10), ("B", 30), ("C", 20)])
        self.assertEqual([r[0] for r in ranked], ["B", "C", "A"])

    def test_rank_entities_respects_top_k(self):
        ranked = coding_agent.rank_entities([("A", 10), ("B", 30), ("C", 20)], top_k=1)
        self.assertEqual(ranked, [("B", 30)])


if __name__ == "__main__":
    unittest.main()
