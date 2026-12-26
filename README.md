# Zippto Night Owl – Business Intelligence & Unit-Economics Analysis

**India AI Open Round 2 – Data Analyst (Gen AI)***

End-to-end analytics project evaluating whether Zippto's late-night delivery service (00:00–04:00 IST, launched 28 September 2026) is financially sustainable, how customer behavior and common-threshold delivery SLA compare between day and night, and whether the free-delivery A/B test drives profitable growth.

---

## Verified Key Findings (Official Post-Launch: 28 Sep – 22 Nov 2026 IST)

| Q# | Metric | Verified Result |
|---|---|---|
| Q1 | Delivered orders (all 16 weeks, cleaned) | **316,981** (from 340,249 raw rows) |
| Q2 | Net GMV by city since launch (ranked) | #1 Bengaluru: **₹32,123,771.74**; #2 Mumbai: **₹29,164,027.49**; #3 Gurugram: **₹17,017,372.66**; #4 Hyderabad: **₹16,815,852.52** |
| Q3 | Night order share since launch | **16.89%** (`29,343` / `173,726`) |
| Q4 | AOV (GMV) — Night vs. Day | Night **₹475.08** vs. Day **₹575.30** (−₹100.22) |
| Q5 | Official On-Time % *(+ common thresholds)* | Night **80.31%** (15m SLA; **28.35%** ≤10m) vs. Day **66.58%** (10m SLA; **96.79%** ≤15m) |
| Q6 | Contribution margin / order (official) | Night **−₹21.52** (−₹631,513.43 total) vs. Day **+₹97.17** (+₹14,030,313.76 total) |
| Q7 | Most negative city CM / night order | **Hyderabad (−₹52.14/order)** *(Gurugram worst total loss: −₹265,379.95)* |
| Q8 | Night repeat rate (≥2 orders) | **85.72%** (`7,687` / `8,968` night customers) |
| Q9 | Refund rate (% of GMV) — Night vs. Day | Night **2.72%** vs. Day **1.81%** |
| Q10 | Duplicate order rows removed | **3,702** (`1,133` byte-exact + `2,569` cross-system/city-variant) |
| Q11 | Raw rows stamped in UTC | **102,224** (`30.04%` of `340,249` raw rows) |
| Q12 | Experiment orders/assigned user & lift | Free Delivery **0.746706** vs. Control **0.650129** (**+14.85%**, Delta-method 95% CI `[+9.99%, +19.72%]`, `p = 1.66e-10`) |

### Executive & Financial Conclusions
- **Continue night operations selectively with operational modifications.** Do not expand immediately—all four cities currently post negative aggregate night contribution margin (Bengaluru −₹1.77, Mumbai −₹9.41, Gurugram −₹50.65, Hyderabad −₹52.14 per night order; only store `SBEN01` is individually profitable at +₹636.62).
- **Prioritize Bengaluru & Mumbai** for controlled fee and basket-size pilots (uniform ₹25 night fee; MOV/bundles targeting ₹575 AOV).
- **Evaluate Hyderabad & Gurugram for night-store consolidation** (4 → 2 night-enabled stores each = 4 fewer stores × ₹2,300 = **potential avoidable fixed-cost savings of ₹9,200/night or ₹515,200 / ₹5.152 lakh over 56 nights**). Actual profitability depends on retained demand, delivery distance, rider costs, capacity, and customer experience.
- **Experiment insight:** Free delivery yielded no statistically significant SRM mismatch (`p = 0.339`) and no statistically significant evidence of day-order cannibalization (`p = 0.275`), but reduced variable CM per assigned user by **−31.0%** (`₹27.82` vs. `₹40.30`, `p = 5.50e-48`).

---

## Project Architecture

