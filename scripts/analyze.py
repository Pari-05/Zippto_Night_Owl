#!/usr/bin/env python3
"""End-to-end reproducible analysis pipeline for Zippto Night Owl (v1.1).

Produces verified answers for all 12 business questions (M3), data quality audit (M1),
unit economics waterfalls (M2), A/B experiment readout with SRM/p-values/CIs/novelty (M4),
bonus halo & 4-week forecast analyses, aggregated data cubes for the Streamlit dashboard (M5),
and publication-ready matplotlib charts for the PDF report.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path

import numpy as np
import pandas as pd

# ── Paths ──────────────────────────────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
DEFAULT_RAW_DIR = Path(os.environ.get("ZIPPTO_RAW_DIR", str(PROJECT_DIR.parent)))
DATA_DIR = PROJECT_DIR / "data"
CHARTS_DIR = PROJECT_DIR / "charts"

DATA_DIR.mkdir(parents=True, exist_ok=True)
CHARTS_DIR.mkdir(parents=True, exist_ok=True)

# ── Constants ──────────────────────────────────────────────────────────────────
LAUNCH_TS = pd.Timestamp("2026-09-28 00:00:00")
DATASET_START = pd.Timestamp("2026-08-03 00:00:00")
NIGHT_END_HOUR = 4  # Night = [00:00, 04:00) IST

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

Z_95 = 1.959963984540054


# ── Exact Statistical Helpers (stdlib/numpy, zero extra dependencies) ──────────
def normal_two_sided_p(z: float) -> float:
    """Two-sided p-value from standard normal z-statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def chi2_df1_p(chi2: float) -> float:
    """Upper-tail p-value for chi-square distribution with df=1."""
    # For df=1, chi2 = Z^2, so P(Chi2 >= x) = erfc(sqrt(x / 2)).
    return math.erfc(math.sqrt(max(chi2, 0.0) / 2.0))


def two_prop_z_test(x1: int, n1: int, x2: int, n2: int) -> dict[str, float]:
    """Two-sided z-test and 95% Wald CI for difference in proportions (p1 - p2)."""
    p1 = x1 / n1
    p2 = x2 / n2
    diff = p1 - p2
    p_pool = (x1 + x2) / (n1 + n2)
    se_pool = math.sqrt(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2))
    z = diff / se_pool if se_pool > 0 else 0.0
    se_unpool = math.sqrt(p1 * (1.0 - p1) / n1 + p2 * (1.0 - p2) / n2)
    return {
        "p_treat": p1,
        "p_ctrl": p2,
        "diff": diff,
        "lift_pct": (p1 / p2 - 1.0) * 100.0 if p2 > 0 else 0.0,
        "ci_low": diff - Z_95 * se_unpool,
        "ci_high": diff + Z_95 * se_unpool,
        "z": z,
        "p_value": normal_two_sided_p(z),
    }


def welch_t_test(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    """Large-sample Welch two-sample test (normal approx; n >= 20k per arm)."""
    n1, n2 = len(a), len(b)
    m1, m2 = float(np.mean(a)), float(np.mean(b))
    v1, v2 = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))
    diff = m1 - m2
    se = math.sqrt(v1 / n1 + v2 / n2)
    t_stat = diff / se if se > 0 else 0.0
    return {
        "mean_treat": m1,
        "mean_ctrl": m2,
        "diff": diff,
        "lift_pct": (m1 / m2 - 1.0) * 100.0 if m2 != 0 else 0.0,
        "ci_low": diff - Z_95 * se,
        "ci_high": diff + Z_95 * se,
        "z_or_t": t_stat,
        "p_value": normal_two_sided_p(t_stat),
    }


def hour_band_label(hour: int) -> str:
    """Map IST hour (0-23) to a business hour band."""
    if 0 <= hour < 4:
        return "Night (00-04)"
    if 4 <= hour < 6:
        return "Early (04-06)"
    if 6 <= hour < 12:
        return "Morning (06-12)"
    if 12 <= hour < 17:
        return "Afternoon (12-17)"
    if 17 <= hour < 22:
        return "Evening (17-22)"
    return "Late Eve (22-24)"


