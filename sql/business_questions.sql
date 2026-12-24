-- =============================================================================
-- Zippto Night Owl: Executable DuckDB SQL for All 12 Mandatory Questions
-- Tables expected (loaded from data/processed/*.parquet + raw_orders):
--   raw_orders, orders_standardized, delivered_orders, refunds_clean,
--   store_night_calendar, experiment_assignment, cost_rider_by_hour, stores
-- Definitions:
--   Night = 00:00 IST inclusive to 04:00 IST exclusive (is_night = TRUE)
--   Since launch = placed on or after 2026-09-28 00:00:00 IST (since_launch = TRUE)
--   Cleaned data = deduplicated, test-excluded, city-standardized, IST timestamps
--   Refunds = separate negative rows ('<order_id>-R') linked to original order_id
-- =============================================================================

-- [Q1] How many delivered orders are there after cleaning (all 16 weeks)?
SELECT
    COUNT(*) AS delivered_orders_all_16_weeks
FROM delivered_orders;

-- [Q2] What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
SELECT
    RANK() OVER (ORDER BY SUM(gmv) - SUM(refunded_gmv) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv) - SUM(refunded_gmv), 2) AS net_gmv_inr
FROM delivered_orders
WHERE since_launch = TRUE
GROUP BY city
ORDER BY city_rank;

-- [Q3] What share of orders since launch are night orders (%)?
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_share_pct
FROM delivered_orders
WHERE since_launch = TRUE;

-- [Q4] What is the average order value (GMV) of night orders and of day orders since launch?
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS total_gmv_inr,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr
FROM delivered_orders
WHERE since_launch = TRUE
GROUP BY day_part
ORDER BY day_part DESC;

-- [Q5] What is the on-time % (delivered within promised minutes) for night and day orders since launch?
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_minutes,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_minutes
FROM delivered_orders
WHERE since_launch = TRUE
GROUP BY day_part
ORDER BY day_part DESC;

-- [Q6] What is the contribution margin per order for night and day orders since launch
-- (net revenue after discounts, minus rider cost, packaging and night store cost,
-- including store-nights with no orders)?
WITH order_econ AS (
    SELECT
        day_part,
        COUNT(*) AS delivered_orders,
        SUM(gmv) AS gross_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost
    FROM delivered_orders
    WHERE since_launch = TRUE
    GROUP BY day_part
),
store_cost AS (
    SELECT
        'Night' AS day_part,
        SUM(night_store_cost) AS total_night_store_cost,
        COUNT(*) AS total_store_nights,
        SUM(CASE WHEN is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM store_night_calendar
)
SELECT
    o.day_part,
    o.delivered_orders,
    ROUND(o.gross_gmv, 2) AS gross_gmv_inr,
    ROUND(o.total_discount, 2) AS total_discount_inr,
    ROUND(o.total_delivery_fee, 2) AS total_delivery_fee_inr,
    ROUND(o.total_net_revenue, 2) AS net_revenue_inr,
    ROUND(o.total_rider_cost, 2) AS rider_cost_inr,
    ROUND(o.total_packaging_cost, 2) AS packaging_cost_inr,
    ROUND(COALESCE(s.total_night_store_cost, 0.0), 2) AS night_store_cost_inr,
    COALESCE(s.total_store_nights, 0) AS store_nights,
    COALESCE(s.zero_order_store_nights, 0) AS zero_order_store_nights,
    ROUND(
        o.total_net_revenue
        - o.total_rider_cost
        - o.total_packaging_cost
        - COALESCE(s.total_night_store_cost, 0.0),
        2
    ) AS total_contribution_margin_inr,
    ROUND(
        (
            o.total_net_revenue
            - o.total_rider_cost
            - o.total_packaging_cost
            - COALESCE(s.total_night_store_cost, 0.0)
        ) / o.delivered_orders,
        2
    ) AS cm_per_order_inr
FROM order_econ o
LEFT JOIN store_cost s
    ON o.day_part = s.day_part
ORDER BY o.day_part DESC;

-- [Q7] Which city has the most negative contribution margin per night order?
WITH city_night_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(gmv) AS gross_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY city
),
city_store_cost AS (
    SELECT
        city,
        COUNT(*) AS store_nights,
        SUM(night_store_cost) AS night_store_cost
    FROM store_night_calendar
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    s.store_nights,
    ROUND(o.net_revenue, 2) AS net_revenue_inr,
    ROUND(o.rider_cost, 2) AS rider_cost_inr,
    ROUND(o.packaging_cost, 2) AS packaging_cost_inr,
    ROUND(s.night_store_cost, 2) AS night_store_cost_inr,
    ROUND(o.net_revenue - o.rider_cost - o.packaging_cost - s.night_store_cost, 2) AS total_night_cm_inr,
    ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - s.night_store_cost) / o.night_orders, 2) AS cm_per_night_order_inr
FROM city_night_orders o
JOIN city_store_cost s
    ON o.city = s.city
ORDER BY cm_per_night_order_inr ASC;

-- [Q8] What is the night repeat rate: of customers with at least one night order since launch,
-- what % placed 2 or more?
WITH customer_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM customer_night_orders;

-- [Q9] What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch?
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN refund_count > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refunded_gmv), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(refunded_gmv) / SUM(gmv), 4) AS refund_rate_pct
FROM delivered_orders
WHERE since_launch = TRUE
GROUP BY day_part
ORDER BY day_part DESC;

-- [Q10] How many duplicate order rows did you remove?
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT TRIM(order_id)) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT TRIM(order_id)) AS duplicate_order_rows_removed
FROM raw_orders;

-- [Q11] How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS total_raw_rows,
    SUM(CASE WHEN TRIM(source_system) = 'legacy_pos' THEN 1 ELSE 0 END) AS utc_stamped_raw_rows,
    SUM(CASE WHEN TRIM(source_system) = 'app' THEN 1 ELSE 0 END) AS ist_stamped_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN TRIM(source_system) = 'legacy_pos' THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders;

-- [Q12] Experiment: how many night orders per assigned user did the free-delivery group
-- and the control group place since launch, and what is the % lift?
WITH assigned AS (
    SELECT
        TRIM(customer_id) AS customer_id,
        TRIM(experiment_group) AS experiment_group
    FROM experiment_assignment
),
user_night_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM delivered_orders
    WHERE since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
),
group_summary AS (
    SELECT
        a.experiment_group,
        COUNT(*) AS assigned_users,
        COALESCE(SUM(u.night_orders), 0) AS total_night_orders,
        COALESCE(SUM(u.night_orders), 0)::DOUBLE / NULLIF(COUNT(*), 0) AS night_orders_per_assigned_user,
        SUM(CASE WHEN COALESCE(u.night_orders, 0) > 0 THEN 1 ELSE 0 END) AS active_night_users
    FROM assigned a
    LEFT JOIN user_night_orders u
        ON a.customer_id = u.customer_id
    GROUP BY a.experiment_group
)
SELECT
    g.experiment_group,
    g.assigned_users,
    g.active_night_users,
    g.total_night_orders,
    ROUND(g.night_orders_per_assigned_user, 6) AS night_orders_per_assigned_user,
    ROUND(
        CASE
            WHEN MAX(CASE WHEN g.experiment_group = 'control' THEN g.night_orders_per_assigned_user END) OVER () > 0
            THEN 100.0 * (
                g.night_orders_per_assigned_user
                - MAX(CASE WHEN g.experiment_group = 'control' THEN g.night_orders_per_assigned_user END) OVER ()
            ) / MAX(CASE WHEN g.experiment_group = 'control' THEN g.night_orders_per_assigned_user END) OVER ()
            ELSE NULL
        END,
        2
    ) AS lift_vs_control_pct
FROM group_summary g
ORDER BY g.experiment_group DESC;
