"""Statistical and unit-economics evaluation of the Free-Delivery Night Experiment."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from src.data_loader import load_cost_sheet


def compute_relative_lift_delta_ci(
    mean_t: float,
    var_t: float,
    n_t: int,
    mean_c: float,
    var_c: float,
    n_c: int,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """95% CI for relative lift (mean_t / mean_c - 1) via the Delta method.

    Accounts for sampling uncertainty in BOTH treatment and control means,
    unlike dividing the difference CI by a fixed control mean.
    """
    if mean_c <= 0 or mean_t <= 0 or n_t <= 1 or n_c <= 1:
        return (float("nan"), float("nan"))
    ratio = mean_t / mean_c
    se_ratio = ratio * np.sqrt((var_t / (n_t * (mean_t ** 2))) + (var_c / (n_c * (mean_c ** 2))))
    z = float(stats.norm.ppf(1.0 - alpha / 2.0))
    return (100.0 * (ratio - 1.0 - z * se_ratio), 100.0 * (ratio - 1.0 + z * se_ratio))


def analyze_experiment(
    delivered_df: pd.DataFrame,
    experiment_df: pd.DataFrame,
    customers_df: pd.DataFrame | None = None,
    cities: list[str] | None = None,
    cost_sheet: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run customer-level ITT analysis for free_delivery vs control since launch.

    Preserves the full assigned-user denominator (including zero-order users).
    Optionally filters by city using `customers_df` so the ITT denominator
    matches the exact city population.
    """
    cs = cost_sheet or load_cost_sheet()
    gm = float(cs["gross_margin_on_goods"])

    assigned = experiment_df[["customer_id", "experiment_group"]].copy()
    if cities is not None and customers_df is not None:
        city_cust = customers_df[customers_df["city"].isin(cities)]["customer_id"]
        assigned = assigned[assigned["customer_id"].isin(city_cust)].copy()

    post_night = delivered_df[delivered_df["since_launch"] & delivered_df["is_night"]].copy()
    if cities is not None:
        post_night = post_night[post_night["city"].isin(cities)].copy()

    user_agg = (
        post_night.groupby("customer_id", as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_discount=("discount", "sum"),
            night_delivery_fee=("delivery_fee", "sum"),
            night_net_revenue=("net_revenue", "sum"),
            night_rider_cost=("rider_cost", "sum"),
            night_packaging_cost=("packaging_cost", "sum"),
            night_cm_before_store=("cm_before_night_store", "sum"),
            night_refunded_gmv=("refunded_gmv", "sum"),
        )
    )
    user_df = assigned.merge(user_agg, on="customer_id", how="left").fillna(0.0)
    user_df["night_orders"] = user_df["night_orders"].astype(int)
    user_df["is_active_night"] = (user_df["night_orders"] >= 1).astype(int)
    user_df["is_repeat_night"] = (user_df["night_orders"] >= 2).astype(int)

    rows = []
    for grp in ["free_delivery", "control"]:
        sub = user_df[user_df["experiment_group"] == grp]
        n_users = int(len(sub))
        tot_orders = int(sub["night_orders"].sum())
        active_users = int(sub["is_active_night"].sum())
        repeat_users = int(sub["is_repeat_night"].sum())
        tot_gmv = float(sub["night_gmv"].sum())
        tot_disc = float(sub["night_discount"].sum())
        tot_fee = float(sub["night_delivery_fee"].sum())
        tot_rev = float(sub["night_net_revenue"].sum())
        tot_rider = float(sub["night_rider_cost"].sum())
        tot_pkg = float(sub["night_packaging_cost"].sum())
        tot_cm_var = float(sub["night_cm_before_store"].sum())
        tot_ref = float(sub["night_refunded_gmv"].sum())
        rows.append(
            {
                "experiment_group": grp,
                "assigned_users": n_users,
                "active_night_users": active_users,
                "conversion_rate_pct": (100.0 * active_users / n_users) if n_users else 0.0,
                "repeat_night_users": repeat_users,
                "repeat_rate_among_active_pct": (100.0 * repeat_users / active_users) if active_users else 0.0,
                "total_night_orders": tot_orders,
                "night_orders_per_assigned_user": (tot_orders / n_users) if n_users else 0.0,
                "night_orders_per_active_user": (tot_orders / active_users) if active_users else 0.0,
                "night_aov": (tot_gmv / tot_orders) if tot_orders else 0.0,
                "total_gmv": tot_gmv,
                "total_discount": tot_disc,
                "total_delivery_fee": tot_fee,
                "net_revenue": tot_rev,
                "rider_cost": tot_rider,
                "packaging_cost": tot_pkg,
                "var_cm_before_store": tot_cm_var,
                "var_cm_per_order": (tot_cm_var / tot_orders) if tot_orders else 0.0,
                "var_cm_per_assigned_user": (tot_cm_var / n_users) if n_users else 0.0,
                "refund_rate_pct": (100.0 * tot_ref / tot_gmv) if tot_gmv else 0.0,
                "refund_adjusted_var_cm_per_assigned_user": (
                    (tot_cm_var - gm * tot_ref) / n_users
                ) if n_users else 0.0,
            }
        )
    summary_df = pd.DataFrame(rows)

    fd = user_df[user_df["experiment_group"] == "free_delivery"]
    ct = user_df[user_df["experiment_group"] == "control"]

    n_fd, n_ct = len(fd), len(ct)
    stats_out: dict[str, Any] = {"has_both_groups": bool(n_fd > 0 and n_ct > 0)}

    if n_fd > 0 and n_ct > 0:
        srm_chi2, srm_p = stats.chisquare([n_fd, n_ct])

        mean_fd = float(fd["night_orders"].mean())
        mean_ct = float(ct["night_orders"].mean())
        var_fd = float(fd["night_orders"].var(ddof=1))
        var_ct = float(ct["night_orders"].var(ddof=1))
        diff_orders = mean_fd - mean_ct
        t_stat, p_val = stats.ttest_ind(fd["night_orders"], ct["night_orders"], equal_var=False)
        se_diff = float(np.sqrt(var_fd / n_fd + var_ct / n_ct))
        ci_low, ci_high = diff_orders - 1.96 * se_diff, diff_orders + 1.96 * se_diff
        lift_pct = (100.0 * diff_orders / mean_ct) if mean_ct > 0 else float("nan")

        rel_ci_low, rel_ci_high = compute_relative_lift_delta_ci(
            mean_fd, var_fd, n_fd, mean_ct, var_ct, n_ct
        )

        p_fd = float(fd["is_active_night"].mean())
        p_ct = float(ct["is_active_night"].mean())
        pooled = (fd["is_active_night"].sum() + ct["is_active_night"].sum()) / (n_fd + n_ct)
        se_conv = float(np.sqrt(pooled * (1 - pooled) * (1 / n_fd + 1 / n_ct))) if 0 < pooled < 1 else 0.0
        z_conv = (p_fd - p_ct) / se_conv if se_conv > 0 else 0.0
        p_conv = float(2 * (1 - stats.norm.cdf(abs(z_conv))))

        cm_fd = float(fd["night_cm_before_store"].mean())
        cm_ct = float(ct["night_cm_before_store"].mean())
        var_cm_fd = float(fd["night_cm_before_store"].var(ddof=1))
        var_cm_ct = float(ct["night_cm_before_store"].var(ddof=1))
        cm_diff = cm_fd - cm_ct
        cm_rel_pct = (100.0 * cm_diff / cm_ct) if cm_ct != 0 else float("nan")
        t_cm, p_cm = stats.ttest_ind(fd["night_cm_before_store"], ct["night_cm_before_store"], equal_var=False)
        se_cm = float(np.sqrt(var_cm_fd / n_fd + var_cm_ct / n_ct))

        post_day = delivered_df[delivered_df["since_launch"] & (~delivered_df["is_night"])]
        if cities is not None:
            post_day = post_day[post_day["city"].isin(cities)]
        day_counts = post_day.groupby("customer_id").size().rename("day_orders")
        day_df = assigned.merge(day_counts, on="customer_id", how="left").fillna({"day_orders": 0})
        d_fd = day_df[day_df["experiment_group"] == "free_delivery"]["day_orders"]
        d_ct = day_df[day_df["experiment_group"] == "control"]["day_orders"]
        t_day, p_day = stats.ttest_ind(d_fd, d_ct, equal_var=False)

        stats_out.update(
            {
                "srm_chi2": float(srm_chi2),
                "srm_p_value": float(srm_p),
                "mean_orders_fd": mean_fd,
                "mean_orders_ct": mean_ct,
                "diff_orders_per_user": diff_orders,
                "ci_95_diff_orders": (ci_low, ci_high),
                "lift_pct": float(lift_pct),
                "ci_95_lift_pct": (float(rel_ci_low), float(rel_ci_high)),
                "ci_method": "Delta method (accounts for variance in both arms)",
                "t_stat_orders": float(t_stat),
                "p_value_orders": float(p_val),
                "conversion_fd_pct": 100.0 * p_fd,
                "conversion_ct_pct": 100.0 * p_ct,
                "conversion_diff_pp": 100.0 * (p_fd - p_ct),
                "z_stat_conv": float(z_conv),
                "p_value_conv": p_conv,
                "var_cm_per_user_fd": cm_fd,
                "var_cm_per_user_ct": cm_ct,
                "diff_var_cm_per_user": cm_diff,
                "pct_change_var_cm_per_user": float(cm_rel_pct),
                "ci_95_diff_var_cm_per_user": (cm_diff - 1.96 * se_cm, cm_diff + 1.96 * se_cm),
                "t_stat_var_cm": float(t_cm),
                "p_value_var_cm": float(p_cm),
                "day_orders_per_user_fd": float(d_fd.mean()),
                "day_orders_per_user_ct": float(d_ct.mean()),
                "t_stat_day_check": float(t_day),
                "p_value_day_check": float(p_day),
            }
        )

    city_rows = []
    if customers_df is not None:
        cust_city = assigned.merge(customers_df[["customer_id", "city"]], on="customer_id", how="left")
        merged = cust_city.merge(
            user_agg[["customer_id", "night_orders", "night_cm_before_store"]],
            on="customer_id",
            how="left",
        ).fillna(0)
        for city, g in merged.groupby("city"):
            g_fd = g[g["experiment_group"] == "free_delivery"]
            g_ct = g[g["experiment_group"] == "control"]
            r_fd = float(g_fd["night_orders"].mean()) if len(g_fd) else 0.0
            r_ct = float(g_ct["night_orders"].mean()) if len(g_ct) else 0.0
            lift = (100.0 * (r_fd - r_ct) / r_ct) if r_ct > 0 else float("nan")
            _, p_c = (
                stats.ttest_ind(g_fd["night_orders"], g_ct["night_orders"], equal_var=False)
                if (len(g_fd) > 1 and len(g_ct) > 1)
                else (0.0, 1.0)
            )
            city_rows.append(
                {
                    "city": city,
                    "fd_users": len(g_fd),
                    "ct_users": len(g_ct),
                    "fd_orders": int(g_fd["night_orders"].sum()),
                    "ct_orders": int(g_ct["night_orders"].sum()),
                    "fd_rate": r_fd,
                    "ct_rate": r_ct,
                    "lift_pct": lift,
                    "p_value": float(p_c),
                    "fd_var_cm_per_user": float(g_fd["night_cm_before_store"].mean()) if len(g_fd) else 0.0,
                    "ct_var_cm_per_user": float(g_ct["night_cm_before_store"].mean()) if len(g_ct) else 0.0,
                }
            )
    city_exp_df = (
        pd.DataFrame(city_rows).sort_values("lift_pct", ascending=False).reset_index(drop=True)
        if city_rows
        else pd.DataFrame()
    )

    return {
        "summary": summary_df,
        "stats": stats_out,
        "by_city": city_exp_df,
        "user_level": user_df,
    }


if __name__ == "__main__":
    from src.data_loader import load_processed_tables

    tables = load_processed_tables()
    out = analyze_experiment(
        tables["delivered_orders"],
        tables["experiment_assignment"],
        tables["customers"],
    )
    print("=== EXPERIMENT SUMMARY ===")
    print(out["summary"].to_string(index=False))
    print("\n=== STATISTICAL TESTS ===")
    for k, v in out["stats"].items():
        print(f"  {k}: {v}")
    print("\n=== EXPERIMENT BY CITY ===")
    print(out["by_city"].to_string(index=False))
