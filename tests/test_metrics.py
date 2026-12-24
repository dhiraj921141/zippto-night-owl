"""Automated regression tests for Q1-Q12 benchmarks, CFO math, SLA, stats, reports & Streamlit."""

from __future__ import annotations

from pathlib import Path
import pandas as pd
import pytest

from src.analysis import (
    compute_breakeven_scenarios,
    compute_common_sla_comparison,
    compute_consolidation_savings,
)
from src.data_loader import (
    PROCESSED_DIR,
    PROJECT_ROOT,
    REPORTS_DIR,
    SQL_DIR,
    load_cost_sheet,
    load_processed_tables,
)
from src.experiment import analyze_experiment
from src.metrics import (
    compute_kpi_summary,
    compute_night_repeat_rate,
    create_analytics_connection,
    parse_named_sql_queries,
    run_all_business_questions,
)


@pytest.fixture(scope="module")
def tables() -> dict[str, pd.DataFrame]:
    return load_processed_tables()


@pytest.fixture(scope="module")
def q_results() -> dict[str, pd.DataFrame]:
    return run_all_business_questions()


def test_all_12_verified_regression_benchmarks(q_results: dict[str, pd.DataFrame]) -> None:
    """Verify live SQL outputs match the 12 independently audited benchmarks."""
    assert set(q_results.keys()) == {f"Q{i}" for i in range(1, 13)}
    assert int(q_results["Q1"].iloc[0]["delivered_orders_all_16_weeks"]) == 316981

    q2 = q_results["Q2"].set_index("city")["net_gmv_inr"].to_dict()
    assert pytest.approx(q2["Bengaluru"], abs=0.01) == 32123771.74
    assert pytest.approx(q2["Mumbai"], abs=0.01) == 29164027.49
    assert pytest.approx(q2["Gurugram"], abs=0.01) == 17017372.66
    assert pytest.approx(q2["Hyderabad"], abs=0.01) == 16815852.52

    assert pytest.approx(float(q_results["Q3"].iloc[0]["night_order_share_pct"]), abs=0.01) == 16.89

    q4 = q_results["Q4"].set_index("day_part")["aov_gmv_inr"].to_dict()
    assert pytest.approx(q4["Night"], abs=0.01) == 475.08
    assert pytest.approx(q4["Day"], abs=0.01) == 575.30

    q5 = q_results["Q5"].set_index("day_part")["on_time_pct"].to_dict()
    assert pytest.approx(q5["Night"], abs=0.01) == 80.31
    assert pytest.approx(q5["Day"], abs=0.01) == 66.58

    q6 = q_results["Q6"].set_index("day_part")
    assert pytest.approx(float(q6.loc["Night", "cm_per_order_inr"]), abs=0.01) == -21.52
    assert pytest.approx(float(q6.loc["Day", "cm_per_order_inr"]), abs=0.01) == 97.17
    assert pytest.approx(float(q6.loc["Night", "total_contribution_margin_inr"]), abs=0.01) == -631513.43
    assert pytest.approx(float(q6.loc["Day", "total_contribution_margin_inr"]), abs=0.01) == 14030313.76

    q7 = q_results["Q7"].iloc[0]
    assert q7["city"] == "Hyderabad"
    assert pytest.approx(float(q7["cm_per_night_order_inr"]), abs=0.01) == -52.14

    assert pytest.approx(float(q_results["Q8"].iloc[0]["night_repeat_rate_pct"]), abs=0.01) == 85.72

    q9 = q_results["Q9"].set_index("day_part")["refund_rate_pct"].to_dict()
    assert pytest.approx(q9["Night"], abs=0.01) == 2.72
    assert pytest.approx(q9["Day"], abs=0.01) == 1.81

    assert int(q_results["Q10"].iloc[0]["duplicate_order_rows_removed"]) == 3702
    assert int(q_results["Q11"].iloc[0]["utc_stamped_raw_rows"]) == 102224

    q12 = q_results["Q12"].set_index("experiment_group")
    assert pytest.approx(float(q12.loc["free_delivery", "night_orders_per_assigned_user"]), abs=1e-6) == 0.746706
    assert pytest.approx(float(q12.loc["control", "night_orders_per_assigned_user"]), abs=1e-6) == 0.650129
    assert pytest.approx(float(q12.loc["free_delivery", "lift_vs_control_pct"]), abs=0.01) == 14.85


