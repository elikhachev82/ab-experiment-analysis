-- Schema for the OTD alerting-dashboard experiment database
-- (data/experiment.db, built by generate_orders.py).
--
-- lines  : one row per production line, with its treatment assignment
-- orders : one row per shipped order, with an on-time/late outcome and
--          which period (pre-rollout / post-rollout) it belongs to

CREATE TABLE lines (
    line_id   TEXT PRIMARY KEY,
    treatment INTEGER NOT NULL  -- 1 = exception-based alerting, 0 = static weekly report
);

CREATE TABLE orders (
    order_id  INTEGER PRIMARY KEY,
    line_id   TEXT NOT NULL,
    ship_date TEXT NOT NULL,     -- ISO date, e.g. '2026-01-05'
    period    TEXT NOT NULL CHECK (period IN ('pre', 'post')),
    on_time   INTEGER NOT NULL CHECK (on_time IN (0, 1)),
    FOREIGN KEY (line_id) REFERENCES lines(line_id)
);

CREATE INDEX idx_orders_line_period ON orders(line_id, period);
CREATE INDEX idx_orders_ship_date ON orders(ship_date);
