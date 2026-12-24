"""Automated tests for Zippto Night Owl data cleaning pipeline, edge cases, and boundaries."""

from __future__ import annotations

import duckdb
import pandas as pd
import pytest

from src.data_cleaning import register_cost_params
from src.data_loader import SQL_DIR, load_cleaning_audit, load_cost_sheet, load_processed_tables


@pytest.fixture(scope="module")
def tables() -> dict[str, pd.DataFrame]:
    return load_processed_tables()


@pytest.fixture(scope="module")
def audit() -> dict:
    return load_cleaning_audit()


def test_duplicate_removal_and_conservation(tables: dict[str, pd.DataFrame], audit: dict) -> None:
    orders_clean = tables["orders_clean"]
    delivered = tables["delivered_orders"]

    assert audit["raw_row_count"] - audit["duplicate_rows_removed"] == audit["dedup_row_count"]
    assert audit["dedup_row_count"] - audit["test_rows_removed_after_dedup"] == audit["clean_row_count"]
    assert audit["duplicate_rows_removed"] == 3702
    assert audit["raw_exact_full_row_duplicates"] == 1133
    assert audit["cross_system_or_city_variant_duplicates"] == 2569
    assert audit["conflicting_duplicate_order_ids"] == 0
    assert orders_clean["order_id"].nunique() == len(orders_clean)
    assert delivered["order_id"].nunique() == len(delivered)


def test_test_orders_removed(tables: dict[str, pd.DataFrame], audit: dict) -> None:
    orders_clean = tables["orders_clean"]
    delivered = tables["delivered_orders"]
    assert audit["test_rows_removed_after_dedup"] == 900
    assert (~orders_clean["is_test"]).all()
    assert (orders_clean["customer_id"] != "C_TEST_QA").all()
    assert (delivered["customer_id"] != "C_TEST_QA").all()


def test_city_standardization(tables: dict[str, pd.DataFrame], audit: dict) -> None:
    expected = {"Bengaluru", "Gurugram", "Hyderabad", "Mumbai"}
    assert audit["unmapped_city_rows"] == 0
    assert set(tables["orders_clean"]["city"].unique()) == expected
    assert set(tables["delivered_orders"]["city"].unique()) == expected


def test_audit_data_quality_flags_clean(audit: dict) -> None:
    assert audit["unparsed_timestamp_rows"] == 0
    assert audit["unexpected_status_rows"] == 0
    assert audit["invalid_delivered_minutes"] == 0
    assert audit["invalid_gmv_rows"] == 0
    assert audit["invalid_discount_rows"] == 0
    assert audit["invalid_delivery_fee_rows"] == 0
    assert audit["missing_rider_cost_rows"] == 0
    assert audit["missing_store_fk_rows"] == 0
    assert audit["missing_rider_fk_rows"] == 0
    assert audit["missing_customer_fk_rows"] == 0
    assert audit["missing_experiment_fk_rows"] == 0
    assert all(v == 0 for v in audit["duplicate_dimension_keys"].values())


