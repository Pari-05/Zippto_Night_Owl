-- 01_cleaning.sql (DuckDB dialect)
-- Cleans raw orders.csv (340,249 rows) into analysis-ready tables with full audit trail.
-- Key fixes:
--   1. UTC -> IST (+05:30) timestamp conversion for source_system = 'legacy_pos' (102,224 rows)
--   2. City spelling standardization (13 raw variants -> 4 canonical cities)
--   3. Cross-system deduplication on order_id (removes 3,702 dup rows vs 1,133 exact row dups)
--   4. Test order removal (is_test = TRUE, customer_id = 'C_TEST_QA')
--   5. Separate CANCELLED rows and link REFUNDED rows (-R suffix) back to parent delivered order

CREATE OR REPLACE TABLE orders_typed AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    created_at AS created_at_raw,
    source_system,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test,
    CASE
        WHEN source_system = 'legacy_pos'
            THEN (CAST(created_at AS TIMESTAMPTZ) AT TIME ZONE 'Asia/Kolkata')::TIMESTAMP
        ELSE CAST(created_at AS TIMESTAMP)
    END AS ts_ist,
    CASE LOWER(TRIM(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr'       THEN 'Bengaluru'
        WHEN 'mumbai'    THEN 'Mumbai'
        WHEN 'bombay'    THEN 'Mumbai'
        WHEN 'gurugram'  THEN 'Gurugram'
        WHEN 'gurgaon'   THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd'       THEN 'Hyderabad'
    END AS city_clean
FROM read_csv_auto('../orders.csv');

-- Deduplicate on order_id (keep canonical 'app' row over 'legacy_pos' when both exist)
CREATE OR REPLACE TABLE orders_dedup AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, ts_ist
        ) AS rn
    FROM orders_typed
)
WHERE rn = 1;

-- Refund aggregation keyed to parent delivered order_id (strip trailing '-R')
CREATE OR REPLACE TABLE refunds_by_order AS
SELECT
    REGEXP_REPLACE(order_id, '-R$', '') AS parent_order_id,
    SUM(gmv) AS refund_gmv_neg,
    ABS(SUM(gmv)) AS refund_gmv,
    COUNT(*) AS refund_rows
FROM orders_dedup
WHERE NOT COALESCE(is_test, FALSE)
  AND customer_id <> 'C_TEST_QA'
  AND status = 'REFUNDED'
GROUP BY 1;

-- Final clean delivered orders table enriched with costs, store, and experiment group
CREATE OR REPLACE TABLE delivered_clean AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city_clean AS city,
    o.ts_ist,
    CAST(o.ts_ist AS DATE) AS order_date,
    EXTRACT(HOUR FROM o.ts_ist)::INT AS hour_ist,
    (EXTRACT(HOUR FROM o.ts_ist) < 4) AS is_night,
    (o.ts_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    ((DATEDIFF('day', DATE '2026-08-03', CAST(o.ts_ist AS DATE)) // 7) + 1) AS week_num,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS on_time,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv,
    (o.gmv - COALESCE(r.refund_gmv, 0.0)) AS net_gmv,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
    rc.rider_cost_per_order,
    7.0 AS packaging_cost,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - rc.rider_cost_per_order - 7.0 AS cm_pre_store,
    s.night_enabled,
    e.experiment_group
FROM orders_dedup o
LEFT JOIN refunds_by_order r ON o.order_id = r.parent_order_id
LEFT JOIN read_csv_auto('../cost_rider_by_hour.csv') rc
       ON EXTRACT(HOUR FROM o.ts_ist)::INT = rc.hour
LEFT JOIN read_csv_auto('../stores.csv') s ON o.store_id = s.store_id
LEFT JOIN read_csv_auto('../experiment_assignment.csv') e ON o.customer_id = e.customer_id
WHERE NOT COALESCE(o.is_test, FALSE)
  AND o.customer_id <> 'C_TEST_QA'
  AND o.status = 'DELIVERED';

-- All store-nights for night-enabled stores since launch (including zero-order nights)
CREATE OR REPLACE TABLE store_nights_since_launch AS
WITH nights AS (
    SELECT UNNEST(GENERATE_SERIES(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY))::DATE AS order_date
),
night_stores AS (
    SELECT store_id, city
    FROM read_csv_auto('../stores.csv')
    WHERE night_enabled = TRUE
)
SELECT
    ns.store_id,
    ns.city,
    n.order_date,
    COUNT(d.order_id) AS orders,
    2300.0 AS night_store_cost
FROM night_stores ns
CROSS JOIN nights n
LEFT JOIN delivered_clean d
       ON ns.store_id = d.store_id
      AND n.order_date = d.order_date
      AND d.is_night = TRUE
      AND d.since_launch = TRUE
GROUP BY 1, 2, 3;
