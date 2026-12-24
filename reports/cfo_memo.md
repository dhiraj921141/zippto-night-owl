# MEMORANDUM — TO THE CHIEF FINANCIAL OFFICER

**To:** Chief Financial Officer, Zippto  
**From:** Analytics & Business Intelligence Team  
**Date:** 25 December 2026  
**Subject:** Zippto Night Owl Performance Review & Strategic Recommendation (Weeks 9–16)

---

### Executive Decision
**Recommendation: Continue Night Operations Selectively with Operational Modifications.** Do **not** expand night operations immediately (all four cities currently lose money at night in aggregate), and do **not** pause night delivery wholesale. End the ₹0 free-delivery subsidy, prioritize **Bengaluru and Mumbai** for controlled profitability-improvement pilots (fee and basket-size changes), and **evaluate Hyderabad and Gurugram for night-store consolidation** (4 → 2 night-enabled stores each). Expand only after achieving sustainable positive contribution margins.

---

### 1. Is Night Delivery Financially Sustainable Today?
**No—under the current fee, AOV, and store footprint.** Over 56 post-launch nights (2026-08-03 baseline; post-launch 28 Sep – 2026-11-22), Zippto delivered **29,343 night orders** (16.89% of post-launch volume) across 16 night-enabled stores (**896 store-nights**, 0 zero-order nights). Net revenue of **₹3,336,581.57** against **₹1,701,894** rider cost, **₹205,401** packaging (₹7/order), and **₹2,060,800** fixed night store cost (₹2,300/store-night) yields **-₹631,513.43 total contribution margin (-₹21.52/order)**. Sensitivity deducting 22% margin on ₹378,998.28 refunded GMV puts night at **-₹714,893.05 (-₹24.36/order)**.

### 2. Night vs. Day Comparison (Incl. Common SLA Thresholds)
| Metric (Since Launch) | Night (00:00–03:59 IST) | Day (06:00–23:59 IST) | Variance / Note |
|---|---:|---:|---|
| Delivered Orders | 29,343 (16.89%) | 144,383 (83.11%) | 16 of 28 stores open at night |
| Average Order Value (GMV) | ₹475.08 | ₹575.30 | -₹100.22 (-17.4%) |
| Official On-Time % | 80.31% (15m SLA) | 66.58% (10m SLA) | Different SLA windows |
| Delivered ≤10 min (Common) | **28.35%** | **66.58%** | Night is slower in absolute time |
| Delivered ≤15 min (Common) | **80.31%** | **96.79%** | Avg 12.51m night vs 9.12m day |
| Refund Rate (% of GMV) | 2.72% | 1.81% | +0.91 pp (1.50×) |
| Contribution Margin / Order | **-₹21.52** | **+₹97.17** | -₹118.70 |

### 3. City Performance: All Four Cities Currently Negative in Aggregate
- **Closest to Break-Even:** **Bengaluru** (-₹1.77/order; ₹-17,815.72 total; 45.0 orders/SN). Only one store (**SBEN01**) is profitable (+₹636.62, 46.2 ord/SN). **Mumbai** is second closest (-₹9.41/order; ₹-84,421.58 total; 40.1 ord/SN).
- **Largest Losses:** **Hyderabad** has the most negative CM per night order (**-₹52.14/order**; ₹-263,896.17 total; 22.6 ord/SN). **Gurugram** has the largest total loss (**₹-265,379.95**; -₹50.65/order; 23.4 ord/SN). Together, Hyderabad and Gurugram drive **83.8%** of total night losses.

### 4. Free-Delivery Experiment Verdict (ITT, All 42,000 Assigned Users)
- **Demand:** Free delivery **0.746706** vs. Control **0.650129** night orders/assigned user (**+14.85% relative lift**, Delta-method 95% CI [+9.99%, +19.72%], Welch *t* = 6.39, *p* = 1.66e-10).
- **Diagnostics:** SRM check *p* = 0.339 (no statistically significant mismatch; does not prove perfect randomization). Day orders: 3.454 vs. 3.421 (*p* = 0.275; **no statistically significant evidence of day-order cannibalization was observed**). Active conversion: 21.53% vs. 21.18% (*p* = 0.377). Active-user order frequency was 3.47 vs. 3.07 (observational comparison; overall repeat rate **85.72%**).
- **Variable Profitability:** Waiving ₹25/order reduced variable CM per assigned user from **₹40.30** to **₹27.82** (**-₹12.48/user, -31.0%**, *p* = 5.50e-48).

### 5. Recommended Next Steps & Potential Quantified Impact
1. **Run Fee & Basket-Size Pilots in Bengaluru & Mumbai:** Replace ₹0 free delivery with a uniform ₹25 fee (illustrative flat-volume break-even drops from 47.2 to **37.0 orders/SN**). Even assuming demand reverts to control-arm rates (*illustrative sensitivity, not guaranteed*), Bengaluru projects **+₹372/SN** and Mumbai projects **-₹37/SN**. Pair with a minimum-order-value (MOV) / bundle test targeting ₹575 AOV (illustrative break-even: **27.3 orders/SN**).
2. **Evaluate Night-Store Consolidation in Hyderabad & Gurugram (4 → 2 Stores Each):** Reducing **4 night-enabled stores** (Hyderabad: −2, Gurugram: −2) creates **potential avoidable fixed-cost savings of ₹9,200/night (₹515,200 or ₹5.152 lakh over 56 nights)**. Actual net profitability depends on retained demand, delivery distance, rider costs, store capacity, and customer experience.
3. **Investigate Night Refund Rate (2.72% vs. 1.81% Day):** Audit overnight stockouts, picker accuracy, and top-refunded SKUs before any expansion.

*Audit basis: 340,249 raw rows → 3,702 duplicates removed → 900 QA test rows removed → 316,981 clean delivered orders; 102,224 UTC rows converted to IST. Key risks: untested intermediate fees (₹10–₹19), demand drop beyond control elasticity, and ETA drift from store consolidation.*