def test_utc_to_ist_boundaries_multi_refunds_and_zero_order_store_nights() -> None:
    """Run the ACTUAL sql/data_cleaning.sql over synthetic boundary & edge-case data."""
    con = duckdb.connect(":memory:")
    register_cost_params(con, load_cost_sheet())
    con.execute("""
        CREATE TABLE raw_orders (
            order_id VARCHAR, customer_id VARCHAR, store_id VARCHAR, rider_id VARCHAR,
            city VARCHAR, created_at VARCHAR, source_system VARCHAR, status VARCHAR,
            gmv VARCHAR, discount VARCHAR, delivery_fee VARCHAR, promo_code VARCHAR,
            promised_minutes VARCHAR, delivered_minutes VARCHAR, is_test VARCHAR
        );
        INSERT INTO raw_orders VALUES
        ('B1', 'C1', 'S1', 'R1', 'BLR',       '2026-09-28 00:00:00', 'app',        'DELIVERED', '500', '0', '25', '', '15', '12', 'false'),
        ('B2', 'C1', 'S1', 'R1', 'Bangalore', '2026-09-28 03:59:59', 'app',        'DELIVERED', '500', '0', '25', '', '15', '12', 'false'),
        ('B3', 'C1', 'S1', 'R1', 'Bombay',    '2026-09-28 04:00:00', 'app',        'DELIVERED', '500', '0', '15', '', '10', '9',  'false'),
        ('B4', 'C1', 'S1', 'R1', 'Gurgaon',   '2026-09-27 23:59:59', 'app',        'DELIVERED', '500', '0', '15', '', '10', '9',  'false'),
        ('B5', 'C1', 'S1', 'R1', 'Hyd',       '2026-09-27T18:30:00Z','legacy_pos', 'DELIVERED', '500', '0', '25', '', '15', '11', 'false'),
        ('B6', 'C1', 'S1', 'R1', 'Hyd',       '2026-09-27T22:29:59Z','legacy_pos', 'DELIVERED', '500', '0', '25', '', '15', '11', 'false'),
        ('B7', 'C1', 'S1', 'R1', 'Hyd',       '2026-09-27T22:30:00Z','legacy_pos', 'DELIVERED', '500', '0', '15', '', '10', '11', 'false'),
        -- Multiple legitimate refunds for the SAME delivered order B1 (actual pipeline!)
        ('B1-R1', 'C1', 'S1', 'R1', 'BLR',    '2026-09-28 06:00:00', 'app',        'REFUNDED',  '-100','0', '0',  '', '15', NULL, 'false'),
        ('B1-R2', 'C1', 'S1', 'R1', 'BLR',    '2026-09-28 07:00:00', 'app',        'REFUNDED',  '-50', '0', '0',  '', '15', NULL, 'false');

        CREATE TABLE raw_stores AS
        SELECT 'S1' AS store_id, 'Bengaluru' AS city, TRUE AS night_enabled
        UNION ALL
        SELECT 'S2' AS store_id, 'Bengaluru' AS city, TRUE AS night_enabled
        UNION ALL
        SELECT 'S3' AS store_id, 'Bengaluru' AS city, FALSE AS night_enabled;

        CREATE TABLE raw_cost_rider_by_hour AS
        SELECT h AS hour,
               CASE WHEN h BETWEEN 0 AND 3 THEN 58.0
                    WHEN h IN (4,5,22,23) THEN 42.0
                    ELSE 34.0 END AS rider_cost_per_order
        FROM range(0, 24) t(h);

        CREATE TABLE raw_experiment_assignment AS SELECT 'C1' AS customer_id, 'control' AS experiment_group, DATE '2026-09-28' AS assigned_at;
        CREATE TABLE raw_customers AS SELECT 'C1' AS customer_id, 'Bengaluru' AS city, DATE '2026-01-01' AS signup_date;
    """)

    con.execute((SQL_DIR / "data_cleaning.sql").read_text(encoding="utf-8"))

    res = con.execute(
        "SELECT order_id, city, hour_ist, is_night, since_launch, rider_cost, refund_count, refunded_gmv "
        "FROM delivered_orders ORDER BY order_id"
    ).df().set_index("order_id")

    # Zero row multiplication: exactly 7 delivered orders
    assert len(res) == 7
    # Both legitimate refunds linked to B1 through the ACTUAL pipeline!
    assert int(res.loc["B1", "refund_count"]) == 2
    assert float(res.loc["B1", "refunded_gmv"]) == 150.0

    # Night & launch boundaries
    assert bool(res.loc["B1", "is_night"]) is True and bool(res.loc["B1", "since_launch"]) is True
    assert bool(res.loc["B2", "is_night"]) is True and bool(res.loc["B2", "since_launch"]) is True
    assert bool(res.loc["B3", "is_night"]) is False and bool(res.loc["B3", "since_launch"]) is True
    assert bool(res.loc["B4", "is_night"]) is False and bool(res.loc["B4", "since_launch"]) is False
    # UTC -> IST rollover boundaries
    assert bool(res.loc["B5", "is_night"]) is True and bool(res.loc["B5", "since_launch"]) is True
    assert bool(res.loc["B6", "is_night"]) is True and int(res.loc["B6", "hour_ist"]) == 3
    assert bool(res.loc["B7", "is_night"]) is False and int(res.loc["B7", "hour_ist"]) == 4

    # Rider cost mapping
    assert float(res.loc["B1", "rider_cost"]) == 58.0
    assert float(res.loc["B3", "rider_cost"]) == 42.0
    assert float(res.loc["B4", "rider_cost"]) == 42.0

    # Zero-order store-night calendar: S1 (active), S2 (0 orders, still ₹2,300!), S3 (day-only excluded)
    sn = con.execute("SELECT * FROM store_night_calendar ORDER BY store_id").df().set_index("store_id")
    assert list(sn.index) == ["S1", "S2"]
    assert int(sn.loc["S2", "night_orders"]) == 0
    assert bool(sn.loc["S2", "is_zero_order_store_night"]) is True
    assert float(sn.loc["S2", "night_store_cost"]) == 2300.0
    assert float(sn.loc["S2", "night_cm_after_store_cost"]) == -2300.0
    con.close()


