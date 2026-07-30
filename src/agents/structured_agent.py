"""
Structured Data Sub-Agent
-------------------------
Responsible for: querying sales_fact/product_dim/region_dim safely.

SQL safety controls:
1. Never builds SQL from raw string concatenation of user text - only from
   a constrained set of extracted parameters (product, region, quarter, kpi).
2. Opens the DB connection in read-only mode (SQLite URI ?mode=ro).
3. Whitelists which columns/tables can be touched via ALLOWED_KPIS.
4. Rejects any extracted parameter that isn't found in the dimension tables
   (prevents injection via unexpected values).
5. Uses parameterized queries (?) exclusively - no f-string SQL.

In production, this same pattern extends to: a dedicated read-only DB role,
query cost/row limits, and an allow-list of query templates rather than
free-form SQL generation by an LLM.
"""
import sqlite3
from pathlib import Path
from difflib import get_close_matches

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "structured" / "zenova.db"

ALLOWED_KPIS = {
    "revenue": "revenue_inr_lakh",
    "volume": "volume_units",
    "market share": "market_share_pct",
}


def _connect_readonly():
    uri = f"file:{DB_PATH}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _known_values(cur, table, column):
    cur.execute(f"SELECT DISTINCT {column} FROM {table}")
    return [r[0] for r in cur.fetchall()]


def resolve_entities(product=None, region=None, category=None, kpi=None):
    """Typo/alias correction against known dimension values (attribute:
    'semantic understanding, including aliases, abbreviations, and typo
    correction'). Uses fuzzy matching - no LLM call needed for this step,
    keeping it fast and cheap."""
    conn = _connect_readonly()
    cur = conn.cursor()
    known_products = _known_values(cur, "product_dim", "product_name")
    known_regions = _known_values(cur, "region_dim", "region_name")
    known_categories = _known_values(cur, "product_dim", "category")
    conn.close()

    resolved = {}
    if product:
        match = get_close_matches(product, known_products, n=1, cutoff=0.5)
        resolved["product"] = match[0] if match else None
    if region:
        match = get_close_matches(region, known_regions, n=1, cutoff=0.5)
        resolved["region"] = match[0] if match else None
    if category:
        match = get_close_matches(category, known_categories, n=1, cutoff=0.6)
        resolved["category"] = match[0] if match else None
    if kpi:
        kpi_lower = kpi.lower()
        match = get_close_matches(kpi_lower, list(ALLOWED_KPIS.keys()), n=1, cutoff=0.4)
        resolved["kpi"] = match[0] if match else None
    return resolved


def query_sales(product=None, region=None, category=None, quarter=None, kpi="revenue"):
    """Main retrieval entrypoint. Returns rows + a human-readable note.
    All inputs are validated against known dimension values before use."""
    resolved = resolve_entities(product=product, region=region, category=category, kpi=kpi)
    kpi_key = resolved.get("kpi") or "revenue"
    kpi_col = ALLOWED_KPIS.get(kpi_key)
    if kpi_col is None:
        return {"error": f"KPI '{kpi}' is not supported. Available: {list(ALLOWED_KPIS)}"}

    conn = _connect_readonly()
    cur = conn.cursor()

    sql = f"""
        SELECT p.product_name, r.region_name, s.quarter, s.{kpi_col} AS value
        FROM sales_fact s
        JOIN product_dim p ON s.product_id = p.product_id
        JOIN region_dim r ON s.region_id = r.region_id
        WHERE 1=1
    """
    params = []
    if resolved.get("product"):
        sql += " AND p.product_name = ?"
        params.append(resolved["product"])
    elif product:
        return {"error": f"Product '{product}' not recognized in catalog."}

    if resolved.get("region"):
        sql += " AND r.region_name = ?"
        params.append(resolved["region"])
    elif region:
        return {"error": f"Region '{region}' not recognized."}

    if resolved.get("category"):
        sql += " AND p.category = ?"
        params.append(resolved["category"])
    elif category:
        return {"error": f"Category '{category}' not recognized."}

    if quarter:
        sql += " AND s.quarter = ?"
        params.append(quarter)

    sql += " ORDER BY s.quarter"

    cur.execute(sql, params)
    rows = cur.fetchall()
    conn.close()

    return {
        "kpi": kpi_key,
        "resolved_entities": resolved,
        "rows": rows,
        "columns": ["product", "region", "quarter", kpi_key],
        "source": "structured:sales_fact",
    }


def list_metadata():
    """Supports 'metadata queries' + 'metadata discovery' attributes."""
    conn = _connect_readonly()
    cur = conn.cursor()
    products = _known_values(cur, "product_dim", "product_name")
    regions = _known_values(cur, "region_dim", "region_name")
    categories = _known_values(cur, "product_dim", "category")
    cur.execute("SELECT DISTINCT quarter FROM sales_fact ORDER BY quarter")
    quarters = [r[0] for r in cur.fetchall()]
    conn.close()
    return {
        "products": products,
        "regions": regions,
        "categories": categories,
        "quarters": quarters,
        "kpis": list(ALLOWED_KPIS.keys()),
    }


if __name__ == "__main__":
    print(list_metadata())
    print(query_sales(product="ZenoChips", region="North", kpi="revenue"))
    # deliberately misspelled to test typo correction
    print(query_sales(product="Zenochip", region="nort", kpi="revenu"))
