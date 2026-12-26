"""Zippto Night Owl — Interactive Analytics Dashboard (Streamlit).

Loads pre-aggregated cleaned cubes from ./data/ for instant, no-login deployment
on Streamlit Community Cloud.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ── Design Tokens (WCAG AA contrast, tinted neutrals) ──────────────────────────
COLORS = {
    "ink": "#0F172A",
    "slate": "#475569",
    "muted": "#64748B",
    "border": "#E2E8F0",
    "surface": "#F8FAFC",
    "pos": "#0F766E",     # emerald-teal
    "neg": "#DC2626",     # crimson
    "neg_dark": "#991B1B",
    "accent": "#2563EB",  # cobalt
    "day": "#0F766E",
    "night": "#DC2626",
}

BAND_ORDER = [
    "Night (00-04)",
    "Morning (06-12)",
    "Afternoon (12-17)",
    "Evening (17-22)",
    "Late Eve (22-24)",
]

DATA_DIR = Path(__file__).resolve().parent / "data"

st.set_page_config(
    page_title="Zippto Night Owl",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    f"""
    <style>
      .block-container {{ padding-top: 1.5rem; padding-bottom: 2rem; max-width: 1320px; }}
      div[data-testid="stMetric"] {{
        background: {COLORS['surface']};
        border: 1px solid {COLORS['border']};
        border-radius: 10px;
        padding: 12px 14px;
      }}
      div[data-testid="stMetricValue"] {{ font-variant-numeric: tabular-nums; color: {COLORS['ink']}; }}
      div[data-testid="stMetricLabel"] {{ color: {COLORS['slate']}; font-size: 0.82rem; }}
      .verdict-banner {{
        background: {COLORS['ink']};
        color: #F8FAFC;
        border-radius: 10px;
        padding: 14px 18px;
        margin-bottom: 1rem;
        font-size: 0.94rem;
        line-height: 1.45;
      }}
      .verdict-banner b {{ color: #5EEAD4; }}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def load_data() -> dict:
    """Load pre-aggregated dashboard artifacts once per session."""
    summary = json.loads((DATA_DIR / "results_summary.json").read_text(encoding="utf-8"))
    return {
        "summary": summary,
        "cube": pd.read_csv(DATA_DIR / "cube_metrics.csv"),
        "city_ue": pd.read_csv(DATA_DIR / "city_unit_economics.csv"),
        "hour_ue": pd.read_csv(DATA_DIR / "hour_unit_economics.csv"),
        "exp_weekly": pd.read_csv(DATA_DIR / "experiment_weekly.csv"),
        "forecast": pd.read_csv(DATA_DIR / "forecast_4wk.csv"),
        "repeat_city": pd.read_csv(DATA_DIR / "repeat_by_city.csv"),
    }


def inr(value: float, decimals: int = 0) -> str:
    """Format INR currency with consistent negative sign placement."""
    sign = "−" if value < 0 else ""
    return f"{sign}₹{abs(value):,.{decimals}f}"


def style_fig(fig: go.Figure, height: int = 380) -> go.Figure:
    """Apply consistent layout, grid, margins, and typography across charts."""
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=16, r=16, t=44, b=28),
        font=dict(color=COLORS["ink"], size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=None),
        hoverlabel=dict(bgcolor=COLORS["ink"], font_color="#FFFFFF"),
    )
    fig.update_xaxes(showgrid=False, linecolor=COLORS["border"])
    fig.update_yaxes(gridcolor="#F1F5F9", zerolinecolor=COLORS["border"])
    return fig


