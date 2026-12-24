# Zippto Night Owl – Comprehensive Business Analysis Report

**India AI Open Round 2 – Data Analyst (Gen AI)**  
**Analysis Period:** 2026-08-03 – 2026-11-22 (16 weeks; Night launched 28 September 2026)  
**Source of Truth:** Reproducible DuckDB SQL pipeline (`cost_sheet.json` parameterized via `cost_params` table) over untouched raw datasets.

---

## 1. Executive Summary
Zippto launched late-night delivery (00:00–04:00 IST) on 28 September 2026 across 16 of its 28 dark stores in Bengaluru, Mumbai, Gurugram, and Hyderabad. Across 56 post-launch nights, Night Owl delivered **29,343 orders (16.89% of post-launch volume)** with **85.72%** repeat rate. Under current operations, night delivery generates **-₹631,513.43 total contribution margin (-₹21.52/order)** vs. Day's **+₹14,030,313.76 (+₹97.17/order)**.

All four cities currently post negative aggregate night contribution margin. The free-delivery experiment produced a statistically significant **+14.85% relative lift** in night orders/assigned user (Delta-method 95% CI [+9.99%, +19.72%], *p* = 1.66e-10) with no statistically significant evidence of day-order cannibalization (*p* = 0.275), but reduced variable CM per assigned user by **-31.0%** (₹27.82 vs. ₹40.30, *p* = 5.50e-48). Management should **continue selectively with modifications**, pilot fee/MOV fixes in Bengaluru and Mumbai, evaluate Hyderabad and Gurugram for night-store consolidation (**potential avoidable fixed-cost savings: ₹9,200/night or ₹515,200 over 56 nights**), and expand only after achieving sustainable positive contribution margins.

---

## 2. Business Problem
Determine whether Zippto's night delivery is financially sustainable, how customer behavior and delivery SLA differ between day and night, whether the free-delivery experiment drives profitable growth, and what concrete actions the CFO should take.

---

## 3. Dataset Overview & 4. Data Dictionary
| Table | Rows | Columns | Primary Key / Notes |
|---|---:|---:|---|
| `orders.csv` (raw) | 340,249 | 15 | `order_id`; refunds use `<order_id>-R` suffix |
| `customers.csv` | 42,000 | 3 | `customer_id` (PK), `city`, `signup_date` |
| `stores.csv` | 28 | 3 | `store_id` (PK); 16 `night_enabled = True` (4/city) |
| `riders.csv` | 240 | 2 | `rider_id` (PK), `city` (60/city) |
| `experiment_assignment.csv` | 42,000 | 3 | `customer_id` (PK, 1:1 with `customers.csv`, assigned 2026-09-28) |
| `cost_rider_by_hour.csv` | 24 | 2 | `hour`: 0–3 ₹58, 4–5 & 22–23 ₹42, 6–21 ₹34 |
| `cost_sheet.json` | — | 3 params | 22% gross margin, ₹7 packaging/order, ₹2,300/store-night |

---

## 5. Cleaning Methodology & 6. Data Quality Audit
All raw files remain unmodified. `raw_orders` is ingested with `all_varchar=true` and parsed with `TRY_CAST` in DuckDB so host OS time zones never corrupt mixed UTC/IST timestamps.

| Audit Check | Value |
|---|---:|
| Raw `orders.csv` rows | 340,249 |
| UTC-stamped raw rows (`legacy_pos`, converted +05:30 to IST) | 102,224 (30.04%) |
| Exact byte-level duplicates removed | 1,133 |
| Cross-system / city-variant duplicates removed | 2,569 |
| **Total duplicate rows removed (Q10)** | **3,702** |
| Conflicting duplicate `order_id`s | 0 |
| QA test rows removed after dedup (`C_TEST_QA`) | 900 (917 raw) |
| Cancelled orders excluded | 8,661 |
| Refund rows identified (`-R` / `-R#`, exact +6h lag) | 10,005 (unmatched: 0, multi-refund orders: 0) |
| Unmapped cities / unparsed timestamps / unexpected statuses | 0 / 0 / 0 |
| Invalid GMV / discount / fee / delivered_minutes | 0 / 0 / 0 / 0 |
| Missing rider cost / store / rider / customer / exp FKs | 0 / 0 / 0 / 0 / 0 |
| **Final Cleaned Delivered Orders (Q1)** | **316,981** |