def load_and_clean(raw_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load raw datasets, clean orders with full audit trail, and return clean tables."""
    with open(raw_dir / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    rider_costs = pd.read_csv(raw_dir / "cost_rider_by_hour.csv")
    stores = pd.read_csv(raw_dir / "stores.csv")
    customers = pd.read_csv(raw_dir / "customers.csv")
    exp = pd.read_csv(raw_dir / "experiment_assignment.csv")
    raw = pd.read_csv(raw_dir / "orders.csv")

    raw_rows = len(raw)
    utc_raw_rows = int(raw["source_system"].eq("legacy_pos").sum())
    exact_dups = int(raw.duplicated().sum())

    # 1. Normalize timestamps to IST (naive timestamp representing Asia/Kolkata wall clock)
    ts_ist = pd.Series(pd.NaT, index=raw.index, dtype="datetime64[ns]")
    is_app = raw["source_system"] == "app"
    is_leg = raw["source_system"] == "legacy_pos"
    ts_ist.loc[is_app] = pd.to_datetime(raw.loc[is_app, "created_at"])
    ts_ist.loc[is_leg] = (
        pd.to_datetime(raw.loc[is_leg, "created_at"], utc=True)
        .dt.tz_convert("Asia/Kolkata")
        .dt.tz_localize(None)
    )
    raw["ts_ist"] = ts_ist

    # Impact of UTC->IST conversion on the 00-04 window for legacy_pos raw rows
    leg_utc_hour = pd.to_datetime(raw.loc[is_leg, "created_at"], utc=True).dt.hour
    leg_ist_hour = raw.loc[is_leg, "ts_ist"].dt.hour
    utc_night_before = int((leg_utc_hour < NIGHT_END_HOUR).sum())
    ist_night_after = int((leg_ist_hour < NIGHT_END_HOUR).sum())

    # 2. Normalize city names
    raw["city_clean"] = raw["city"].str.strip().str.lower().map(CITY_MAP)
    if raw["city_clean"].isna().any():
        bad = raw.loc[raw["city_clean"].isna(), "city"].unique().tolist()
        raise ValueError(f"Unmapped city spellings found: {bad}")
    city_variants_fixed = int((raw["city"] != raw["city_clean"]).sum())
    distinct_raw_cities = int(raw["city"].nunique())

    # 3. Deduplicate on order_id (preferring 'app' row over 'legacy_pos', then earliest ts_ist)
    raw["src_rank"] = np.where(raw["source_system"] == "app", 0, 1)
    raw_sorted = raw.sort_values(["order_id", "src_rank", "ts_ist"])
    dup_mask = raw_sorted.duplicated(subset=["order_id"], keep="first")
    dedup = raw_sorted[~dup_mask].copy()
    dup_rows_removed = raw_rows - len(dedup)
    dup_by_status = raw_sorted.loc[dup_mask, "status"].value_counts().to_dict()

    # 4. Separate test orders, cancellations, refunds, and delivered orders
    raw_test_mask = raw["is_test"].fillna(False) | (raw["customer_id"] == "C_TEST_QA")
    dedup_test_mask = dedup["is_test"].fillna(False) | (dedup["customer_id"] == "C_TEST_QA")
    test_rows_after_dedup = int(dedup_test_mask.sum())
    test_rows_raw = int(raw_test_mask.sum())
    non_test = dedup[~dedup_test_mask].copy()

    cancelled_rows = int((non_test["status"] == "CANCELLED").sum())
    refund_rows = non_test[non_test["status"] == "REFUNDED"].copy()
    delivered = non_test[non_test["status"] == "DELIVERED"].copy()

    # 5. Link refunds to parent delivered orders by stripping '-R' suffix
    refund_rows["base_order_id"] = refund_rows["order_id"].str.replace(r"-R$", "", regex=True)
    refund_agg = (
        refund_rows.groupby("base_order_id", as_index=False)
        .agg(refund_gmv_neg=("gmv", "sum"), refund_count=("order_id", "count"))
    )
    delivered = delivered.merge(
        refund_agg, left_on="order_id", right_on="base_order_id", how="left"
    )
    delivered["refund_gmv_neg"] = delivered["refund_gmv_neg"].fillna(0.0)
    delivered["refund_gmv"] = -delivered["refund_gmv_neg"]
    delivered["is_refunded"] = delivered["refund_count"].fillna(0) > 0
    delivered.drop(columns=["base_order_id", "refund_count"], inplace=True)

    # 6. Enrich delivered orders with time dimensions, costs, store, and experiment group
    delivered["order_date"] = delivered["ts_ist"].dt.normalize()
    delivered["hour"] = delivered["ts_ist"].dt.hour
    delivered["hour_band"] = delivered["hour"].map(hour_band_label)
    delivered["is_night"] = delivered["hour"] < NIGHT_END_HOUR
    delivered["period"] = np.where(delivered["is_night"], "Night", "Day")
    delivered["since_launch"] = delivered["ts_ist"] >= LAUNCH_TS
    delivered["week_num"] = ((delivered["order_date"] - DATASET_START).dt.days // 7) + 1
    delivered["on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

    # Join rider cost by hour, store metadata, and experiment group
    delivered = delivered.merge(rider_costs, on="hour", how="left")
    delivered = delivered.merge(stores[["store_id", "night_enabled"]], on="store_id", how="left")
    delivered = delivered.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="left")

    # Unit economics per order (excluding fixed night store cost, which is allocated by store-night)
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    delivered["net_gmv"] = delivered["gmv"] - delivered["refund_gmv"]
    delivered["net_revenue"] = gm_rate * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"]
    delivered["packaging_cost"] = pkg_cost
    delivered["cm_pre_store"] = (
        delivered["net_revenue"] - delivered["rider_cost_per_order"] - delivered["packaging_cost"]
    )

    # Build store-nights table for night-enabled stores since launch (including zero-order nights!)
    store_cost_per_night = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    launch_dates = pd.date_range(
        start=LAUNCH_TS.normalize(),
        end=delivered["order_date"].max(),
        freq="D",
    )
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]].copy()
    store_nights = (
        night_stores.assign(_key=1)
        .merge(pd.DataFrame({"order_date": launch_dates, "_key": 1}), on="_key")
        .drop(columns="_key")
    )
    night_counts = (
        delivered[delivered["since_launch"] & delivered["is_night"]]
        .groupby(["store_id", "order_date"], as_index=False)
        .agg(orders=("order_id", "count"), gmv=("gmv", "sum"))
    )
    store_nights = store_nights.merge(night_counts, on=["store_id", "order_date"], how="left")
    store_nights["orders"] = store_nights["orders"].fillna(0).astype(int)
    store_nights["gmv"] = store_nights["gmv"].fillna(0.0)
    store_nights["fixed_cost"] = store_cost_per_night
    store_nights["week_num"] = ((store_nights["order_date"] - DATASET_START).dt.days // 7) + 1

    # Allocate store-night fixed cost evenly across orders in that store-night
    delivered["store_night_cost"] = 0.0
    sn_lookup = store_nights.set_index(["store_id", "order_date"])["orders"]
    mask_night_launch = delivered["since_launch"] & delivered["is_night"]
    idx_tuples = list(zip(delivered.loc[mask_night_launch, "store_id"], delivered.loc[mask_night_launch, "order_date"]))
    counts_for_orders = np.array([sn_lookup.get(k, 0) for k in idx_tuples], dtype=float)
    delivered.loc[mask_night_launch, "store_night_cost"] = np.where(
        counts_for_orders > 0, store_cost_per_night / counts_for_orders, 0.0
    )
    delivered["cm_allocated"] = delivered["cm_pre_store"] - delivered["store_night_cost"]

    audit = {
        "raw_rows": raw_rows,
        "utc_raw_rows": utc_raw_rows,
        "app_raw_rows": raw_rows - utc_raw_rows,
        "utc_night_before_fix": utc_night_before,
        "ist_night_after_fix": ist_night_after,
        "utc_night_shifted_in": ist_night_after - utc_night_before,
        "distinct_raw_city_spellings": distinct_raw_cities,
        "city_variant_rows_fixed": city_variants_fixed,
        "exact_full_row_duplicates": exact_dups,
        "dup_rows_removed_by_order_id": dup_rows_removed,
        "dup_by_status": {k: int(v) for k, v in dup_by_status.items()},
        "test_rows_raw": test_rows_raw,
        "test_rows_removed_after_dedup": test_rows_after_dedup,
        "cancelled_rows_removed_after_dedup": cancelled_rows,
        "refund_rows_linked_after_dedup": len(refund_rows),
        "clean_delivered_all_16_weeks": len(delivered),
        "clean_delivered_since_launch": int(delivered["since_launch"].sum()),
        "launch_date_start": str(launch_dates.min().date()),
        "launch_date_end": str(launch_dates.max().date()),
        "num_nights_since_launch": len(launch_dates),
        "num_night_enabled_stores": len(night_stores),
        "total_store_nights": len(store_nights),
        "zero_order_store_nights": int((store_nights["orders"] == 0).sum()),
        "total_night_store_cost_inr": float(store_nights["fixed_cost"].sum()),
    }
    return delivered, store_nights, audit, cost_sheet, rider_costs, stores, exp, customers


def compute_all_metrics(
    delivered: pd.DataFrame,
    store_nights: pd.DataFrame,
    audit: dict,
    cost_sheet: dict,
    exp: pd.DataFrame,
    customers: pd.DataFrame,
) -> dict:
    """Compute answers to Q1-Q12, unit economics, A/B experiment, halo, and forecast."""
    sl = delivered[delivered["since_launch"]].copy()
    sl_night = sl[sl["is_night"]]
    sl_day = sl[~sl["is_night"]]

    total_night_store_cost = float(store_nights["fixed_cost"].sum())

    # ── Q1–Q12 ─────────────────────────────────────────────────────────────────
    q2_city = (
        sl.groupby("city_clean", as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            net_gmv=("net_gmv", "sum"),
        )
        .sort_values("net_gmv", ascending=False)
    )
    q2_city["rank"] = np.arange(1, len(q2_city) + 1)

    night_share_pct = float(len(sl_night) / len(sl) * 100.0)
    aov_night = float(sl_night["gmv"].mean())
    aov_day = float(sl_day["gmv"].mean())
    ontime_night_pct = float(sl_night["on_time"].mean() * 100.0)
    ontime_day_pct = float(sl_day["on_time"].mean() * 100.0)

    # Contribution margin per order (incl. zero-order store-nights in total night store cost!)
    cm_night_total = float(sl_night["cm_pre_store"].sum()) - total_night_store_cost
    cm_night_per_order = cm_night_total / len(sl_night)
    cm_day_total = float(sl_day["cm_pre_store"].sum())
    cm_day_per_order = cm_day_total / len(sl_day)

    # Also compute CM if refunds are netted out of goods margin (for sensitivity transparency)
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    cm_night_after_refunds_per_order = (cm_night_total - gm_rate * float(sl_night["refund_gmv"].sum())) / len(sl_night)
    cm_day_after_refunds_per_order = (cm_day_total - gm_rate * float(sl_day["refund_gmv"].sum())) / len(sl_day)

    # City-level night unit economics (Q7)
    city_sn = (
        store_nights.groupby("city", as_index=False)
        .agg(
            store_nights=("fixed_cost", "count"),
            zero_order_store_nights=("orders", lambda s: int((s == 0).sum())),
            night_store_cost=("fixed_cost", "sum"),
        )
        .rename(columns={"city": "city_clean"})
    )
    city_night_ue = (
        sl_night.groupby("city_clean", as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost_per_order", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            cm_pre_store=("cm_pre_store", "sum"),
            on_time_pct=("on_time", lambda s: float(s.mean() * 100.0)),
        )
        .merge(city_sn, on="city_clean", how="left")
    )
    city_night_ue["cm_total"] = city_night_ue["cm_pre_store"] - city_night_ue["night_store_cost"]
    city_night_ue["cm_per_order"] = city_night_ue["cm_total"] / city_night_ue["orders"]
    city_night_ue["cm_pre_store_per_order"] = city_night_ue["cm_pre_store"] / city_night_ue["orders"]
    city_night_ue["store_cost_per_order"] = city_night_ue["night_store_cost"] / city_night_ue["orders"]
    city_night_ue["net_rev_per_order"] = city_night_ue["net_revenue"] / city_night_ue["orders"]
    city_night_ue["aov"] = city_night_ue["gmv"] / city_night_ue["orders"]
    city_night_ue["refund_rate_pct"] = city_night_ue["refund_gmv"] / city_night_ue["gmv"] * 100.0
    city_night_ue = city_night_ue.sort_values("cm_per_order", ascending=True)
    worst_city = str(city_night_ue.iloc[0]["city_clean"])

    # Hour-band unit economics (M2)
    band_order = [
        "Night (00-04)",
        "Early (04-06)",
        "Morning (06-12)",
        "Afternoon (12-17)",
        "Evening (17-22)",
        "Late Eve (22-24)",
    ]
    hour_ue = (
        sl.groupby("hour_band", as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost_per_order", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            cm_pre_store=("cm_pre_store", "sum"),
            on_time_pct=("on_time", lambda s: float(s.mean() * 100.0)),
        )
    )
    hour_ue["fixed_store_cost"] = np.where(hour_ue["hour_band"] == "Night (00-04)", total_night_store_cost, 0.0)
    hour_ue["cm_total"] = hour_ue["cm_pre_store"] - hour_ue["fixed_store_cost"]
    hour_ue["aov"] = hour_ue["gmv"] / hour_ue["orders"]
    hour_ue["discount_per_order"] = hour_ue["discount"] / hour_ue["orders"]
    hour_ue["delivery_fee_per_order"] = hour_ue["delivery_fee"] / hour_ue["orders"]
    hour_ue["net_rev_per_order"] = hour_ue["net_revenue"] / hour_ue["orders"]
    hour_ue["rider_cost_per_order"] = hour_ue["rider_cost"] / hour_ue["orders"]
    hour_ue["packaging_per_order"] = hour_ue["packaging_cost"] / hour_ue["orders"]
    hour_ue["store_cost_per_order"] = hour_ue["fixed_store_cost"] / hour_ue["orders"]
    hour_ue["cm_per_order"] = hour_ue["cm_total"] / hour_ue["orders"]
    hour_ue["refund_rate_pct"] = hour_ue["refund_gmv"] / hour_ue["gmv"] * 100.0
    hour_ue["sort_idx"] = hour_ue["hour_band"].map({b: i for i, b in enumerate(band_order)})
    hour_ue = hour_ue.sort_values("sort_idx").drop(columns="sort_idx")

    # Q8: Night repeat rate
    night_cust_counts = sl_night.groupby("customer_id")["order_id"].count()
    repeat_night_cust = int((night_cust_counts >= 2).sum())
    total_night_cust = int(len(night_cust_counts))
    night_repeat_rate_pct = repeat_night_cust / total_night_cust * 100.0

    # Q9: Refund rate
    refund_rate_night_pct = float(sl_night["refund_gmv"].sum() / sl_night["gmv"].sum() * 100.0)
    refund_rate_day_pct = float(sl_day["refund_gmv"].sum() / sl_day["gmv"].sum() * 100.0)

    # ── M4: Experiment Analysis (User-Level, Intent-to-Treat) ──────────────────
    n_treat = int((exp["experiment_group"] == "free_delivery").sum())
    n_ctrl = int((exp["experiment_group"] == "control").sum())
    n_total = n_treat + n_ctrl
    srm_chi2 = ((n_treat - n_total / 2) ** 2 + (n_ctrl - n_total / 2) ** 2) / (n_total / 2)
    srm_p = chi2_df1_p(srm_chi2)

    # Pre-launch balance check (weeks 1-8, day orders per assigned user)
    pre = delivered[~delivered["since_launch"]]
    pre_user = pre.groupby("customer_id").agg(pre_orders=("order_id", "count"), pre_gmv=("gmv", "sum"))
    exp_user = exp[["customer_id", "experiment_group"]].merge(pre_user, on="customer_id", how="left").fillna(0.0)

    # Post-launch night orders per user
    night_user = sl_night.groupby("customer_id").agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
        night_delivery_fee=("delivery_fee", "sum"),
        night_cm_pre_store=("cm_pre_store", "sum"),
        night_cm_allocated=("cm_allocated", "sum"),
    )
    exp_user = exp_user.merge(night_user, on="customer_id", how="left").fillna(0.0)
    exp_user["converted_night"] = (exp_user["night_orders"] > 0).astype(int)

    # Also post-launch day orders per user (for Bonus halo check & spillovers!)
    day_user = sl_day.groupby("customer_id").agg(day_orders=("order_id", "count"), day_gmv=("gmv", "sum"))
    exp_user = exp_user.merge(day_user, on="customer_id", how="left").fillna(0.0)

    t_df = exp_user[exp_user["experiment_group"] == "free_delivery"]
    c_df = exp_user[exp_user["experiment_group"] == "control"]

    # Frequency among buyers (orders per night buyer)
    t_buyers = t_df[t_df["night_orders"] > 0]
    c_buyers = c_df[c_df["night_orders"] > 0]

    # Order-level AOV & CM for night orders by group
    sl_n_t = sl_night[sl_night["experiment_group"] == "free_delivery"]
    sl_n_c = sl_night[sl_night["experiment_group"] == "control"]

    # City-level randomization balance check (42,000 assigned users across 4 cities)
    exp_city = exp[["customer_id", "experiment_group"]].merge(
        customers[["customer_id", "city"]], on="customer_id", how="left"
    )
    city_ct = pd.crosstab(exp_city["city"], exp_city["experiment_group"])
    city_balance_rows = []
    overall_treat_rate = n_treat / n_total
    city_chi2 = 0.0
    for city_name, row in city_ct.iterrows():
        t_cnt = int(row.get("free_delivery", 0))
        c_cnt = int(row.get("control", 0))
        tot_cnt = t_cnt + c_cnt
        exp_t = tot_cnt * overall_treat_rate
        exp_c = tot_cnt * (1.0 - overall_treat_rate)
        city_chi2 += ((t_cnt - exp_t) ** 2) / exp_t + ((c_cnt - exp_c) ** 2) / exp_c
        city_balance_rows.append({
            "city": str(city_name),
            "free_delivery": t_cnt,
            "control": c_cnt,
            "total": tot_cnt,
            "treat_share_pct": round(t_cnt / tot_cnt * 100.0, 2),
        })
    # Wilson-Hilferty / exact df=3 chi-square survival: P(Chi2_3 >= x) = erfc(sqrt(x/2)) + sqrt(2*x/pi)*exp(-x/2)
    city_chi2_p = math.erfc(math.sqrt(city_chi2 / 2.0)) + math.sqrt(2.0 * city_chi2 / math.pi) * math.exp(-city_chi2 / 2.0)

    exp_metrics = {
        "n_free_delivery": n_treat,
        "n_control": n_ctrl,
        "srm_chi2": float(srm_chi2),
        "srm_p_value": float(srm_p),
        "city_balance": city_balance_rows,
        "city_balance_chi2": float(city_chi2),
        "city_balance_p_value": float(city_chi2_p),
        "pre_launch_orders_per_user": welch_t_test(t_df["pre_orders"].to_numpy(), c_df["pre_orders"].to_numpy()),
        "pre_launch_gmv_per_user": welch_t_test(t_df["pre_gmv"].to_numpy(), c_df["pre_gmv"].to_numpy()),
        "night_conversion": two_prop_z_test(int(t_df["converted_night"].sum()), n_treat, int(c_df["converted_night"].sum()), n_ctrl),
        "night_orders_per_user": welch_t_test(t_df["night_orders"].to_numpy(), c_df["night_orders"].to_numpy()),
        "night_orders_per_buyer": welch_t_test(t_buyers["night_orders"].to_numpy(), c_buyers["night_orders"].to_numpy()),
        "night_aov": welch_t_test(sl_n_t["gmv"].to_numpy(), sl_n_c["gmv"].to_numpy()),
        "night_cm_pre_store_per_order": welch_t_test(sl_n_t["cm_pre_store"].to_numpy(), sl_n_c["cm_pre_store"].to_numpy()),
        "night_cm_allocated_per_user": welch_t_test(t_df["night_cm_allocated"].to_numpy(), c_df["night_cm_allocated"].to_numpy()),
        "night_cm_pre_store_per_user": welch_t_test(t_df["night_cm_pre_store"].to_numpy(), c_df["night_cm_pre_store"].to_numpy()),
        "post_day_orders_per_user": welch_t_test(t_df["day_orders"].to_numpy(), c_df["day_orders"].to_numpy()),
    }

    # Weekly novelty check (Weeks 9–16)
    wk_exp = (
        sl_night.groupby(["week_num", "experiment_group"], as_index=False)
        .agg(orders=("order_id", "count"), gmv=("gmv", "sum"), buyers=("customer_id", "nunique"))
    )
    wk_pivot = wk_exp.pivot(index="week_num", columns="experiment_group", values="orders").fillna(0)
    wk_pivot["treat_per_user"] = wk_pivot["free_delivery"] / n_treat
    wk_pivot["ctrl_per_user"] = wk_pivot["control"] / n_ctrl
    wk_pivot["lift_pct"] = (wk_pivot["treat_per_user"] / wk_pivot["ctrl_per_user"] - 1.0) * 100.0
    wk_pivot["week_start"] = [
        str((DATASET_START + pd.Timedelta(days=int(w - 1) * 7)).date()) for w in wk_pivot.index
    ]
    exp_weekly = wk_pivot.reset_index().rename(
        columns={"free_delivery": "treat_orders", "control": "ctrl_orders"}
    )

    # ── Bonus 1: Day-Order Halo Check (Do night users order more during the day?) ─
    # Controlled DiD check: compare pre-launch vs post-launch day orders for night users vs non-night users
    halo_user = exp_user.copy()
    halo_user["is_night_user"] = halo_user["night_orders"] > 0
    nu = halo_user[halo_user["is_night_user"]]
    nnu = halo_user[~halo_user["is_night_user"]]
    halo_summary = {
        "night_users_count": int(len(nu)),
        "non_night_users_count": int(len(nnu)),
        "raw_post_day_orders_night_users": float(nu["day_orders"].mean()),
        "raw_post_day_orders_non_night_users": float(nnu["day_orders"].mean()),
        "raw_pre_day_orders_night_users": float(nu["pre_orders"].mean()),
        "raw_pre_day_orders_non_night_users": float(nnu["pre_orders"].mean()),
        "did_day_orders_change_night_users": float((nu["day_orders"] - nu["pre_orders"]).mean()),
        "did_day_orders_change_non_night_users": float((nnu["day_orders"] - nnu["pre_orders"]).mean()),
        "did_diff_test": welch_t_test(
            (nu["day_orders"] - nu["pre_orders"]).to_numpy(),
            (nnu["day_orders"] - nnu["pre_orders"]).to_numpy(),
        ),
        "exp_causal_day_orders_lift": exp_metrics["post_day_orders_per_user"],
    }

    # ── Bonus 2: 4-Week Night Demand Forecast (Weeks 17–20) ────────────────────
    wk_night = (
        sl_night.groupby("week_num", as_index=False)
        .agg(orders=("order_id", "count"), gmv=("gmv", "sum"))
        .sort_values("week_num")
    )
    x = wk_night["week_num"].to_numpy(dtype=float)
    y = wk_night["orders"].to_numpy(dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    y_hat = intercept + slope * x
    n_obs = len(x)
    resid_std = float(np.std(y - y_hat, ddof=2))
    x_mean = float(np.mean(x))
    s_xx = float(np.sum((x - x_mean) ** 2))
    t_95_df6 = 2.44691185  # exact Student-t 97.5th percentile for df = 8 - 2 = 6
    fc_weeks = np.array([17, 18, 19, 20], dtype=float)
    fc_orders = intercept + slope * fc_weeks
    fc_rows = []
    for w, pred in zip(fc_weeks, fc_orders):
        pi_half = t_95_df6 * resid_std * math.sqrt(1.0 + 1.0 / n_obs + ((w - x_mean) ** 2) / s_xx)
        fc_rows.append({
            "week_num": int(w),
            "week_start": str((DATASET_START + pd.Timedelta(days=int(w - 1) * 7)).date()),
            "type": "forecast",
            "orders": float(round(pred, 1)),
            "ci_low": float(round(pred - pi_half, 1)),
            "ci_high": float(round(pred + pi_half, 1)),
        })
    hist_rows = []
    for _, row in wk_night.iterrows():
        w = int(row["week_num"])
        hist_rows.append({
            "week_num": w,
            "week_start": str((DATASET_START + pd.Timedelta(days=(w - 1) * 7)).date()),
            "type": "actual",
            "orders": float(row["orders"]),
            "ci_low": float(row["orders"]),
            "ci_high": float(row["orders"]),
        })
    forecast_df = pd.DataFrame(hist_rows + fc_rows)

    # ── Dashboard Cubes (fast, zero-lag Streamlit filters!) ────────────────────
    cube = (
        sl.groupby(["week_num", "city_clean", "hour_band", "period", "experiment_group"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost_per_order", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            store_night_cost=("store_night_cost", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            on_time_orders=("on_time", "sum"),
            cm_pre_store=("cm_pre_store", "sum"),
            cm_allocated=("cm_allocated", "sum"),
            unique_customers=("customer_id", "nunique"),
        )
        .rename(columns={"city_clean": "city"})
    )
    cube["week_start"] = cube["week_num"].map(
        lambda w: str((DATASET_START + pd.Timedelta(days=int(w - 1) * 7)).date())
    )

    daily = (
        sl.groupby(["order_date", "city_clean", "period"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            net_revenue=("net_revenue", "sum"),
            cm_pre_store=("cm_pre_store", "sum"),
            cm_allocated=("cm_allocated", "sum"),
            on_time_orders=("on_time", "sum"),
            refund_gmv=("refund_gmv", "sum"),
        )
        .rename(columns={"city_clean": "city"})
    )
    daily["order_date"] = daily["order_date"].dt.strftime("%Y-%m-%d")

    # ── Save CSV & JSON Artifacts ──────────────────────────────────────────────
    q2_city.to_csv(DATA_DIR / "q2_net_gmv_by_city.csv", index=False)
    city_night_ue.to_csv(DATA_DIR / "city_unit_economics.csv", index=False)
    hour_ue.to_csv(DATA_DIR / "hour_unit_economics.csv", index=False)
    exp_weekly.to_csv(DATA_DIR / "experiment_weekly.csv", index=False)
    forecast_df.to_csv(DATA_DIR / "forecast_4wk.csv", index=False)
    store_nights.to_csv(DATA_DIR / "night_store_nights.csv", index=False)
    cube.to_csv(DATA_DIR / "cube_metrics.csv", index=False)
    daily.to_csv(DATA_DIR / "daily_metrics.csv", index=False)

    # Also save night repeat counts by city & experiment group for dashboard drill-down
    repeat_by_city = (
        sl_night.groupby(["city_clean", "customer_id"])["order_id"]
        .count()
        .reset_index(name="n_orders")
        .groupby("city_clean", as_index=False)
        .agg(
            night_customers=("customer_id", "count"),
            repeat_customers=("n_orders", lambda s: int((s >= 2).sum())),
        )
        .rename(columns={"city_clean": "city"})
    )
    repeat_by_city["repeat_rate_pct"] = (
        repeat_by_city["repeat_customers"] / repeat_by_city["night_customers"] * 100.0
    )
    repeat_by_city.to_csv(DATA_DIR / "repeat_by_city.csv", index=False)

    results = {
        "audit": audit,
        "questions": {
            "Q1_clean_delivered_all_16_weeks": int(len(delivered)),
            "Q2_net_gmv_by_city_since_launch": q2_city.to_dict(orient="records"),
            "Q3_night_share_pct": round(night_share_pct, 2),
            "Q3_night_orders": int(len(sl_night)),
            "Q3_total_orders_since_launch": int(len(sl)),
            "Q4_aov_night": round(aov_night, 2),
            "Q4_aov_day": round(aov_day, 2),
            "Q5_ontime_night_pct": round(ontime_night_pct, 2),
            "Q5_ontime_day_pct": round(ontime_day_pct, 2),
            "Q6_cm_night_per_order": round(cm_night_per_order, 2),
            "Q6_cm_day_per_order": round(cm_day_per_order, 2),
            "Q6_cm_night_per_order_after_refund_margin": round(cm_night_after_refunds_per_order, 2),
            "Q6_cm_day_per_order_after_refund_margin": round(cm_day_after_refunds_per_order, 2),
            "Q7_worst_city_night_cm": worst_city,
            "Q7_worst_city_night_cm_per_order": round(float(city_night_ue.iloc[0]["cm_per_order"]), 2),
            "Q8_night_repeat_rate_pct": round(night_repeat_rate_pct, 2),
            "Q8_repeat_night_customers": repeat_night_cust,
            "Q8_total_night_customers": total_night_cust,
            "Q9_refund_rate_night_pct": round(refund_rate_night_pct, 2),
            "Q9_refund_rate_day_pct": round(refund_rate_day_pct, 2),
            "Q10_duplicate_rows_removed": int(audit["dup_rows_removed_by_order_id"]),
            "Q10_exact_full_row_duplicates": int(audit["exact_full_row_duplicates"]),
            "Q11_raw_utc_rows": int(audit["utc_raw_rows"]),
            "Q12_free_delivery_night_orders_per_user": round(exp_metrics["night_orders_per_user"]["mean_treat"], 4),
            "Q12_control_night_orders_per_user": round(exp_metrics["night_orders_per_user"]["mean_ctrl"], 4),
            "Q12_lift_pct": round(exp_metrics["night_orders_per_user"]["lift_pct"], 2),
        },
        "experiment": exp_metrics,
        "halo": halo_summary,
        "forecast_slope_orders_per_week": round(float(slope), 2),
        "forecast_resid_std": round(resid_std, 2),
    }

    with open(DATA_DIR / "results_summary.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    with open(DATA_DIR / "halo_summary.json", "w", encoding="utf-8") as f:
        json.dump(halo_summary, f, indent=2)

    return results


def generate_charts(results: dict) -> None:
    """Render clean, publication-quality PNG charts for the PDF report."""
    import matplotlib.pyplot as plt
    import matplotlib.ticker as mtick

    plt.rcParams.update({
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
        "axes.edgecolor": "#E2E8F0",
        "axes.grid": True,
        "grid.color": "#F1F5F9",
        "grid.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 10,
    })

    # 1. Unit Economics by Hour Band
    hour_ue = pd.read_csv(DATA_DIR / "hour_unit_economics.csv")
    fig, ax = plt.subplots(figsize=(9, 4.5))
    colors = ["#DC2626" if v < 0 else "#0F766E" for v in hour_ue["cm_per_order"]]
    bars = ax.bar(hour_ue["hour_band"], hour_ue["cm_per_order"], color=colors, width=0.62)
    ax.axhline(0, color="#334155", linewidth=1)
    ax.set_title("Contribution Margin per Order by Hour Band (Since Launch)", fontweight="bold", pad=12)
    ax.set_ylabel("INR (₹) per Order")
    ax.tick_params(axis="x", rotation=18)
    for bar, val in zip(bars, hour_ue["cm_per_order"]):
        offset = 3 if val >= 0 else -7
        va = "bottom" if val >= 0 else "top"
        ax.text(bar.get_x() + bar.get_width() / 2, val + offset, f"₹{val:.1f}", ha="center", va=va, fontsize=9, fontweight="bold")
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "cm_by_hour_band.png", dpi=180)
    plt.close(fig)

    # 2. Night CM per Order by City
    city_ue = pd.read_csv(DATA_DIR / "city_unit_economics.csv")
    fig, ax = plt.subplots(figsize=(8, 4.2))
    x = np.arange(len(city_ue))
    w = 0.36
    b1 = ax.bar(x - w / 2, city_ue["cm_pre_store_per_order"], w, label="Before store fixed cost", color="#3B82F6")
    b2 = ax.bar(x + w / 2, city_ue["cm_per_order"], w, label="After ₹2,300/store-night cost", color="#DC2626")
    ax.axhline(0, color="#334155", linewidth=1)
    ax.set_xticks(x)
    ax.set_xticklabels(city_ue["city_clean"])
    ax.set_title("Night Order Contribution Margin by City (₹/Order)", fontweight="bold", pad=12)
    ax.set_ylabel("INR (₹) per Night Order")
    ax.legend(frameon=False)
    for bars in (b1, b2):
        for bar in bars:
            val = bar.get_height()
            offset = 2.5 if val >= 0 else -3.5
            va = "bottom" if val >= 0 else "top"
            ax.text(bar.get_x() + bar.get_width() / 2, val + offset, f"₹{val:.0f}", ha="center", va=va, fontsize=8.5, fontweight="bold")
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "night_cm_by_city.png", dpi=180)
    plt.close(fig)

    # 3. Experiment Weekly Lift (Novelty Effect Check)
    exp_wk = pd.read_csv(DATA_DIR / "experiment_weekly.csv")
    fig, ax1 = plt.subplots(figsize=(9, 4.4))
    ax1.plot(exp_wk["week_num"], exp_wk["treat_per_user"], marker="o", linewidth=2.2, color="#2563EB", label="Free delivery")
    ax1.plot(exp_wk["week_num"], exp_wk["ctrl_per_user"], marker="o", linewidth=2.2, color="#64748B", label="Control")
    ax1.set_title("Night Orders per Assigned User by Week (Weeks 9–16)", fontweight="bold", pad=12)
    ax1.set_xlabel("Week Number (Week 9 = Launch)")
    ax1.set_ylabel("Night Orders / Assigned User")
    ax1.legend(loc="upper left", frameon=False)
    ax2 = ax1.twinx()
    ax2.bar(exp_wk["week_num"], exp_wk["lift_pct"], alpha=0.18, color="#0F766E", width=0.5, label="% Lift (right axis)")
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax2.set_ylabel("Lift (%)")
    ax2.spines["top"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "experiment_weekly_lift.png", dpi=180)
    plt.close(fig)

    # 4. 4-Week Night Demand Forecast
    fc = pd.read_csv(DATA_DIR / "forecast_4wk.csv")
    act = fc[fc["type"] == "actual"]
    fut = fc[fc["type"] == "forecast"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.plot(act["week_num"], act["orders"], marker="o", linewidth=2.2, color="#0F172A", label="Actual (W9–W16)")
    bridge_x = [act["week_num"].iloc[-1]] + fut["week_num"].tolist()
    bridge_y = [act["orders"].iloc[-1]] + fut["orders"].tolist()
    ax.plot(bridge_x, bridge_y, marker="o", linestyle="--", linewidth=2.2, color="#2563EB", label="Linear Forecast (W17–W20)")
    ax.fill_between(fut["week_num"], fut["ci_low"], fut["ci_high"], color="#2563EB", alpha=0.15, label="95% Prediction Band")
    ax.set_title("Weekly Night Order Volume & 4-Week Forecast", fontweight="bold", pad=12)
    ax.set_xlabel("Week Number")
    ax.set_ylabel("Night Orders")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "night_demand_forecast.png", dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Zippto Night Owl reproducible analysis pipeline.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR, help="Directory containing raw CSV/JSON inputs")
    args = parser.parse_args()
    delivered, store_nights, audit, cost_sheet, _, _, exp, customers = load_and_clean(args.raw_dir)
    results = compute_all_metrics(delivered, store_nights, audit, cost_sheet, exp, customers)
    generate_charts(results)
    print(json.dumps(results["questions"], indent=2))
    print("\n--- AUDIT ---")
    print(json.dumps(results["audit"], indent=2))
    print("\n--- EXPERIMENT KEY STATS ---")
    for k in ["n_free_delivery", "n_control", "srm_chi2", "srm_p_value"]:
        print(f"  {k}: {results['experiment'][k]}")
    for k in [
        "pre_launch_orders_per_user",
        "night_conversion",
        "night_orders_per_user",
        "night_orders_per_buyer",
        "night_aov",
        "night_cm_pre_store_per_order",
        "night_cm_allocated_per_user",
        "post_day_orders_per_user",
    ]:
        print(f"  {k}: {results['experiment'][k]}")
    print("\n--- HALO ---")
    print(json.dumps(results["halo"], indent=2))


if __name__ == "__main__":
    main()
