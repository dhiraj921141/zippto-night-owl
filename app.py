"""Zippto Night Owl – Interactive Business Intelligence Dashboard.

Run locally:
    streamlit run app.py
"""

from __future__ import annotations

import datetime as dt
import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analysis import (
    compute_breakeven_scenarios,
    compute_city_night_profitability,
    compute_common_sla_comparison,
    compute_day_vs_night_summary,
    compute_store_night_profitability,
    compute_weekly_trends,
)
from src.data_loader import (
    DATASET_END_DATE,
    DATASET_START_DATE,
    LAUNCH_DATE_IST,
    PROCESSED_DIR,
    RAW_DIR,
    REPORTS_DIR,
    load_cleaning_audit,
    load_cost_sheet,
    load_processed_tables,
)
from src.experiment import analyze_experiment
from src.metrics import (
    build_answer_table,
    compute_kpi_summary,
    compute_night_repeat_rate,
)

# -----------------------------------------------------------------------------
# Page configuration & executive BI styling
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Zippto Night Owl – BI Dashboard",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .block-container { padding-top: 1.3rem; padding-bottom: 2rem; }
        div[data-testid="stMetric"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.8rem 0.95rem;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        }
        div[data-testid="stMetricLabel"] {
            font-size: 0.80rem;
            color: #475569;
            font-weight: 600;
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.40rem;
            color: #0F172A;
            font-weight: 700;
        }
        .scope-badge {
            display: inline-block;
            background: #F1F5F9;
            color: #334155;
            border: 1px solid #CBD5E1;
            border-radius: 6px;
            padding: 0.25rem 0.65rem;
            font-size: 0.82rem;
            margin-bottom: 0.7rem;
        }
        .insight-box {
            background: #F0FDFA;
            border-left: 4px solid #0F766E;
            padding: 0.75rem 1rem;
            border-radius: 6px;
            font-size: 0.91rem;
            color: #0F172A;
            margin: 0.5rem 0 0.9rem 0;
        }
        .warn-box {
            background: #FEF2F2;
            border-left: 4px solid #DC2626;
            padding: 0.75rem 1rem;
            border-radius: 6px;
            font-size: 0.91rem;
            color: #0F172A;
            margin: 0.5rem 0 0.9rem 0;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

PALETTE = {
    "Night": "#0F766E",
    "Day": "#64748B",
    "Positive": "#0F766E",
    "Negative": "#DC2626",
    "Accent": "#D97706",
    "Free": "#0284C7",
    "Control": "#475569",
}


# -----------------------------------------------------------------------------
# Cached data loading (single source of truth; cloud-safe without raw orders.csv)
# -----------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_all_data():
    tables = load_processed_tables()
    audit = load_cleaning_audit()
    cost_sheet = load_cost_sheet()

    has_raw_orders = (RAW_DIR / "orders.csv").exists()
    if has_raw_orders:
        answer_df = build_answer_table()
        answer_source = "Live DuckDB SQL over raw + processed tables"
    else:
        answer_df = pd.read_csv(PROCESSED_DIR / "answer_table.csv")
        answer_source = "Verified processed answer_table.csv (raw orders.csv omitted in deployment)"

    d = tables["delivered_orders"].copy()
    d["order_date_ist"] = pd.to_datetime(d["order_date_ist"]).dt.date
    tables["delivered_orders"] = d

    sn = tables["store_night_calendar"].copy()
    sn["night_date"] = pd.to_datetime(sn["night_date"]).dt.date
    tables["store_night_calendar"] = sn
    return tables, audit, cost_sheet, answer_df, answer_source


def fmt_inr(val: float, decimals: int = 0) -> str:
    sign = "-" if val < 0 else ""
    abs_val = abs(val)
    if decimals == 0:
        return f"{sign}₹{abs_val:,.0f}"
    return f"{sign}₹{abs_val:,.{decimals}f}"


def fmt_inr_compact(val: float) -> str:
    sign = "-" if val < 0 else ""
    a = abs(val)
    if a >= 1e7:
        return f"{sign}₹{a / 1e7:.2f} Cr"
    if a >= 1e5:
        return f"{sign}₹{a / 1e5:.2f} L"
    return f"{sign}₹{a:,.0f}"


def apply_plotly_theme(fig: go.Figure, height: int = 360) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=20, r=20, t=52, b=20),
        font=dict(family="sans-serif", size=12, color="#0F172A"),
        title=dict(font=dict(size=14.5, color="#0F172A")),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