---

## 7. Business Metric Definitions
- **Night:** `00:00 IST` inclusive to `04:00 IST` exclusive. **Day:** all other hours (actual operating day: 06:00–23:59 IST).
- **Since launch:** `created_at_ist >= 2026-09-28 00:00:00 IST` (56 nights).
- **Net GMV:** Original delivered GMV − Refunded GMV (attributed to original delivered order timestamp & city).
- **AOV:** Total original delivered GMV / Delivered order count.
- **Official On-Time %:** `delivered_minutes <= promised_minutes` (Night: 15 min; Day: 10 min).
- **Net Revenue:** `0.22 × (GMV − Discount) + Delivery Fee`.
- **Contribution Margin:** `Net Revenue − Rider Cost − ₹7 Packaging − Night Store Cost` (896 eligible store-nights; 0 zero-order store-nights observed).
- **Refund-adjusted CM (sensitivity only):** Subtracts `0.22 × refunded_gmv`.

---

## 8. Answers to All 12 Mandatory Business Questions
| Q# | Business Question | Actual Calculated Answer |
|---|---|---|
| Q1 | How many delivered orders are there after cleaning (all 16 weeks)? | 316,981 |
| Q2 | What is the net GMV (GMV minus refunds) by city since launch? Rank the cities. | #1 Bengaluru: ₹32,123,771.74; #2 Mumbai: ₹29,164,027.49; #3 Gurugram: ₹17,017,372.66; #4 Hyderabad: ₹16,815,852.52 |
| Q3 | What share of orders since launch are night orders (%)? | 16.89% (29,343 / 173,726) |
| Q4 | What is the average order value (GMV) of night orders and day orders since launch? | Night: ₹475.08; Day: ₹575.30 |
| Q5 | What is the on-time % (delivered within promised minutes) for night and day orders since launch? | Night: 80.31%; Day: 66.58% |
| Q6 | What is the contribution margin per order for night and day orders since launch? | Night: ₹-21.52; Day: ₹97.17 |
| Q7 | Which city has the most negative contribution margin per night order? | Hyderabad (₹-52.14 per night order) |
| Q8 | What is the night repeat rate among night customers since launch? | 85.72% (7,687 / 8,968) |
| Q9 | What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch? | Night: 2.72%; Day: 1.81% |
| Q10 | How many duplicate order rows did you remove? | 3,702 |
| Q11 | How many raw rows have timestamps stamped in UTC? | 102,224 (30.04% of raw rows) |
| Q12 | Experiment: night orders per assigned user (free_delivery vs control) and % lift? | Free Delivery: 0.7467; Control: 0.6501; Lift: +14.85% |

---

## 9. Executable SQL Queries (Q1–Q12)
#### Q1: How many delivered orders are there after cleaning (all 16 weeks)?
- **Answer:** 316,981
- **Definition:** Count of unique non-test orders with status = 'DELIVERED' from 2026-08-03 to 2026-11-22 IST.
- **Interpretation:** Excludes 3,702 duplicate rows, 900 unique QA test rows, 8,661 cancelled orders, and 10,005 refund rows.
- **Assumptions:** Deterministic dedup on order_id after city & IST normalization; all 16 weeks covered.

```sql
SELECT
    COUNT(*) AS delivered_orders_all_16_weeks
FROM delivered_orders
```

#### Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
- **Answer:** #1 Bengaluru: ₹32,123,771.74 | #2 Mumbai: ₹29,164,027.49 | #3 Gurugram: ₹17,017,372.66 | #4 Hyderabad: ₹16,815,852.52
- **Definition:** Original delivered GMV minus refunded GMV (linked via base order_id) for orders placed >= 2026-09-28 00:00 IST.
- **Interpretation:** Bengaluru leads Net GMV; Hyderabad ranks 4th.
- **Assumptions:** Refunds attributed to original delivered order's timestamp and city (all 10,005 matched).

```sql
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
ORDER BY city_rank
```