```text
zippto-night-owl/
├── .streamlit/config.toml       # Clean executive BI theme
├── data/
│   ├── raw/                     # Untouched original datasets (verify rules before publishing!)
│   └── processed/               # Cleaned Parquet tables, cost_sheet.json mirror, cleaning_audit.json, answer_table.csv
├── docs/
│   ├── environment_versions.txt # Exact tested Python package versions
│   └── walkthrough_prep.md      # 20-min presentation flow, module guide, 52 Q&As & 3-line summary
├── notebooks/
│   ├── 01_exploratory_analysis.ipynb
│   ├── 02_data_cleaning.ipynb
│   └── 03_business_analysis.ipynb
├── reports/
│   ├── figures/                 # 5 high-DPI report charts (incl. common SLA comparison)
│   ├── cfo_memo.md              # Standalone 1-page executive CFO memo
│   ├── business_analysis.md     # Full 18-section report (GitHub-safe tables)
│   └── business_analysis.pdf    # Downloadable PDF (Page 1 = 1-page CFO memo)
├── sql/
│   ├── data_cleaning.sql        # Parameterized DuckDB cleaning & store-night calendar SQL
│   ├── business_questions.sql   # Executable SQL for Q1–Q12
│   └── validation_queries.sql   # Reconciliation & integrity checks (V1–V9)
├── src/
│   ├── data_loader.py           # OS-agnostic paths & cloud-safe cost_sheet/data loaders
│   ├── data_cleaning.py         # DuckDB pipeline runner + comprehensive integrity audit
│   ├── metrics.py               # Single-source-of-truth SQL runner & KPI helpers
│   ├── analysis.py              # Common SLA, consolidation savings, city/store & break-even analytics
│   ├── experiment.py            # ITT A/B test, Delta-method lift CI, SRM, Welch t-test & cannibalization check
│   └── build_reports.py         # Dynamic chart, Markdown, CFO memo & ReportLab PDF generator
├── tests/
│   ├── test_data_cleaning.py    # Boundary, UTC->IST, multi-refund, conflict, zero-order SN & audit tests
│   └── test_metrics.py          # Q1–Q12 benchmarks, CFO math, common SLA, cloud fallback & Streamlit AppTest
├── app.py                       # 5-page interactive Streamlit BI dashboard
├── requirements.txt
└── .gitignore
```

---

## Setup, Execution & Verification

```bash
# 1. Install dependencies (tested on Python 3.13.2)
pip install -r requirements.txt

# 2. Place original competition files in data/raw/
#    orders.csv, customers.csv, stores.csv, riders.csv,
#    experiment_assignment.csv, cost_rider_by_hour.csv, cost_sheet.json

# 3. Execute end-to-end reproducible pipeline
python -m src.data_cleaning
python -m src.metrics
python -m src.build_reports
python -m pytest -v

# 4. Launch interactive BI dashboard
streamlit run app.py
```

---

## Reports, Dashboard & Links

- **One-Page CFO Memo:** [reports/cfo_memo.md](reports/cfo_memo.md)
- **Business Analysis Report (Markdown):** [reports/business_analysis.md](reports/business_analysis.md)
- **Downloadable PDF Report:** [reports/business_analysis.pdf](reports/business_analysis.pdf)
- **AI Walkthrough Guide (52 Q&As):** [docs/walkthrough_prep.md](docs/walkthrough_prep.md)
- **Live Streamlit Dashboard:** *(Deploy via steps below and add your verified public URL here.)*
- **GitHub Repository:** *(Create public repo `zippto-night-owl`, verify data-redistribution rules, and push.)*

### Data Redistribution & Cloud Deployment Notes
- Confirm the official India AI Open Round 2 rules **before** committing `data/raw/` or row-level `data/processed/*.parquet` to a public GitHub repository.
- When `data/raw/orders.csv` is omitted in deployment, `app.py` seamlessly falls back to `data/processed/answer_table.csv` (preserving Q10 = `3,702` and Q11 = `102,224`) and `data/processed/cost_sheet.json` (mirrored automatically by `src/data_cleaning.py`).
- **Streamlit Community Cloud steps:** Push repo → visit https://share.streamlit.io → **New app** → choose repo, branch `main`, entry point `app.py` → click **Deploy** → verify all 5 pages, filters, reset, and download buttons in an **incognito browser window**.

---

## Limitations & Future Improvements
- Only ₹0 and ₹25 delivery fees were tested (no intermediate ₹10–₹19 price elasticity observed).
- 8-week post-launch horizon may include novelty effects.
- `cost_sheet.json` assumes a flat ₹2,300/store-night cost across all cities; real-world dark-store rent and staffing vary by location.
- Official contribution margin excludes refunds (refund-adjusted sensitivity is reported separately: −₹24.36/night order vs. −₹21.52 official).
- Future improvements: test MOV-gated night fee waivers, model city-specific fixed costs, add SKU-level refund root-cause analysis, and track post-MOV cohort retention.