def main() -> None:
    tables, audit, cost_sheet, answer_df, answer_source = load_all_data()
    delivered_all = tables["delivered_orders"]
    sn_all = tables["store_night_calendar"]
    stores_df = tables["stores"]
    customers_df = tables["customers"]
    exp_df = tables["experiment_assignment"]

    # -------------------------------------------------------------------------
    # Sidebar navigation & global filters
    # -------------------------------------------------------------------------
    st.sidebar.title("🌙 Zippto Night Owl")
    st.sidebar.caption("India AI Open Round 2 • BI Dashboard")

    page = st.sidebar.radio(
        "Navigate",
        [
            "Executive Overview",
            "Night Delivery Analysis",
            "Financial Performance",
            "Customer & Experiment",
            "Data Quality & Q1–Q12",
        ],
    )

    st.sidebar.markdown("---")
    st.sidebar.subheader("Global Filters")

    default_start = dt.date.fromisoformat(LAUNCH_DATE_IST)
    min_date = dt.date.fromisoformat(DATASET_START_DATE)
    max_date = dt.date.fromisoformat(DATASET_END_DATE)
    all_cities = sorted(stores_df["city"].unique().tolist())
    all_day_parts = ["Night", "Day"]
    all_exp_groups = ["free_delivery", "control"]

    if st.sidebar.button("Reset Filters to Post-Launch", width="stretch"):
        st.session_state["f_dates"] = (default_start, max_date)
        st.session_state["f_cities"] = all_cities
        st.session_state["f_day_parts"] = all_day_parts
        st.session_state["f_stores"] = sorted(stores_df["store_id"].unique().tolist())
        st.session_state["f_exp"] = all_exp_groups
        st.rerun()

    disable_global = page == "Data Quality & Q1–Q12"
    disable_exp_note = page == "Customer & Experiment"

    date_range = st.sidebar.date_input(
        "Order Date Range (IST)",
        value=st.session_state.get("f_dates", (default_start, max_date)),
        min_value=min_date,
        max_value=max_date,
        key="f_dates",
        disabled=disable_global or disable_exp_note,
    )
    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_d, end_d = date_range[0], date_range[1]
    else:
        start_d, end_d = default_start, max_date

    sel_cities = st.sidebar.multiselect(
        "City",
        options=all_cities,
        default=all_cities,
        key="f_cities",
        disabled=disable_global,
    )
    sel_day_parts = st.sidebar.multiselect(
        "Day / Night",
        options=all_day_parts,
        default=all_day_parts,
        key="f_day_parts",
        disabled=disable_global or disable_exp_note,
    )
    avail_stores = sorted(
        stores_df[stores_df["city"].isin(sel_cities)]["store_id"].unique().tolist()
    )
    sel_stores = st.sidebar.multiselect(
        "Store",
        options=avail_stores,
        default=avail_stores,
        key="f_stores",
        disabled=disable_global or disable_exp_note,
    )
    sel_exp = st.sidebar.multiselect(
        "Experiment Group",
        options=all_exp_groups,
        default=all_exp_groups,
        key="f_exp",
        disabled=disable_global or disable_exp_note,
    )

    if disable_global:
        st.sidebar.caption("Page 5 always shows official full-dataset audit & Q1–Q12 answers.")
    elif disable_exp_note:
        st.sidebar.caption("Page 4 filters by City only so both arms & full ITT post-launch denominators stay valid.")

    # Apply global filters to delivered orders
    mask = (
        (delivered_all["order_date_ist"] >= start_d)
        & (delivered_all["order_date_ist"] <= end_d)
        & (delivered_all["city"].isin(sel_cities))
        & (delivered_all["day_part"].isin(sel_day_parts))
        & (delivered_all["store_id"].isin(sel_stores))
        & (delivered_all["experiment_group"].isin(sel_exp))
    )
    f_delivered = delivered_all[mask].copy()

    single_arm_selected = set(sel_exp) != set(all_exp_groups)
    include_store_cost = ("Night" in sel_day_parts) and (not single_arm_selected)

    sn_mask = (
        (sn_all["night_date"] >= max(start_d, default_start))
        & (sn_all["night_date"] <= end_d)
        & (sn_all["city"].isin(sel_cities))
        & (sn_all["store_id"].isin(sel_stores))
    )
    f_sn = sn_all[sn_mask].copy() if include_store_cost else sn_all.iloc[0:0].copy()

    # Header & explicit scope badge
    st.title("Zippto Night Owl – Business Intelligence Dashboard")
    is_default_post = (
        start_d == default_start
        and end_d == max_date
        and set(sel_cities) == set(all_cities)
        and set(sel_day_parts) == set(all_day_parts)
        and set(sel_stores) == set(avail_stores)
        and not single_arm_selected
    )
    if disable_global:
        scope_text = "Scope: <b>Official Full Dataset &amp; Post-Launch Definitions</b> (independent of sidebar filters)"
    elif disable_exp_note:
        scope_text = (
            f"Scope: <b>Full Experiment Observation Period ({LAUNCH_DATE_IST} to {DATASET_END_DATE} IST) • "
            f"All Assigned Users (ITT)</b> • Cities: {', '.join(sel_cities) or 'None'}"
        )
    elif is_default_post:
        scope_text = f"Scope: <b>Official Post-Launch Results ({start_d} to {end_d} IST)</b> • All cities, stores, slots &amp; experiment arms"
    else:
        scope_text = (
            f"Scope: <b>Filtered Results ({start_d} to {end_d} IST)</b> • {len(sel_cities)} cities • "
            f"{len(sel_stores)} stores • {', '.join(sel_day_parts) or 'None'} • {', '.join(sel_exp) or 'None'}"
        )
    st.markdown(f'<div class="scope-badge">{scope_text}</div>', unsafe_allow_html=True)

    # Clear banner for single-arm experiment filtering (never mislabel as Official CM!)
    if single_arm_selected and ("Night" in sel_day_parts) and (not disable_global) and (not disable_exp_note):
        st.info(
            "Single experiment arm selected: shared fixed night store operating costs "
            f"(₹{cost_sheet['night_store_cost_per_store_per_night_inr']:,.0f}/store-night) serve both arms simultaneously "
            "and cannot be attributed to one arm without an explicit allocation rule. "
            "Profitability metrics below show **Variable Contribution Margin (excl. fixed night store cost)**—"
            "do not interpret unallocated fixed costs as zero business costs."
        )

    if len(f_delivered) == 0 and page not in {"Data Quality & Q1–Q12", "Customer & Experiment"}:
        st.warning("No delivered orders match the selected filters. Adjust or reset filters in the sidebar.")
        return

    # -------------------------------------------------------------------------
    # PAGE 1: Executive Overview
    # -------------------------------------------------------------------------
    if page == "Executive Overview":
        kpis = compute_kpi_summary(
            f_delivered,
            f_sn,
            include_night_store_cost=include_store_cost,
            cost_sheet=cost_sheet,
        )
        cm_label = "CM / Order" if include_store_cost else "Var CM / Order"

        c1, c2, c3, c4, c5, c6, c7 = st.columns(7)
        c1.metric("Delivered Orders", f"{kpis['delivered_orders']:,}")
        c2.metric("Net GMV", fmt_inr_compact(kpis["net_gmv"]))
        c3.metric("AOV (GMV)", fmt_inr(kpis["aov"], 2))
        c4.metric("Night Share", f"{kpis['night_share_pct']:.2f}%")
        c5.metric("On-Time %", f"{kpis['on_time_pct']:.2f}%")
        c6.metric("Refund Rate", f"{kpis['refund_rate_pct']:.2f}%")
        c7.metric(cm_label, fmt_inr(kpis["cm_per_order"], 2))

        # Dynamic executive takeaway (always calculated from live data!)
        off_dvn = compute_day_vs_night_summary(delivered_all, sn_all, cost_sheet=cost_sheet).set_index("day_part")
        off_cn = compute_city_night_profitability(delivered_all, sn_all, cost_sheet=cost_sheet)
        off_rep = compute_night_repeat_rate(delivered_all[delivered_all["since_launch"]])
        best_c = off_cn.sort_values("cm_per_order", ascending=False).iloc[0]
        worst_c = off_cn.sort_values("cm_per_order", ascending=True).iloc[0]
        second_worst = off_cn.sort_values("cm_per_order", ascending=True).iloc[1]
        loss_share_2 = 100.0 * (worst_c["total_night_cm"] + second_worst["total_night_cm"]) / off_cn["total_night_cm"].sum()
        off_night_share = 100.0 * off_dvn.loc["Night", "orders"] / (off_dvn.loc["Night", "orders"] + off_dvn.loc["Day", "orders"])

        st.markdown(
            f"""
            <div class="insight-box">
                <b>Official Post-Launch Benchmark (Fixed Scope: {LAUNCH_DATE_IST} to {DATASET_END_DATE} IST):</b>
                Night delivery represents <b>{off_night_share:.2f}%</b> of post-launch orders
                ({int(off_dvn.loc['Night', 'orders']):,} of {int(off_dvn['orders'].sum()):,}) with
                <b>{off_rep['repeat_rate_pct']:.2f}%</b> repeat rate, but loses
                <b>{fmt_inr(off_dvn.loc['Night', 'cm_per_order'], 2)}/order ({fmt_inr_compact(off_dvn.loc['Night', 'total_cm'])} total)</b>
                vs. Day's <b>+{fmt_inr(off_dvn.loc['Day', 'cm_per_order'], 2)}/order ({fmt_inr_compact(off_dvn.loc['Day', 'total_cm'])})</b>.
                All four cities are aggregate night loss-makers; <b>{best_c['city']}</b> is closest to break-even
                ({fmt_inr(best_c['cm_per_order'], 2)}/order), while <b>{worst_c['city']}</b> ({fmt_inr(worst_c['cm_per_order'], 2)}/order)
                and <b>{second_worst['city']}</b> ({fmt_inr(second_worst['cm_per_order'], 2)}/order) drive
                <b>{loss_share_2:.1f}%</b> of total night losses.
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Weekly trend explicitly labeled Full 16-Week Results
        weekly_base = delivered_all[
            (delivered_all["city"].isin(sel_cities))
            & (delivered_all["day_part"].isin(sel_day_parts))
            & (delivered_all["store_id"].isin(sel_stores))
            & (delivered_all["experiment_group"].isin(sel_exp))
        ]
        weekly_df = compute_weekly_trends(weekly_base)
        col_l, col_r = st.columns([3, 2])
        with col_l:
            st.caption("Scope: **Full 16-Week Results** (filtered by City, Store, Slot & Experiment Group; ignores date slider)")
            fig_wk = px.bar(
                weekly_df,
                x="week_number",
                y="delivered_orders",
                color="day_part",
                barmode="stack",
                color_discrete_map=PALETTE,
                title="Weekly Delivered Orders (Weeks 1–16 • Night Launch = Week 9)",
                labels={"week_number": "Week #", "delivered_orders": "Delivered Orders", "day_part": "Slot"},
            )
            fig_wk.add_vline(x=8.5, line_dash="dash", line_color="#DC2626", annotation_text="Night Launch")
            st.plotly_chart(apply_plotly_theme(fig_wk, 360), width="stretch")

        with col_r:
            st.caption("Scope: **Filtered Results**")
            city_perf = (
                f_delivered.groupby("city", as_index=False)
                .agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"))
                .sort_values("net_gmv", ascending=True)
            )
            fig_city = px.bar(
                city_perf,
                x="net_gmv",
                y="city",
                orientation="h",
                color="city",
                color_discrete_sequence=["#0F766E", "#0284C7", "#64748B", "#475569"],
                title="Net GMV by City (₹)",
                labels={"net_gmv": "Net GMV (₹)", "city": "City"},
                text=city_perf["net_gmv"].map(fmt_inr_compact),
            )
            fig_city.update_layout(showlegend=False)
            fig_city.update_traces(textposition="outside")
            st.plotly_chart(apply_plotly_theme(fig_city, 360), width="stretch")

        st.subheader("Day vs. Night Performance Comparison")
        st.caption(
            "Scope: **Filtered Results**. "
            + (
                "Includes fixed night store cost for selected dates/cities/stores."
                if include_store_cost
                else "Excludes shared fixed night store cost because a single experiment arm or Day-only filter is active."
            )
        )
        dvn = compute_day_vs_night_summary(
            f_delivered.assign(since_launch=True),
            f_sn,
            cost_sheet=cost_sheet,
        )
        cm_col_name = "CM/Ord (₹)" if include_store_cost else "Var CM/Ord (₹)"
        tot_cm_col = "Total CM (₹)" if include_store_cost else "Total Var CM (₹)"
        dvn_show = dvn[dvn["orders"] > 0][
            [
                "day_part", "orders", "net_gmv", "aov", "on_time_pct",
                "avg_promised_min", "avg_delivered_min", "refund_rate_pct",
                "avg_net_revenue", "avg_rider_cost", "avg_night_store_cost",
                "cm_per_order", "total_cm",
            ]
        ].copy()
        dvn_show.columns = [
            "Slot", "Orders", "Net GMV (₹)", "AOV (₹)", "On-Time %",
            "Avg Promised (m)", "Avg Delivered (m)", "Refund Rate %",
            "Net Rev/Ord (₹)", "Rider/Ord (₹)", "Store Cost/Ord (₹)",
            cm_col_name, tot_cm_col,
        ]
        st.dataframe(
            dvn_show.style.format(
                {
                    "Orders": "{:,.0f}",
                    "Net GMV (₹)": "₹{:,.0f}",
                    "AOV (₹)": "₹{:,.2f}",
                    "On-Time %": "{:.2f}%",
                    "Avg Promised (m)": "{:.1f}",
                    "Avg Delivered (m)": "{:.2f}",
                    "Refund Rate %": "{:.2f}%",
                    "Net Rev/Ord (₹)": "₹{:,.2f}",
                    "Rider/Ord (₹)": "₹{:,.2f}",
                    "Store Cost/Ord (₹)": "₹{:,.2f}",
                    cm_col_name: "₹{:,.2f}",
                    tot_cm_col: "₹{:,.0f}",
                }
            ),
            width="stretch",
            hide_index=True,
        )

    # -------------------------------------------------------------------------
    # PAGE 2: Night Delivery Analysis
    # -------------------------------------------------------------------------
    elif page == "Night Delivery Analysis":
        night_f = f_delivered[f_delivered["is_night"]]
        day_f = f_delivered[~f_delivered["is_night"]]
        rep = compute_night_repeat_rate(f_delivered)

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Night Orders", f"{len(night_f):,}")
        c2.metric("Night AOV", fmt_inr(night_f["gmv"].mean() if len(night_f) else 0, 2))
        c3.metric("Night On-Time %", f"{100 * night_f['is_on_time'].mean():.2f}%" if len(night_f) else "—")
        c4.metric(
            "Night Repeat Rate",
            f"{rep['repeat_rate_pct']:.2f}%",
            f"{rep['repeat_night_customers']:,} / {rep['night_customers']:,} users",
        )
        c5.metric(
            "Night Refund Rate",
            f"{100 * night_f['refunded_gmv'].sum() / night_f['gmv'].sum():.2f}%" if len(night_f) else "—",
        )

        # Common SLA comparison (dynamic!)
        sla_df = compute_common_sla_comparison(f_delivered)
        sla_map = sla_df.set_index("day_part")
        if len(night_f) > 0 and len(day_f) > 0:
            st.markdown(
                f"""
                <div class="insight-box">
                    <b>Common-Threshold SLA Check (Filtered Results):</b>
                    Official night on-time % (<b>{sla_map.loc['Night', 'official_on_time_pct']:.2f}%</b>) looks higher than
                    day (<b>{sla_map.loc['Day', 'official_on_time_pct']:.2f}%</b>) <i>only because night carries a
                    {sla_map.loc['Night', 'avg_promised_min']:.0f}-min promise vs. {sla_map.loc['Day', 'avg_promised_min']:.0f}-min by day</i>.
                    At a <b>common 10-min threshold</b>, night delivers <b>{sla_map.loc['Night', 'within_10_min_pct']:.2f}%</b> vs. day's
                    <b>{sla_map.loc['Day', 'within_10_min_pct']:.2f}%</b>.
                    At a <b>common 15-min threshold</b>, night delivers <b>{sla_map.loc['Night', 'within_15_min_pct']:.2f}%</b> vs. day's
                    <b>{sla_map.loc['Day', 'within_15_min_pct']:.2f}%</b> (avg {sla_map.loc['Night', 'avg_delivered_min']:.2f} vs. {sla_map.loc['Day', 'avg_delivered_min']:.2f} min).
                </div>
                """,
                unsafe_allow_html=True,
            )

        # Common SLA Chart + Daily Trend
        col1, col2 = st.columns(2)
        with col1:
            st.caption("Scope: **Filtered Results**")
            sla_valid = sla_df[sla_df["orders"] > 0]
            sla_long = sla_valid.melt(
                id_vars=["day_part"],
                value_vars=["official_on_time_pct", "within_10_min_pct", "within_15_min_pct"],
                var_name="metric",
                value_name="pct",
            )
            sla_long["metric"] = sla_long["metric"].map(
                {
                    "official_on_time_pct": "Official SLA %",
                    "within_10_min_pct": "≤10 min (Common)",
                    "within_15_min_pct": "≤15 min (Common)",
                }
            )
            fig_sla = px.bar(
                sla_long,
                x="metric",
                y="pct",
                color="day_part",
                barmode="group",
                color_discrete_map=PALETTE,
                title="Official vs. Common-Threshold Delivery SLA %",
                labels={"metric": "Threshold", "pct": "Orders Delivered (%)", "day_part": "Slot"},
                text=sla_long["pct"].map(lambda v: f"{v:.1f}%"),
            )
            fig_sla.update_traces(textposition="outside")
            fig_sla.update_yaxes(range=[0, 112])
            st.plotly_chart(apply_plotly_theme(fig_sla, 340), width="stretch")

        with col2:
            st.caption("Scope: **Filtered Results**")
            hr = f_delivered.groupby(["hour_ist", "day_part"], as_index=False).agg(orders=("order_id", "count"))
            all_hrs = pd.DataFrame({"hour_ist": list(range(24))})
            hr_plot = all_hrs.merge(hr, on="hour_ist", how="left").fillna({"orders": 0, "day_part": "Closed"})
            fig_hr = px.bar(
                hr_plot,
                x="hour_ist",
                y="orders",
                color="day_part",
                color_discrete_map={**PALETTE, "Closed": "#E2E8F0"},
                title="Hourly Order Distribution (00:00–03:59 Night • 04:00–05:59 Closed)",
                labels={"hour_ist": "Hour of Day (IST)", "orders": "Delivered Orders", "day_part": "Slot"},
            )
            fig_hr.update_xaxes(dtick=1)
            st.plotly_chart(apply_plotly_theme(fig_hr, 340), width="stretch")

        # Daily night trend
        st.caption("Scope: **Filtered Results**")
        daily_n = (
            night_f.groupby("order_date_ist", as_index=False)
            .agg(orders=("order_id", "count"))
            .sort_values("order_date_ist")
        )
        if len(daily_n):
            fig_dn = px.line(
                daily_n,
                x="order_date_ist",
                y="orders",
                title="Daily Night Order Trend (IST)",
                labels={"order_date_ist": "Date", "orders": "Night Orders"},
                markers=True,
            )
            fig_dn.update_traces(line_color=PALETTE["Night"])
            st.plotly_chart(apply_plotly_theme(fig_dn, 300), width="stretch")
        else:
            st.info("No night orders in the selected filter slice.")

        # City-wise & store-wise night performance
        col_a, col_b = st.columns([2, 3])
        with col_a:
            if len(night_f) > 0:
                st.caption("Scope: **Filtered Results**")
                city_n = (
                    night_f.groupby("city", as_index=False)
                    .agg(night_orders=("order_id", "count"))
                    .sort_values("night_orders", ascending=False)
                )
                fig_cn = px.bar(
                    city_n,
                    x="city",
                    y="night_orders",
                    color="city",
                    color_discrete_sequence=["#0F766E", "#0284C7", "#64748B", "#475569"],
                    title="City-wise Night Demand",
                    text_auto=",",
                )
                fig_cn.update_layout(showlegend=False)
                st.plotly_chart(apply_plotly_theme(fig_cn, 330), width="stretch")

        with col_b:
            if len(f_sn) > 0:
                st.markdown("#### Store-wise Night Performance")
                st.caption("Scope: **Filtered Date/City/Store** (all experiment arms combined; includes ₹2,300/store-night cost)")
                st_perf = compute_store_night_profitability(f_sn, cost_sheet=cost_sheet)
                st_show = st_perf[
                    ["store_id", "city", "night_orders", "orders_per_store_night", "breakeven_orders_per_sn", "total_night_cm", "cm_per_order"]
                ].copy()
                st_show.columns = ["Store", "City", "Orders", "Orders/Night", "Break-Even/Night", "Night CM (₹)", "CM/Order (₹)"]
                st.dataframe(
                    st_show.style.format(
                        {
                            "Orders": "{:,.0f}",
                            "Orders/Night": "{:.1f}",
                            "Break-Even/Night": "{:.1f}",
                            "Night CM (₹)": "₹{:,.0f}",
                            "CM/Order (₹)": "₹{:,.2f}",
                        }
                    ).map(
                        lambda v: "color: #DC2626; font-weight: 600" if isinstance(v, (int, float)) and v < 0 else (
                            "color: #0F766E; font-weight: 600" if isinstance(v, (int, float)) and v > 0 else ""
                        ),
                        subset=["Night CM (₹)", "CM/Order (₹)"],
                    ),
                    width="stretch",
                    hide_index=True,
                    height=295,
                )
            elif single_arm_selected:
                st.info("Store-night profitability table is hidden for single-arm views because fixed store costs are shared across both arms.")

    # -------------------------------------------------------------------------
    # PAGE 3: Financial Performance
    # -------------------------------------------------------------------------
    elif page == "Financial Performance":
        kpis = compute_kpi_summary(
            f_delivered,
            f_sn,
            include_night_store_cost=include_store_cost,
            cost_sheet=cost_sheet,
        )
        cm_title = "Total CM (Official)" if include_store_cost else "Variable CM (Excl. Store Cost)"
        cm_ord_title = "CM / Order (Official)" if include_store_cost else "Variable CM / Order"
        gm_pct = 100.0 * float(cost_sheet["gross_margin_on_goods"])

        row1 = st.columns(5)
        row1[0].metric("Gross GMV", fmt_inr_compact(kpis["gross_gmv"]))
        row1[1].metric("Refunds", fmt_inr_compact(kpis["refunded_gmv"]), f"{kpis['refund_rate_pct']:.2f}% of GMV", delta_color="inverse")
        row1[2].metric("Discounts", fmt_inr_compact(kpis["discount"]))
        row1[3].metric("Net Revenue", fmt_inr_compact(kpis["net_revenue"]))
        row1[4].metric(cm_title, fmt_inr_compact(kpis["total_cm"]))

        row2 = st.columns(4)
        row2[0].metric("Rider Cost", fmt_inr_compact(kpis["rider_cost"]))
        row2[1].metric("Packaging Cost", fmt_inr_compact(kpis["packaging_cost"]))
        row2[2].metric(
            "Night Store Cost",
            fmt_inr_compact(kpis["night_store_cost"]) if include_store_cost else "Unallocated*",
            None if include_store_cost else "Shared across both arms",
        )
        row2[3].metric(
            f"Refund-Adj. {'CM' if include_store_cost else 'Var CM'} (Sensitivity)",
            fmt_inr_compact(kpis["refund_adjusted_cm"]),
            f"Excl. {gm_pct:.0f}% margin on refunds",
        )

        col_w, col_c = st.columns([3, 2])
        with col_w:
            st.caption(f"Scope: **Filtered Results** • {cm_ord_title}: **{fmt_inr(kpis['cm_per_order'], 2)}**")
            if include_store_cost:
                wf_labels = ["Net Revenue", "Rider Cost", "Packaging Cost", "Night Store Cost", "Contribution Margin"]
                wf_vals = [kpis["net_revenue"], -kpis["rider_cost"], -kpis["packaging_cost"], -kpis["night_store_cost"], kpis["total_cm"]]
                wf_measure = ["relative", "relative", "relative", "relative", "total"]
            else:
                wf_labels = ["Net Revenue", "Rider Cost", "Packaging Cost", "Variable CM"]
                wf_vals = [kpis["net_revenue"], -kpis["rider_cost"], -kpis["packaging_cost"], kpis["total_cm"]]
                wf_measure = ["relative", "relative", "relative", "total"]

            fig_wf = go.Figure(
                go.Waterfall(
                    orientation="v",
                    measure=wf_measure,
                    x=wf_labels,
                    y=wf_vals,
                    text=[fmt_inr_compact(v) for v in wf_vals],
                    textposition="outside",
                    increasing=dict(marker=dict(color=PALETTE["Positive"])),
                    decreasing=dict(marker=dict(color=PALETTE["Negative"])),
                    totals=dict(marker=dict(color="#0F172A")),
                )
            )
            fig_wf.update_layout(title=f"Net Revenue to {'Contribution Margin' if include_store_cost else 'Variable CM'} Waterfall (₹)")
            st.plotly_chart(apply_plotly_theme(fig_wf, 385), width="stretch")

        with col_c:
            st.caption(f"Scope: **Official Post-Launch Fixed Scope** ({LAUNCH_DATE_IST} to {DATASET_END_DATE}, all arms)")
            city_n_prof = compute_city_night_profitability(
                delivered_all[delivered_all["city"].isin(sel_cities)],
                sn_all[sn_all["city"].isin(sel_cities)],
                cost_sheet=cost_sheet,
            )
            city_n_prof["color"] = city_n_prof["cm_per_order"].apply(lambda x: "Loss" if x < 0 else "Profit")
            fig_cp = px.bar(
                city_n_prof,
                x="city",
                y="cm_per_order",
                color="color",
                color_discrete_map={"Loss": PALETTE["Negative"], "Profit": PALETTE["Positive"]},
                title="City Night CM per Order (₹)",
                text=city_n_prof["cm_per_order"].map(lambda v: fmt_inr(v, 2)),
            )
            fig_cp.add_hline(y=0, line_color="#0F172A", line_width=1)
            fig_cp.update_layout(showlegend=False)
            fig_cp.update_traces(textposition="outside")
            st.plotly_chart(apply_plotly_theme(fig_cp, 385), width="stretch")

        # Dynamic break-even portfolio anchor
        be_df = compute_breakeven_scenarios(delivered_all, sn_all, cost_sheet=cost_sheet)
        be_status_val = float(be_df.iloc[0]["breakeven_orders_per_store_night"])
        cur_ops_sn = float(be_df.iloc[0]["current_orders_per_store_night"])

        # Store-night volume & zero-order audit
        st.subheader("Store-Night Volume & Zero-Order Audit")
        if len(f_sn) > 0:
            col_s1, col_s2 = st.columns([2, 3])
            with col_s1:
                tot_sn = len(f_sn)
                zero_sn = int(f_sn["is_zero_order_store_night"].sum())
                st.metric("Eligible Store-Nights", f"{tot_sn:,}")
                st.metric("Zero-Order Store-Nights", f"{zero_sn:,}", "Calendar enforced via LEFT JOIN")
                st.metric(
                    "Orders / Store-Night",
                    f"{f_sn['night_orders'].mean():.1f}",
                    f"Min {int(f_sn['night_orders'].min())} • Max {int(f_sn['night_orders'].max())}",
                )
            with col_s2:
                fig_hist = px.histogram(
                    f_sn,
                    x="night_orders",
                    color="city",
                    nbins=25,
                    barmode="overlay",
                    opacity=0.72,
                    title=f"Orders per Store-Night (vs. {be_status_val:.1f} Portfolio Break-Even)",
                    labels={"night_orders": "Orders per Store-Night", "count": "Store-Nights"},
                )
                fig_hist.add_vline(
                    x=be_status_val,
                    line_dash="dash",
                    line_color="#DC2626",
                    annotation_text=f"Break-Even: {be_status_val:.1f}",
                )
                st.plotly_chart(apply_plotly_theme(fig_hist, 320), width="stretch")
        elif single_arm_selected:
            st.info("Store-night calendar applies to total store volume across both experiment arms; select both arms to inspect fixed store-night coverage.")

        # Break-even scenarios table (explicitly illustrative, fixed official scope)
        st.subheader("Illustrative Break-Even Scenarios (Official Post-Launch Portfolio)")
        st.caption(
            f"Scope: **Official Post-Launch Fixed Scope**. Assumptions from `cost_sheet.json`: "
            f"{gm_pct:.0f}% gross margin on (GMV − Discount), ₹{cost_sheet['packaging_cost_per_order']:.0f} packaging/order, "
            f"₹{cost_sheet['night_store_cost_per_store_per_night_inr']:,.0f} fixed store cost/store-night. "
            f"Current portfolio avg = **{cur_ops_sn:.1f} orders/store-night**. "
            "Scenarios are **illustrative sensitivities holding volume flat**, not guaranteed outcomes."
        )
        be_show = be_df[
            [
                "scenario", "assumed_aov", "assumed_fee", "assumed_rider_cost",
                "var_cm_per_order", "breakeven_orders_per_store_night",
                "cm_per_store_night_at_current_vol", "profitable_at_current_vol",
            ]
        ].copy()
        be_show.columns = [
            "Scenario", "AOV (₹)", "Fee (₹)", "Rider (₹)",
            "Var CM/Ord (₹)", "Break-Even Ord/SN", f"CM/SN @ {cur_ops_sn:.1f} Ord (₹)", "Profitable?",
        ]
        st.dataframe(
            be_show.style.format(
                {
                    "AOV (₹)": "₹{:,.0f}",
                    "Fee (₹)": "₹{:,.0f}",
                    "Rider (₹)": "₹{:,.0f}",
                    "Var CM/Ord (₹)": "₹{:,.2f}",
                    "Break-Even Ord/SN": "{:.1f}",
                    f"CM/SN @ {cur_ops_sn:.1f} Ord (₹)": "₹{:,.0f}",
                }
            ),
            width="stretch",
            hide_index=True,
        )

    # -------------------------------------------------------------------------
    # PAGE 4: Customer & Experiment Analysis
    # -------------------------------------------------------------------------
    elif page == "Customer & Experiment":
        exp_out = analyze_experiment(
            delivered_all,
            exp_df,
            customers_df=customers_df,
            cities=sel_cities,
            cost_sheet=cost_sheet,
        )
        esum = exp_out["summary"].set_index("experiment_group")
        estats = exp_out["stats"]

        if not estats.get("has_both_groups"):
            st.warning("Select at least one city to evaluate the free-delivery experiment.")
            return

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Free Delivery Rate", f"{estats['mean_orders_fd']:.4f}", f"{int(esum.loc['free_delivery', 'total_night_orders']):,} orders")
        k2.metric("Control Rate", f"{estats['mean_orders_ct']:.4f}", f"{int(esum.loc['control', 'total_night_orders']):,} orders")
        k3.metric("Relative Lift", f"{estats['lift_pct']:+.2f}%", f"p = {estats['p_value_orders']:.2e}")
        k4.metric(
            "Var CM / Assigned User",
            fmt_inr(estats["var_cm_per_user_fd"], 2),
            f"{estats['diff_var_cm_per_user']:+.2f} vs ₹{estats['var_cm_per_user_ct']:.2f}",
            delta_color="normal",
        )
        k5.metric(
            "SRM Check (p-val)",
            f"{estats['srm_p_value']:.3f}",
            "No SRM detected (p>0.05)" if estats["srm_p_value"] > 0.05 else "SRM Alert",
        )

        st.markdown(
            f"""
            <div class="warn-box">
                <b>Demand vs. Variable Margin Trade-off (All Assigned Users — ITT):</b>
                Free delivery produced a statistically significant <b>{estats['lift_pct']:+.2f}% relative lift</b>
                in night orders per assigned user (Delta-method 95% CI:
                [{estats['ci_95_lift_pct'][0]:+.2f}%, {estats['ci_95_lift_pct'][1]:+.2f}%],
                Welch <i>t</i> = {estats['t_stat_orders']:.2f}, <i>p</i> = {estats['p_value_orders']:.2e}).
                Active night conversion differed by {estats['conversion_diff_pp']:+.2f} pp
                ({estats['conversion_fd_pct']:.2f}% vs. {estats['conversion_ct_pct']:.2f}%, <i>p</i> = {estats['p_value_conv']:.3f},
                not statistically significant), while orders per active user were
                {esum.loc['free_delivery', 'night_orders_per_active_user']:.2f} vs. {esum.loc['control', 'night_orders_per_active_user']:.2f}
                (observational comparison; does not establish a causal mechanism on its own).
                Waiving the delivery fee reduced <b>variable CM per assigned user by ₹{abs(estats['diff_var_cm_per_user']):.2f}
                ({estats['pct_change_var_cm_per_user']:.1f}%)</b> (<i>p</i> = {estats['p_value_var_cm']:.2e}).
                Day-order check: {estats['day_orders_per_user_fd']:.3f} vs. {estats['day_orders_per_user_ct']:.3f} orders/user
                (<i>p</i> = {estats['p_value_day_check']:.3f}) — <b>no statistically significant evidence of day-order cannibalization was observed</b>.
            </div>
            """,
            unsafe_allow_html=True,
        )

        col1, col2 = st.columns(2)
        with col1:
            chart_arm = exp_out["summary"].copy()
            chart_arm["label"] = chart_arm["experiment_group"].map(
                {"free_delivery": "Free Delivery (₹0)", "control": "Control (₹25)"}
            )
            fig_exp = go.Figure()
            for _, r in chart_arm.iterrows():
                grp_key = r["experiment_group"]
                sub_u = exp_out["user_level"][exp_out["user_level"]["experiment_group"] == grp_key]["night_orders"]
                se = float(sub_u.std(ddof=1) / (len(sub_u) ** 0.5)) if len(sub_u) > 1 else 0.0
                fig_exp.add_trace(
                    go.Bar(
                        x=[r["label"]],
                        y=[r["night_orders_per_assigned_user"]],
                        error_y=dict(type="data", array=[1.96 * se]),
                        marker_color=PALETTE["Free"] if grp_key == "free_delivery" else PALETTE["Control"],
                        text=[f"{r['night_orders_per_assigned_user']:.4f}"],
                        textposition="outside",
                        name=r["label"],
                    )
                )
            fig_exp.update_layout(title="Night Orders per Assigned User (±95% CI)", showlegend=False, yaxis_title="Orders / Assigned User")
            st.plotly_chart(apply_plotly_theme(fig_exp, 340), width="stretch")

        with col2:
            fig_cm_u = px.bar(
                chart_arm,
                x="label",
                y="var_cm_per_assigned_user",
                color="label",
                color_discrete_map={"Free Delivery (₹0)": PALETTE["Negative"], "Control (₹25)": PALETTE["Positive"]},
                title="Variable CM per Assigned User (Excl. Fixed Store Cost, ₹)",
                text=chart_arm["var_cm_per_assigned_user"].map(lambda v: fmt_inr(v, 2)),
            )
            fig_cm_u.update_layout(showlegend=False, xaxis_title="", yaxis_title="Variable CM / User (₹)")
            fig_cm_u.update_traces(textposition="outside")
            st.plotly_chart(apply_plotly_theme(fig_cm_u, 340), width="stretch")

        if len(exp_out["by_city"]) > 0:
            st.subheader("City-Level Experiment Results (ITT, Selected Cities)")
            bc = exp_out["by_city"][
                ["city", "fd_users", "ct_users", "fd_rate", "ct_rate", "lift_pct", "p_value", "fd_var_cm_per_user", "ct_var_cm_per_user"]
            ].copy()
            bc.columns = [
                "City", "FD Users", "CT Users", "FD Ord/User", "CT Ord/User", "Lift %", "p-value", "FD Var CM/User", "CT Var CM/User"
            ]
            st.dataframe(
                bc.style.format(
                    {
                        "FD Users": "{:,.0f}",
                        "CT Users": "{:,.0f}",
                        "FD Ord/User": "{:.4f}",
                        "CT Ord/User": "{:.4f}",
                        "Lift %": "{:+.2f}%",
                        "p-value": "{:.4f}",
                        "FD Var CM/User": "₹{:,.2f}",
                        "CT Var CM/User": "₹{:,.2f}",
                    }
                ),
                width="stretch",
                hide_index=True,
            )

        st.subheader("Active Night Customer Order Frequency Distribution")
        active_u = exp_out["user_level"][exp_out["user_level"]["night_orders"] >= 1].copy()
        active_u["orders_bucket"] = active_u["night_orders"].clip(upper=8).astype(str)
        active_u.loc[active_u["night_orders"] >= 8, "orders_bucket"] = "8+"
        freq = (
            active_u.groupby(["orders_bucket", "experiment_group"], as_index=False)
            .size()
            .rename(columns={"size": "customers"})
        )
        rep_all = compute_night_repeat_rate(delivered_all[delivered_all["since_launch"] & delivered_all["city"].isin(sel_cities)])
        fig_rep = px.bar(
            freq,
            x="orders_bucket",
            y="customers",
            color="experiment_group",
            barmode="group",
            category_orders={"orders_bucket": ["1", "2", "3", "4", "5", "6", "7", "8+"]},
            color_discrete_map={"free_delivery": PALETTE["Free"], "control": PALETTE["Control"]},
            title=f"Night Orders per Active Customer ({rep_all['repeat_rate_pct']:.2f}% placed 2+ orders)",
            labels={"orders_bucket": "Night Orders Since Launch", "customers": "Unique Customers", "experiment_group": "Arm"},
        )
        st.plotly_chart(apply_plotly_theme(fig_rep, 320), width="stretch")

        with st.expander("Statistical Methodology & Limitations"):
            st.markdown(
                """
                - **Intention-to-Treat (ITT):** All assigned users in each arm remain in the denominator, including zero-order customers.
                - **Relative Lift 95% CI (Delta Method):** Accounts for sampling variance in *both* treatment and control means (`SE(r) = (μT/μC) · sqrt(sT²/(nT·μT²) + sC²/(nC·μC²))`).
                - **Welch's *t*-test & Pooled *z*-test:** Welch's *t*-test avoids assuming equal variance for skewed order counts and margins; pooled two-proportion *z*-test compares binary active-night conversion.
                - **Sample Ratio Mismatch (SRM):** Chi-square test checks whether arm counts deviate from 50/50. Passing SRM means *no statistically significant mismatch was detected*—it does not prove perfect randomization.
                - **Variable CM Only:** Shared fixed night store costs are excluded from arm-level comparisons because stores serve both arms simultaneously.
                - **Limitations:** 8-week observation period may include novelty effects; only ₹0 and ₹25 fee points were tested (no intermediate ₹10–₹19 price elasticity observed).
                """
            )

    # -------------------------------------------------------------------------
    # PAGE 5: Data Quality & Business Questions (Q1–Q12)
    # -------------------------------------------------------------------------
    elif page == "Data Quality & Q1–Q12":
        st.caption(f"Answer source: **{answer_source}**")
        a1, a2, a3, a4, a5, a6 = st.columns(6)
        a1.metric("Raw Rows", f"{audit['raw_row_count']:,}")
        a2.metric("Duplicates Removed", f"{audit['duplicate_rows_removed']:,}")
        a3.metric("Test Rows Removed", f"{audit['test_rows_removed_after_dedup']:,}")
        a4.metric("UTC Raw Rows", f"{audit['utc_raw_rows']:,}")
        a5.metric("Refund Records", f"{audit['refund_records_identified']:,}")
        a6.metric("Delivered (Clean)", f"{audit['final_delivered_order_count']:,}")

        col_f1, col_f2 = st.columns(2)
        with col_f1:
            funnel_df = pd.DataFrame(
                {
                    "Stage": [
                        "1. Raw orders.csv",
                        "2. After order_id dedup",
                        "3. After removing QA test orders",
                        "4. Delivered orders (excl. refund/cancel)",
                    ],
                    "Rows": [
                        audit["raw_row_count"],
                        audit["dedup_row_count"],
                        audit["clean_row_count"],
                        audit["final_delivered_order_count"],
                    ],
                }
            )
            fig_fun = px.bar(
                funnel_df,
                x="Rows",
                y="Stage",
                orientation="h",
                color_discrete_sequence=[PALETTE["Night"]],
                title="Data Cleaning Funnel",
                text=funnel_df["Rows"].map(lambda v: f"{v:,}"),
            )
            fig_fun.update_yaxes(autorange="reversed")
            fig_fun.update_traces(textposition="outside")
            st.plotly_chart(apply_plotly_theme(fig_fun, 320), width="stretch")

        with col_f2:
            audit_rows = pd.DataFrame(
                [
                    ("Raw exact full-row duplicates", f"{audit['raw_exact_full_row_duplicates']:,}"),
                    ("Cross-system / city-variant duplicates", f"{audit['cross_system_or_city_variant_duplicates']:,}"),
                    ("Conflicting duplicate order_ids", f"{audit.get('conflicting_duplicate_order_ids', 0)}"),
                    ("Total duplicate rows removed (Q10)", f"{audit['duplicate_rows_removed']:,}"),
                    ("UTC raw rows (Q11)", f"{audit['utc_raw_rows']:,}"),
                    ("Unmapped city strings / Unparsed timestamps", f"{audit['unmapped_city_rows']} / {audit['unparsed_timestamp_rows']}"),
                    ("Unexpected statuses / Missing rider costs", f"{audit.get('unexpected_status_rows', 0)} / {audit.get('missing_rider_cost_rows', 0)}"),
                    ("Invalid GMV / discount / fee / delivered_min", f"{audit['invalid_gmv_rows']} / {audit.get('invalid_discount_rows', 0)} / {audit.get('invalid_delivery_fee_rows', 0)} / {audit['invalid_delivered_minutes']}"),
                    ("Unmatched refunds / Multi-refund orders", f"{audit['unmatched_refund_rows']} / {audit.get('orders_with_multiple_refunds', 0)}"),
                    ("Eligible store-nights (zero-order)", f"{audit['total_store_nights']} ({audit['zero_order_store_nights']})"),
                ],
                columns=["Validation Check", "Result"],
            )
            st.markdown("#### Comprehensive Validation & Integrity Audit")
            st.dataframe(audit_rows, width="stretch", hide_index=True, height=320)

        # Download buttons (PDF, CSV, JSON)
        st.subheader("Download Submission Deliverables")
        d1, d2, d3 = st.columns(3)
        pdf_path = REPORTS_DIR / "business_analysis.pdf"
        if pdf_path.exists():
            d1.download_button(
                "Download Business Analysis PDF",
                data=pdf_path.read_bytes(),
                file_name="zippto_night_owl_business_analysis.pdf",
                mime="application/pdf",
                width="stretch",
            )
        else:
            d1.caption("PDF report not found. Run `python -m src.build_reports`.")

        d2.download_button(
            "Download Answer Table (CSV)",
            data=answer_df.to_csv(index=False).encode("utf-8"),
            file_name="zippto_night_owl_answer_table.csv",
            mime="text/csv",
            width="stretch",
        )
        d3.download_button(
            "Download Cleaning Audit (JSON)",
            data=json.dumps(audit, indent=2).encode("utf-8"),
            file_name="zippto_night_owl_cleaning_audit.json",
            mime="application/json",
            width="stretch",
        )

        st.subheader("All 12 Mandatory Business Questions & Answers")
        st.dataframe(
            answer_df[["Question", "Business Question", "Answer", "Definition", "Interpretation"]],
            width="stretch",
            hide_index=True,
        )

        st.subheader("Executable DuckDB SQL Queries")
        for _, row in answer_df.iterrows():
            with st.expander(f"{row['Question']}: {row['Business Question']} → **{row['Answer']}**"):
                st.markdown(f"**Metric Definition:** {row['Definition']}")
                st.markdown(f"**Assumptions:** {row['Assumptions']}")
                st.code(row["SQL Query"], language="sql")


if __name__ == "__main__":
    main()
