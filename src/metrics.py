"""Single source of truth for business metrics and SQL execution.

Executes the exact queries in `sql/business_questions.sql` via DuckDB so the
answer table, dashboard, report, and tests share identical calculations.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from src.data_loader import (
    PROCESSED_DIR,
    RAW_DIR,
    SQL_DIR,
    load_cost_sheet,
)


def parse_named_sql_queries(sql_path: Path) -> dict[str, str]:
    """Parse `-- [Q1] ...` labelled SQL blocks from a .sql file."""
    text = sql_path.read_text(encoding="utf-8")
    pattern = re.compile(r"--\s*\[(Q\d+|V\d+)\][^\n]*\n(.*?)(?=(?:\n--\s*\[(?:Q\d+|V\d+)\])|\Z)", re.DOTALL)
    queries: dict[str, str] = {}
    for match in pattern.finditer(text):
        key = match.group(1).strip()
        sql = match.group(2).strip().rstrip(";")
        queries[key] = sql
    return queries


def create_analytics_connection(
    processed_dir: Path = PROCESSED_DIR,
    raw_dir: Path = RAW_DIR,
) -> duckdb.DuckDBPyConnection:
    """Create an in-memory DuckDB connection registering processed Parquet tables and raw_orders."""
    con = duckdb.connect(":memory:")
    parquet_tables = [
        "orders_clean",
        "delivered_orders",
        "refunds_clean",
        "store_night_calendar",
        "customers",
        "stores",
        "riders",
        "experiment_assignment",
        "cost_rider_by_hour",
    ]
    for name in parquet_tables:
        path = processed_dir / f"{name}.parquet"
        if not path.exists():
            raise FileNotFoundError(
                f"Missing processed table {path}. Run `python -m src.data_cleaning` first."
            )
        escaped = str(path.resolve()).replace("'", "''")
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{escaped}')")

    raw_orders_path = raw_dir / "orders.csv"
    if raw_orders_path.exists():
        escaped_raw = str(raw_orders_path.resolve()).replace("'", "''")
        con.execute(
            f"CREATE VIEW raw_orders AS SELECT * FROM read_csv_auto('{escaped_raw}', header=true, all_varchar=true)"
        )
    return con


def run_all_business_questions(
    processed_dir: Path = PROCESSED_DIR,
    raw_dir: Path = RAW_DIR,
    sql_path: Path = SQL_DIR / "business_questions.sql",
) -> dict[str, pd.DataFrame]:
    """Execute Q1–Q12 SQL queries and return a mapping {q_id: DataFrame}."""
    queries = parse_named_sql_queries(sql_path)
    con = create_analytics_connection(processed_dir=processed_dir, raw_dir=raw_dir)
    results: dict[str, pd.DataFrame] = {}
    try:
        for qid, sql in queries.items():
            results[qid] = con.execute(sql).df()
    finally:
        con.close()
    return results


def build_answer_table(
    processed_dir: Path = PROCESSED_DIR,
    raw_dir: Path = RAW_DIR,
    sql_path: Path = SQL_DIR / "business_questions.sql",
) -> pd.DataFrame:
    """Build the structured Q1–Q12 answer table directly from live SQL outputs."""
    queries = parse_named_sql_queries(sql_path)
    res = run_all_business_questions(processed_dir=processed_dir, raw_dir=raw_dir, sql_path=sql_path)

    q1 = int(res["Q1"].iloc[0]["delivered_orders_all_16_weeks"])
    q2_df = res["Q2"]
    q2_text = " | ".join(
        f"#{int(r.city_rank)} {r.city}: ₹{r.net_gmv_inr:,.2f}" for r in q2_df.itertuples()
    )
    q3_row = res["Q3"].iloc[0]
    q4_map = res["Q4"].set_index("day_part")["aov_gmv_inr"].to_dict()
    q5_map = res["Q5"].set_index("day_part")["on_time_pct"].to_dict()
    q6_map = res["Q6"].set_index("day_part")["cm_per_order_inr"].to_dict()
    q6_night = res["Q6"].set_index("day_part").loc["Night"]
    q7_row = res["Q7"].iloc[0]
    q8_row = res["Q8"].iloc[0]
    q9_map = res["Q9"].set_index("day_part")["refund_rate_pct"].to_dict()
    q10_row = res["Q10"].iloc[0]
    q11_row = res["Q11"].iloc[0]
    q12_df = res["Q12"].set_index("experiment_group")
    fd_rate = float(q12_df.loc["free_delivery", "night_orders_per_assigned_user"])
    ct_rate = float(q12_df.loc["control", "night_orders_per_assigned_user"])
    lift_pct = float(q12_df.loc["free_delivery", "lift_vs_control_pct"])

    rows: list[dict[str, Any]] = [
        {
            "Question": "Q1",
            "Business Question": "How many delivered orders are there after cleaning (all 16 weeks)?",
            "Answer": f"{q1:,}",
            "Definition": "Count of unique non-test orders with status = 'DELIVERED' from 2026-08-03 to 2026-11-22 IST.",
            "Interpretation": "Excludes 3,702 duplicate rows, 900 unique QA test rows, 8,661 cancelled orders, and 10,005 refund rows.",
            "Assumptions": "Deterministic dedup on order_id after city & IST normalization; all 16 weeks covered.",
            "SQL Query": queries["Q1"],
        },
        {
            "Question": "Q2",
            "Business Question": "What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
            "Answer": q2_text,
            "Definition": "Original delivered GMV minus refunded GMV (linked via base order_id) for orders placed >= 2026-09-28 00:00 IST.",
            "Interpretation": f"{q2_df.iloc[0]['city']} leads Net GMV; {q2_df.iloc[-1]['city']} ranks 4th.",
            "Assumptions": "Refunds attributed to original delivered order's timestamp and city (all 10,005 matched).",
            "SQL Query": queries["Q2"],
        },
        {
            "Question": "Q3",
            "Business Question": "What share of orders since launch are night orders (%)?",
            "Answer": f"{float(q3_row['night_order_share_pct']):.2f}% ({int(q3_row['night_orders']):,} / {int(q3_row['total_orders_since_launch']):,})",
            "Definition": "Night orders (00:00 <= IST < 04:00) divided by all delivered orders since 2026-09-28 00:00 IST.",
            "Interpretation": "Night orders already represent roughly one in six post-launch orders across the 4 cities.",
            "Assumptions": "Only 16 of 28 stores are night-enabled; hours 04:00–05:59 have zero orders.",
            "SQL Query": queries["Q3"],
        },
        {
            "Question": "Q4",
            "Business Question": "What is the average order value (GMV) of night orders and day orders since launch?",
            "Answer": f"Night: ₹{float(q4_map['Night']):,.2f} | Day: ₹{float(q4_map['Day']):,.2f}",
            "Definition": "Total original delivered GMV divided by delivered order count, split by Night vs. Day since launch.",
            "Interpretation": f"Night AOV is ₹{float(q4_map['Day']) - float(q4_map['Night']):,.2f} lower than Day AOV, compressing gross margin per order.",
            "Assumptions": "Uses original delivered GMV per questions.md; refund-adjusted AOV reported as sensitivity.",
            "SQL Query": queries["Q4"],
        },
        {
            "Question": "Q5",
            "Business Question": "What is the on-time % (delivered within promised minutes) for night and day orders since launch?",
            "Answer": f"Night: {float(q5_map['Night']):.2f}% | Day: {float(q5_map['Day']):.2f}%",
            "Definition": "Percentage of delivered orders where delivered_minutes <= promised_minutes, since launch.",
            "Interpretation": "Compare alongside promised SLA window (night orders carry a 15-min promise vs. 10-min for day).",
            "Assumptions": "Check SLA mix (10 min vs 15 min) when interpreting operational speed.",
            "SQL Query": queries["Q5"],
        },
        {
            "Question": "Q6",
            "Business Question": "What is the contribution margin per order for night and day orders since launch?",
            "Answer": f"Night: ₹{float(q6_map['Night']):,.2f} | Day: ₹{float(q6_map['Day']):,.2f}",
            "Definition": "[0.22*(GMV - Discount) + Delivery Fee - Rider Cost - ₹7 Packaging - Night Store Cost] / Delivered Orders.",
            "Interpretation": f"Night is deeply loss-making (₹{float(q6_night['total_contribution_margin_inr']):,.0f} total CM incl. ₹{float(q6_night['night_store_cost_inr']):,.0f} fixed store cost over {int(q6_night['store_nights'])} store-nights).",
            "Assumptions": "Includes all 896 eligible store-nights (0 zero-order store-nights occurred in dataset). Refunds excluded from official CM formula.",
            "SQL Query": queries["Q6"],
        },
        {
            "Question": "Q7",
            "Business Question": "Which city has the most negative contribution margin per night order?",
            "Answer": f"{q7_row['city']} (₹{float(q7_row['cm_per_night_order_inr']):,.2f} per night order)",
            "Definition": "Lowest city-level (Night Net Revenue - Rider - Packaging - City Night Store Cost) / City Night Orders.",
            "Interpretation": f"Smaller night volume spreads ₹515,200 fixed store cost over fewer orders ({int(q7_row['night_orders']):,} in {q7_row['city']}).",
            "Assumptions": "Each city has 4 night-enabled stores × 56 nights × ₹2,300 = ₹515,200.",
            "SQL Query": queries["Q7"],
        },
        {
            "Question": "Q8",
            "Business Question": "What is the night repeat rate among night customers since launch?",
            "Answer": f"{float(q8_row['night_repeat_rate_pct']):.2f}% ({int(q8_row['repeat_night_customers']):,} / {int(q8_row['night_customers']):,})",
            "Definition": "Percentage of unique customers with >=1 delivered night order since launch who placed >=2 delivered night orders.",
            "Interpretation": "Measures sticky night habit formation vs. one-time trial.",
            "Assumptions": "Delivered orders only since 2026-09-28 00:00 IST.",
            "SQL Query": queries["Q8"],
        },
        {
            "Question": "Q9",
            "Business Question": "What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch?",
            "Answer": f"Night: {float(q9_map['Night']):.2f}% | Day: {float(q9_map['Day']):.2f}%",
            "Definition": "SUM(ABS(refunded_gmv)) / SUM(original_delivered_gmv) × 100, attributed to original order's day/night slot.",
            "Interpretation": f"Night refund rate is {float(q9_map['Night']) - float(q9_map['Day']):.2f} pp higher than Day, indicating quality/fulfilment friction.",
            "Assumptions": "All refunds occur 6 hours after original order; linked via base_order_id.",
            "SQL Query": queries["Q9"],
        },
        {
            "Question": "Q10",
            "Business Question": "How many duplicate order rows did you remove?",
            "Answer": f"{int(q10_row['duplicate_order_rows_removed']):,}",
            "Definition": "Raw row count minus unique order_id count (1,133 byte-exact + 2,569 cross-system/city-variant duplicates).",
            "Interpretation": "All 2,569 cross-system duplicates share identical IST timestamps and financial values across app & legacy_pos.",
            "Assumptions": "Refund rows use distinct '-R' IDs so none were dropped by order_id deduplication.",
            "SQL Query": queries["Q10"],
        },
        {
            "Question": "Q11",
            "Business Question": "How many raw rows have timestamps stamped in UTC?",
            "Answer": f"{int(q11_row['utc_stamped_raw_rows']):,} ({float(q11_row['utc_share_pct']):.2f}% of raw rows)",
            "Definition": "Count of all raw orders.csv rows from source_system = 'legacy_pos' (100% end with ISO 'Z' UTC marker).",
            "Interpretation": "Converting UTC to IST (+05:30) is critical; otherwise 5.5-hour shift corrupts night vs. day classification.",
            "Assumptions": "Counted on raw rows prior to deduplication and test-order removal per Q11 wording.",
            "SQL Query": queries["Q11"],
        },
        {
            "Question": "Q12",
            "Business Question": "Experiment: night orders per assigned user (free_delivery vs control) and % lift?",
            "Answer": f"Free Delivery: {fd_rate:.4f} | Control: {ct_rate:.4f} | Lift: {lift_pct:+.2f}%",
            "Definition": "Total delivered night orders since launch divided by ALL assigned users in each arm (incl. zero-order users).",
            "Interpretation": f"Free delivery drove {int(q12_df.loc['free_delivery', 'total_night_orders']):,} orders across {int(q12_df.loc['free_delivery', 'assigned_users']):,} users vs. {int(q12_df.loc['control', 'total_night_orders']):,} across {int(q12_df.loc['control', 'assigned_users']):,} control users.",
            "Assumptions": "Intention-to-treat (ITT) denominator includes all 42,000 assigned customers.",
            "SQL Query": queries["Q12"],
        },
    ]
    return pd.DataFrame(rows)


def compute_kpi_summary(
    delivered_df: pd.DataFrame,
    store_night_df: pd.DataFrame | None = None,
    include_night_store_cost: bool = True,
    cost_sheet: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Compute consistent KPI metrics on any (optionally filtered) slice of delivered_orders.

    Guarantees identical formulas to `sql/business_questions.sql`.
    """
    cs = cost_sheet or load_cost_sheet()
    gross_margin = float(cs["gross_margin_on_goods"])
    pkg_cost_per_order = float(cs["packaging_cost_per_order"])

    n_orders = int(len(delivered_df))
    if n_orders == 0:
        night_store_cost = float(store_night_df["night_store_cost"].sum()) if (include_night_store_cost and store_night_df is not None and len(store_night_df) > 0) else 0.0
        return {
            "delivered_orders": 0,
            "night_orders": 0,
            "day_orders": 0,
            "night_share_pct": 0.0,
            "gross_gmv": 0.0,
            "refunded_gmv": 0.0,
            "net_gmv": 0.0,
            "aov": 0.0,
            "on_time_pct": 0.0,
            "refund_rate_pct": 0.0,
            "discount": 0.0,
            "delivery_fee": 0.0,
            "net_revenue": 0.0,
            "rider_cost": 0.0,
            "packaging_cost": 0.0,
            "night_store_cost": night_store_cost,
            "total_cm": -night_store_cost,
            "cm_per_order": 0.0,
            "refund_adjusted_cm": -night_store_cost,
        }

    night_mask = delivered_df["is_night"].astype(bool)
    night_orders = int(night_mask.sum())
    day_orders = n_orders - night_orders

    gross_gmv = float(delivered_df["gmv"].sum())
    refunded_gmv = float(delivered_df["refunded_gmv"].sum())
    net_gmv = gross_gmv - refunded_gmv
    discount = float(delivered_df["discount"].sum())
    delivery_fee = float(delivered_df["delivery_fee"].sum())
    net_revenue = gross_margin * (gross_gmv - discount) + delivery_fee
    rider_cost = float(delivered_df["rider_cost"].sum())
    packaging_cost = pkg_cost_per_order * n_orders
    night_store_cost = (
        float(store_night_df["night_store_cost"].sum())
        if (include_night_store_cost and store_night_df is not None and len(store_night_df) > 0)
        else 0.0
    )
    total_cm = net_revenue - rider_cost - packaging_cost - night_store_cost
    # Sensitivity: subtract gross margin lost on refunded GMV (22% * refunded GMV)
    refund_adjusted_cm = total_cm - gross_margin * refunded_gmv

    return {
        "delivered_orders": n_orders,
        "night_orders": night_orders,
        "day_orders": day_orders,
        "night_share_pct": (100.0 * night_orders / n_orders) if n_orders > 0 else 0.0,
        "gross_gmv": gross_gmv,
        "refunded_gmv": refunded_gmv,
        "net_gmv": net_gmv,
        "aov": gross_gmv / n_orders,
        "on_time_pct": 100.0 * float(delivered_df["is_on_time"].mean()),
        "refund_rate_pct": (100.0 * refunded_gmv / gross_gmv) if gross_gmv > 0 else 0.0,
        "discount": discount,
        "delivery_fee": delivery_fee,
        "net_revenue": net_revenue,
        "rider_cost": rider_cost,
        "packaging_cost": packaging_cost,
        "night_store_cost": night_store_cost,
        "total_cm": total_cm,
        "cm_per_order": total_cm / n_orders,
        "refund_adjusted_cm": refund_adjusted_cm,
    }


def compute_night_repeat_rate(delivered_df: pd.DataFrame) -> dict[str, float | int]:
    """Compute customer night repeat rate on a post-launch delivered orders slice."""
    night = delivered_df[delivered_df["is_night"].astype(bool)]
    if len(night) == 0:
        return {"night_customers": 0, "repeat_night_customers": 0, "repeat_rate_pct": 0.0}
    counts = night.groupby("customer_id").size()
    n_cust = int(len(counts))
    n_rep = int((counts >= 2).sum())
    return {
        "night_customers": n_cust,
        "repeat_night_customers": n_rep,
        "repeat_rate_pct": 100.0 * n_rep / n_cust if n_cust > 0 else 0.0,
    }


if __name__ == "__main__":
    results = run_all_business_questions()
    for qid, df in results.items():
        print(f"\n=== {qid} ===")
        print(df.to_string(index=False))

    answer_df = build_answer_table()
    out_csv = PROCESSED_DIR / "answer_table.csv"
    answer_df.to_csv(out_csv, index=False)
    print(f"\nSaved answer table to {out_csv} ({len(answer_df)} rows)")
