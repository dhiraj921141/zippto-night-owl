# Zippto Night Owl – AI Technical Walkthrough Prep Guide

## Competition 3-Line Project Description (567 characters, ≤600)

> Zippto Night Owl analyzes 340,249 raw order rows across 16 weeks to assess night-delivery sustainability, customer repeat behavior, and a free-delivery A/B test.
> Built with Python, DuckDB SQL, Pandas, SciPy, Plotly, Streamlit, and ReportLab, it delivers a reproducible cleaning pipeline, 12 validated SQL queries, a 5-page BI dashboard, a PDF report with a 1-page CFO memo, and 17 pytest checks.
> Next improvements include testing intermediate ₹10–₹19 night fees, city-specific store costs, SKU-level refund root-cause analysis, and post-MOV cohort retention tracking.

*(Exact length verified: 567 chars)*

---

## 20-Minute Walkthrough Presentation Flow

| Time | Segment | Key Talking Points |
|---|---|---|
| **0–2 min** | Business problem & objectives | Night delivery launched 28 Sep 2026 across 16 of 28 stores in 4 cities. CFO needs: sustainability, day vs. night behavior, free-delivery A/B verdict, and clear action plan. |
| **2–6 min** | Dataset & data cleaning | 340,249 raw rows → `all_varchar=true` timezone-safe DuckDB ingest → 102,224 UTC rows converted `+05:30` → 13 city spellings mapped → 3,702 dupes removed (1,133 exact + 2,569 cross-system) → 900 QA test rows removed → 10,005 `-R` refunds linked by original order (+6h lag) → 316,981 delivered orders. |
| **6–10 min** | SQL questions & key findings | Walk through `sql/business_questions.sql` Q1–Q12. Highlight **common SLA threshold finding**: Night 80.31% official (15m SLA) vs. Day 66.58% (10m SLA), yet **≤10m is 28.35% Night vs. 66.58% Day** and **≤15m is 80.31% Night vs. 96.79% Day**! |
| **10–14 min** | Financial & experiment analysis | Night P&L waterfall (−₹6.32L / −₹21.52 per order vs. Day +₹1.40 Cr / +₹97.17). All 4 cities negative in aggregate; `SBEN01` is the sole profitable store (+₹636.62). A/B test: +14.85% lift (Delta-method 95% CI [+9.99%, +19.72%], *p* = 1.66e-10), SRM *p* = 0.339, day-order *p* = 0.275, but −31.0% variable CM/assigned user (*p* = 5.50e-48). |
| **14–17 min** | Dashboard demonstration | Show global filters, clear scope badges, common SLA chart, single-arm **Variable CM** labeling switch, break-even sensitivity, and direct PDF/CSV/JSON downloads on Page 5. |
| **17–19 min** | CFO recommendation | Selective continuation with modifications: end ₹0 subsidy; pilot fee/MOV in Bengaluru & Mumbai; evaluate Hyderabad & Gurugram consolidation (4 → 2 night stores each = **potential avoidable fixed-cost savings of ₹9,200/night or ₹515,200 / ₹5.152 lakh over 56 nights**). |
| **19–20 min** | Testing & limitations | Show automated pytest suite, cloud fallback without raw CSV, untested intermediate fees (₹10–₹19), flat store-cost assumption, and 8-week novelty caveat. |

---

## Module-by-Module Codebase Guide

