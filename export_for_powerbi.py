"""
Exports two CSVs from data/experiment.db for Power BI to import directly:

  dashboard/daily_otd_by_line.csv - daily grain, one row per (line, day).
      This is the PRIMARY import: Power BI's DAX measures compute the
      pre/post rollups and lift from this raw grain, the way a real BI
      workflow would (aggregate in the tool, not pre-aggregate in SQL).

  dashboard/line_summary.csv - one row per line, pre/post OTD already
      rolled up. Handy as a quick-reference table but NOT required if the
      daily file is imported and the DAX measures in POWERBI_SPEC.md are
      built -- it's included mainly so the numbers are easy to eyeball
      without opening Power BI.

Run generate_orders.py first if data/experiment.db doesn't exist yet.
Run this with: python3 export_for_powerbi.py
"""
import csv
import os
import sqlite3

DB_PATH = os.path.join("data", "experiment.db")
OUT_DIR = "dashboard"

DAILY_QUERY = """
SELECT
    o.ship_date,
    o.line_id,
    l.treatment,
    o.period,
    COUNT(*)                                  AS orders,
    SUM(o.on_time)                            AS on_time_orders,
    CAST(SUM(o.on_time) AS REAL) / COUNT(*)   AS otd_rate
FROM orders o
JOIN lines l ON l.line_id = o.line_id
GROUP BY o.ship_date, o.line_id, l.treatment, o.period
ORDER BY o.ship_date, o.line_id;
"""

SUMMARY_QUERY = """
SELECT
    l.line_id,
    l.treatment,
    pre.pre_otd_rate    AS baseline_otd,
    post.post_otd_rate  AS post_otd,
    pre.pre_order_count,
    post.post_order_count
FROM lines l
JOIN (
    SELECT line_id, CAST(SUM(on_time) AS REAL) / COUNT(*) AS pre_otd_rate, COUNT(*) AS pre_order_count
    FROM orders WHERE period = 'pre' GROUP BY line_id
) pre ON pre.line_id = l.line_id
JOIN (
    SELECT line_id, CAST(SUM(on_time) AS REAL) / COUNT(*) AS post_otd_rate, COUNT(*) AS post_order_count
    FROM orders WHERE period = 'post' GROUP BY line_id
) post ON post.line_id = l.line_id
ORDER BY l.line_id;
"""


def export(cur, query, headers, out_path):
    cur.execute(query)
    rows = cur.fetchall()
    with open(out_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
    print(f"Wrote {len(rows):,} rows to {out_path}")


if not os.path.exists(DB_PATH):
    raise SystemExit(f"{DB_PATH} not found -- run `python3 generate_orders.py` first.")

os.makedirs(OUT_DIR, exist_ok=True)
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

export(
    cur,
    DAILY_QUERY,
    ["ship_date", "line_id", "treatment", "period", "orders", "on_time_orders", "otd_rate"],
    os.path.join(OUT_DIR, "daily_otd_by_line.csv"),
)
export(
    cur,
    SUMMARY_QUERY,
    ["line_id", "treatment", "baseline_otd", "post_otd", "pre_order_count", "post_order_count"],
    os.path.join(OUT_DIR, "line_summary.csv"),
)

conn.close()