#### Q3: What share of orders since launch are night orders (%)?
- **Answer:** 16.89% (29,343 / 173,726)
- **Definition:** Night orders (00:00 <= IST < 04:00) divided by all delivered orders since 2026-09-28 00:00 IST.
- **Interpretation:** Night orders already represent roughly one in six post-launch orders across the 4 cities.
- **Assumptions:** Only 16 of 28 stores are night-enabled; hours 04:00–05:59 have zero orders.

```sql
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_share_pct
FROM delivered_orders
WHERE since_launch = TRUE
```

#### Q4: What is the average order value (GMV) of night orders and day orders since launch?
- **Answer:** Night: ₹475.08 | Day: ₹575.30
- **Definition:** Total original delivered GMV divided by delivered order count, split by Night vs. Day since launch.
- **Interpretation:** Night AOV is ₹100.22 lower than Day AOV, compressing gross margin per order.
- **Assumptions:** Uses original delivered GMV per questions.md; refund-adjusted AOV reported as sensitivity.

```sql
SELECT
    day_part,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS total_gmv_inr,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr
FROM delivered_orders
WHERE since_launch = TRUE
GROUP BY day_part
ORDER BY day_part DESC
```

#### Q5: What is the on-time % (delivered within promised minutes) for night and day orders since launch?
- **Answer:** Night: 80.31% | Day: 66.58%
- **Definition:** Percentage of delivered orders where delivered_minutes <= promised_minutes, since launch.
- **Interpretation:** Compare alongside promised SLA window (night orders carry a 15-min promise vs. 10-min for day).
- **Assumptions:** Check SLA mix (10 min vs 15 min) when interpreting operational speed.

```sql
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
ORDER BY day_part DESC
```

#### Q6: What is the contribution margin per order for night and day orders since launch?
- **Answer:** Night: ₹-21.52 | Day: ₹97.17
- **Definition:** [0.22*(GMV - Discount) + Delivery Fee - Rider Cost - ₹7 Packaging - Night Store Cost] / Delivered Orders.
- **Interpretation:** Night is deeply loss-making (₹-631,513 total CM incl. ₹2,060,800 fixed store cost over 896 store-nights).
- **Assumptions:** Includes all 896 eligible store-nights (0 zero-order store-nights occurred in dataset). Refunds excluded from official CM formula.

```sql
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
ORDER BY o.day_part DESC
```

#### Q7: Which city has the most negative contribution margin per night order?
- **Answer:** Hyderabad (₹-52.14 per night order)
- **Definition:** Lowest city-level (Night Net Revenue - Rider - Packaging - City Night Store Cost) / City Night Orders.
- **Interpretation:** Smaller night volume spreads ₹515,200 fixed store cost over fewer orders (5,061 in Hyderabad).
- **Assumptions:** Each city has 4 night-enabled stores × 56 nights × ₹2,300 = ₹515,200.

```sql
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
ORDER BY cm_per_night_order_inr ASC
```

#### Q8: What is the night repeat rate among night customers since launch?
- **Answer:** 85.72% (7,687 / 8,968)
- **Definition:** Percentage of unique customers with >=1 delivered night order since launch who placed >=2 delivered night orders.
- **Interpretation:** Measures sticky night habit formation vs. one-time trial.
- **Assumptions:** Delivered orders only since 2026-09-28 00:00 IST.

```sql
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
FROM customer_night_orders
```

#### Q9: What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch?
- **Answer:** Night: 2.72% | Day: 1.81%
- **Definition:** SUM(ABS(refunded_gmv)) / SUM(original_delivered_gmv) × 100, attributed to original order's day/night slot.
- **Interpretation:** Night refund rate is 0.91 pp higher than Day, indicating quality/fulfilment friction.
- **Assumptions:** All refunds occur 6 hours after original order; linked via base_order_id.

```sql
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
ORDER BY day_part DESC
```

#### Q10: How many duplicate order rows did you remove?
- **Answer:** 3,702
- **Definition:** Raw row count minus unique order_id count (1,133 byte-exact + 2,569 cross-system/city-variant duplicates).
- **Interpretation:** All 2,569 cross-system duplicates share identical IST timestamps and financial values across app & legacy_pos.
- **Assumptions:** Refund rows use distinct '-R' IDs so none were dropped by order_id deduplication.

