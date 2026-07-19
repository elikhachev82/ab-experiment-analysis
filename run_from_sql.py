"""
Reads the line-level pre/post OTD summary out of data/experiment.db (built
by generate_orders.py, query #3 in sql/queries.sql) and runs the exact same
statistical analysis as experiment_analysis.py -- naive Welch's t-test,
covariate-adjusted regression, MDE/power check -- but sourced from a SQL
rollup of individual order records instead of a hand-built dict.

This is the piece that maps onto a real pipeline: raw transactional data ->
SQL aggregation -> Python statistical layer -> (Power BI for visualization,
see dashboard/POWERBI_SPEC.md).

Run generate_orders.py first if data/experiment.db doesn't exist yet.
Run this with: python3 run_from_sql.py
"""
import os
import sqlite3
import statistics as pystats

from stats_lib import minimum_detectable_effect, ols_multiple, std, welch_t_test

DB_PATH = os.path.join("data", "experiment.db")

COMBINED_QUERY = """
SELECT
    l.line_id,
    l.treatment,
    pre.pre_otd_rate    AS baseline_otd,
    post.post_otd_rate  AS post_otd
FROM lines l
JOIN (
    SELECT line_id, CAST(SUM(on_time) AS REAL) / COUNT(*) AS pre_otd_rate
    FROM orders WHERE period = 'pre' GROUP BY line_id
) pre ON pre.line_id = l.line_id
JOIN (
    SELECT line_id, CAST(SUM(on_time) AS REAL) / COUNT(*) AS post_otd_rate
    FROM orders WHERE period = 'post' GROUP BY line_id
) post ON post.line_id = l.line_id
ORDER BY l.line_id;
"""

if not os.path.exists(DB_PATH):
    raise SystemExit(f"{DB_PATH} not found -- run `python3 generate_orders.py` first.")

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.execute(COMBINED_QUERY)
rows = cur.fetchall()
conn.close()

lines = [
    {"line_id": r[0], "treatment": r[1], "baseline_otd": r[2], "post_otd": r[3]}
    for r in rows
]

treatment_group = [l for l in lines if l["treatment"] == 1]
control_group = [l for l in lines if l["treatment"] == 0]

print("=" * 72)
print("DATA SOURCE: SQL rollup of order-level records (data/experiment.db)")
print("=" * 72)
print(f"  Lines loaded: {len(lines)} ({len(treatment_group)} treatment / {len(control_group)} control)")

# ---------------------------------------------------------------------------
# Naive analysis (same as experiment_analysis.py, sourced from SQL now)
# ---------------------------------------------------------------------------
post_treatment = [l["post_otd"] for l in treatment_group]
post_control = [l["post_otd"] for l in control_group]

naive_result = welch_t_test(post_treatment, post_control)

print()
print("=" * 72)
print("NAIVE ANALYSIS: Welch's two-sample t-test on raw post-period OTD")
print("=" * 72)
print(f"  Mean OTD, treatment : {naive_result['mean_a']:.4f}")
print(f"  Mean OTD, control   : {naive_result['mean_b']:.4f}")
print(f"  Estimated effect    : {naive_result['diff']:+.4f} ({naive_result['diff'] * 100:+.2f} pp)")
print(f"  t-statistic         : {naive_result['t_stat']:.3f}")
print(f"  degrees of freedom  : {naive_result['df']:.2f}")
print(f"  p-value (two-sided) : {naive_result['p_value']:.4f}")
print(f"  Significant at 0.05?: {'YES' if naive_result['p_value'] < 0.05 else 'NO'}")

# ---------------------------------------------------------------------------
# Covariate-adjusted analysis
# ---------------------------------------------------------------------------
y = [l["post_otd"] for l in lines]
X = [[l["treatment"], l["baseline_otd"]] for l in lines]
adjusted = ols_multiple(y, X)
treatment_coef = adjusted["coefficients"][0]
baseline_coef = adjusted["coefficients"][1]

resid_sd_adjusted = pystats.pstdev(adjusted["residuals"])
resid_sd_naive = pystats.pstdev(
    [p - naive_result["mean_a"] for p in post_treatment]
    + [p - naive_result["mean_b"] for p in post_control]
)
variance_reduction = 1 - (resid_sd_adjusted / resid_sd_naive) ** 2

print()
print("=" * 72)
print("COVARIATE-ADJUSTED ANALYSIS (regression on baseline OTD)")
print("=" * 72)
print(f"  Treatment effect (b1) : {treatment_coef:+.4f} ({treatment_coef * 100:+.2f} pp)")
print(f"  Baseline coefficient  : {baseline_coef:+.4f}")
print(f"  Variance reduction from covariate adjustment: {variance_reduction * 100:.1f}%")

# ---------------------------------------------------------------------------
# Power check
# ---------------------------------------------------------------------------
pooled_sd = std(post_treatment + post_control)
mde = minimum_detectable_effect(pooled_sd, len(treatment_group), alpha=0.05, power=0.8)

print()
print("=" * 72)
print("POWER CHECK")
print("=" * 72)
print(f"  Pooled SD (post-period OTD): {pooled_sd:.4f}")
print(f"  MDE at this sample size    : {mde * 100:.2f} percentage points")

print()
print("=" * 72)
print("NOTE")
print("=" * 72)
print(
    "  This run's line-level OTD rates come from aggregating individual order\n"
    "  records via SQL, not from experiment_analysis.py's direct line-level\n"
    "  simulation -- so exact figures differ slightly (order-level binomial\n"
    "  sampling adds its own noise on top of the line-level noise). Same\n"
    "  underlying design, same conclusion: naive test can look significant at\n"
    "  n=10/group while still being underpowered for the true effect size."
)
