-- =============================================================================
-- Zippto Night Owl: Reproducible Data Cleaning Pipeline (DuckDB SQL)
-- Source tables expected in DuckDB session:
--   raw_orders (loaded with all_varchar=true for timezone safety),
--   raw_customers, raw_stores, raw_riders,
--   raw_experiment_assignment, raw_cost_rider_by_hour,
--   cost_params (1-row table loaded from cost_sheet.json:
--                gross_margin_on_goods DOUBLE,
--                packaging_cost_per_order DOUBLE,
--                night_store_cost_per_store_per_night_inr DOUBLE)
-- Business constants:
--   Night window:   00:00 IST inclusive to 04:00 IST exclusive (hour_ist IN 0,1,2,3)
--   Launch cutoff:  2026-09-28 00:00:00 IST
--   Week 1 start:   2026-08-03
-- =============================================================================

-- Step 1: Standardize city names, safely parse & convert legacy_pos UTC timestamps
-- to IST (+330 min), and preserve app IST timestamps verbatim.
-- Uses TRY_CAST so malformed timestamps become NULL and are flagged in the audit.
-- Uses '-R[0-9]*$' to link both single ('O123-R') and multiple ('O123-R1', 'O123-R2')
-- legitimate refunds back to the original delivered order_id.
CREATE OR REPLACE TABLE orders_standardized AS
SELECT
    TRIM(order_id) AS order_id,
    REGEXP_REPLACE(TRIM(order_id), '-R[0-9]*$', '') AS base_order_id,
    TRIM(customer_id) AS customer_id,
    TRIM(store_id) AS store_id,
    TRIM(rider_id) AS rider_id,
    TRIM(city) AS city_raw,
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
        ELSE NULL
    END AS city,
    created_at AS created_at_raw,
    TRIM(source_system) AS source_system,
    CASE
        WHEN TRIM(source_system) = 'legacy_pos' THEN
            TRY_CAST(
                TRY_CAST(REPLACE(REPLACE(TRIM(created_at), 'T', ' '), 'Z', '') AS TIMESTAMP)
                + INTERVAL 330 MINUTE AS TIMESTAMP
            )
        WHEN TRIM(source_system) = 'app' THEN
            TRY_CAST(TRIM(created_at) AS TIMESTAMP)
        ELSE NULL
    END AS created_at_ist,
    UPPER(TRIM(status)) AS status,
    TRY_CAST(gmv AS DOUBLE) AS gmv,
    TRY_CAST(discount AS DOUBLE) AS discount,
    TRY_CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    NULLIF(TRIM(COALESCE(CAST(promo_code AS VARCHAR), '')), '') AS promo_code,
    TRY_CAST(promised_minutes AS INTEGER) AS promised_minutes,
    TRY_CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    TRY_CAST(is_test AS BOOLEAN) AS is_test
FROM raw_orders;

-- Step 2: Deduplicate on order_id after standardization.
-- Deterministic tie-break: prefer 'app' source_system over 'legacy_pos'.
-- Legitimate refund rows have distinct '-R' / '-R#' order_ids so they are retained.
CREATE OR REPLACE TABLE orders_dedup AS
WITH ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY
                CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
                created_at_ist,
                city_raw
        ) AS rn
    FROM orders_standardized
)
SELECT * EXCLUDE (rn)
FROM ranked
WHERE rn = 1;