```sql
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT TRIM(order_id)) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT TRIM(order_id)) AS duplicate_order_rows_removed
FROM raw_orders
```

#### Q11: How many raw rows have timestamps stamped in UTC?
- **Answer:** 102,224 (30.04% of raw rows)
- **Definition:** Count of all raw orders.csv rows from source_system = 'legacy_pos' (100% end with ISO 'Z' UTC marker).
- **Interpretation:** Converting UTC to IST (+05:30) is critical; otherwise 5.5-hour shift corrupts night vs. day classification.
- **Assumptions:** Counted on raw rows prior to deduplication and test-order removal per Q11 wording.

```sql
SELECT
    COUNT(*) AS total_raw_rows,
    SUM(CASE WHEN TRIM(source_system) = 'legacy_pos' THEN 1 ELSE 0 END) AS utc_stamped_raw_rows,
    SUM(CASE WHEN TRIM(source_system) = 'app' THEN 1 ELSE 0 END) AS ist_stamped_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN TRIM(source_system) = 'legacy_pos' THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders
```

#### Q12: Experiment: night orders per assigned user (free_delivery vs control) and % lift?
- **Answer:** Free Delivery: 0.7467 | Control: 0.6501 | Lift: +14.85%
- **Definition:** Total delivered night orders since launch divided by ALL assigned users in each arm (incl. zero-order users).
- **Interpretation:** Free delivery drove 15,754 orders across 21,098 users vs. 13,589 across 20,902 control users.
- **Assumptions:** Intention-to-treat (ITT) denominator includes all 42,000 assigned customers.

```sql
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
ORDER BY g.experiment_group DESC
```

---

## 10. City Profitability Analysis
![Night P&L Waterfall](figures/night_waterfall.png)
![City Night CM and Break-Even](figures/city_night_cm.png)

| City | Night Orders | AOV | Ord/SN | BE Ord/SN | Net Rev (₹) | Store Cost (₹) | Total Night CM (₹) | CM/Order (₹) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Bengaluru | 10,070 | ₹477.32 | 45.0 | 46.6 | ₹1,151,934.28 | ₹515,200 | ₹-17,815.72 | -₹1.77 |
| Mumbai | 8,973 | ₹472.94 | 40.1 | 47.9 | ₹1,014,023.42 | ₹515,200 | ₹-84,421.58 | -₹9.41 |
| Gurugram | 5,239 | ₹471.39 | 23.4 | 48.2 | ₹590,355.05 | ₹515,200 | ₹-265,379.95 | -₹50.65 |
| Hyderabad | 5,061 | ₹478.21 | 22.6 | 46.3 | ₹580,268.83 | ₹515,200 | ₹-263,896.17 | -₹52.14 |

*(Only store **SBEN01** is individually profitable at +₹636.62, 46.2 ord/SN. All four cities are negative in aggregate.)*

---

## 11. Day vs. Night Comparison & 12. Common Delivery SLA Comparison
![Weekly Delivered Orders](figures/weekly_orders.png)
![Common Delivery SLA Comparison](figures/common_sla.png)

| Delivery Threshold (Since Launch) | Night | Day |
|---|---:|---:|
| Official On-Time % (promised window) | 80.31% (15m SLA) | 66.58% (10m SLA) |
| Delivered within 10 minutes (common) | **28.35%** | **66.58%** |
| Delivered within 15 minutes (common) | **80.31%** | **96.79%** |
| Average delivery time | **12.51 min** | **9.12 min** |

Night delivery achieves a higher official on-time % solely because its promised SLA is 50% looser (15 min vs. 10 min); absolute delivery speed is substantially slower at night.

---

## 13. Customer Repeat Behaviour
Among **8,968** unique customers with ≥1 delivered night order since launch, **7,687 (85.72%)** placed 2 or more night orders.

---

## 14. Free-Delivery Experiment Analysis (ITT, All 42,000 Users)
![Experiment Paradox](figures/experiment_paradox.png)