def test_sql_validation_queries_reconcile() -> None:
    val_queries = parse_named_sql_queries(SQL_DIR / "validation_queries.sql")
    con = create_analytics_connection()
    try:
        v2 = con.execute(val_queries["V2"]).fetchone()[0]
        v3 = con.execute(val_queries["V3"]).fetchone()[0]
        v4 = con.execute(val_queries["V4"]).fetchone()
        v5 = con.execute(val_queries["V5"]).fetchone()
        v6 = con.execute(val_queries["V6"]).fetchone()
        v7 = con.execute(val_queries["V7"]).fetchone()
        v8 = con.execute(val_queries["V8"]).fetchone()
        v9 = con.execute(val_queries["V9"]).fetchone()
    finally:
        con.close()

    assert v2 == 0 and v3 == 0
    assert v4[0] == v4[1]
    assert pytest.approx(v5[0], abs=0.01) == v5[1]
    assert pytest.approx(v6[0], abs=0.01) == v6[1] == pytest.approx(v6[2], abs=0.01)
    assert v7[0] == 896 and v7[1] == 16 and v7[2] == 56
    assert v8 == (0, 0, 0)
    assert v9[0] == 42000 and v9[1] == 42000


def test_python_matches_sql_and_delta_ci(
    tables: dict[str, pd.DataFrame],
    q_results: dict[str, pd.DataFrame],
) -> None:
    delivered = tables["delivered_orders"]
    sn = tables["store_night_calendar"]
    exp = tables["experiment_assignment"]
    cust = tables["customers"]

    post_night = delivered[delivered["since_launch"] & delivered["is_night"]]
    post_day = delivered[delivered["since_launch"] & (~delivered["is_night"])]

    py_n = compute_kpi_summary(post_night, sn, include_night_store_cost=True)
    py_d = compute_kpi_summary(post_day, sn.iloc[0:0], include_night_store_cost=False)
    q6 = q_results["Q6"].set_index("day_part")
    q9 = q_results["Q9"].set_index("day_part")

    assert pytest.approx(py_n["cm_per_order"], abs=0.01) == float(q6.loc["Night", "cm_per_order_inr"])
    assert pytest.approx(py_d["cm_per_order"], abs=0.01) == float(q6.loc["Day", "cm_per_order_inr"])
    assert pytest.approx(py_n["refund_rate_pct"], abs=0.001) == float(q9.loc["Night", "refund_rate_pct"])
    assert pytest.approx(py_d["refund_rate_pct"], abs=0.001) == float(q9.loc["Day", "refund_rate_pct"])

    py_rep = compute_night_repeat_rate(delivered[delivered["since_launch"]])
    q8 = q_results["Q8"].iloc[0]
    assert py_rep["night_customers"] == int(q8["night_customers"])
    assert pytest.approx(py_rep["repeat_rate_pct"], abs=0.01) == float(q8["night_repeat_rate_pct"])

    py_exp = analyze_experiment(delivered, exp, customers_df=cust)
    ci_lo, ci_hi = py_exp["stats"]["ci_95_lift_pct"]
    assert ci_lo < py_exp["stats"]["lift_pct"] < ci_hi
    assert "Delta method" in py_exp["stats"]["ci_method"]


def test_cfo_consolidation_savings_regression(tables: dict[str, pd.DataFrame]) -> None:
    """Prevent regression of the ₹18,400/₹10.3L store-consolidation math error."""
    savings = compute_consolidation_savings(
        tables["store_night_calendar"],
        stores_reduced_by_city={"Hyderabad": 2, "Gurugram": 2},
    )
    assert savings["total_stores_reduced"] == 4
    assert savings["nights"] == 56
    assert savings["nightly_fixed_cost_saving_inr"] == 9200.0
    assert savings["period_fixed_cost_saving_inr"] == 515200.0
    assert pytest.approx(savings["period_fixed_cost_saving_lakhs"], abs=1e-6) == 5.152


