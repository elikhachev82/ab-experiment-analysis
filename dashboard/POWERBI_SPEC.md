# Power BI dashboard spec

Build guide for a `.pbix` on top of this experiment's data. Data lives in two
CSVs exported from the SQL layer (`export_for_powerbi.py`); the daily file is
the primary import, so the rollups get computed as DAX measures inside Power
BI, the way a real dashboard would — not pre-aggregated in SQL and just
displayed.

## 1. Import

- `dashboard/daily_otd_by_line.csv` — **primary table**, one row per
  (line, day): `ship_date, line_id, treatment, period, orders, on_time_orders, otd_rate`
- `dashboard/line_summary.csv` — optional reference table, one row per line
  with pre/post already rolled up. Useful to eyeball numbers without
  building measures first; not required for the dashboard itself.

Set column types on import: `ship_date` → Date, `treatment` → Whole Number,
`period`/`line_id` → Text, `orders`/`on_time_orders` → Whole Number. Drop the
`otd_rate` column from the daily table on import (or just ignore it) — it
gets recomputed properly via DAX measures below so numerator/denominator
stay correct when you slice and filter.

## 2. Calculated column

On `daily_otd_by_line`:

```
Arm = IF(daily_otd_by_line[treatment] = 1, "Treatment (Alerting)", "Control (Static Report)")
```

## 3. DAX measures

```
Total Orders        = SUM(daily_otd_by_line[orders])
On-Time Orders       = SUM(daily_otd_by_line[on_time_orders])
OTD Rate             = DIVIDE([On-Time Orders], [Total Orders])

Pre OTD Rate         = CALCULATE([OTD Rate], daily_otd_by_line[period] = "pre")
Post OTD Rate        = CALCULATE([OTD Rate], daily_otd_by_line[period] = "post")
Lift (pp)            = ([Post OTD Rate] - [Pre OTD Rate]) * 100

Treatment Post OTD   = CALCULATE([OTD Rate], daily_otd_by_line[period] = "post", daily_otd_by_line[treatment] = 1)
Control Post OTD     = CALCULATE([OTD Rate], daily_otd_by_line[period] = "post", daily_otd_by_line[treatment] = 0)
Arm Lift (pp)        = ([Treatment Post OTD] - [Control Post OTD]) * 100
```

`Arm Lift (pp)` is the headline number — it should land close to the
covariate-adjusted effect from `run_from_sql.py` (a few points off is
expected: Power BI's version here is a simple group difference, not the
covariate-adjusted regression estimate).

## 4. Pages

**Page 1 — Overview**
- Four KPI cards: `Pre OTD Rate`, `Treatment Post OTD`, `Control Post OTD`, `Arm Lift (pp)`
- Line chart: `OTD Rate` (Y) by `ship_date` (X), split by `Arm` (legend).
  Add a constant/reference line at the rollout date (2026-02-02) via the
  Analytics pane, or drop a text box annotation there — this is the visual
  that tells the story at a glance: two lines tracking together pre-rollout,
  diverging after.
- Slicers: `Arm`, `period`

**Page 2 — Line-level detail**
- Table or matrix (source: `line_summary.csv`, or a matrix over the daily
  table grouped by `line_id`): `line_id`, `Arm`, pre OTD, post OTD, lift,
  order counts.
- Conditional formatting (color scale) on the lift column.
- Bar chart: post-period OTD rate by `line_id`, colored by `Arm`, sorted
  descending — makes it obvious the effect isn't uniform across lines.

**Page 3 — Methodology / caveats**
- Text box covering: cluster-randomized by production line (10/10), pre-period
  OTD as covariate, n=10/group.
- Explicitly note Power BI is doing descriptive aggregation here, not the
  inferential test — significance, the covariate-adjusted regression, and
  the power/MDE check are computed in Python (`stats_lib.py`,
  `run_from_sql.py`) because DAX isn't the right tool for a t-test or a
  minimum-detectable-effect calculation. Naming that boundary explicitly is
  itself a good interview point: knowing which tool does which job.

## 5. Save

Save the `.pbix` in `dashboard/`. It won't be committed to git (binary,
and Power BI files don't diff meaningfully) — the CSVs and this spec are
what's version-controlled; the `.pbix` is a local build artifact you can
regenerate from them at any time.
