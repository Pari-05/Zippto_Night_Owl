# Zippto Night Owl — Full Analytical Report (Round 2)

> **Executive Summary:** Overnight delivery (00:00–04:00 IST) loses **−₹21.52 per order** (`−₹6.31 lakh` over Weeks 9–16), driven by **₹2,300/store-night** fixed store overhead on low-density cities (**Hyderabad −₹52.14**, **Gurugram −₹50.65**). The free-delivery experiment produced a **+14.85%** aggregate order lift that **collapsed to −0.03% by Week 16** (pure novelty) while costing **₹24.73/order** in margin. **Recommendation:** End the free-delivery waiver, pause/consolidate Hyderabad & Gurugram night stores, and retain Bengaluru & Mumbai with MOV-gated delivery fees.

---

## M1. Data Quality Audit & Cleaning Waterfall

Every raw dataset was inspected before aggregation (`orders.csv`: **340,249 rows**; `customers.csv`: 42,000; `stores.csv`: 28, of which 16 are `night_enabled`; `riders.csv`: 240; `experiment_assignment.csv`: 42,000).

| Issue Found | Raw Count / Impact | Fix Applied | After Cleaning |
| :--- | :--- | :--- | :--- |
| **Mixed UTC & IST timestamps** | `102,224` `legacy_pos` rows stamped in UTC (`Z` suffix); `238,025` `app` rows in IST | Convert `legacy_pos` UTC → `Asia/Kolkata` (+05:30). Moves **+2,702** raw rows into the `00:00–04:00 IST` night window (`7,504 → 10,206`). | 100% IST wall-clock |
| **Cross-system duplicates** | `3,702` duplicate rows on `order_id` (`1,547` cross-system `app`+`legacy_pos` pairs, `2,155` same-system pairs). Only **`1,133`** are exact full-row duplicates! | `ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY app_first)` | `336,547` unique rows |
| **Dirty city spellings** | `13` raw variants (`BLR`, `Bangalore`, `bengaluru `, `Bombay`, `mumbai`, `Gurgaon`, `gurugram`, `Hyd`, `hyderabad `) across `102,359` rows | `LOWER(TRIM(city))` mapped to 4 canonical names; 0 mismatches vs `stores.csv` | `4` clean cities |
| **Test orders** | `917` raw rows (`900` after dedup) with `is_test = TRUE` and `customer_id = 'C_TEST_QA'` | Excluded completely | `0` test rows |
| **Cancelled orders** | `8,793` raw rows (`8,661` after dedup), all with null `delivered_minutes` | Excluded from delivered KPIs | `0` cancelled rows |
| **Refund rows (`-R` suffix)** | `10,128` raw rows (`10,005` after dedup), negative GMV (`20%–100%`, mean `60%`), **lagged +6 hours** after parent order | Strip `-R` and `LEFT JOIN` to parent delivered `order_id` (attributes refund to parent order's IST period) | `100%` linked |
| **Final Clean Delivered Orders** | **340,249 raw rows** | Post-cleaning delivered orders (16 weeks) | **316,981** (`173,726` post-launch) |

---

## M2. Unit Economics Waterfall (Post-Launch, 28 Sep – 22 Nov 2026)

Cost assumptions from `cost_sheet.json` and `cost_rider_by_hour.csv`:
- **Net revenue** = `0.22 × (GMV − discount) + delivery_fee`
- **Packaging** = `₹7.00 / order`
- **Rider cost** = `₹58` (00–03), `₹42` (04–05, 22–23), `₹34` (06–21)
- **Night store fixed cost** = `₹2,300 / night-enabled store / night` across **16 stores × 56 nights = 896 store-nights** (`₹20,60,800` total; **0** zero-order store-nights).

### By Hour Band

| Hour Band (IST) | Orders | AOV (₹) | Net Rev (₹) | Rider (₹) | Pack (₹) | Store Fixed (₹) | **CM / Order (₹)** | On-Time % | Refund % |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Night (00–04)** | 29,343 | 475.08 | 113.71 | 58.00 | 7.00 | 70.23 | **−21.52** | 80.31% | 2.72% |
| Morning (06–12) | 30,545 | 573.51 | 138.61 | 34.00 | 7.00 | 0.00 | **+97.61** | 66.46% | 1.88% |
| Afternoon (12–17) | 39,435 | 579.37 | 139.88 | 34.00 | 7.00 | 0.00 | **+98.88** | 67.13% | 1.80% |
| Evening (17–22) | 59,747 | 573.48 | 138.58 | 34.00 | 7.00 | 0.00 | **+97.58** | 66.10% | 1.77% |
| Late Eve (22–24) | 14,656 | 575.48 | 139.02 | 42.00 | 7.00 | 0.00 | **+90.02** | 67.34% | 1.85% |

*Sensitivity note:* If the 22% goods margin on refunded GMV is also deducted, Night CM/order is **−₹24.36** (Day: **+₹94.88**).

### Night Orders by City

| City | Night Orders | AOV (₹) | Pre-Store CM/Order (₹) | Store Fixed/Order (₹) | **Final CM/Order (₹)** | Orders/Store-Night |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Hyderabad** | 5,061 | 478.21 | +49.65 | 101.80 | **−52.14** | 22.6 |
| **Gurugram** | 5,239 | 471.39 | +47.68 | 98.34 | **−50.65** | 23.4 |
| **Mumbai** | 8,973 | 472.94 | +48.01 | 57.42 | **−9.41** | 40.1 |
| **Bengaluru** | 10,070 | 477.32 | +49.39 | 51.16 | **−1.77** | 45.0 |

**Key Insight:** Night orders *do* generate positive variable margin (`+₹48.71/order`), so the verdict hinges on **store-night order density**. At ~₹49 pre-store CM, each store needs **~47 night orders/night** to break even (`2300 / 49`). Bengaluru is already at 45.0 orders/store-night; Hyderabad and Gurugram are less than half that.

---

## M3. The 12 Business Questions — Answer Table

Full SQL queries are in [`sql/02_business_questions.sql`](../sql/02_business_questions.sql).

| # | Business Question | Answer | SQL Query Ref |
| :---: | :--- | :--- | :--- |
| 1 | Delivered orders after cleaning (all 16 weeks) | **316,981** | `02_business_questions.sql` — `Q1` |
| 2 | Net GMV (GMV − refunds) by city since launch, ranked | **1. Bengaluru ₹32,123,771.74** · **2. Mumbai ₹29,164,027.49** · **3. Gurugram ₹17,017,372.66** · **4. Hyderabad ₹16,815,852.52** | `02_business_questions.sql` — `Q2` |
| 3 | Share of orders since launch that are night (%) | **16.89%** (29,343 / 173,726) | `02_business_questions.sql` — `Q3` |
| 4 | AOV (GMV) of night and day orders since launch | **Night ₹475.08** · **Day ₹575.30** | `02_business_questions.sql` — `Q4` |
| 5 | On-time % for night and day orders since launch | **Night 80.31%** · **Day 66.58%** | `02_business_questions.sql` — `Q5` |
| 6 | Contribution margin / order (night vs day, incl. store-nights) | **Night −₹21.52** · **Day +₹97.17** | `02_business_questions.sql` — `Q6` |
| 7 | City with the most negative CM per night order | **Hyderabad (−₹52.14 / order)** | `02_business_questions.sql` — `Q7` |
| 8 | Night repeat rate (% with 2+ night orders since launch) | **85.72%** (7,687 / 8,968) | `02_business_questions.sql` — `Q8` |
| 9 | Refund rate (refunded GMV % of GMV), night vs day | **Night 2.72%** · **Day 1.81%** | `02_business_questions.sql` — `Q9` |
| 10 | Duplicate order rows removed | **3,702** (by `order_id`; only `1,133` exact full-row dupes) | `02_business_questions.sql` — `Q10` |
| 11 | Raw rows with timestamps stamped in UTC | **102,224** (all `legacy_pos`) | `02_business_questions.sql` — `Q11` |
| 12 | Experiment: night orders/user (free delivery vs control) & % lift | **0.7467 vs 0.6501 (+14.85% lift)** | `02_business_questions.sql` — `Q12` |

---

## M4. Free-Delivery Experiment Readout (Intent-to-Treat)

- **Sample:** `n = 42,000` assigned users on `2026-09-28` (`free_delivery`: **21,098**, `control`: **20,902**).
- **Randomization / Balance Checks:**
  - **SRM test:** $\chi^2 = 0.915$, **$p = 0.339$** → No sample ratio mismatch.
  - **City balance ($\chi^2 = 2.41$, $p = 0.493$):** Bengaluru `50.47%` treat (`7,255/14,374`), Mumbai `50.53%` (`6,387/12,641`), Gurugram `49.54%` (`3,729/7,527`), Hyderabad `49.97%` (`3,727/7,458`) → Balanced across all cities.
  - **Pre-launch orders/user (W1–W8):** `3.4076` vs `3.4141` (`diff = −0.0065`, **$p = 0.826$**) and **Pre-launch GMV/user:** `₹1,961.78` vs `₹1,972.91` (`p = 0.534`) → Well balanced.

| Metric | Free Delivery | Control | Diff | 95% CI | Lift % | p-value |
| :--- | ---: | ---: | ---: | :---: | ---: | ---: |
| Night Conversion Rate | 21.53% | 21.18% | +0.35 pp | `[−0.43, +1.14]` pp | +1.67% | 0.377 |
| **Night Orders / Assigned User** | **0.7467** | **0.6501** | **+0.0966** | `[+0.0670, +0.1262]` | **+14.85%** | `1.64e-10` |
| Night Orders / Buyer (Freq.) | 3.4685 | 3.0703 | +0.3982 | `[+0.3291, +0.4673]` | +12.97% | `1.37e-29` |
| Night AOV (₹) | 475.54 | 474.54 | +0.99 | `[−4.19, +6.18]` | +0.21% | 0.707 |
| Night CM Pre-Store / Order (₹) | **37.26** | **61.99** | **−24.73** | `[−25.86, −23.59]` | **−39.89%** | `< 1e-300` |
| Night CM Allocated / User (₹) | **−24.58** | **−5.41** | **−19.17** | `[−20.50, −17.84]` | N/A (both < 0) | `6.92e-176` |
| Post-Launch Day Orders / User | 3.4539 | 3.4213 | +0.0326 | `[−0.0260, +0.0912]` | +0.95% | 0.275 |

### Novelty Effect Check (Weeks 9–16)

| Week | W9 (Launch) | W10 | W11 | W12 | W13 | W14 | W15 | **W16** |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Free Delivery (ord/user) | 0.1084 | 0.1003 | 0.0954 | 0.0904 | 0.0883 | 0.0917 | 0.0880 | **0.0842** |
| Control (ord/user) | 0.0794 | 0.0789 | 0.0851 | 0.0790 | 0.0801 | 0.0815 | 0.0819 | **0.0843** |
| **Lift vs Control (%)** | **+36.57%** | **+27.19%** | **+12.05%** | **+14.42%** | **+10.19%** | **+12.51%** | **+7.47%** | **−0.03%** |

**Takeaway:** Evaluating only the 8-week average (`+14.85%`) is misleading. The subsidy's lift decayed steadily every week and hit **zero by Week 16**, proving it **failed to build a sticky habit** while burning **₹24.73/order** in margin.

---

## M6. CFO Memo

See standalone 1-page memo: [`report/CFO_MEMO.md`](CFO_MEMO.md).

---

## M7. AI Judgment: How I Used & Checked AI (and One Place It Was Wrong)

- **Where AI helped:** Rapidly scaffolding the DuckDB SQL cleaning pipeline, statistical test helpers (`erfc`-based z/chi² tests), Streamlit dashboard layout, and chart formatting.
- **How I verified every number:** Cross-checked every Python metric against independent SQL logic, asserted zero unmapped cities and zero store-city mismatches, verified 100% refund-to-parent linkage, and verified SRM + pre-launch balance before trusting experiment p-values.
- **One concrete place naive AI was wrong:**
  1. Initial automated EDA ran `df.drop_duplicates()` and reported **`1,133` duplicate rows**. Manually inspecting `order_id` duplicates revealed **`3,702` duplicate rows** — because **`2,569` extra duplicates** differed across `source_system`, `created_at` (IST vs UTC `Z`), and city spellings (`mumbai` vs `Mumbai`)!
  2. Similarly, a naive `status = 'REFUNDED'` time-window filter misclassifies **daytime orders refunded at night** because refund rows carry a **+6-hour timestamp lag** and a `-R` suffix on `order_id`. Catching both bugs shifted night refund rate, deduplicated order counts, and net GMV to their true values.

---

## Bonus Analyses (+30 pts)

1. **Day-Order Halo Check:** Free-delivery users placed `+0.0326` more daytime orders/user post-launch (`p = 0.275`, not significant). A DiD check comparing `(post − pre)` day orders for night buyers vs non-night buyers yields `−0.053` (`p = 0.089`, not significant). **No halo effect exists.**
2. **4-Week Night Demand Forecast (W17–W20):** Linear OLS trend on Weeks 9–16 (`−51.6` orders/week) with Student-t (`df = 6`) 95% prediction intervals predicts: **W17: 3,436** (`[3,162, 3,710]`) · **W18: 3,384** · **W19: 3,332** · **W20: 3,281**. *Limitation:* Extrapolates from `n = 8` weekly points assuming the current regime; removing free delivery and pausing Hyderbad/Gurugram will step-down baseline volume.
3. **"Ask the Data" Interactive Chat:** Built directly into the Streamlit dashboard (`app.py`, Tab 6) as a **deterministic rule-based Q&A** engine over verified pipeline metrics (not an LLM; zero external API keys required so it works live in any incognito browser).
