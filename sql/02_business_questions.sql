-- 02_business_questions.sql (DuckDB dialect)
-- Exact queries for all 12 Zippto Night Owl business questions.
-- Prerequisite: run 01_cleaning.sql first.

-- Q1. How many delivered orders are there after cleaning (all 16 weeks)?
-- Answer: 316,981
SELECT COUNT(*) AS clean_delivered_orders
FROM delivered_clean;

-- Q2. What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
-- Answer: 1) Bengaluru 32,123,771.74 | 2) Mumbai 29,164,027.49 | 3) Gurugram 17,017,372.66 | 4) Hyderabad 16,815,852.52
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv
FROM delivered_clean
WHERE since_launch
GROUP BY city
ORDER BY city_rank;

-- Q3. What share of orders since launch are night orders (%)?
-- Answer: 16.89% (29,343 of 173,726)
SELECT
    COUNT(*) FILTER (WHERE is_night) AS night_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 2) AS night_share_pct
FROM delivered_clean
WHERE since_launch;

-- Q4. What is the average order value (GMV) of night orders and of day orders since launch?
-- Answer: Night = INR 475.08 | Day = INR 575.30
SELECT
    CASE WHEN is_night THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS period,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_inr
FROM delivered_clean
WHERE since_launch
GROUP BY 1;

-- Q5. What is the on-time % (delivered within promised minutes) for night and day orders since launch?
-- Answer: Night = 80.31% | Day = 66.58%
SELECT
    CASE WHEN is_night THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS period,
    ROUND(100.0 * AVG(CASE WHEN on_time THEN 1 ELSE 0 END), 2) AS on_time_pct
FROM delivered_clean
WHERE since_launch
GROUP BY 1;

-- Q6. Contribution margin per order for night and day orders since launch
--     (incl. night store cost across all store-nights, even zero-order nights).
-- Answer: Night = -INR 21.52 | Day = +INR 97.17
WITH night_fixed AS (
    SELECT SUM(night_store_cost) AS total_night_store_cost
    FROM store_nights_since_launch
)
SELECT
    CASE WHEN d.is_night THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS period,
    COUNT(*) AS orders,
    ROUND(SUM(d.cm_pre_store) / COUNT(*), 2) AS cm_pre_store_per_order,
    ROUND(
        CASE WHEN d.is_night THEN (SELECT total_night_store_cost FROM night_fixed) ELSE 0.0 END
        / COUNT(*),
        2
    ) AS store_cost_per_order,
    ROUND(
        (SUM(d.cm_pre_store) - CASE WHEN d.is_night THEN (SELECT total_night_store_cost FROM night_fixed) ELSE 0.0 END)
        / COUNT(*),
        2
    ) AS cm_per_order
FROM delivered_clean d
WHERE d.since_launch
GROUP BY d.is_night;

-- Q7. Which city has the most negative contribution margin per night order?
-- Answer: Hyderabad (-INR 52.14 per night order)
WITH city_fixed AS (
    SELECT city, SUM(night_store_cost) AS night_store_cost
    FROM store_nights_since_launch
    GROUP BY city
)
SELECT
    d.city,
    COUNT(*) AS night_orders,
    ROUND(SUM(d.cm_pre_store) / COUNT(*), 2) AS cm_pre_store_per_order,
    ROUND(cf.night_store_cost / COUNT(*), 2) AS store_cost_per_order,
    ROUND((SUM(d.cm_pre_store) - cf.night_store_cost) / COUNT(*), 2) AS cm_per_night_order
FROM delivered_clean d
JOIN city_fixed cf ON d.city = cf.city
WHERE d.since_launch AND d.is_night
GROUP BY d.city, cf.night_store_cost
ORDER BY cm_per_night_order ASC;

-- Q8. Night repeat rate: of customers with >= 1 night order since launch, what % placed >= 2?
-- Answer: 85.72% (7,687 of 8,968 customers)
WITH per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM delivered_clean
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
    COUNT(*) AS total_night_customers,
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 2) AS night_repeat_rate_pct
FROM per_customer;

-- Q9. Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
-- Answer: Night = 2.72% | Day = 1.81%
SELECT
    CASE WHEN is_night THEN 'Night (00-04 IST)' ELSE 'Day (04-24 IST)' END AS period,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM delivered_clean
WHERE since_launch
GROUP BY 1;

-- Q10. How many duplicate order rows did you remove?
-- Answer: 3,702 (by order_id; only 1,133 are exact full-row duplicates)
SELECT
    (SELECT COUNT(*) FROM orders_typed) - (SELECT COUNT(*) FROM orders_dedup) AS duplicate_rows_removed;

-- Q11. How many raw rows have timestamps stamped in UTC?
-- Answer: 102,224 (all source_system = 'legacy_pos')
SELECT COUNT(*) AS raw_utc_rows
FROM orders_typed
WHERE source_system = 'legacy_pos';

-- Q12. Experiment: night orders per assigned user (free_delivery vs control) since launch, and % lift.
-- Answer: free_delivery = 0.7467 | control = 0.6501 | lift = +14.85%
WITH user_night AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COUNT(d.order_id) AS night_orders
    FROM read_csv_auto('../experiment_assignment.csv') e
    LEFT JOIN delivered_clean d
           ON e.customer_id = d.customer_id
          AND d.since_launch = TRUE
          AND d.is_night = TRUE
    GROUP BY 1, 2
),
arm_stats AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        AVG(night_orders) AS night_orders_per_user
    FROM user_night
    GROUP BY 1
)
SELECT
    *,
    ROUND(
        100.0 * (
            MAX(CASE WHEN experiment_group = 'free_delivery' THEN night_orders_per_user END) OVER ()
            / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
            - 1.0
        ),
        2
    ) AS lift_pct_free_vs_control
FROM arm_stats
ORDER BY experiment_group DESC;