def answer_question(prompt: str, q: dict, summary: dict) -> tuple[str, str]:
    """Deterministic Q&A over verified summary metrics (no API key needed)."""
    p = prompt.lower()
    if any(k in p for k in ["worst", "most negative", "lose", "city"]):
        return ("success", f"**{q['Q7_worst_city_night_cm']}** loses the most at night: **{inr(q['Q7_worst_city_night_cm_per_order'], 2)}/order** (Gurugram: −₹50.65). Bengaluru is nearly break-even at **−₹1.77/order**.")
    if any(k in p for k in ["novelty", "week 16", "decay", "habit"]):
        return ("success", "Pure **novelty effect**. Free-delivery lift fell from **+36.57% (W9)** → **+12.05% (W11)** → **−0.03% (W16)**.")
    if any(k in p for k in ["free delivery", "experiment", "a/b", "ab", "kill", "stop", "decision"]):
        return ("success", "**End the free-delivery waiver.** Overall lift (+14.85%) vanished by W16 (−0.03%), destroyed **₹24.73/order** in margin (`p < 1e-300`), and produced no daytime halo (`p = 0.275`).")
    if any(k in p for k in ["duplicate", "dup", "clean", "utc", "refund"]):
        return ("success", f"Removed **{q['Q10_duplicate_rows_removed']:,}** duplicates by `order_id` (vs {q['Q10_exact_full_row_duplicates']:,} exact), converted **{q['Q11_raw_utc_rows']:,}** UTC rows to IST (+5:30), dropped **900** deduped test rows, and linked **10,005** deduped `-R` refund rows to parent orders.")
    if any(k in p for k in ["forecast", "next 4", "predict", "future"]):
        return ("success", f"Trend: **{summary['forecast_slope_orders_per_week']} orders/week**. Forecast: W17 ≈ **3,436** · W18 ≈ **3,384** · W19 ≈ **3,332** · W20 ≈ **3,281** (±173 95% band).")
    if any(k in p for k in ["margin", "cm", "unit economics", "profit"]):
        return ("success", f"Post-launch **Night CM/order = {inr(q['Q6_cm_night_per_order'], 2)}** vs **Day {inr(q['Q6_cm_day_per_order'], 2)}**. Variable night CM is **+₹48.71/order**; `₹2,300/store-night` adds **₹70.23/order**.")
    if any(k in p for k in ["halo", "day order"]):
        return ("success", "No daytime halo: free-delivery vs control day orders/user is **+0.033 (`p = 0.275`)**.")
    if re.search(r"repeat|retention", p):
        return ("success", f"Night repeat rate is **{q['Q8_night_repeat_rate_pct']:.2f}%** ({q['Q8_repeat_night_customers']:,} / {q['Q8_total_night_customers']:,} night buyers placed 2+ orders).")
    return ("info", "Ask about: **worst city**, **night margin**, **free delivery / novelty**, **duplicates / UTC**, **repeat rate**, **day halo**, or **forecast**.")


