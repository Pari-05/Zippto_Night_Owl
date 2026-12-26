# CFO DECISION MEMO — Zippto Night Owl (00:00–04:00 IST)

**To:** Chief Financial Officer, Zippto  
**From:** Data Analytics  
**Date:** 26 December 2026  
**Data window:** 28 September – 22 November 2026 (56 nights, 8 weeks post-launch; 173,726 cleaned delivered orders)

---

## Decision: **Modify & Shrink — Do NOT Kill Everywhere, Do NOT Subsidize**

1. **End the night free-delivery waiver immediately** (revert to paid delivery fee; test ₹25 + MOV ₹399).
2. **Pause overnight hours in Hyderabad and Gurugram** (or consolidate 4 stores → 1–2 hub stores per city).
3. **Keep night operations in Bengaluru and Mumbai** with fixed-cost discipline and a target of **≥47 orders/store-night** (break-even).

---

## 3 Pieces of Evidence

### 1. Night orders lose money — strictly because of fixed store overhead and low density in 2 cities
- Across all 4 cities, post-launch **Night CM/order = −₹21.52** (total loss **₹6.31 lakh** over 8 weeks) vs **Day CM/order = +₹97.17**.
- Variable unit economics are **actually positive** (`+₹48.71/order` pre-store: ₹113.71 net revenue − ₹58 rider − ₹7 packaging). The **₹2,300/store-night fixed cost** (₹20.61 lakh across 896 store-nights = **₹70.23/order**) flips night profitable → unprofitable.
- Losses are heavily concentrated: **Hyderabad (−₹52.14/order)** and **Gurugram (−₹50.65/order)** average ~22–23 orders/store-night, whereas **Bengaluru (−₹1.77/order)** and **Mumbai (−₹9.41/order)** are close to break-even.

### 2. Free delivery creates a textbook novelty spike, not a lasting habit
- The experiment is balanced (`SRM p = 0.339`, pre-launch orders/user `p = 0.826`).
- Overall, `free_delivery` generated **0.7467** night orders/user vs **0.6501** control (**+14.85% lift**, `p = 1.6×10⁻¹⁰`), driven by frequency (`+12.97%` orders/buyer), not new customer conversion (`+1.67%`, `p = 0.377`).
- **However, the lift collapsed over 8 weeks:** **+36.57% (W9)** → **+27.19% (W10)** → **+12.05% (W11)** → **+7.47% (W15)** → **−0.03% (W16)**.
- Meanwhile, waiving delivery fees destroyed **₹24.73/order** in contribution margin (`₹37.26` vs `₹61.99` control, `p < 10⁻³⁰⁰`).

### 3. There is no daytime halo to justify burning cash at night
- Comparing post-launch daytime orders per assigned user shows **no significant spillover**: `free_delivery` vs `control` = **+0.0326 orders/user (`p = 0.275`)**.
- A difference-in-differences check of pre- vs post-launch day orders likewise shows **no lift** (`−0.053`, `p = 0.089`).

---

## Key Risks & Mitigations

| Risk | Likelihood | Mitigation |
| :--- | :--- | :--- |
| Churn of high-repeat night buyers (85.7% repeat rate) when free delivery ends | Medium | Grandfather free delivery *only* above ₹499 basket MOV (protects CM/order while retaining core users). |
| Longer delivery times if Hyderabad/Gurugram consolidate to hub stores | Medium | Night on-time rate is currently **80.3%** (vs 66.6% day), giving buffer for slightly wider hub radii. |
| Refund leakage remains higher at night (**2.72%** vs **1.81%** day) | Medium | Audit night picking/packing QC; every 1pp cut in night refunds saves ~₹30k per 8 weeks in goods margin. |
| Residual fixed-cost leases/rider guarantees on paused shifts | Low–Med | Reallocate night-shift riders to 18:00–24:00 peak (where day on-time is only **66.6%**) to lift day SLA & revenue. |
