"""
Coding Sub-Agent
----------------
Handles numeric computation the orchestrator needs but shouldn't hallucinate:
period-over-period growth, comparisons across entities, aggregations.

SAFETY: does NOT eval() arbitrary user text. It only exposes a fixed set of
named operations that the orchestrator calls with structured arguments
extracted from sub-agent results. This avoids the classic "LLM writes
Python, agent executes it" injection risk while still satisfying the
"coding" sub-agent requirement in the spec.

Open-ended code execution is intentionally not exposed in this prototype.
"""


def pct_change(old_value, new_value):
    if old_value == 0:
        return None
    return round(((new_value - old_value) / old_value) * 100, 2)


def compare_series(rows, label_col_idx=2, value_col_idx=3):
    """Given rows like (product, region, quarter, value), compute
    quarter-over-quarter % change for a temporal-reasoning answer.

    A structured query can legitimately return several rows for the same
    quarter (for example, one row per region when a product is specified
    without a region).  Those rows are first aggregated by period; comparing
    adjacent raw rows would otherwise report a region-to-region difference
    as a quarter-over-quarter change.
    """
    by_period = {}
    for row in rows:
        label = row[label_col_idx]
        by_period[label] = by_period.get(label, 0) + row[value_col_idx]

    series = sorted(by_period.items())
    if len(series) < 2:
        return {"error": "Not enough time periods to compare."}

    changes = []
    for i in range(1, len(series)):
        prev = series[i - 1][1]
        curr = series[i][1]
        changes.append(
            {
                "from": series[i - 1][0],
                "to": series[i][0],
                "pct_change": pct_change(prev, curr),
            }
        )
    latest_vs_first = pct_change(series[0][1], series[-1][1])
    return {
        "series_points": [
            {"period": period, "value": round(value, 2)} for period, value in series
        ],
        "quarterly_changes": changes,
        "overall_change_pct": latest_vs_first,
    }


def rank_entities(entity_value_pairs, top_k=None, descending=True):
    """Used for 'compare X vs Y' style questions across entities."""
    ranked = sorted(entity_value_pairs, key=lambda x: x[1], reverse=descending)
    return ranked[:top_k] if top_k else ranked


if __name__ == "__main__":
    rows = [
        ("ZenoChips", "North", "2024-Q4", 149.01),
        ("ZenoChips", "North", "2025-Q1", 175.18),
    ]
    print(compare_series(rows))