def main() -> None:
    d = load_data()
    summary = d["summary"]
    q, audit, exp = summary["questions"], summary["audit"], summary["experiment"]
    cube = d["cube"]

    # ── Sidebar Filters ────────────────────────────────────────────────────────
    st.sidebar.title("🦉 Night Owl")
    st.sidebar.caption("28 Sep – 22 Nov 2026 IST · Cleaned post-launch")

    all_cities = sorted(cube["city"].unique())
    sel_cities = st.sidebar.multiselect("City", all_cities, default=all_cities)

    avail_bands = [b for b in BAND_ORDER if b in cube["hour_band"].unique()]
    sel_bands = st.sidebar.multiselect("Hour band (IST)", avail_bands, default=avail_bands)

    all_weeks = sorted(cube["week_num"].unique())
    sel_weeks = st.sidebar.select_slider("Week range (W9 = launch)", options=all_weeks, value=(all_weeks[0], all_weeks[-1]))

    all_groups = sorted(cube["experiment_group"].unique())
    sel_groups = st.sidebar.multiselect("Experiment group", all_groups, default=all_groups)

    filt = cube[
        cube["city"].isin(sel_cities)
        & cube["hour_band"].isin(sel_bands)
        & cube["week_num"].between(sel_weeks[0], sel_weeks[1])
        & cube["experiment_group"].isin(sel_groups)
    ]

    # ── Header ─────────────────────────────────────────────────────────────────
    st.title("Zippto Night Owl — Profitability & Experiment Readout")
    st.markdown(
        "<div class='verdict-banner'>"
        "<b>Verdict: Modify &amp; Shrink.</b> End free delivery (W16 lift collapsed to −0.03%; −₹24.73/order margin hit), "
        "pause/consolidate <b>Hyderabad (−₹52.14)</b> &amp; <b>Gurugram (−₹50.65)</b>, and retain "
        "<b>Bengaluru (−₹1.77)</b> &amp; <b>Mumbai (−₹9.41)</b> with MOV-gated fees."
        "</div>",
        unsafe_allow_html=True,
    )

    if filt.empty:
        st.warning("No rows match the selected filters. Reset one or more sidebar filters.")
        return

    # ── KPI Strip (Dynamic to Filters) ─────────────────────────────────────────
    total_orders = int(filt["orders"].sum())
    total_gmv = float(filt["gmv"].sum())
    total_refund = float(filt["refund_gmv"].sum())
    total_cm = float(filt["cm_allocated"].sum())
    aov = total_gmv / total_orders
    cm_per_order = total_cm / total_orders
    on_time_pct = float(filt["on_time_orders"].sum()) / total_orders * 100.0
    refund_pct = total_refund / total_gmv * 100.0 if total_gmv > 0 else 0.0

    # ponytail: repeat_by_city is pre-aggregated post-launch by city (exact for city filter, approx when sliced by week/arm)
    rep_sub = d["repeat_city"][d["repeat_city"]["city"].isin(sel_cities)]
    night_repeat = float(rep_sub["repeat_customers"].sum() / rep_sub["night_customers"].sum() * 100.0) if len(rep_sub) else 0.0

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Orders", f"{total_orders:,}")
    k2.metric("Gross GMV", inr(total_gmv))
    k3.metric("AOV", inr(aov, 2))
    k4.metric("CM / Order", inr(cm_per_order, 2), f"Total {inr(total_cm)}", delta_color="normal" if cm_per_order >= 0 else "inverse")
    k5.metric("On-Time %", f"{on_time_pct:.2f}%")
    k6.metric("Night Repeat Rate", f"{night_repeat:.2f}%", help=f"Filtered refund rate: {refund_pct:.2f}% (city-level repeat rate across W9–W16)")

    # ── Tabs ───────────────────────────────────────────────────────────────────
    tab_ov, tab_ue, tab_exp, tab_dq, tab_bonus, tab_chat = st.tabs([
        "Overview",
        "Unit Economics",
        "A/B Experiment",
        "Data Quality & 12 Qs",
        "Bonus: Halo & Forecast",
        "Ask the Data",
    ])

    with tab_ov:
        left, right = st.columns(2)
        with left:
            by_wk = filt.groupby(["week_num", "period"], as_index=False)["orders"].sum()
            fig = px.line(
                by_wk, x="week_num", y="orders", color="period", markers=True,
                title="Weekly Orders by Period",
                labels={"week_num": "Week", "orders": "Orders"},
                color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]},
            )
            st.plotly_chart(style_fig(fig), use_container_width=True)

        with right:
            by_city = filt.groupby(["city", "period"], as_index=False).agg(gmv=("gmv", "sum"), refund_gmv=("refund_gmv", "sum"))
            by_city["net_gmv"] = by_city["gmv"] - by_city["refund_gmv"]
            fig = px.bar(
                by_city, x="city", y="net_gmv", color="period", barmode="group",
                title="Net GMV by City & Period",
                labels={"net_gmv": "Net GMV (₹)", "city": ""},
                color_discrete_map={"Night": COLORS["night"], "Day": COLORS["day"]},
            )
            st.plotly_chart(style_fig(fig), use_container_width=True)

        st.subheader("Drill-Down: City × Hour Band")
        dd = filt.groupby(["city", "hour_band"], as_index=False).agg(
            orders=("orders", "sum"),
            gmv=("gmv", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            cm_allocated=("cm_allocated", "sum"),
            on_time_orders=("on_time_orders", "sum"),
        )
        dd["aov"] = dd["gmv"] / dd["orders"]
        dd["cm_per_order"] = dd["cm_allocated"] / dd["orders"]
        dd["on_time_pct"] = dd["on_time_orders"] / dd["orders"] * 100.0
        dd["refund_pct"] = dd["refund_gmv"] / dd["gmv"] * 100.0
        st.dataframe(
            dd[["city", "hour_band", "orders", "gmv", "aov", "cm_per_order", "on_time_pct", "refund_pct"]].sort_values(["city", "hour_band"]),
            use_container_width=True,
            hide_index=True,
            column_config={
                "city": "City",
                "hour_band": "Hour Band",
                "orders": st.column_config.NumberColumn("Orders", format="%d"),
                "gmv": st.column_config.NumberColumn("GMV", format="₹%.0f"),
                "aov": st.column_config.NumberColumn("AOV", format="₹%.2f"),
                "cm_per_order": st.column_config.NumberColumn("CM / Order", format="₹%.2f"),
                "on_time_pct": st.column_config.NumberColumn("On-Time", format="%.2f%%"),
                "refund_pct": st.column_config.NumberColumn("Refund", format="%.2f%%"),
            },
        )

    with tab_ue:
        hour_ue = d["hour_ue"]
        nr = hour_ue[hour_ue["hour_band"] == "Night (00-04)"].iloc[0]
        goods_margin = float(nr["net_rev_per_order"] - nr["delivery_fee_per_order"])
        wf = go.Figure(go.Waterfall(
            orientation="v",
            measure=["relative", "relative", "relative", "relative", "relative", "total"],
            x=["Goods Margin<br>(22%)", "Delivery<br>Fee", "Rider<br>(₹58)", "Packaging<br>(₹7)", "Night Store<br>(₹2,300/night)", "Night CM<br>/ Order"],
            y=[goods_margin, float(nr["delivery_fee_per_order"]), -float(nr["rider_cost_per_order"]), -float(nr["packaging_per_order"]), -float(nr["store_cost_per_order"]), 0],
            text=[f"+₹{goods_margin:.1f}", f"+₹{nr['delivery_fee_per_order']:.1f}", f"−₹{nr['rider_cost_per_order']:.0f}", f"−₹{nr['packaging_per_order']:.0f}", f"−₹{nr['store_cost_per_order']:.1f}", f"−₹{abs(nr['cm_per_order']):.2f}"],
            textposition="outside",
            increasing={"marker": {"color": COLORS["pos"]}},
            decreasing={"marker": {"color": COLORS["neg"]}},
            totals={"marker": {"color": COLORS["neg_dark"]}},
        ))
        wf.update_layout(title="Night Order Contribution Margin Bridge (Incl. All 896 Store-Nights)", yaxis_title="₹ / Order")
        st.plotly_chart(style_fig(wf, height=400), use_container_width=True)

        c1, c2 = st.columns(2)
        with c1:
            fig_h = px.bar(
                hour_ue, x="hour_band", y="cm_per_order",
                color=hour_ue["cm_per_order"] < 0,
                color_discrete_map={True: COLORS["neg"], False: COLORS["pos"]},
                title="CM / Order by Hour Band",
                labels={"cm_per_order": "CM / Order (₹)", "hour_band": ""},
            )
            fig_h.update_layout(showlegend=False)
            st.plotly_chart(style_fig(fig_h), use_container_width=True)

        with c2:
            city_ue = d["city_ue"]
            fig_c = go.Figure()
            fig_c.add_bar(name="Pre-store CM", x=city_ue["city_clean"], y=city_ue["cm_pre_store_per_order"], marker_color=COLORS["accent"])
            fig_c.add_bar(name="After store cost", x=city_ue["city_clean"], y=city_ue["cm_per_order"], marker_color=COLORS["neg"])
            fig_c.update_layout(barmode="group", title="Night CM / Order by City", yaxis_title="₹ / Order")
            st.plotly_chart(style_fig(fig_c), use_container_width=True)

        st.dataframe(
            city_ue[["city_clean", "orders", "aov", "net_rev_per_order", "cm_pre_store_per_order", "store_cost_per_order", "cm_per_order", "cm_total"]],
            use_container_width=True,
            hide_index=True,
            column_config={
                "city_clean": "City",
                "orders": st.column_config.NumberColumn("Night Orders", format="%d"),
                "aov": st.column_config.NumberColumn("AOV", format="₹%.2f"),
                "net_rev_per_order": st.column_config.NumberColumn("Net Rev / Ord", format="₹%.2f"),
                "cm_pre_store_per_order": st.column_config.NumberColumn("Pre-Store CM", format="₹%.2f"),
                "store_cost_per_order": st.column_config.NumberColumn("Store Fixed", format="₹%.2f"),
                "cm_per_order": st.column_config.NumberColumn("Final CM / Ord", format="₹%.2f"),
                "cm_total": st.column_config.NumberColumn("Total Night CM", format="₹%.0f"),
            },
        )

    with tab_exp:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("SRM Check", f"p = {exp['srm_p_value']:.3f}", help=f"free_delivery: {exp['n_free_delivery']:,} | control: {exp['n_control']:,} | χ² = {exp['srm_chi2']:.3f}")
        m2.metric("Orders / User Lift", f"+{exp['night_orders_per_user']['lift_pct']:.2f}%", f"p = {exp['night_orders_per_user']['p_value']:.2e}")
        m3.metric("CM / Order Hit", inr(exp["night_cm_pre_store_per_order"]["diff"], 2), "vs Control", delta_color="inverse")
        m4.metric("Week 16 Lift", f"{d['exp_weekly'].iloc[-1]['lift_pct']:.2f}%", "From +36.57% (W9)", delta_color="inverse")

        ew = d["exp_weekly"]
        ca, cb = st.columns(2)
        with ca:
            fig_w = go.Figure()
            fig_w.add_scatter(x=ew["week_num"], y=ew["treat_per_user"], mode="lines+markers", name="Free delivery", line={"color": COLORS["accent"], "width": 2.5})
            fig_w.add_scatter(x=ew["week_num"], y=ew["ctrl_per_user"], mode="lines+markers", name="Control", line={"color": COLORS["muted"], "width": 2.5})
            fig_w.update_layout(title="Night Orders / Assigned User by Week", xaxis_title="Week", yaxis_title="Orders / User")
            st.plotly_chart(style_fig(fig_w), use_container_width=True)
        with cb:
            fig_l = px.bar(
                ew, x="week_num", y="lift_pct",
                title="Weekly % Lift Decay (Novelty Effect)",
                labels={"week_num": "Week", "lift_pct": "% Lift"},
                color=ew["lift_pct"] > 0,
                color_discrete_map={True: COLORS["pos"], False: COLORS["neg"]},
            )
            fig_l.update_layout(showlegend=False)
            st.plotly_chart(style_fig(fig_l), use_container_width=True)

        labels = {
            "pre_launch_orders_per_user": "Pre-launch Orders/User (Balance)",
            "night_conversion": "Night Conversion Rate",
            "night_orders_per_user": "Night Orders / Assigned User",
            "night_orders_per_buyer": "Night Orders / Buyer (Freq.)",
            "night_aov": "Night AOV (₹)",
            "night_cm_pre_store_per_order": "Night CM Pre-Store / Order (₹)",
            "night_cm_allocated_per_user": "Night CM Allocated / User (₹)",
            "post_day_orders_per_user": "Post-launch Day Orders / User",
        }
        exp_rows = [
            {
                "Metric": label,
                "Free Delivery": round(exp[k].get("mean_treat", exp[k].get("p_treat")), 4),
                "Control": round(exp[k].get("mean_ctrl", exp[k].get("p_ctrl")), 4),
                "Diff": round(exp[k]["diff"], 4),
                "95% CI": f"[{exp[k]['ci_low']:.4f}, {exp[k]['ci_high']:.4f}]",
                "Lift %": f"{exp[k]['lift_pct']:+.2f}%",
                "p-value": f"{exp[k]['p_value']:.4g}",
            }
            for k, label in labels.items()
        ]
        st.dataframe(pd.DataFrame(exp_rows), use_container_width=True, hide_index=True)

    with tab_dq:
        st.subheader("Data Cleaning Waterfall (M1)")
        audit_df = pd.DataFrame([
            ("Raw orders.csv rows", audit["raw_rows"], "16 weeks raw data"),
            ("UTC → IST converted (+05:30)", audit["utc_raw_rows"], f"+{audit['utc_night_shifted_in']:,} rows shifted into 00–04 IST"),
            ("City spellings standardized", audit["city_variant_rows_fixed"], f"{audit['distinct_raw_city_spellings']} spellings → 4 cities"),
            ("Duplicates removed (order_id)", -audit["dup_rows_removed_by_order_id"], f"vs {audit['exact_full_row_duplicates']:,} exact full-row dupes"),
            ("Test orders removed (C_TEST_QA)", -audit["test_rows_removed_after_dedup"], f"{audit['test_rows_raw']} raw rows"),
            ("Cancelled orders excluded", -audit["cancelled_rows_removed_after_dedup"], "Null delivered_minutes"),
            ("Refunds linked (−R suffix)", -audit["refund_rows_linked_after_dedup"], "Joined to parent order (avoids +6h lag)"),
            ("Clean delivered (all 16 weeks)", audit["clean_delivered_all_16_weeks"], f"{audit['clean_delivered_since_launch']:,} post-launch · {audit['total_store_nights']} store-nights"),
        ], columns=["Step", "Rows", "Note"])
        st.dataframe(audit_df, use_container_width=True, hide_index=True)

        st.subheader("12 Business Questions — Verified Answers (M3)")
        q_rows = [
            ("1", "Clean delivered orders (all 16 weeks)", f"{q['Q1_clean_delivered_all_16_weeks']:,}"),
            ("2", "Net GMV by city since launch (ranked)", "1. Bengaluru ₹32.12M · 2. Mumbai ₹29.16M · 3. Gurugram ₹17.02M · 4. Hyderabad ₹16.82M"),
            ("3", "Night share of orders since launch", f"{q['Q3_night_share_pct']:.2f}% ({q['Q3_night_orders']:,} / {q['Q3_total_orders_since_launch']:,})"),
            ("4", "AOV (night vs day)", f"Night ₹{q['Q4_aov_night']:.2f} · Day ₹{q['Q4_aov_day']:.2f}"),
            ("5", "On-time % (night vs day)", f"Night {q['Q5_ontime_night_pct']:.2f}% · Day {q['Q5_ontime_day_pct']:.2f}%"),
            ("6", "CM / order (night vs day)", f"Night −₹{abs(q['Q6_cm_night_per_order']):.2f} · Day +₹{q['Q6_cm_day_per_order']:.2f}"),
            ("7", "Most negative night CM / order city", f"{q['Q7_worst_city_night_cm']} (−₹{abs(q['Q7_worst_city_night_cm_per_order']):.2f})"),
            ("8", "Night repeat rate (2+ orders)", f"{q['Q8_night_repeat_rate_pct']:.2f}% ({q['Q8_repeat_night_customers']:,} / {q['Q8_total_night_customers']:,})"),
            ("9", "Refund rate (night vs day)", f"Night {q['Q9_refund_rate_night_pct']:.2f}% · Day {q['Q9_refund_rate_day_pct']:.2f}%"),
            ("10", "Duplicate order rows removed", f"{q['Q10_duplicate_rows_removed']:,} (only {q['Q10_exact_full_row_duplicates']:,} exact)"),
            ("11", "Raw UTC-stamped rows", f"{q['Q11_raw_utc_rows']:,}"),
            ("12", "Night orders/user & % lift", f"Free {q['Q12_free_delivery_night_orders_per_user']:.4f} vs Ctrl {q['Q12_control_night_orders_per_user']:.4f} (+{q['Q12_lift_pct']:.2f}%)"),
        ]
        st.dataframe(pd.DataFrame(q_rows, columns=["#", "Question", "Answer"]), use_container_width=True, hide_index=True)

    with tab_bonus:
        halo = summary["halo"]
        b1, b2, b3 = st.columns(3)
        b1.metric("Causal Day Orders Lift", f"{halo['exp_causal_day_orders_lift']['diff']:+.4f}", f"p = {halo['exp_causal_day_orders_lift']['p_value']:.3f}")
        b2.metric("DiD Day Change (Night vs Non)", f"{halo['did_diff_test']['diff']:+.4f}", f"p = {halo['did_diff_test']['p_value']:.3f}")
        b3.metric("Night / Non-Night Users", f"{halo['night_users_count']:,} / {halo['non_night_users_count']:,}")
        st.info("No statistically significant daytime halo exists under either the randomized comparison (p = 0.275) or DiD check (p = 0.089).")

        fc = d["forecast"]
        act, fut = fc[fc["type"] == "actual"], fc[fc["type"] == "forecast"]
        fig_fc = go.Figure()
        fig_fc.add_scatter(x=act["week_num"], y=act["orders"], mode="lines+markers", name="Actual (W9–W16)", line={"color": COLORS["ink"], "width": 2.5})
        fig_fc.add_scatter(x=[act["week_num"].iloc[-1]] + fut["week_num"].tolist(), y=[act["orders"].iloc[-1]] + fut["orders"].tolist(), mode="lines+markers", name="Forecast (W17–W20)", line={"color": COLORS["accent"], "width": 2.5, "dash": "dash"})
        fig_fc.add_scatter(x=fut["week_num"].tolist() + fut["week_num"].tolist()[::-1], y=fut["ci_high"].tolist() + fut["ci_low"].tolist()[::-1], fill="toself", fillcolor="rgba(37,99,235,0.14)", line={"color": "rgba(0,0,0,0)"}, name="95% Band")
        fig_fc.update_layout(title=f"4-Week Night Demand Forecast ({summary['forecast_slope_orders_per_week']} orders/week)", xaxis_title="Week", yaxis_title="Night Orders")
        st.plotly_chart(style_fig(fig_fc), use_container_width=True)
        st.dataframe(fut[["week_num", "week_start", "orders", "ci_low", "ci_high"]], use_container_width=True, hide_index=True)

    with tab_chat:
        st.caption("Ask about: *worst city* · *night margin* · *novelty effect* · *free delivery* · *duplicates / UTC* · *repeat rate* · *halo* · *forecast*")
        prompt = st.text_input("Ask the data (no API key needed):", placeholder="e.g., Should we kill free delivery at night?")
        if prompt:
            level, msg = answer_question(prompt, q, summary)
            getattr(st, level)(msg)


if __name__ == "__main__":
    main()