| File | Responsibility | Connects To |
|---|---|---|
| `src/data_loader.py` | Central OS-agnostic paths (`Path(__file__).resolve()`) and loaders, including cloud-safe `load_cost_sheet()` fallback (`raw/` → `processed/` → `cleaning_audit.json`). | Imported by every `src/` module, `app.py`, notebooks, and tests. |
| `sql/data_cleaning.sql` | Single-source-of-truth DuckDB SQL: `TRY_CAST` parsing, UTC→IST conversion, `order_id` dedup, `-R[0-9]*$` multi-refund linking, `cost_params` join, and `CROSS JOIN` 896-row store-night calendar. | Executed by `src/data_cleaning.py` and tested directly in `tests/test_data_cleaning.py`. |
| `src/data_cleaning.py` | Registers `cost_params` from `cost_sheet.json`, runs cleaning SQL, checks conflicting dupes / malformed timestamps / FKs / dup dim keys / multi-refunds, exports ZSTD Parquet + `cost_sheet.json` mirror + `cleaning_audit.json`. | Feeds `data/processed/`. |
| `sql/business_questions.sql` | Clearly labelled, standalone executable SQL queries `[Q1]`–`[Q12]`. | Parsed and executed by `src/metrics.py`. |
| `sql/validation_queries.sql` | Reconciliation checks `[V1]`–`[V9]` verifying conservation, zero fan-out, city/store/total CM match, calendar completeness, and experiment denominator. | Executed by `tests/test_metrics.py` and Notebook 02. |
| `src/metrics.py` | Runs Q1–Q12 SQL, constructs `answer_table.csv`, provides `compute_kpi_summary()` and `compute_night_repeat_rate()`. | Used by `app.py`, `src/build_reports.py`, and tests. |
| `src/analysis.py` | Common SLA comparison, dynamic store-consolidation savings, city/store night profitability, weekly trends, Day vs. Night P&L, and illustrative break-even scenarios. | Used by `app.py`, `src/build_reports.py`, and tests. |
| `src/experiment.py` | Customer-level ITT A/B test, Delta-method 95% CI for relative lift, SRM chi-square test, Welch's *t*-test, conversion *z*-test, variable CM/user, day-order cannibalization check, and city-level breakdown. | Used by `app.py`, `src/build_reports.py`, and tests. |
| `src/build_reports.py` | Generates 5 Matplotlib PNGs, dynamic `reports/cfo_memo.md`, GitHub-safe `reports/business_analysis.md`, and ReportLab `reports/business_analysis.pdf` (bundled `DejaVu Sans` for `₹`). | Reads live outputs from `src/`. |
| `app.py` | 5-page Streamlit + Plotly BI dashboard with `@st.cache_data`, explicit scope badges, single-arm **Variable CM** labeling, dynamic takeaways, empty-state guards, and PDF/CSV/JSON downloads. | Calls `src/` directly; falls back to `data/processed/` when `data/raw/orders.csv` is absent. |

---

## 52 Technical & Business Interview Questions (Simple, Natural Answers)

### Python, Pandas & Architecture (1–7)
1. **Why load `orders.csv` with `all_varchar=true` in DuckDB?** Auto-inference turned `created_at` into `TIMESTAMP WITH TIME ZONE`, silently shifting naive IST strings based on the local OS timezone. Loading as strings guarantees identical `+330 min` conversion on Windows, Linux, and cloud servers.
2. **Why `TRY_CAST` instead of `CAST` in cleaning SQL?** `TRY_CAST` converts malformed timestamps or bad numeric strings to `NULL` so the audit counts and flags them explicitly instead of silently crashing.
3. **Why Parquet over CSV in `data/processed/`?** Compressed (~3.5× smaller), much faster startup for Streamlit, and preserves exact column types (timestamps, floats, booleans).
4. **Why cast cost literals (`7.0`, `2300.0`) or pass them via `cost_params`?** Passing `cost_sheet.json` as a 1-row `cost_params` table keeps **one single source of truth** (zero hardcoded constants in SQL) and guarantees `DOUBLE` (`float64`) types in Pandas instead of `Decimal` objects.
5. **How did you fix the `week_number` rounding bug?** `CAST(days / 7 AS INTEGER)` rounds (`4/7 → 1`) in DuckDB. Switching to `FLOOR(days / 7.0)` guarantees exactly 7 days per week across Weeks 1–16 (verified by pytest).
6. **Why use `pathlib.Path(__file__).resolve().parent.parent`?** Makes every path relative and OS-independent for Windows, Linux, notebooks, pytest, and Streamlit Cloud.
7. **How do you prevent duplicated logic across notebooks, dashboard, and reports?** All logic lives once inside `sql/` and `src/`. Notebooks, `app.py`, `src/build_reports.py`, and `tests/` import and call those shared functions.