-- Step 3: Exclude test/QA records (is_test = TRUE or customer_id = 'C_TEST_QA').
CREATE OR REPLACE TABLE orders_clean AS
SELECT
    *,
    CAST(created_at_ist AS DATE) AS order_date_ist,
    EXTRACT(HOUR FROM created_at_ist)::INTEGER AS hour_ist,
    (EXTRACT(HOUR FROM created_at_ist)::INTEGER >= 0 AND EXTRACT(HOUR FROM created_at_ist)::INTEGER < 4) AS is_night,
    CASE
        WHEN EXTRACT(HOUR FROM created_at_ist)::INTEGER < 4 THEN 'Night'
        ELSE 'Day'
    END AS day_part,
    (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    (DATE_TRUNC('week', CAST(created_at_ist AS DATE)))::DATE AS week_start_ist
FROM orders_dedup
WHERE COALESCE(is_test, FALSE) = FALSE
  AND UPPER(COALESCE(customer_id, '')) <> 'C_TEST_QA';

-- Step 4: Clean refunds table (negative GMV rows, status = 'REFUNDED').
-- Linked via base_order_id to the ORIGINAL delivered order so every refund
-- inherits the original order's date, hour, day/night flag, city, store, and customer.
CREATE OR REPLACE TABLE refunds_clean AS
SELECT
    r.order_id AS refund_order_id,
    r.base_order_id AS order_id,
    r.created_at_ist AS refund_created_at_ist,
    r.source_system AS refund_source_system,
    r.gmv AS refund_gmv_signed,
    ABS(r.gmv) AS refund_gmv_abs,
    d.city AS city,
    d.store_id AS store_id,
    d.customer_id AS customer_id,
    d.created_at_ist AS original_created_at_ist,
    d.order_date_ist AS original_order_date_ist,
    d.hour_ist AS original_hour_ist,
    d.is_night AS original_is_night,
    d.day_part AS original_day_part,
    d.since_launch AS original_since_launch
FROM orders_clean r
LEFT JOIN (
    SELECT * FROM orders_clean WHERE status = 'DELIVERED'
) d
    ON r.base_order_id = d.order_id
WHERE r.status = 'REFUNDED';

-- Step 5: Aggregate refunds to order_id level BEFORE joining to delivered orders
-- to guarantee zero row multiplication (handles multiple legitimate refunds per order).
CREATE OR REPLACE TABLE refunds_by_order AS
SELECT
    order_id,
    COUNT(*) AS refund_count,
    SUM(refund_gmv_abs) AS refunded_gmv
FROM refunds_clean
GROUP BY order_id;

-- Step 6: Analytical fact table for delivered orders (1 row per delivered order).
-- All configurable unit-economics parameters come from `cost_params` (cost_sheet.json).
CREATE OR REPLACE TABLE delivered_orders AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    s.night_enabled,
    o.created_at_ist,
    o.order_date_ist,
    o.week_start_ist,
    (CAST(FLOOR(DATEDIFF('day', DATE '2026-08-03', o.order_date_ist) / 7.0) AS INTEGER) + 1) AS week_number,
    o.hour_ist,
    o.is_night,
    o.day_part,
    o.since_launch,
    o.source_system,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
    COALESCE(r.refund_count, 0)::INTEGER AS refund_count,
    COALESCE(r.refunded_gmv, 0.0) AS refunded_gmv,
    (o.gmv - COALESCE(r.refunded_gmv, 0.0)) AS net_gmv,
    (cp.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
    CAST(cr.rider_cost_per_order AS DOUBLE) AS rider_cost,
    cp.packaging_cost_per_order AS packaging_cost,
    (cp.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee
        - CAST(cr.rider_cost_per_order AS DOUBLE) - cp.packaging_cost_per_order) AS cm_before_night_store,
    e.experiment_group,
    CAST(c.signup_date AS DATE) AS signup_date
FROM orders_clean o
CROSS JOIN cost_params cp
LEFT JOIN refunds_by_order r
    ON o.order_id = r.order_id
LEFT JOIN raw_stores s
    ON o.store_id = s.store_id
LEFT JOIN raw_cost_rider_by_hour cr
    ON o.hour_ist = CAST(cr.hour AS INTEGER)
LEFT JOIN raw_experiment_assignment e
    ON o.customer_id = e.customer_id
LEFT JOIN raw_customers c
    ON o.customer_id = c.customer_id
WHERE o.status = 'DELIVERED';

-- Step 7: Complete store-night calendar for all night-enabled stores since launch
-- through the final delivered order date (ensures zero-order store-nights are counted).
CREATE OR REPLACE TABLE store_night_calendar AS
WITH bounds AS (
    SELECT
        DATE '2026-09-28' AS launch_date,
        MAX(order_date_ist) AS max_date
    FROM delivered_orders
),
dates AS (
    SELECT CAST(UNNEST(GENERATE_SERIES(b.launch_date, b.max_date, INTERVAL 1 DAY)) AS DATE) AS night_date
    FROM bounds b
),
night_stores AS (
    SELECT
        TRIM(store_id) AS store_id,
        TRIM(city) AS city,
        CAST(night_enabled AS BOOLEAN) AS night_enabled
    FROM raw_stores
    WHERE CAST(night_enabled AS BOOLEAN) = TRUE
),
night_orders_agg AS (
    SELECT
        store_id,
        order_date_ist AS night_date,
        COUNT(*) AS night_orders,
        SUM(gmv) AS night_gmv,
        SUM(refunded_gmv) AS night_refunded_gmv,
        SUM(discount) AS night_discount,
        SUM(delivery_fee) AS night_delivery_fee,
        SUM(net_revenue) AS night_net_revenue,
        SUM(rider_cost) AS night_rider_cost,
        SUM(packaging_cost) AS night_packaging_cost,
        SUM(cm_before_night_store) AS night_cm_before_store_cost
    FROM delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY store_id, order_date_ist
)
SELECT
    ns.store_id,
    ns.city,
    d.night_date,
    COALESCE(a.night_orders, 0)::INTEGER AS night_orders,
    COALESCE(a.night_gmv, 0.0) AS night_gmv,
    COALESCE(a.night_refunded_gmv, 0.0) AS night_refunded_gmv,
    COALESCE(a.night_discount, 0.0) AS night_discount,
    COALESCE(a.night_delivery_fee, 0.0) AS night_delivery_fee,
    COALESCE(a.night_net_revenue, 0.0) AS night_net_revenue,
    COALESCE(a.night_rider_cost, 0.0) AS night_rider_cost,
    COALESCE(a.night_packaging_cost, 0.0) AS night_packaging_cost,
    COALESCE(a.night_cm_before_store_cost, 0.0) AS night_cm_before_store_cost,
    cp.night_store_cost_per_store_per_night_inr AS night_store_cost,
    (COALESCE(a.night_cm_before_store_cost, 0.0) - cp.night_store_cost_per_store_per_night_inr) AS night_cm_after_store_cost,
    (COALESCE(a.night_orders, 0) = 0) AS is_zero_order_store_night
FROM night_stores ns
CROSS JOIN dates d
CROSS JOIN cost_params cp
LEFT JOIN night_orders_agg a
    ON ns.store_id = a.store_id
   AND d.night_date = a.night_date
ORDER BY ns.city, ns.store_id, d.night_date;