def test_common_sla_and_breakeven_calculations(tables: dict[str, pd.DataFrame]) -> None:
    d = tables["delivered_orders"]
    sn = tables["store_night_calendar"]
    sla = compute_common_sla_comparison(d[d["since_launch"]]).set_index("day_part")

    assert pytest.approx(sla.loc["Night", "within_10_min_pct"], abs=0.01) == 28.35
    assert pytest.approx(sla.loc["Day", "within_10_min_pct"], abs=0.01) == 66.58
    assert pytest.approx(sla.loc["Night", "within_15_min_pct"], abs=0.01) == 80.31
    assert pytest.approx(sla.loc["Day", "within_15_min_pct"], abs=0.01) == 96.79
    assert pytest.approx(sla.loc["Night", "avg_delivered_min"], abs=0.01) == 12.51
    assert pytest.approx(sla.loc["Day", "avg_delivered_min"], abs=0.01) == 9.12

    be = compute_breakeven_scenarios(d, sn)
    assert pytest.approx(float(be.iloc[0]["breakeven_orders_per_store_night"]), abs=0.1) == 47.2
    assert pytest.approx(float(be.iloc[1]["breakeven_orders_per_store_night"]), abs=0.1) == 37.0
    assert pytest.approx(float(be.iloc[3]["breakeven_orders_per_store_night"]), abs=0.1) == 27.3


def test_cost_sheet_single_source_and_rawless_fallback(tmp_path: Path) -> None:
    """Ensure cost_sheet.json and Q10/Q11 answer_table work cleanly without data/raw/."""
    cs_raw = load_cost_sheet()
    cs_fallback = load_cost_sheet(raw_dir=tmp_path / "missing_raw", processed_dir=PROCESSED_DIR)
    assert cs_raw == cs_fallback

    ans = pd.read_csv(PROCESSED_DIR / "answer_table.csv").set_index("Question")
    assert "3,702" in str(ans.loc["Q10", "Answer"])
    assert "102,224" in str(ans.loc["Q11", "Answer"])


def test_zero_denominator_safety() -> None:
    empty_df = pd.DataFrame(
        columns=["is_night", "day_part", "gmv", "refunded_gmv", "discount", "delivery_fee", "rider_cost", "is_on_time", "promised_minutes", "delivered_minutes", "customer_id"]
    )
    kpis = compute_kpi_summary(empty_df, None, include_night_store_cost=False)
    assert kpis["delivered_orders"] == 0 and kpis["cm_per_order"] == 0.0 and kpis["refund_rate_pct"] == 0.0
    assert compute_night_repeat_rate(empty_df)["repeat_rate_pct"] == 0.0
    sla = compute_common_sla_comparison(empty_df)
    assert int(sla["orders"].sum()) == 0


def test_reports_clean_no_stale_errors() -> None:
    for fname in ["cfo_memo.md", "business_analysis.md", "business_analysis.pdf"]:
        path = REPORTS_DIR / fname
        assert path.exists() and path.stat().st_size > 1000

    for md_name in ["cfo_memo.md", "business_analysis.md"]:
        text = (REPORTS_DIR / md_name).read_text(encoding="utf-8")
        assert "18,400" not in text
        assert "10.3 lakh" not in text.lower()
        assert "10.3L" not in text
        assert "++" not in text
        assert "9,200" in text
        assert "515,200" in text
        assert "no statistically significant evidence of day-order cannibalization" in text.lower()


def test_streamlit_all_pages_filters_and_single_arm_labels() -> None:
    from streamlit.testing.v1 import AppTest

    pages = [
        "Executive Overview",
        "Night Delivery Analysis",
        "Financial Performance",
        "Customer & Experiment",
        "Data Quality & Q1–Q12",
    ]
    app_path = str(PROJECT_ROOT / "app.py")
    for p in pages:
        at = AppTest.from_file(app_path, default_timeout=45)
        at.run()
        at.radio[0].set_value(p).run()
        assert len(at.exception) == 0, f"{p} raised {[e.value for e in at.exception]}"

    # Test single-arm filter switches label to Variable CM (never "Total CM (Official)")
    at = AppTest.from_file(app_path, default_timeout=45)
    at.run()
    at.radio[0].set_value("Financial Performance").run()
    exp_ms = [m for m in at.multiselect if m.label == "Experiment Group"][0]
    exp_ms.set_value(["free_delivery"]).run()
    assert len(at.exception) == 0
    metric_labels = [m.label for m in at.metric]
    assert "Variable CM (Excl. Store Cost)" in metric_labels
    assert "Total CM (Official)" not in metric_labels

    # Test Reset button restores full post-launch defaults
    reset_btn = [b for b in at.button if "Reset Filters" in b.label][0]
    reset_btn.click().run()
    assert len(at.exception) == 0

    # Test empty filter state handled gracefully
    city_ms = [m for m in at.multiselect if m.label == "City"][0]
    city_ms.set_value([]).run()
    assert len(at.exception) == 0
    assert any("No delivered orders match" in w.value for w in at.warning)
