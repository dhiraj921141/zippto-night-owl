-- =============================================================================
-- Zippto Night Owl: Data Integrity & Reconciliation Validation Queries
-- =============================================================================

-- [V1] Row-count conservation: raw = unique + duplicates
SELECT
    (SELECT COUNT(*) FROM raw_orders) AS raw_rows,
    (SELECT COUNT(*) FROM orders_clean) AS clean_rows,
    (SELECT COUNT(*) FROM raw_orders) - (SELECT COUNT(DISTINCT TRIM(order_id)) FROM raw_orders) AS dupes_removed;

-- [V2] No duplicate order_id in delivered_orders
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_delivered_order_ids
FROM delivered_orders;

-- [V3] Zero unmatched refunds
SELECT COUNT(*) AS unmatched_refunds
FROM refunds_clean
WHERE original_created_at_ist IS NULL;

-- [V4] Zero row multiplication after joining refunds
SELECT
    (SELECT COUNT(*) FROM orders_clean WHERE status = 'DELIVERED') AS clean_delivered_orders,
    (SELECT COUNT(*) FROM delivered_orders) AS fact_delivered_orders;

-- [V5] Total post-launch refunded GMV matches between refunds_clean and delivered_orders
SELECT
    ROUND((SELECT SUM(refund_gmv_abs) FROM refunds_clean WHERE original_since_launch = TRUE), 2) AS refunds_clean_sum,
    ROUND((SELECT SUM(refunded_gmv) FROM delivered_orders WHERE since_launch = TRUE), 2) AS delivered_fact_refunds_sum;

-- [V6] Financial reconciliation: city-level vs store-level vs total night CM
WITH by_city AS (
    SELECT SUM(night_cm_after_store_cost) AS cm FROM (
        SELECT city, SUM(night_cm_after_store_cost) AS night_cm_after_store_cost
        FROM store_night_calendar GROUP BY city
    )
),
by_store AS (
    SELECT SUM(night_cm_after_store_cost) AS cm FROM (
        SELECT store_id, SUM(night_cm_after_store_cost) AS night_cm_after_store_cost
        FROM store_night_calendar GROUP BY store_id
    )
),
total_direct AS (
    SELECT
        SUM(net_revenue - rider_cost - packaging_cost)
        - (SELECT SUM(night_store_cost) FROM store_night_calendar) AS cm
    FROM delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
)
SELECT
    ROUND(by_city.cm, 2) AS city_level_cm,
    ROUND(by_store.cm, 2) AS store_level_cm,
    ROUND(total_direct.cm, 2) AS direct_total_cm
FROM by_city, by_store, total_direct;

-- [V7] Store-night calendar completeness (16 night-enabled stores x 56 nights = 896)
SELECT
    COUNT(*) AS total_store_nights,
    COUNT(DISTINCT store_id) AS night_stores,
    COUNT(DISTINCT night_date) AS nights,
    SUM(CASE WHEN is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_store_nights
FROM store_night_calendar;

-- [V8] Boundary check: night orders only in hours 0..3 and never before launch
SELECT
    SUM(CASE WHEN is_night AND hour_ist NOT IN (0, 1, 2, 3) THEN 1 ELSE 0 END) AS invalid_night_hours,
    SUM(CASE WHEN NOT is_night AND hour_ist IN (0, 1, 2, 3) THEN 1 ELSE 0 END) AS misclassified_day_hours,
    SUM(CASE WHEN is_night AND NOT since_launch THEN 1 ELSE 0 END) AS pre_launch_night_delivered
FROM delivered_orders;

-- [V9] Experiment denominator integrity: all 42,000 assigned users represented
SELECT
    COUNT(*) AS total_assigned_rows,
    COUNT(DISTINCT customer_id) AS distinct_assigned_users,
    SUM(CASE WHEN experiment_group = 'free_delivery' THEN 1 ELSE 0 END) AS free_delivery_users,
    SUM(CASE WHEN experiment_group = 'control' THEN 1 ELSE 0 END) AS control_users
FROM experiment_assignment;
