# Project 4: Controlled Experiment on a Real Business Lever

**GitHub:** https://github.com/elikhachev82/ab-experiment-analysis

## The business scenario
Does an exception-based alerting dashboard (flags at-risk orders proactively)
improve on-time delivery (OTD) vs. the standard static weekly report? This
extends the real operations dashboard already on the resume into a
next-iteration test of a specific change.

**Design**: cluster-randomized at the production-line level (you can't
randomize individual orders within a line without contaminating both arms),
10 lines to treatment, 10 to control, with each line's pre-period OTD rate
captured as a covariate.

## What was actually built
- **`stats_lib.py`** — a small statistics library built from first
  principles: Welch's t-test, a Student's t-distribution CDF via the
  regularized incomplete beta function (Numerical Recipes' algorithm, since
  scipy isn't installable in this sandbox), multiple linear regression via
  the normal equations solved with Gauss-Jordan elimination, and a
  minimum-detectable-effect calculator. **Validated** against known critical
  values: t=2.228 at df=10 gives p=0.0500 (the textbook value), t=1.96 at
  very high df converges to 0.0500 (matching the normal approximation).
- **`experiment_analysis.py`** — simulates the experiment with a known true
  effect (+4 percentage points) baked in, then runs three analyses on it:
  a naive two-sample t-test, a covariate-adjusted regression (CUPED-style),
  and a minimum-detectable-effect / power check.
- **`generate_orders.py` + `sql/`** — a lower layer: instead of one pre/post
  OTD rate per line, generates individual order-level records (~50K orders,
  20 lines, 28 pre-period days + 56 post-period days) into a SQLite database
  (`data/experiment.db`), with the true per-line OTD probability manifesting
  through binomial sampling — the way real operational data would arrive.
  `sql/queries.sql` rolls this back up to line-level pre/post rates.
- **`run_from_sql.py`** — reads that SQL rollup and feeds it into the same
  `stats_lib` functions as `experiment_analysis.py`. Same design, same
  conclusion, sourced from a SQL aggregation of raw records instead of a
  hand-built dict — this is the piece that maps onto a real pipeline:
  raw data → SQL → Python stats → BI visualization.
- **`export_for_powerbi.py` + `dashboard/`** — exports the daily and
  line-level rollups as CSVs for Power BI, plus `dashboard/POWERBI_SPEC.md`,
  a full build spec (data model, DAX measures, pages) for a dashboard on top
  of this data — the closer analogue to the actual on-the-job tool.
- **`dashboard/ab_experiment_dashboard.pbix`** (not in git — Power BI files
  are binary and don't diff meaningfully; regenerate from the CSVs + spec
  above) — three pages built from the exported CSVs: an Overview page (KPI
  cards for pre/post OTD and the arm lift, a daily OTD trend line by arm
  with the rollout date marked, split by an `Arm` slicer), a Line Detail
  page (per-line pre/post table plus a bar chart showing the effect isn't
  uniform across lines — one control line, chronically weak both pre and
  post, is a good example of why the covariate adjustment matters), and a
  Methodology page documenting the design and explicitly noting that
  inferential statistics live in the Python layer, not in DAX. The DAX
  `Arm Lift (pp)` measure (a raw, unweighted group difference) landed at
  +7.32pp — close to the naive Python t-test's +7.30pp, as expected, and
  distinct from the covariate-adjusted regression's +8.18pp, which only
  exists in the Python layer.

## Run it
```
python3 experiment_analysis.py   # pure-Python simulation + analysis

python3 generate_orders.py       # builds data/experiment.db from scratch
python3 run_from_sql.py          # same analysis, sourced from SQL
python3 export_for_powerbi.py    # writes dashboard/*.csv for Power BI import
```

## What the output actually shows (from a real run, seed=42)
```
NAIVE ANALYSIS: t-stat=2.332, df=16.68, p=0.0325 -- significant at 0.05
COVARIATE-ADJUSTED: treatment effect +6.03pp, 69.6% variance reduction vs. naive
POWER CHECK: MDE at n=10/group is 7.58pp, but true simulated effect is only 4pp
             -> flagged as underpowered by the script itself
```
The naive test happened to reach significance in this particular random draw, 
but the power check honestly flags that at n=10/group the study is *underpowered*
to reliably detect an effect the size that was actually simulated. That's
the real lesson of the project — a significant p-value on an underpowered
design is still not something to trust blindly, and the covariate-adjusted
model (which cut residual variance by 70%) is the tool that would let you
actually detect a real effect at this sample size.

