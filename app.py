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
    """Deterministic rule-based Q&A over verified summary metrics (no LLM / no API key needed)."""
    p = prompt.lower().strip()
    if any(k in p for k in ["net gmv", "gmv by city", "rank", "q2"]):
        rows = q["Q2_net_gmv_by_city_since_launch"]
        txt = " · ".join(f"{r['rank']}. **{r['city_clean']}** {inr(r['net_gmv'], 2)}" for r in rows)
        return ("success", f"Net GMV by city since launch: {txt}.")
    if any(k in p for k in ["worst", "most negative", "lose", "q7"]):
        return ("success", f"**{q['Q7_worst_city_night_cm']}** loses the most at night: **{inr(q['Q7_worst_city_night_cm_per_order'], 2)}/order** (Gurugram: −₹50.65). Bengaluru is nearly break-even at **−₹1.77/order**.")
    if any(k in p for k in ["novelty", "week 16", "decay", "habit"]):
        return ("success", "Pure **novelty effect**. Free-delivery lift fell from **+36.57% (W9)** → **+12.05% (W11)** → **−0.03% (W16)**.")
    if any(k in p for k in ["free delivery", "experiment", "a/b", "ab", "kill", "stop", "decision", "q12", "lift", "srm", "balance"]):
        return ("success", f"**End the free-delivery waiver.** Overall lift (**+{q['Q12_lift_pct']:.2f}%**, {q['Q12_free_delivery_night_orders_per_user']:.4f} vs {q['Q12_control_night_orders_per_user']:.4f} night orders/user) vanished by W16 (**−0.03%**), destroyed **₹24.73/order** in margin (`p < 1e-300`), and produced no daytime halo (`p = 0.275`). SRM `p = {summary['experiment']['srm_p_value']:.3f}`, city balance `p = {summary['experiment']['city_balance_p_value']:.3f}`.")
    if any(k in p for k in ["duplicate", "dup", "clean", "utc", "test order", "q10", "q11"]):
        return ("success", f"Removed **{q['Q10_duplicate_rows_removed']:,}** duplicates by `order_id` (vs {q['Q10_exact_full_row_duplicates']:,} exact), converted **{q['Q11_raw_utc_rows']:,}** UTC rows to IST (+5:30), dropped **900** deduped test rows (`C_TEST_QA`), and linked **10,005** deduped `-R` refund rows to parent orders.")
    if any(k in p for k in ["refund", "q9"]):
        return ("success", f"Post-launch refund rate (refunded GMV % of GMV): **Night {q['Q9_refund_rate_night_pct']:.2f}%** vs **Day {q['Q9_refund_rate_day_pct']:.2f}%**.")
    if any(k in p for k in ["on-time", "ontime", "sla", "promised", "q5"]):
        return ("success", f"Post-launch on-time delivery %: **Night {q['Q5_ontime_night_pct']:.2f}%** vs **Day {q['Q5_ontime_day_pct']:.2f}%**.")
    if any(k in p for k in ["aov", "average order", "basket", "q4"]):
        return ("success", f"Post-launch AOV: **Night ₹{q['Q4_aov_night']:.2f}** vs **Day ₹{q['Q4_aov_day']:.2f}**.")
    if any(k in p for k in ["share", "night order", "q3"]):
        return ("success", f"Night share since launch: **{q['Q3_night_share_pct']:.2f}%** ({q['Q3_night_orders']:,} of {q['Q3_total_orders_since_launch']:,} delivered orders).")
    if any(k in p for k in ["total", "delivered", "16 week", "q1"]):
        return ("success", f"Total clean delivered orders across all 16 weeks: **{q['Q1_clean_delivered_all_16_weeks']:,}** ({q['Q3_total_orders_since_launch']:,} post-launch).")
    if any(k in p for k in ["forecast", "next 4", "predict", "future"]):
        return ("success", f"Linear trend: **{summary['forecast_slope_orders_per_week']} orders/week** (W9–W16). Forecast: W17 ≈ **3,436** · W18 ≈ **3,384** · W19 ≈ **3,332** · W20 ≈ **3,281** (Student-t 95% PI).")
    if any(k in p for k in ["margin", "cm", "unit economics", "profit", "q6"]):
        return ("success", f"Post-launch **Night CM/order = {inr(q['Q6_cm_night_per_order'], 2)}** vs **Day {inr(q['Q6_cm_day_per_order'], 2)}**. Variable night CM is **+₹48.71/order**; `₹2,300/store-night` across 896 store-nights adds **₹70.23/order**.")
    if any(k in p for k in ["halo", "day order"]):
        return ("success", "No daytime halo: free-delivery vs control day orders/user is **+0.0326 (`p = 0.275`)**; DiD check is **−0.053 (`p = 0.089`)**.")
    if re.search(r"repeat|retention|q8", p):
        return ("success", f"Night repeat rate is **{q['Q8_night_repeat_rate_pct']:.2f}%** ({q['Q8_repeat_night_customers']:,} / {q['Q8_total_night_customers']:,} night buyers placed 2+ orders).")
    if "city" in p:
        return ("success", f"**{q['Q7_worst_city_night_cm']}** has the worst night CM (**{inr(q['Q7_worst_city_night_cm_per_order'], 2)}/order**), while **Bengaluru** leads Net GMV (**₹32.12M**) and is near break-even (**−₹1.77/order**).")
    return ("info", "Ask about any of the 12 questions or analyses: **total orders (Q1)**, **net GMV by city (Q2)**, **night share (Q3)**, **AOV (Q4)**, **on-time % (Q5)**, **CM/margin (Q6)**, **worst city (Q7)**, **repeat rate (Q8)**, **refund rate (Q9)**, **duplicates/UTC (Q10–Q11)**, **experiment/novelty (Q12)**, **day halo**, or **forecast**.")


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

    # Repeat rate is pre-aggregated by city across W9-W16 night buyers
    night_selected = "Night (00-04)" in sel_bands
    if night_selected:
        rep_sub = d["repeat_city"][d["repeat_city"]["city"].isin(sel_cities)]
        night_repeat_val = float(rep_sub["repeat_customers"].sum() / rep_sub["night_customers"].sum() * 100.0) if len(rep_sub) else 0.0
        night_repeat_str = f"{night_repeat_val:.2f}%"
        is_full_slice = (sel_weeks == (all_weeks[0], all_weeks[-1])) and (set(sel_groups) == set(all_groups))
        repeat_help = (
            f"Filtered refund rate: {refund_pct:.2f}%"
            if is_full_slice
            else f"Filtered refund rate: {refund_pct:.2f}% (Note: repeat rate is city-level across all W9–W16 night buyers)"
        )
    else:
        night_repeat_str = "N/A"
        repeat_help = f"Night (00-04) excluded from filter. Filtered refund rate: {refund_pct:.2f}%"

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Orders", f"{total_orders:,}")
    k2.metric("Gross GMV", inr(total_gmv))
    k3.metric("AOV", inr(aov, 2))
    k4.metric("CM / Order", inr(cm_per_order, 2), f"Total {inr(total_cm)}", delta_color="normal" if cm_per_order >= 0 else "inverse")
    k5.metric("On-Time %", f"{on_time_pct:.2f}%")
    k6.metric("Night Repeat Rate", night_repeat_str, help=repeat_help)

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
        hour_ue_f = (
            filt.groupby("hour_band", as_index=False)
            .agg(
                orders=("order_id" if "order_id" in filt.columns else "orders", "sum"),
                gmv=("gmv", "sum"),
                net_revenue=("net_revenue", "sum"),
                delivery_fee=("delivery_fee", "sum"),
                rider_cost=("rider_cost", "sum"),
                packaging_cost=("packaging_cost", "sum"),
                store_night_cost=("store_night_cost", "sum"),
                cm_pre_store=("cm_pre_store", "sum"),
                cm_allocated=("cm_allocated", "sum"),
            )
        )
        hour_ue_f["net_rev_per_order"] = hour_ue_f["net_revenue"] / hour_ue_f["orders"]
        hour_ue_f["delivery_fee_per_order"] = hour_ue_f["delivery_fee"] / hour_ue_f["orders"]
        hour_ue_f["rider_cost_per_order"] = hour_ue_f["rider_cost"] / hour_ue_f["orders"]
        hour_ue_f["packaging_per_order"] = hour_ue_f["packaging_cost"] / hour_ue_f["orders"]
        hour_ue_f["store_cost_per_order"] = hour_ue_f["store_night_cost"] / hour_ue_f["orders"]
        hour_ue_f["cm_per_order"] = hour_ue_f["cm_allocated"] / hour_ue_f["orders"]
        hour_ue_f["sort_idx"] = hour_ue_f["hour_band"].map({b: i for i, b in enumerate(BAND_ORDER)})
        hour_ue_f = hour_ue_f.sort_values("sort_idx").drop(columns="sort_idx")

        night_rows_f = hour_ue_f[hour_ue_f["hour_band"] == "Night (00-04)"]
        if not night_rows_f.empty:
            nr = night_rows_f.iloc[0]
            goods_margin = float(nr["net_rev_per_order"] - nr["delivery_fee_per_order"])
            cm_val = float(nr["cm_per_order"])
            cm_lbl = f"+₹{cm_val:.2f}" if cm_val >= 0 else f"−₹{abs(cm_val):.2f}"
            wf = go.Figure(go.Waterfall(
                orientation="v",
                measure=["relative", "relative", "relative", "relative", "relative", "total"],
                x=["Goods Margin<br>(22%)", "Delivery<br>Fee", "Rider<br>(₹58)", "Packaging<br>(₹7)", "Night Store<br>(₹2,300/night)", "Night CM<br>/ Order"],
                y=[goods_margin, float(nr["delivery_fee_per_order"]), -float(nr["rider_cost_per_order"]), -float(nr["packaging_per_order"]), -float(nr["store_cost_per_order"]), 0],
                text=[f"+₹{goods_margin:.1f}", f"+₹{nr['delivery_fee_per_order']:.1f}", f"−₹{nr['rider_cost_per_order']:.0f}", f"−₹{nr['packaging_per_order']:.0f}", f"−₹{nr['store_cost_per_order']:.1f}", cm_lbl],
                textposition="outside",
                increasing={"marker": {"color": COLORS["pos"]}},
                decreasing={"marker": {"color": COLORS["neg"]}},
                totals={"marker": {"color": COLORS["pos"] if cm_val >= 0 else COLORS["neg_dark"]}},
            ))
            wf.update_layout(title="Night Order Contribution Margin Bridge (Filtered)", yaxis_title="₹ / Order")
            st.plotly_chart(style_fig(wf, height=400), use_container_width=True)
        else:
            st.info("Select **Night (00-04)** in the Hour band filter to view the Night Order Contribution Margin Bridge.")

        c1, c2 = st.columns(2)
        with c1:
            fig_h = px.bar(
                hour_ue_f, x="hour_band", y="cm_per_order",
                color=hour_ue_f["cm_per_order"] < 0,
                color_discrete_map={True: COLORS["neg"], False: COLORS["pos"]},
                title="CM / Order by Hour Band (Filtered)",
                labels={"cm_per_order": "CM / Order (₹)", "hour_band": ""},
            )
            fig_h.update_layout(showlegend=False)
            st.plotly_chart(style_fig(fig_h), use_container_width=True)

        filt_night = filt[filt["period"] == "Night"]
        if not filt_night.empty:
            city_ue_f = (
                filt_night.groupby("city", as_index=False)
                .agg(
                    orders=("orders", "sum"),
                    gmv=("gmv", "sum"),
                    net_revenue=("net_revenue", "sum"),
                    cm_pre_store=("cm_pre_store", "sum"),
                    store_night_cost=("store_night_cost", "sum"),
                    cm_total=("cm_allocated", "sum"),
                )
                .rename(columns={"city": "city_clean"})
            )
            city_ue_f["aov"] = city_ue_f["gmv"] / city_ue_f["orders"]
            city_ue_f["net_rev_per_order"] = city_ue_f["net_revenue"] / city_ue_f["orders"]
            city_ue_f["cm_pre_store_per_order"] = city_ue_f["cm_pre_store"] / city_ue_f["orders"]
            city_ue_f["store_cost_per_order"] = city_ue_f["store_night_cost"] / city_ue_f["orders"]
            city_ue_f["cm_per_order"] = city_ue_f["cm_total"] / city_ue_f["orders"]
            city_ue_f = city_ue_f.sort_values("cm_per_order", ascending=True)

            with c2:
                fig_c = go.Figure()
                fig_c.add_bar(name="Pre-store CM", x=city_ue_f["city_clean"], y=city_ue_f["cm_pre_store_per_order"], marker_color=COLORS["accent"])
                fig_c.add_bar(name="After store cost", x=city_ue_f["city_clean"], y=city_ue_f["cm_per_order"], marker_color=COLORS["neg"])
                fig_c.update_layout(barmode="group", title="Night CM / Order by City (Filtered)", yaxis_title="₹ / Order")
                st.plotly_chart(style_fig(fig_c), use_container_width=True)

            st.dataframe(
                city_ue_f[["city_clean", "orders", "aov", "net_rev_per_order", "cm_pre_store_per_order", "store_cost_per_order", "cm_per_order", "cm_total"]],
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
        else:
            with c2:
                st.info("Select **Night (00-04)** in the Hour band filter to view Night CM by City.")

    with tab_exp:
        ew_f = d["exp_weekly"]
        ew_f = ew_f[ew_f["week_num"].between(sel_weeks[0], sel_weeks[1])]
        last_wk = ew_f.iloc[-1]
        first_wk = ew_f.iloc[0]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("SRM Check", f"p = {exp['srm_p_value']:.3f}", help=f"free_delivery: {exp['n_free_delivery']:,} | control: {exp['n_control']:,} | χ² = {exp['srm_chi2']:.3f} | City balance p = {exp['city_balance_p_value']:.3f}")
        m2.metric("Orders / User Lift (W9–W16)", f"+{exp['night_orders_per_user']['lift_pct']:.2f}%", f"p = {exp['night_orders_per_user']['p_value']:.2e}")
        m3.metric("CM / Order Hit", inr(exp["night_cm_pre_store_per_order"]["diff"], 2), "vs Control", delta_color="inverse")
        m4.metric(f"Week {int(last_wk['week_num'])} Lift", f"{last_wk['lift_pct']:+.2f}%", f"From {first_wk['lift_pct']:+.2f}% (W{int(first_wk['week_num'])})", delta_color="inverse" if last_wk["lift_pct"] <= 0 else "normal")

        ca, cb = st.columns(2)
        with ca:
            fig_w = go.Figure()
            fig_w.add_scatter(x=ew_f["week_num"], y=ew_f["treat_per_user"], mode="lines+markers", name="Free delivery", line={"color": COLORS["accent"], "width": 2.5})
            fig_w.add_scatter(x=ew_f["week_num"], y=ew_f["ctrl_per_user"], mode="lines+markers", name="Control", line={"color": COLORS["muted"], "width": 2.5})
            fig_w.update_layout(title="Night Orders / Assigned User by Week", xaxis_title="Week", yaxis_title="Orders / User")
            st.plotly_chart(style_fig(fig_w), use_container_width=True)
        with cb:
            fig_l = px.bar(
                ew_f, x="week_num", y="lift_pct",
                title="Weekly % Lift Decay (Novelty Effect)",
                labels={"week_num": "Week", "lift_pct": "% Lift"},
                color=ew_f["lift_pct"] > 0,
                color_discrete_map={True: COLORS["pos"], False: COLORS["neg"]},
            )
            fig_l.update_layout(showlegend=False)
            st.plotly_chart(style_fig(fig_l), use_container_width=True)

        labels = {
            "pre_launch_orders_per_user": "Pre-launch Orders/User (Balance)",
            "pre_launch_gmv_per_user": "Pre-launch GMV/User (Balance, ₹)",
            "night_conversion": "Night Conversion Rate",
            "night_orders_per_user": "Night Orders / Assigned User",
            "night_orders_per_buyer": "Night Orders / Buyer (Freq.)",
            "night_aov": "Night AOV (₹)",
            "night_cm_pre_store_per_order": "Night CM Pre-Store / Order (₹)",
            "night_cm_allocated_per_user": "Night CM Allocated / User (₹)",
            "post_day_orders_per_user": "Post-launch Day Orders / User",
        }
        exp_rows = []
        for k, label in labels.items():
            v_t = exp[k].get("mean_treat", exp[k].get("p_treat"))
            v_c = exp[k].get("mean_ctrl", exp[k].get("p_ctrl"))
            lift_str = "N/A (both < 0)" if (v_t < 0 and v_c < 0) else f"{exp[k]['lift_pct']:+.2f}%"
            exp_rows.append({
                "Metric": label,
                "Free Delivery": round(v_t, 4),
                "Control": round(v_c, 4),
                "Diff": round(exp[k]["diff"], 4),
                "95% CI": f"[{exp[k]['ci_low']:.4f}, {exp[k]['ci_high']:.4f}]",
                "Lift %": lift_str,
                "p-value": f"{exp[k]['p_value']:.4g}",
            })
        st.dataframe(pd.DataFrame(exp_rows), use_container_width=True, hide_index=True)

        if "city_balance" in exp:
            st.subheader(f"Randomization Balance Across Cities (χ² = {exp['city_balance_chi2']:.2f}, p = {exp['city_balance_p_value']:.3f})")
            cb_df = pd.DataFrame(exp["city_balance"])
            st.dataframe(cb_df, use_container_width=True, hide_index=True)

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
        st.caption("Deterministic rule-based Q&A over verified pipeline metrics (no LLM / no API key required). Ask about any of Q1–Q12, unit economics, experiment/novelty, city balance, day halo, or 4-week forecast.")
        if "chat_history" not in st.session_state:
            st.session_state.chat_history = []
        for role, content in st.session_state.chat_history:
            with st.chat_message(role):
                st.markdown(content)
        prompt = st.chat_input("Ask the data (e.g., Should we kill free delivery at night? or What is net GMV by city?)")
        if prompt:
            st.session_state.chat_history.append(("user", prompt))
            with st.chat_message("user"):
                st.markdown(prompt)
            _, msg = answer_question(prompt, q, summary)
            st.session_state.chat_history.append(("assistant", msg))
            with st.chat_message("assistant"):
                st.markdown(msg)


if __name__ == "__main__":
    main()