### DuckDB, SQL, Joins & Window Functions (8–15)
8. **Why DuckDB instead of PostgreSQL?** Zero-server embedded engine, blazing fast on 340k rows and Parquet, supports modern analytical SQL (`WINDOW`, `CTE`, `GENERATE_SERIES`, `REGEXP_REPLACE`).
9. **How does `ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY ...)` deduplicate?** Ranks duplicate rows sharing an `order_id` deterministically (preferring `app` over `legacy_pos`), then keeps `WHERE rn = 1`.
10. **What is a CTE (`WITH ... AS`) and why use it?** Named temporary result sets that break complex queries (like Q6, Q7, Q12) into clean, readable, testable steps.
11. **Why use `CROSS JOIN` + `LEFT JOIN` for `store_night_calendar`?** Grouping orders directly drops store-nights with zero orders and undercounts fixed ₹2,300 costs. `CROSS JOIN` creates all 16 × 56 = 896 eligible store-nights first, then `LEFT JOIN` attaches orders (filling missing with 0).
12. **Why `COALESCE(SUM(...), 0)` in Q12 and `store_night_calendar`?** Summing zero matching rows produces `NULL` in SQL; `COALESCE` converts it to `0` so zero-order users and store-nights are counted correctly.
13. **Why `NULLIF(COUNT(*), 0)`?** Guards against division-by-zero errors on empty subsets.
14. **Difference between `RANK()` and `ROW_NUMBER()`?** `RANK()` gives tied cities the same rank (used in Q2); `ROW_NUMBER()` forces unique sequential integers (used for deduplication).
15. **How do you prevent join fan-out (row multiplication)?** Aggregate `refunds_clean` to 1 row per `order_id` (`refunds_by_order`) *before* `LEFT JOIN`-ing to `delivered_orders`, then assert row count conservation in validation query `V4`.

### Data Cleaning, Timezones, Duplicates & Refunds (16–24)
16. **How many raw UTC rows were there, and how did you verify?** 102,224 (30.04%) from `source_system = 'legacy_pos'`; 100% end in `'Z'`. None of the 238,025 `app` rows end in `'Z'`.
17. **What breaks if you forget UTC→IST conversion?** A 5.5-hour shift flips late-evening/night orders across the `00:00–04:00` boundary, corrupting night order share, rider cost mapping (₹58 vs ₹34), and store-night counts.
18. **Why 3,702 duplicates when raw exact full-row duplicates are 1,133?** The remaining 2,569 pairs are the exact same orders recorded once in `app` (IST) and once in `legacy_pos` (UTC), sometimes with different city spellings (`Bombay` vs `Mumbai`). After normalizing city and timestamp, all 3,702 match with **0 conflicting `order_id`s**.
19. **How did you detect conflicting duplicates?** Grouped `orders_standardized` by `order_id` and checked `COUNT(DISTINCT col) > 1` across all business/financial columns (`0` found in the real dataset; synthetic conflict verified in pytest).
20. **How did you handle test orders?** 917 raw rows (900 unique) had `is_test = TRUE` and `customer_id = 'C_TEST_QA'` (₹1 GMV, including 163 rows where ₹75 discount > ₹1 GMV). Removing them left `0` rows with `gmv <= discount`.
21. **How did you standardize city spellings?** Trimmed whitespace (catching `'bengaluru '` and `'hyderabad '`), lowercased, and mapped all 13 raw variants to 4 canonical cities (`0` unmapped, `0` mismatches vs `stores.csv`/`riders.csv`/`customers.csv`).
22. **Why `REGEXP_REPLACE(order_id, '-R[0-9]*$', '')`?** Links both single (`O123-R`) and multiple (`O123-R1`, `O123-R2`) legitimate refunds to `O123` without discarding valid refund rows during deduplication.
23. **Why attribute refunds to the original order's timestamp?** Every refund occurs **exactly 6.0 hours after delivery**. Using the refund timestamp misclassifies evening day orders as night refunds (even on day-only stores and pre-launch dates!).
24. **Why are there 36 rows on `2026-11-23`?** All 36 are `REFUNDED` rows triggered 6 hours after delivered orders placed late on `2026-11-22`.

