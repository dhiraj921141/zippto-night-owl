"""Deep financial, operational, common-SLA, city, store, and sensitivity analytics."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from src.data_loader import load_cost_sheet


def compute_common_sla_comparison(delivered_df: pd.DataFrame) -> pd.DataFrame:
    """Compare Night vs Day delivery performance using identical minute thresholds.

    Direct comparison of official on-time % is misleading because night orders
    carry a 15-minute promised SLA while day orders carry a 10-minute SLA.
    """
    rows = []
    for part in ["Night", "Day"]:
        sub = delivered_df[delivered_df["day_part"] == part]
        n = int(len(sub))
        if n == 0:
            rows.append(
                {
                    "day_part": part,
                    "orders": 0,
                    "avg_promised_min": np.nan,
                    "avg_delivered_min": np.nan,
                    "official_on_time_pct": np.nan,
                    "within_10_min_pct": np.nan,
                    "within_15_min_pct": np.nan,
                }
            )
            continue
        rows.append(
            {
                "day_part": part,
                "orders": n,
                "avg_promised_min": float(sub["promised_minutes"].mean()),
                "avg_delivered_min": float(sub["delivered_minutes"].mean()),
                "official_on_time_pct": 100.0 * float(sub["is_on_time"].mean()),
                "within_10_min_pct": 100.0 * float((sub["delivered_minutes"] <= 10).mean()),
                "within_15_min_pct": 100.0 * float((sub["delivered_minutes"] <= 15).mean()),
            }
        )
    return pd.DataFrame(rows)


def compute_consolidation_savings(
    store_night_df: pd.DataFrame,
    stores_reduced_by_city: dict[str, int] | None = None,
    cost_sheet: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute potential avoidable fixed night-store cost savings dynamically.

    Default evaluates reducing Hyderabad by 2 stores and Gurugram by 2 stores
    (4 fewer night-enabled stores total × ₹2,300 = ₹9,200/night × 56 nights = ₹515,200).
    Clearly labeled as *potential* fixed operating-cost savings assuming costs are avoidable.
    """
    cs = cost_sheet or load_cost_sheet()
    cost_per_sn = float(cs["night_store_cost_per_store_per_night_inr"])
    reduction = stores_reduced_by_city or {"Hyderabad": 2, "Gurugram": 2}
    total_stores_reduced = int(sum(reduction.values()))
    n_nights = int(store_night_df["night_date"].nunique()) if len(store_night_df) else 0
    nightly_saving = total_stores_reduced * cost_per_sn
    period_saving = nightly_saving * n_nights
    return {
        "stores_reduced_by_city": reduction,
        "total_stores_reduced": total_stores_reduced,
        "cost_per_store_night_inr": cost_per_sn,
        "nights": n_nights,
        "nightly_fixed_cost_saving_inr": nightly_saving,
        "period_fixed_cost_saving_inr": period_saving,
        "period_fixed_cost_saving_lakhs": period_saving / 1e5,
    }


