"""
Generates synthetic FMCG structured data for "Zenova Consumer Goods".
Entities here (products, regions, quarters) deliberately overlap with the
unstructured documents in data/unstructured/, so hybrid retrieval has
something real to join on.
"""
import sqlite3
import random
from pathlib import Path

random.seed(42)

DB_PATH = Path(__file__).parent / "structured" / "zenova.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

PRODUCTS = [
    ("ZenoChips", "Snacks"),
    ("ZenoBar", "Snacks"),
    ("ZenoCola", "Beverages"),
    ("ZenoJuice", "Beverages"),
    ("ZenoWash", "Home Care"),
]
REGIONS = ["North", "South", "East", "West"]
QUARTERS = ["2023-Q4", "2024-Q1", "2024-Q2", "2024-Q3", "2024-Q4", "2025-Q1"]


def build():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.executescript(
        """
        DROP TABLE IF EXISTS product_dim;
        DROP TABLE IF EXISTS region_dim;
        DROP TABLE IF EXISTS sales_fact;

        CREATE TABLE product_dim (
            product_id INTEGER PRIMARY KEY,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL
        );

        CREATE TABLE region_dim (
            region_id INTEGER PRIMARY KEY,
            region_name TEXT NOT NULL,
            country TEXT NOT NULL DEFAULT 'India'
        );

        CREATE TABLE sales_fact (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            region_id INTEGER,
            quarter TEXT,
            revenue_inr_lakh REAL,
            volume_units INTEGER,
            market_share_pct REAL,
            FOREIGN KEY(product_id) REFERENCES product_dim(product_id),
            FOREIGN KEY(region_id) REFERENCES region_dim(region_id)
        );
        """
    )

    for i, (name, cat) in enumerate(PRODUCTS, start=1):
        cur.execute(
            "INSERT INTO product_dim (product_id, product_name, category) VALUES (?,?,?)",
            (i, name, cat),
        )
    for i, r in enumerate(REGIONS, start=1):
        cur.execute(
            "INSERT INTO region_dim (region_id, region_name) VALUES (?,?)", (i, r)
        )

    # Base revenue per product to keep numbers plausible, then apply
    # region/quarter variation with a mild growth trend.
    base_revenue = {1: 120, 2: 80, 3: 150, 4: 60, 5: 40}

    for pid in range(1, len(PRODUCTS) + 1):
        for rid in range(1, len(REGIONS) + 1):
            for qi, q in enumerate(QUARTERS):
                growth = 1 + 0.05 * qi + random.uniform(-0.05, 0.08)
                region_factor = random.uniform(0.7, 1.3)
                revenue = round(base_revenue[pid] * growth * region_factor, 2)
                volume = int(revenue * random.uniform(800, 1200))
                share = round(random.uniform(8, 35), 2)
                cur.execute(
                    """INSERT INTO sales_fact
                       (product_id, region_id, quarter, revenue_inr_lakh, volume_units, market_share_pct)
                       VALUES (?,?,?,?,?,?)""",
                    (pid, rid, q, revenue, volume, share),
                )

    conn.commit()
    conn.close()
    print(f"Structured data written to {DB_PATH}")


if __name__ == "__main__":
    build()
