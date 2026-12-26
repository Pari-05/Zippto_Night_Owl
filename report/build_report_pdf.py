#!/usr/bin/env python3
"""Generate a clean, multi-page PDF report including the 1-page CFO memo."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
CHARTS_DIR = PROJECT_DIR / "charts"
OUT_PDF = Path(__file__).resolve().parent / "Zippto_Night_Owl_Report.pdf"


def add_text_page(pdf: PdfPages, title: str, subtitle: str, blocks: list[tuple[str, str]], footer: str) -> None:
    fig = plt.figure(figsize=(8.27, 11.69))  # A4 portrait
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")

    # Accent header bar
    ax.add_patch(plt.Rectangle((0, 0.915), 1, 0.085, color="#0F172A", transform=ax.transAxes))
    ax.text(0.06, 0.96, title, fontsize=18, fontweight="bold", color="white", va="center")
    ax.text(0.06, 0.932, subtitle, fontsize=10, color="#CBD5E1", va="center")

    y = 0.875
    for heading, body in blocks:
        ax.text(0.06, y, heading, fontsize=11.5, fontweight="bold", color="#0F766E", va="top")
        y -= 0.025
        ax.text(0.06, y, body, fontsize=9.3, color="#1E293B", va="top", linespacing=1.42, family="sans-serif")
        n_lines = body.count("\n") + 1
        y -= (n_lines * 0.0205 + 0.028)

    ax.text(0.06, 0.03, footer, fontsize=8, color="#64748B")
    pdf.savefig(fig)
    plt.close(fig)


def add_chart_page(pdf: PdfPages, title: str, chart_specs: list[tuple[str, Path, str]], footer: str) -> None:
    fig = plt.figure(figsize=(8.27, 11.69))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    ax.add_patch(plt.Rectangle((0, 0.93), 1, 0.07, color="#0F172A", transform=ax.transAxes))
    ax.text(0.06, 0.965, title, fontsize=16, fontweight="bold", color="white", va="center")

    positions = [
        [0.06, 0.50, 0.88, 0.37],
        [0.06, 0.08, 0.88, 0.37],
    ]
    for pos, (label, path, caption) in zip(positions, chart_specs):
        ax_lbl = fig.add_axes([pos[0], pos[1] + pos[3] + 0.005, pos[2], 0.03])
        ax_lbl.axis("off")
        ax_lbl.text(0, 0.2, label, fontsize=11.5, fontweight="bold", color="#0F172A")

        img_ax = fig.add_axes(pos)
        img_ax.imshow(mpimg.imread(path))
        img_ax.axis("off")

        cap_ax = fig.add_axes([pos[0], pos[1] - 0.028, pos[2], 0.026])
        cap_ax.axis("off")
        cap_ax.text(0, 0.4, caption, fontsize=8.7, color="#475569")

    ax.text(0.06, 0.025, footer, fontsize=8, color="#64748B")
    pdf.savefig(fig)
    plt.close(fig)


def main() -> None:
    with open(DATA_DIR / "results_summary.json", "r", encoding="utf-8") as f:
        s = json.load(f)
    q = s["questions"]
    a = s["audit"]

    with PdfPages(OUT_PDF) as pdf:
        # Page 1: 1-Page CFO Memo
        add_text_page(
            pdf,
            "CFO DECISION MEMO: Zippto Night Owl",
            "00:00–04:00 IST | 28 Sep – 22 Nov 2026 (56 nights, 173,726 post-launch delivered orders)",
            [
                ("DECISION: MODIFY & SHRINK — DO NOT KILL EVERYWHERE, DO NOT SUBSIDIZE",
                 "1. End the night free-delivery waiver immediately (test ₹25 fee + ₹399 MOV instead).\n"
                 "2. Pause overnight hours in Hyderabad and Gurugram (or consolidate 4 stores → 1–2 hubs).\n"
                 "3. Keep Bengaluru and Mumbai active with focus on reaching ≥47 orders/store-night."),
                ("EVIDENCE 1 — Losses Come From Fixed Store Overhead & Low-Density Cities",
                 f"• Night CM/order = ₹{q['Q6_cm_night_per_order']:.2f} (total −₹6.31 lakh) vs Day CM/order = +₹{q['Q6_cm_day_per_order']:.2f}.\n"
                 "• Variable margin is positive (+₹48.71/order pre-store). Fixed cost (₹2,300/store-night ×\n"
                 "  896 store-nights = ₹20.61 lakh, or ₹70.23/order) turns night negative overall.\n"
                 "• Hyderabad (−₹52.14) and Gurugram (−₹50.65) average only ~23 orders/store-night.\n"
                 "  Bengaluru (−₹1.77, ~45 orders/store-night) and Mumbai (−₹9.41, ~40) are near break-even."),
                ("EVIDENCE 2 — Free Delivery Is Pure Novelty & Destroys ₹24.73/Order",
                 "• Randomization checks pass: SRM p = 0.339; pre-launch orders/user balance p = 0.826.\n"
                 f"• Overall lift: {q['Q12_free_delivery_night_orders_per_user']:.4f} vs {q['Q12_control_night_orders_per_user']:.4f} night orders/user (+{q['Q12_lift_pct']:.2f}%, p = 1.6e-10).\n"
                 "• Weekly lift COLLAPSED: +36.6% (W9) → +27.2% (W10) → +12.0% (W11) → −0.03% (W16).\n"
                 "• Pre-store CM/order plunged −₹24.73/order (₹37.26 treat vs ₹61.99 ctrl, p < 1e-300)."),
                ("EVIDENCE 3 — Zero Daytime Halo Effect",
                 "• Post-launch day orders/user: +0.0326 vs control (p = 0.275, not significant).\n"
                 "• DiD check (night buyers vs non-night buyers, post − pre): −0.053 (p = 0.089).\n"
                 "• Free delivery at night does NOT drive profitable daytime habit."),
                ("RISKS & MITIGATIONS",
                 "• Churn risk (85.7% repeat rate): gate free delivery on ₹499+ basket MOV, not blanket waiver.\n"
                 "• Hub SLA risk: night on-time is 80.3% (vs 66.6% day), giving buffer for wider hub radii.\n"
                 "• Refund leakage: night refund rate is 2.72% vs 1.81% day — tighten night QC/packing.\n"
                 "• Idle riders: reallocate paused Hyderabad/Gurugram riders to 18:00–24:00 peak (66.6% on-time)."),
            ],
            "Page 1 | Zippto Night Owl — India AI Open Round 2 (Data Analyst · Build)",
        )

        # Page 2: Data Quality + 12 Questions
        add_text_page(
            pdf,
            "M1 Data Quality & M3 The 12 Business Questions",
            "Reproducible DuckDB SQL & Python audit trail (scripts/analyze.py, sql/*.sql)",
            [
                ("DATA QUALITY WATERFALL (orders.csv: 340,249 raw rows → 316,981 clean delivered)",
                 f"• UTC → IST conversion: {a['utc_raw_rows']:,} legacy_pos rows (+2,702 shifted into 00–04 IST window).\n"
                 f"• City spellings fixed: {a['city_variant_rows_fixed']:,} rows ({a['distinct_raw_city_spellings']} raw variants → 4 clean cities; 0 mismatches).\n"
                 f"• Duplicates removed: {a['dup_rows_removed_by_order_id']:,} by order_id (vs ONLY {a['exact_full_row_duplicates']:,} exact full-row dupes).\n"
                 f"• Test orders removed: {a['test_rows_removed_after_dedup']:,} deduped rows (917 raw, customer_id = C_TEST_QA).\n"
                 f"• Cancelled removed: {a['cancelled_rows_removed_after_dedup']:,} | Refunds linked (-R suffix): {a['refund_rows_linked_after_dedup']:,} (all 100% matched)."),
                ("THE 12 BUSINESS QUESTIONS — VERIFIED ANSWER KEY",
                 f"1.  Clean delivered orders (all 16 weeks):        {q['Q1_clean_delivered_all_16_weeks']:,}\n"
                 "2.  Net GMV by city since launch (ranked):        1) Bengaluru ₹32.12M  2) Mumbai ₹29.16M\n"
                 "                                                  3) Gurugram  ₹17.02M  4) Hyderabad ₹16.82M\n"
                 f"3.  Night order share since launch:               {q['Q3_night_share_pct']:.2f}% ({q['Q3_night_orders']:,} / {q['Q3_total_orders_since_launch']:,})\n"
                 f"4.  AOV (night vs day since launch):              Night ₹{q['Q4_aov_night']:.2f}  |  Day ₹{q['Q4_aov_day']:.2f}\n"
                 f"5.  On-time % (night vs day since launch):        Night {q['Q5_ontime_night_pct']:.2f}%  |  Day {q['Q5_ontime_day_pct']:.2f}%\n"
                 f"6.  CM / order (night vs day, incl. store-night): Night ₹{q['Q6_cm_night_per_order']:.2f}  |  Day +₹{q['Q6_cm_day_per_order']:.2f}\n"
                 f"7.  Most negative city CM / night order:          {q['Q7_worst_city_night_cm']} (₹{q['Q7_worst_city_night_cm_per_order']:.2f})\n"
                 f"8.  Night repeat rate (2+ orders since launch):   {q['Q8_night_repeat_rate_pct']:.2f}% ({q['Q8_repeat_night_customers']:,} / {q['Q8_total_night_customers']:,})\n"
                 f"9.  Refund rate (night vs day since launch):      Night {q['Q9_refund_rate_night_pct']:.2f}%  |  Day {q['Q9_refund_rate_day_pct']:.2f}%\n"
                 f"10. Duplicate order rows removed:                 {q['Q10_duplicate_rows_removed']:,} (by order_id)\n"
                 f"11. Raw rows stamped in UTC:                      {q['Q11_raw_utc_rows']:,} (legacy_pos)\n"
                 f"12. Experiment night orders/user & lift:          {q['Q12_free_delivery_night_orders_per_user']:.4f} vs {q['Q12_control_night_orders_per_user']:.4f} (+{q['Q12_lift_pct']:.2f}%)"),
                ("M7. AI JUDGMENT — ONE CONCRETE PLACE NAIVE AI WAS WRONG",
                 "• AI initially used df.drop_duplicates() and reported only 1,133 duplicate rows.\n"
                 "  Checking order_id caught 3,702 duplicates (+2,569 missed cross-system app/legacy_pos\n"
                 "  pairs differing in timezone format and city spelling).\n"
                 "• A naive status='REFUNDED' filter also misattributed day orders refunded +6 hrs later\n"
                 "  into the 00–04 IST night window. Stripping '-R' and joining to the parent order fixed it."),
            ],
            "Page 2 | Zippto Night Owl — India AI Open Round 2 (Data Analyst · Build)",
        )

        # Page 3: Unit Economics Charts
        add_chart_page(
            pdf,
            "M2 Unit Economics Visuals (Hour Band & City)",
            [
                ("1. Contribution Margin per Order by Hour Band",
                 CHARTS_DIR / "cm_by_hour_band.png",
                 "Only Night (00–04 IST) is negative (−₹21.52/order); all daytime bands earn +₹90 to +₹99/order."),
                ("2. Night CM/Order by City: Pre-Store vs After ₹2,300/Store-Night",
                 CHARTS_DIR / "night_cm_by_city.png",
                 "Every city earns ~+₹48–50/order pre-store; low density sinks Hyderabad & Gurugram below −₹50."),
            ],
            "Page 3 | Zippto Night Owl — India AI Open Round 2 (Data Analyst · Build)",
        )

        # Page 4: Experiment & Forecast Charts
        add_chart_page(
            pdf,
            "M4 Experiment Novelty Effect & Bonus 4-Week Forecast",
            [
                ("1. Weekly Night Orders per User & % Lift Decay (W9–W16)",
                 CHARTS_DIR / "experiment_weekly_lift.png",
                 "Free-delivery lift started at +36.57% in Week 9 and vanished completely to −0.03% by Week 16."),
                ("2. Bonus: 4-Week Night Demand Forecast (W17–W20)",
                 CHARTS_DIR / "night_demand_forecast.png",
                 "Trend of −51.6 orders/week predicts W17≈3,436 down to W20≈3,281 orders (±173 95% band)."),
            ],
            "Page 4 | Zippto Night Owl — India AI Open Round 2 (Data Analyst · Build)",
        )

    print(f"Wrote {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