### Financial Metrics, Break-Even & SLA (25–32)
25. **Net GMV vs. Net Revenue?** Net GMV = `original GMV − refunded GMV` (customer merchandise value kept). Net Revenue = `0.22 × (GMV − discount) + delivery fee` (Zippto's take-home economics per `cost_sheet.json`).
26. **Why didn't you subtract refunds inside Q6's official CM?** Followed `cost_sheet.json` exactly for Q6 (−₹21.52/night order), and separately reported refund-adjusted CM (−₹24.36/night order) as a clearly labeled sensitivity.
27. **Why is Night losing −₹21.52/order despite 85.72% repeat rate?** Lower AOV (₹475 vs ₹575 → −₹22 margin), higher rider cost (₹58 vs ₹34.81 day avg → −₹23), and ₹2,300 fixed store cost spread over 32.7 avg orders/SN (+₹70.23/order).
28. **Why is Hyderabad worst/order (−₹52.14) while Gurugram has largest total loss (−₹265,380)?** Hyderabad had fewer orders (5,061 vs 5,239) spreading the same ₹515,200 fixed cost, worsening per-order loss; Gurugram's slightly lower variable margin per order (₹47.68 vs ₹49.65) pushed its total loss ₹1,484 higher.
29. **What is the fixed-cost saving of consolidating Hyderabad & Gurugram from 4 → 2 night stores each?** 2 + 2 = **4 fewer night-enabled stores** × ₹2,300 = **₹9,200/night** × 56 nights = **₹515,200 (₹5.152 lakh)** *potential avoidable fixed-cost savings* (actual profit depends on retained demand, delivery distance, rider costs, capacity & CX).
30. **Why did you previously catch and fix ₹18,400/night?** ₹18,400 mistakenly multiplied all **8** stores (instead of the **4** reduced stores) by ₹2,300. Caught during independent audit and protected by a regression test!
31. **Explain the break-even formula and results.** `Fixed Cost / Variable CM per order`. Status quo: `₹2,300 / ₹48.71 = 47.2 ord/SN`. Uniform ₹25 fee (illustrative, flat volume): `37.0 ord/SN`. ₹25 fee + ₹575 AOV: `27.3 ord/SN`.
32. **Why is the official on-time % comparison misleading?** Night promises **15 min** vs Day's **10 min**. At common thresholds: **≤10 min = 28.35% Night vs 66.58% Day**; **≤15 min = 80.31% Night vs 96.79% Day** (avg **12.51m vs 9.12m**).

### Experiment, Statistics & Causal Interpretation (33–41)
33. **What is Intention-to-Treat (ITT) and why is it mandatory in Q12?** Keeps ALL 42,000 assigned users in the denominator (including zero-order users). Dropping zero-order users introduces survivorship/selection bias.
34. **What does a passing SRM test (`p = 0.339`) actually mean?** No statistically significant sample ratio mismatch was detected relative to 50/50. It does *not* prove perfect randomization.
35. **Why use Welch's *t*-test?** Does not assume equal variance between arms, safer for skewed order counts and margins.
36. **What does `p = 1.66e-10` mean in plain English?** If free delivery truly had zero effect on night orders/user, observing a difference this large or larger by random chance alone would be extraordinarily unlikely (less than 1 in 6 billion).
37. **Why use the Delta method for the relative lift 95% CI?** Dividing the difference CI by a fixed control mean ignores sampling uncertainty in the control mean. The Delta method incorporates variance in *both* arms (`[+9.99%, +19.72%]` vs `[+10.30%, +19.41%]`).
38. **How should you phrase the day-order cannibalization test (`p = 0.275`)?** Say *"No statistically significant evidence of day-order cannibalization was observed"*—never claim *"zero cannibalization occurred"* (absence of evidence ≠ evidence of absence).
39. **Did free delivery causally boost repeat frequency?** Conversion barely moved (+0.35 pp, `p = 0.377`), while active users placed 3.47 vs 3.07 orders. That is an *observational comparison among active users*—it suggests repeat orders drove the lift, though it doesn't isolate a causal mechanism on its own.
40. **Why did free delivery destroy −31.0% variable CM/user?** Waiving ₹25 on *every* order (including orders that would have happened anyway) cost more than the margin from incremental orders (`₹27.82` vs `₹40.30/user`, `p = 5.50e-48`).
41. **Why exclude fixed night store cost when comparing experiment arms?** Both arms share the same 16 dark stores simultaneously; allocating fixed store costs to one arm requires an arbitrary rule. Always label single-arm metrics as **Variable CM**.

### Streamlit, Testing, Deployment & Limitations (42–52)
42. **How does `app.py` stay fast on 317k delivered orders?** `@st.cache_data` loads Parquet once per session, vectorized Pandas boolean filtering handles sidebar updates, and `store_night_calendar` is pre-aggregated (896 rows).
43. **How do you make filter scopes crystal clear?** Every page displays a scope badge, weekly trend explicitly says *Full 16-Week Results*, financial charts distinguish *Filtered* vs *Official Post-Launch Fixed Scope*, and irrelevant filters are disabled on Pages 4 & 5.
44. **What happens if a user selects only `free_delivery` on Financial Performance?** Night store cost shows *Unallocated\**, waterfall omits fixed store cost, and labels switch dynamically from *Total CM (Official)* to **Variable CM (Excl. Store Cost)**.
45. **How does the app handle empty filter selections?** Returns safe zero KPIs (no `ZeroDivisionError`) and displays a friendly `st.warning` instead of a traceback.
46. **How did you test the Streamlit app automatically?** Using `streamlit.testing.v1.AppTest` inside pytest—testing all 5 pages, single-arm label switching, and empty-filter state.
47. **Why remove `use_container_width=True`?** Deprecated in Streamlit 1.69; migrated to `width="stretch"` for clean warning-free logs.
48. **What happens on Streamlit Cloud if `data/raw/orders.csv` isn't pushed?** `app.py` uses `data/processed/*.parquet`, falls back to `data/processed/cost_sheet.json` (mirrored during cleaning), and reads `data/processed/answer_table.csv` preserving exact Q10 (`3,702`) and Q11 (`102,224`).
49. **What should you check before making the GitHub repo public?** Confirm India AI Open Round 2 redistribution rules for both raw and row-level processed data; never expose secrets/credentials; verify deployed URL in an incognito window.
50. **What are the top 3 business limitations?** (1) Only ₹0 and ₹25 fees tested (no ₹10–₹19 elasticity); (2) 8-week launch window may include novelty; (3) Flat ₹2,300/store-night cost across all cities in `cost_sheet.json`.
51. **What should Zippto NOT do right now?** Do *not* expand night delivery immediately (all 4 cities are currently negative in aggregate), and do *not* roll out free night delivery permanently.
52. **What would you build next with 2 more weeks?** Controlled ₹10/₹15/₹19 fee & MOV experiments, SKU-level refund diagnostics (2.72% vs 1.81% day), city-specific fixed-cost modeling, and monthly cohort retention dashboards.
