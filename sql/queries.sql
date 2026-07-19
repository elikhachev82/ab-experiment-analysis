-- Analysis queries for the OTD alerting-dashboard experiment.
-- Run against data/experiment.db (SQLite), built by generate_orders.py.

-- ============================================================
-- 1. Pre-period OTD rate per line (this becomes the covariate)
-- ============================================================
SELECT
    line_id,
    COUNT(*)                                AS pre_order_count,
    SUM(on_time)                            AS pre_on_time_count,
    CAST(SUM(on_time) AS REAL) / COUNT(*)   AS pre_otd_rate
FROM orders
WHERE period = 'pre'
GROUP BY line_id
ORDER BY line_id;

-- ============================================================
-- 2. Post-period OTD rate per line (this becomes the outcome)
-- ============================================================
SELECT
    line_id,
    COUNT(*)                                AS post_order_count,
    SUM(on_time)                            AS post_on_time_count,
    CAST(SUM(on_time) AS REAL) / COUNT(*)   AS post_otd_rate
FROM orders
WHERE period = 'post'
GROUP BY line_id
ORDER BY line_id;

-- ============================================================
-- 3. Analysis-ready view: one row per line, joined to treatment
--    assignment, with both pre and post OTD rates. This is exactly the
--    shape the experiment analysis needs -- run_from_sql.py reads this
--    query's output straight into stats_lib's welch_t_test/ols_multiple.
-- ============================================================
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

-- ============================================================
-- 4. Daily rollup by line (feeds the Power BI trend chart and the
--    dashboard/daily_otd_by_line.csv export -- this is the grain Power BI
--    imports directly, so DAX measures do the aggregation, not SQL).
-- ============================================================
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