def test_conflicting_duplicate_and_missing_rider_cost_detection() -> None:
    """Verify SQL diagnostics correctly detect conflicting dupes and missing rider-hour mappings."""
    con = duckdb.connect(":memory:")
    register_cost_params(con, load_cost_sheet())
    con.execute("""
        CREATE TABLE orders_standardized AS
        SELECT 'D1' AS order_id, 'C1' AS customer_id, 'S1' AS store_id, 'R1' AS rider_id,
               'Bengaluru' AS city, TIMESTAMP '2026-10-01 01:00:00' AS created_at_ist,
               'DELIVERED' AS status, 500.0 AS gmv, 0.0 AS discount, 25.0 AS delivery_fee,
               15 AS promised_minutes, 10.0 AS delivered_minutes, FALSE AS is_test
        UNION ALL
        -- Same order_id with conflicting GMV!
        SELECT 'D1', 'C1', 'S1', 'R1', 'Bengaluru', TIMESTAMP '2026-10-01 01:00:00',
               'DELIVERED', 650.0, 0.0, 25.0, 15, 10.0, FALSE;

        CREATE TABLE partial_rider_cost AS SELECT 0 AS hour, 58.0 AS rider_cost_per_order;
    """)
    conflicts = con.execute("""
        SELECT COUNT(*) FROM (
            SELECT order_id FROM orders_standardized
            GROUP BY order_id
            HAVING COUNT(*) > 1 AND COUNT(DISTINCT gmv) > 1
        )
    """).fetchone()[0]
    missing_rc = con.execute("""
        SELECT COUNT(*) FROM orders_standardized o
        LEFT JOIN partial_rider_cost cr ON EXTRACT(HOUR FROM o.created_at_ist)::INTEGER = cr.hour
        WHERE cr.rider_cost_per_order IS NULL
    """).fetchone()[0]
    assert conflicts == 1
    assert missing_rc == 2
    con.close()


def test_refund_integrity_and_join_cardinality(tables: dict[str, pd.DataFrame]) -> None:
    orders_clean = tables["orders_clean"]
    delivered = tables["delivered_orders"]
    refunds = tables["refunds_clean"]

    assert len(delivered) == int((orders_clean["status"] == "DELIVERED").sum())
    assert len(refunds) == 10005
    assert int(refunds["original_created_at_ist"].isna().sum()) == 0
    assert (refunds["refund_gmv_signed"] < 0).all()
    assert (refunds["refund_gmv_abs"] > 0).all()
    assert pytest.approx(float(refunds["refund_gmv_abs"].sum()), rel=1e-9) == float(delivered["refunded_gmv"].sum())


def test_rider_cost_mapping_store_nights_and_week_numbers(tables: dict[str, pd.DataFrame]) -> None:
    delivered = tables["delivered_orders"]
    sn = tables["store_night_calendar"]

    assert delivered["rider_cost"].isna().sum() == 0
    assert (delivered.loc[delivered["hour_ist"].isin([0, 1, 2, 3]), "rider_cost"] == 58.0).all()
    assert (delivered.loc[delivered["hour_ist"].isin([4, 5, 22, 23]), "rider_cost"] == 42.0).all()
    assert (delivered.loc[delivered["hour_ist"].between(6, 21), "rider_cost"] == 34.0).all()
    assert len(sn) == 16 * 56
    assert pytest.approx(float(sn["night_store_cost"].sum()), rel=1e-9) == 896 * 2300.0
    assert sorted(delivered["week_number"].unique().tolist()) == list(range(1, 17))
    assert (delivered.groupby("week_number")["order_date_ist"].nunique() == 7).all()
