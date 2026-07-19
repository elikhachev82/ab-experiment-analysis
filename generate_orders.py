"""
Generates synthetic order-level data for the OTD alerting-dashboard
experiment and loads it into a SQLite database (data/experiment.db).

This is a lower layer than experiment_analysis.py: instead of directly
simulating one pre/post OTD rate per line, it generates individual order
records (one row per shipped order, with an on-time/late outcome) and lets
the *true* per-line OTD probability manifest through binomial sampling --
the same way real operational data would actually arrive. The SQL layer
(sql/queries.sql, run_from_sql.py) then rolls these order-level records back
up into the line-level pre/post rates that feed the statistical analysis.

Design mirrors experiment_analysis.py: 20 production lines, 10 treatment /
10 control, true effect = +4 percentage points OTD, baseline ~82% OTD, same
seed (42). This is a fresh simulation at order-level granularity though, so
the exact numbers won't match experiment_analysis.py's line-level draws --
that's expected: it's a different layer of the same experiment design, with
its own (binomial) sampling noise on top of the line-level noise.

Periods:
  pre  : 28 days before rollout, all lines still on the static weekly report
  post : 56 days after rollout, treatment lines get exception-based alerts

Run it with: python3 generate_orders.py
"""
import datetime
import os
import random
import sqlite3

random.seed(42)

N_PER_GROUP = 10
TRUE_EFFECT = 0.04
BASELINE_MEAN = 0.82
NOISE_SD = 0.035
PRE_DAYS = 28
POST_DAYS = 56
ORDERS_PER_DAY_MEAN = 30
ORDERS_PER_DAY_SD = 6

DB_PATH = os.path.join("data", "experiment.db")

# ---------------------------------------------------------------------------
# 1. Assign lines and their TRUE underlying OTD probabilities. Same structure
#    as experiment_analysis.py's baseline_otd/post_otd, but here it drives a
#    Bernoulli process per order instead of being reported directly.
# ---------------------------------------------------------------------------
lines = []
for i in range(N_PER_GROUP * 2):
    treatment = 1 if i < N_PER_GROUP else 0
    true_pre_prob = min(0.98, max(0.55, random.gauss(BASELINE_MEAN, 0.06)))
    true_post_prob = min(
        0.999,
        max(0.4, true_pre_prob + treatment * TRUE_EFFECT + random.gauss(0, NOISE_SD)),
    )
    lines.append(
        {
            "line_id": f"LINE-{i + 1:02d}",
            "treatment": treatment,
            "true_pre_prob": true_pre_prob,
            "true_post_prob": true_post_prob,
        }
    )
random.shuffle(lines)

# ---------------------------------------------------------------------------
# 2. Build the SQLite database.
# ---------------------------------------------------------------------------
os.makedirs("data", exist_ok=True)
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
cur.executescript(
    """
    DROP TABLE IF EXISTS orders;
    DROP TABLE IF EXISTS lines;

    CREATE TABLE lines (
        line_id   TEXT PRIMARY KEY,
        treatment INTEGER NOT NULL
    );

    CREATE TABLE orders (
        order_id  INTEGER PRIMARY KEY,
        line_id   TEXT NOT NULL,
        ship_date TEXT NOT NULL,
        period    TEXT NOT NULL CHECK (period IN ('pre', 'post')),
        on_time   INTEGER NOT NULL CHECK (on_time IN (0, 1)),
        FOREIGN KEY (line_id) REFERENCES lines(line_id)
    );
    """
)

for l in lines:
    cur.execute(
        "INSERT INTO lines (line_id, treatment) VALUES (?, ?)",
        (l["line_id"], l["treatment"]),
    )

start_date = datetime.date(2026, 1, 5)  # arbitrary anchor date (a Monday)
rollout_date = start_date + datetime.timedelta(days=PRE_DAYS)

order_id = 1
rows = []
for l in lines:
    for day_offset in range(PRE_DAYS):
        ship_date = start_date + datetime.timedelta(days=day_offset)
        n_orders = max(1, round(random.gauss(ORDERS_PER_DAY_MEAN, ORDERS_PER_DAY_SD)))
        for _ in range(n_orders):
            on_time = 1 if random.random() < l["true_pre_prob"] else 0
            rows.append((order_id, l["line_id"], ship_date.isoformat(), "pre", on_time))
            order_id += 1
    for day_offset in range(POST_DAYS):
        ship_date = rollout_date + datetime.timedelta(days=day_offset)
        n_orders = max(1, round(random.gauss(ORDERS_PER_DAY_MEAN, ORDERS_PER_DAY_SD)))
        for _ in range(n_orders):
            on_time = 1 if random.random() < l["true_post_prob"] else 0
            rows.append((order_id, l["line_id"], ship_date.isoformat(), "post", on_time))
            order_id += 1

cur.executemany(
    "INSERT INTO orders (order_id, line_id, ship_date, period, on_time) VALUES (?, ?, ?, ?, ?)",
    rows,
)
conn.commit()

print(
    f"Generated {len(rows):,} orders across {len(lines)} lines "
    f"({PRE_DAYS} pre-period days + {POST_DAYS} post-period days, "
    f"rollout date {rollout_date.isoformat()})."
)
print(f"Database written to {DB_PATH}")
conn.close()