- **SRM check:** `chi² = 0.91`, `p = 0.339` (no statistically significant mismatch; does not prove perfect randomization).
- **Day-order cannibalization check:** `3.454` vs. `3.421` day orders/user (`p = 0.275`) — no statistically significant evidence of day-order cannibalization was observed.
- **Primary metric (ITT):** Free delivery `0.746706` vs. Control `0.650129` night orders/assigned user (**+14.85%**, Delta-method 95% CI [+9.99%, +19.72%], Welch `t = 6.39`, `p = 1.66e-10`).
- **Conversion vs. Active-User Frequency:** Conversion differed by `+0.35 pp` (`21.53%` vs. `21.18%`, `p = 0.377`, not statistically significant). Active users averaged `3.47` vs. `3.07` orders (observational comparison; does not prove causal mechanism alone).
- **Variable Profitability (excl. shared fixed store cost):** `-31.0%` change (`₹27.82` vs. `₹40.30` per assigned user, `p = 5.50e-48`).

| City | FD Users | CT Users | FD Rate | CT Rate | Lift % | p-value | FD Var CM/User | CT Var CM/User |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Gurugram | 3,729 | 3,798 | 0.7654 | 0.6280 | +21.88% | 0.0001 | ₹27.93 | ₹38.35 |
| Mumbai | 6,387 | 6,254 | 0.7681 | 0.6503 | +18.12% | 0.0000 | ₹28.01 | ₹40.27 |
| Bengaluru | 7,255 | 7,119 | 0.7359 | 0.6646 | +10.74% | 0.0057 | ₹28.24 | ₹41.09 |
| Hyderabad | 3,727 | 3,731 | 0.7124 | 0.6449 | +10.47% | 0.0558 | ₹26.58 | ₹40.81 |

---

## 15. Illustrative Break-Even Scenarios (Current Portfolio Avg = 32.7 Ord/SN)
*All scenarios below hold volume constant as illustrative sensitivities—not guaranteed outcomes.*

| Scenario | AOV | Fee | Var CM/Ord | BE Ord/SN | CM/SN @ 32.7 Ord | Profitable? |
|---|---:|---:|---:|---:|---:|---|
| Status quo (mixed ₹0/₹25 fee, ₹475 AOV) | ₹475 | ₹12 | ₹48.71 | 47.2 | -₹705 | No |
| Uniform ₹25 delivery fee (illustrative, flat volume) | ₹475 | ₹25 | ₹62.13 | 37.0 | -₹265 | No |
| ₹25 fee + pause NIGHT15 discount (illustrative) | ₹475 | ₹25 | ₹64.52 | 35.6 | -₹187 | No |
| ₹25 fee + lift AOV to ₹575 via MOV (illustrative) | ₹575 | ₹25 | ₹84.12 | 27.3 | +₹455 | Yes |
| ₹25 fee + ₹575 AOV + pause NIGHT15 (illustrative) | ₹575 | ₹25 | ₹86.50 | 26.6 | +₹533 | Yes |
| ₹25 fee + ₹575 AOV + rider cost ₹48/order | ₹575 | ₹25 | ₹94.12 | 24.4 | +₹782 | Yes |

---

## 16. Business Recommendations & 17. Risks & Limitations
1. **Continue selectively with modifications**—do not expand night delivery until positive CM is sustainably achieved.
2. **Prioritize Bengaluru & Mumbai for controlled profitability pilots:** Replace ₹0 free delivery with uniform ₹25 fee and test MOV/bundles targeting ₹575 AOV. Illustrative control-rate sensitivity (*not guaranteed*): Bengaluru **+₹372/SN**, Mumbai **-₹37/SN**.
3. **Evaluate Hyderabad & Gurugram for night-store consolidation (4 → 2 night-enabled stores each):** Reducing **4 night-enabled stores** offers **potential avoidable fixed-cost savings of ₹9,200/night (₹515,200 or ₹5.152 lakh over 56 nights)**. Actual impact depends on retained demand, delivery distance, rider cost, capacity, and customer experience.
4. **Target night refund reduction (2.72% → <2.0%)** via overnight fulfillment QA.
5. **Risks & Limitations:** Only ₹0 and ₹25 fees were tested; 8-week horizon may include novelty effects; `cost_sheet.json` assumes identical ₹2,300/store-night cost across cities; official CM excludes refunds (sensitivity reported separately).

---

## 18. One-Page CFO Memo
See standalone [cfo_memo.md](cfo_memo.md) (also Page 1 of `business_analysis.pdf`).