def compute_city_night_profitability(
    delivered_df: pd.DataFrame,
    store_night_df: pd.DataFrame,
    cost_sheet: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """City-level night profitability including fixed night store costs and break-even."""
    cs = cost_sheet or load_cost_sheet()
    gm = float(cs["gross_margin_on_goods"])
    cost_per_store_night = float(cs["night_store_cost_per_store_per_night_inr"])

    night = delivered_df[delivered_df["since_launch"] & delivered_df["is_night"]]
    ord_agg = (
        night.groupby("city", as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refunded_gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            cm_before_store=("cm_before_night_store", "sum"),
            on_time_orders=("is_on_time", "sum"),
            unique_customers=("customer_id", "nunique"),
        )
    )
    sn_agg = (
        store_night_df.groupby("city", as_index=False)
        .agg(
            store_nights=("night_date", "count"),
            night_stores=("store_id", "nunique"),
            night_store_cost=("night_store_cost", "sum"),
            zero_order_store_nights=("is_zero_order_store_night", "sum"),
        )
    )
    df = sn_agg.merge(ord_agg, on="city", how="left").fillna(0)
    df["total_night_cm"] = df["cm_before_store"] - df["night_store_cost"]
    df["cm_per_order"] = np.where(df["night_orders"] > 0, df["total_night_cm"] / df["night_orders"], np.nan)
    df["cm_before_store_per_order"] = np.where(df["night_orders"] > 0, df["cm_before_store"] / df["night_orders"], np.nan)
    df["aov"] = np.where(df["night_orders"] > 0, df["gross_gmv"] / df["night_orders"], np.nan)
    df["orders_per_store_night"] = np.where(df["store_nights"] > 0, df["night_orders"] / df["store_nights"], 0.0)
    df["breakeven_orders_per_store_night"] = np.where(
        df["cm_before_store_per_order"] > 0,
        cost_per_store_night / df["cm_before_store_per_order"],
        np.nan,
    )
    df["volume_gap_orders_per_sn"] = df["breakeven_orders_per_store_night"] - df["orders_per_store_night"]
    df["on_time_pct"] = np.where(df["night_orders"] > 0, 100.0 * df["on_time_orders"] / df["night_orders"], 0.0)
    df["refund_rate_pct"] = np.where(df["gross_gmv"] > 0, 100.0 * df["refunded_gmv"] / df["gross_gmv"], 0.0)
    df["refund_adjusted_cm"] = df["total_night_cm"] - gm * df["refunded_gmv"]
    df["refund_adjusted_cm_per_order"] = np.where(
        df["night_orders"] > 0, df["refund_adjusted_cm"] / df["night_orders"], np.nan
    )
    return df.sort_values("cm_per_order", ascending=True).reset_index(drop=True)


def compute_store_night_profitability(
    store_night_df: pd.DataFrame,
    cost_sheet: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Store-level night profitability across all eligible store-nights."""
    cs = cost_sheet or load_cost_sheet()
    gm = float(cs["gross_margin_on_goods"])
    cost_per_sn = float(cs["night_store_cost_per_store_per_night_inr"])

    df = (
        store_night_df.groupby(["city", "store_id"], as_index=False)
        .agg(
            store_nights=("night_date", "count"),
            zero_order_store_nights=("is_zero_order_store_night", "sum"),
            night_orders=("night_orders", "sum"),
            night_gmv=("night_gmv", "sum"),
            night_refunded_gmv=("night_refunded_gmv", "sum"),
            night_discount=("night_discount", "sum"),
            night_delivery_fee=("night_delivery_fee", "sum"),
            night_net_revenue=("night_net_revenue", "sum"),
            night_rider_cost=("night_rider_cost", "sum"),
            night_packaging_cost=("night_packaging_cost", "sum"),
            cm_before_store=("night_cm_before_store_cost", "sum"),
            night_store_cost=("night_store_cost", "sum"),
            total_night_cm=("night_cm_after_store_cost", "sum"),
        )
    )
    df["cm_per_order"] = np.where(df["night_orders"] > 0, df["total_night_cm"] / df["night_orders"], np.nan)
    df["cm_before_store_per_order"] = np.where(df["night_orders"] > 0, df["cm_before_store"] / df["night_orders"], np.nan)
    df["orders_per_store_night"] = df["night_orders"] / df["store_nights"]
    df["breakeven_orders_per_sn"] = np.where(
        df["cm_before_store_per_order"] > 0, cost_per_sn / df["cm_before_store_per_order"], np.nan
    )
    df["aov"] = np.where(df["night_orders"] > 0, df["night_gmv"] / df["night_orders"], np.nan)
    df["refund_adjusted_cm"] = df["total_night_cm"] - gm * df["night_refunded_gmv"]
    return df.sort_values("total_night_cm", ascending=True).reset_index(drop=True)


def compute_weekly_trends(delivered_df: pd.DataFrame) -> pd.DataFrame:
    """Weekly delivered order and GMV trends split by Day vs Night."""
    return (
        delivered_df.groupby(["week_number", "week_start_ist", "day_part"], as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            gross_gmv=("gmv", "sum"),
            refunded_gmv=("refunded_gmv", "sum"),
            net_gmv=("net_gmv", "sum"),
            net_revenue=("net_revenue", "sum"),
            on_time_orders=("is_on_time", "sum"),
        )
        .assign(on_time_pct=lambda x: 100.0 * x["on_time_orders"] / x["delivered_orders"])
        .sort_values(["week_number", "day_part"])
        .reset_index(drop=True)
    )


def compute_day_vs_night_summary(
    delivered_df: pd.DataFrame,
    store_night_df: pd.DataFrame,
    cost_sheet: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Post-launch Day vs Night comparison with both official and refund-adjusted CM."""
    cs = cost_sheet or load_cost_sheet()
    gm = float(cs["gross_margin_on_goods"])
    post = delivered_df[delivered_df["since_launch"]]
    rows = []
    for part in ["Night", "Day"]:
        sub = post[post["day_part"] == part]
        n = len(sub)
        gmv = float(sub["gmv"].sum())
        ref = float(sub["refunded_gmv"].sum())
        disc = float(sub["discount"].sum())
        fee = float(sub["delivery_fee"].sum())
        rev = float(sub["net_revenue"].sum())
        rider = float(sub["rider_cost"].sum())
        pkg = float(sub["packaging_cost"].sum())
        store_c = float(store_night_df["night_store_cost"].sum()) if part == "Night" else 0.0
        cm = rev - rider - pkg - store_c
        ref_adj_cm = cm - gm * ref
        rows.append(
            {
                "day_part": part,
                "orders": n,
                "gross_gmv": gmv,
                "refunded_gmv": ref,
                "net_gmv": gmv - ref,
                "aov": gmv / n if n else 0.0,
                "avg_discount": disc / n if n else 0.0,
                "avg_delivery_fee": fee / n if n else 0.0,
                "avg_net_revenue": rev / n if n else 0.0,
                "avg_rider_cost": rider / n if n else 0.0,
                "avg_packaging_cost": pkg / n if n else 0.0,
                "avg_night_store_cost": store_c / n if n else 0.0,
                "net_revenue": rev,
                "rider_cost": rider,
                "packaging_cost": pkg,
                "night_store_cost": store_c,
                "total_cm": cm,
                "cm_per_order": cm / n if n else 0.0,
                "refund_adjusted_cm": ref_adj_cm,
                "refund_adjusted_cm_per_order": ref_adj_cm / n if n else 0.0,
                "on_time_pct": 100.0 * float(sub["is_on_time"].mean()) if n else 0.0,
                "avg_promised_min": float(sub["promised_minutes"].mean()) if n else 0.0,
                "avg_delivered_min": float(sub["delivered_minutes"].mean()) if n else 0.0,
                "refund_rate_pct": (100.0 * ref / gmv) if gmv else 0.0,
            }
        )
    return pd.DataFrame(rows)


def compute_breakeven_scenarios(
    delivered_df: pd.DataFrame,
    store_night_df: pd.DataFrame,
    cost_sheet: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Illustrative break-even orders per store-night under pricing/operational levers.

    Scenario outputs are *illustrative sensitivities*, not guaranteed outcomes.
    """
    cs = cost_sheet or load_cost_sheet()
    gm = float(cs["gross_margin_on_goods"])
    cost_per_sn = float(cs["night_store_cost_per_store_per_night_inr"])
    night = delivered_df[delivered_df["since_launch"] & delivered_df["is_night"]]

    n = len(night)
    avg_gmv = float(night["gmv"].mean())
    avg_disc = float(night["discount"].mean())
    avg_fee = float(night["delivery_fee"].mean())
    avg_rider = float(night["rider_cost"].mean())
    avg_pkg = float(night["packaging_cost"].mean())
    actual_ops_sn = n / len(store_night_df)

    scenarios = [
        (f"Status quo (mixed ₹0/₹25 fee, ₹{avg_gmv:,.0f} AOV)", avg_gmv, avg_disc, avg_fee, avg_rider),
        ("Uniform ₹25 delivery fee (illustrative, flat volume)", avg_gmv, avg_disc, 25.0, avg_rider),
        ("₹25 fee + pause NIGHT15 discount (illustrative)", avg_gmv, 0.0, 25.0, avg_rider),
        ("₹25 fee + lift AOV to ₹575 via MOV (illustrative)", 575.0, avg_disc, 25.0, avg_rider),
        ("₹25 fee + ₹575 AOV + pause NIGHT15 (illustrative)", 575.0, 0.0, 25.0, avg_rider),
        ("₹25 fee + ₹575 AOV + rider cost ₹48/order", 575.0, avg_disc, 25.0, 48.0),
    ]
    rows = []
    for label, gmv, disc, fee, rider in scenarios:
        cm_var = gm * (gmv - disc) + fee - rider - avg_pkg
        be_orders = cost_per_sn / cm_var if cm_var > 0 else np.nan
        projected_cm_at_current_vol = actual_ops_sn * cm_var - cost_per_sn
        rows.append(
            {
                "scenario": label,
                "assumed_aov": gmv,
                "assumed_discount": disc,
                "assumed_fee": fee,
                "assumed_rider_cost": rider,
                "var_cm_per_order": cm_var,
                "breakeven_orders_per_store_night": be_orders,
                "current_orders_per_store_night": actual_ops_sn,
                "cm_per_store_night_at_current_vol": projected_cm_at_current_vol,
                "profitable_at_current_vol": projected_cm_at_current_vol >= 0,
            }
        )
    return pd.DataFrame(rows)


def compute_city_day_vs_night_profitability(
    delivered_df: pd.DataFrame,
    store_night_df: pd.DataFrame,
) -> pd.DataFrame:
    """City-level summary comparing Day, Night (incl. store cost), and Combined GMV/CM."""
    post = delivered_df[delivered_df["since_launch"]]
    day = (
        post[~post["is_night"]]
        .groupby("city", as_index=False)
        .agg(
            day_orders=("order_id", "count"),
            day_net_gmv=("net_gmv", "sum"),
            day_cm=("cm_before_night_store", "sum"),
            day_on_time=("is_on_time", "sum"),
        )
    )
    night_df = compute_city_night_profitability(delivered_df, store_night_df)
    merged = day.merge(
        night_df[
            [
                "city",
                "night_orders",
                "gross_gmv",
                "refunded_gmv",
                "total_night_cm",
                "cm_per_order",
                "orders_per_store_night",
                "breakeven_orders_per_store_night",
                "on_time_pct",
                "refund_rate_pct",
            ]
        ].rename(
            columns={
                "gross_gmv": "night_gross_gmv",
                "refunded_gmv": "night_refunded_gmv",
                "cm_per_order": "night_cm_per_order",
                "on_time_pct": "night_on_time_pct",
                "refund_rate_pct": "night_refund_rate_pct",
            }
        ),
        on="city",
        how="outer",
    )
    merged["day_cm_per_order"] = merged["day_cm"] / merged["day_orders"]
    merged["day_on_time_pct"] = 100.0 * merged["day_on_time"] / merged["day_orders"]
    merged["night_net_gmv"] = merged["night_gross_gmv"] - merged["night_refunded_gmv"]
    merged["total_net_gmv"] = merged["day_net_gmv"] + merged["night_net_gmv"]
    merged["combined_cm"] = merged["day_cm"] + merged["total_night_cm"]
    return merged.sort_values("total_net_gmv", ascending=False).reset_index(drop=True)


if __name__ == "__main__":
    from src.data_loader import load_processed_tables

    tables = load_processed_tables()
    d = tables["delivered_orders"]
    sn = tables["store_night_calendar"]

    print("=== COMMON SLA COMPARISON (POST-LAUNCH) ===")
    print(compute_common_sla_comparison(d[d["since_launch"]]).to_string(index=False))

    print("\n=== CONSOLIDATION SAVINGS (HYD -2, GUR -2) ===")
    print(compute_consolidation_savings(sn))

    print("\n=== DAY VS NIGHT SUMMARY (POST-LAUNCH) ===")
    print(compute_day_vs_night_summary(d, sn).to_string(index=False))

    print("\n=== CITY NIGHT PROFITABILITY ===")
    print(compute_city_night_profitability(d, sn).to_string(index=False))
