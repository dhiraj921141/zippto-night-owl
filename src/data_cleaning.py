"""Reproducible data cleaning pipeline executed via DuckDB SQL.

Run from the project root:
    python -m src.data_cleaning
"""

from __future__ import annotations

import json
import shutil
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


def register_cost_params(con: duckdb.DuckDBPyConnection, cost_sheet: dict[str, Any]) -> None:
    """Register official cost parameters from cost_sheet.json as a 1-row DuckDB table."""
    gm = float(cost_sheet["gross_margin_on_goods"])
    pkg = float(cost_sheet["packaging_cost_per_order"])
    nsc = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    con.execute(
        """
        CREATE OR REPLACE TABLE cost_params AS
        SELECT
            CAST(? AS DOUBLE) AS gross_margin_on_goods,
            CAST(? AS DOUBLE) AS packaging_cost_per_order,
            CAST(? AS DOUBLE) AS night_store_cost_per_store_per_night_inr
        """,
        [gm, pkg, nsc],
    )


def create_connection_with_raw_tables(raw_dir: Path = RAW_DIR) -> duckdb.DuckDBPyConnection:
    """Create an in-memory DuckDB connection and load raw CSV files plus cost_params."""
    con = duckdb.connect(":memory:")
    csv_map = {
        "raw_orders": raw_dir / "orders.csv",
        "raw_customers": raw_dir / "customers.csv",
        "raw_stores": raw_dir / "stores.csv",
        "raw_riders": raw_dir / "riders.csv",
        "raw_experiment_assignment": raw_dir / "experiment_assignment.csv",
        "raw_cost_rider_by_hour": raw_dir / "cost_rider_by_hour.csv",
    }
    for table_name, csv_path in csv_map.items():
        if not csv_path.exists():
            raise FileNotFoundError(f"Required raw file missing: {csv_path}")
        escaped_path = str(csv_path.resolve()).replace("'", "''")
        if table_name == "raw_orders":
            # Read raw_orders strictly as VARCHAR so DuckDB never auto-parses mixed UTC/IST timestamps
            # using the host machine's local timezone.
            con.execute(
                f"CREATE TABLE {table_name} AS SELECT * FROM read_csv_auto('{escaped_path}', header=true, all_varchar=true)"
            )
        else:
            con.execute(
                f"CREATE TABLE {table_name} AS SELECT * FROM read_csv_auto('{escaped_path}', header=true)"
            )
    register_cost_params(con, load_cost_sheet(raw_dir))
    return con


def run_cleaning_pipeline(
    raw_dir: Path = RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
    sql_path: Path = SQL_DIR / "data_cleaning.sql",
) -> dict[str, Any]:
    """Execute SQL cleaning pipeline, save Parquet outputs, and return audit dict."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    cost_sheet = load_cost_sheet(raw_dir, processed_dir)
    con = create_connection_with_raw_tables(raw_dir)

    raw_cols_df = pd.read_csv(raw_dir / "orders.csv", dtype=str, keep_default_na=False)
    raw_exact_full_row_dupes = int(raw_cols_df.duplicated(keep="first").sum())
    del raw_cols_df

    cleaning_sql = sql_path.read_text(encoding="utf-8")
    con.execute(cleaning_sql)

    raw_row_count = int(con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0])
    utc_raw_rows = int(
        con.execute("SELECT COUNT(*) FROM raw_orders WHERE TRIM(source_system) = 'legacy_pos'").fetchone()[0]
    )
    ist_raw_rows = int(
        con.execute("SELECT COUNT(*) FROM raw_orders WHERE TRIM(source_system) = 'app'").fetchone()[0]
    )
    dedup_row_count = int(con.execute("SELECT COUNT(*) FROM orders_dedup").fetchone()[0])
    duplicate_rows_removed = raw_row_count - dedup_row_count
    cross_system_or_city_dupes = duplicate_rows_removed - raw_exact_full_row_dupes

    conflicting_duplicate_order_ids = int(
        con.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT order_id
                FROM orders_standardized
                GROUP BY order_id
                HAVING COUNT(*) > 1
                   AND (
                       COUNT(DISTINCT customer_id) > 1 OR
                       COUNT(DISTINCT store_id) > 1 OR
                       COUNT(DISTINCT rider_id) > 1 OR
                       COUNT(DISTINCT city) > 1 OR
                       COUNT(DISTINCT created_at_ist) > 1 OR
                       COUNT(DISTINCT status) > 1 OR
                       COUNT(DISTINCT gmv) > 1 OR
                       COUNT(DISTINCT discount) > 1 OR
                       COUNT(DISTINCT delivery_fee) > 1 OR
                       COUNT(DISTINCT promised_minutes) > 1 OR
                       COUNT(DISTINCT delivered_minutes) > 1 OR
                       COUNT(DISTINCT is_test) > 1
                   )
            )
            """
        ).fetchone()[0]
    )

    test_rows_raw = int(
        con.execute(
            "SELECT COUNT(*) FROM orders_standardized WHERE COALESCE(is_test, FALSE) = TRUE OR UPPER(COALESCE(customer_id, '')) = 'C_TEST_QA'"
        ).fetchone()[0]
    )
    test_rows_removed_after_dedup = int(
        con.execute(
            "SELECT COUNT(*) FROM orders_dedup WHERE COALESCE(is_test, FALSE) = TRUE OR UPPER(COALESCE(customer_id, '')) = 'C_TEST_QA'"
        ).fetchone()[0]
    )
    clean_row_count = int(con.execute("SELECT COUNT(*) FROM orders_clean").fetchone()[0])

    unmapped_city_rows = int(con.execute("SELECT COUNT(*) FROM orders_standardized WHERE city IS NULL").fetchone()[0])
    unparsed_timestamp_rows = int(
        con.execute("SELECT COUNT(*) FROM orders_standardized WHERE created_at_ist IS NULL").fetchone()[0]
    )
    unexpected_status_rows = int(
        con.execute(
            "SELECT COUNT(*) FROM orders_standardized WHERE status IS NULL OR status NOT IN ('DELIVERED', 'REFUNDED', 'CANCELLED')"
        ).fetchone()[0]
    )
    invalid_delivered_minutes = int(
        con.execute(
            """
            SELECT COUNT(*) FROM orders_clean
            WHERE status = 'DELIVERED'
              AND (delivered_minutes IS NULL OR delivered_minutes <= 0 OR promised_minutes IS NULL OR promised_minutes <= 0)
            """
        ).fetchone()[0]
    )
    invalid_gmv_rows = int(
        con.execute("SELECT COUNT(*) FROM orders_clean WHERE status = 'DELIVERED' AND (gmv IS NULL OR gmv <= 0)").fetchone()[0]
    )
    invalid_discount_rows = int(
        con.execute("SELECT COUNT(*) FROM orders_clean WHERE status = 'DELIVERED' AND (discount IS NULL OR discount < 0)").fetchone()[0]
    )
    invalid_delivery_fee_rows = int(
        con.execute("SELECT COUNT(*) FROM orders_clean WHERE status = 'DELIVERED' AND (delivery_fee IS NULL OR delivery_fee < 0)").fetchone()[0]
    )
    gmv_le_discount_rows = int(
        con.execute("SELECT COUNT(*) FROM orders_clean WHERE status = 'DELIVERED' AND gmv <= discount").fetchone()[0]
    )
    unmatched_refund_rows = int(
        con.execute("SELECT COUNT(*) FROM refunds_clean WHERE original_created_at_ist IS NULL").fetchone()[0]
    )
    orders_with_multiple_refunds = int(
        con.execute("SELECT COUNT(*) FROM refunds_by_order WHERE refund_count > 1").fetchone()[0]
    )
    missing_rider_cost_rows = int(
        con.execute("SELECT COUNT(*) FROM delivered_orders WHERE rider_cost IS NULL").fetchone()[0]
    )
    missing_store_fk_rows = int(
        con.execute(
            "SELECT COUNT(*) FROM orders_clean o LEFT JOIN raw_stores s ON o.store_id = s.store_id WHERE s.store_id IS NULL"
        ).fetchone()[0]
    )
    missing_rider_fk_rows = int(
        con.execute(
            "SELECT COUNT(*) FROM orders_clean o LEFT JOIN raw_riders r ON o.rider_id = r.rider_id WHERE r.rider_id IS NULL"
        ).fetchone()[0]
    )
    missing_customer_fk_rows = int(
        con.execute(
            "SELECT COUNT(*) FROM orders_clean o LEFT JOIN raw_customers c ON o.customer_id = c.customer_id WHERE c.customer_id IS NULL"
        ).fetchone()[0]
    )
    missing_experiment_fk_rows = int(
        con.execute(
            "SELECT COUNT(*) FROM orders_clean o LEFT JOIN raw_experiment_assignment e ON o.customer_id = e.customer_id WHERE e.customer_id IS NULL"
        ).fetchone()[0]
    )
    duplicate_dimension_keys = {
        "customers": int(con.execute("SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM raw_customers").fetchone()[0]),
        "stores": int(con.execute("SELECT COUNT(*) - COUNT(DISTINCT store_id) FROM raw_stores").fetchone()[0]),
        "riders": int(con.execute("SELECT COUNT(*) - COUNT(DISTINCT rider_id) FROM raw_riders").fetchone()[0]),
        "experiment_assignment": int(
            con.execute("SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM raw_experiment_assignment").fetchone()[0]
        ),
        "cost_rider_by_hour": int(
            con.execute("SELECT COUNT(*) - COUNT(DISTINCT hour) FROM raw_cost_rider_by_hour").fetchone()[0]
        ),
    }

    status_counts = {
        row[0]: int(row[1])
        for row in con.execute("SELECT status, COUNT(*) FROM orders_clean GROUP BY status ORDER BY status").fetchall()
    }
    raw_status_counts = {
        row[0]: int(row[1])
        for row in con.execute("SELECT UPPER(TRIM(status)), COUNT(*) FROM raw_orders GROUP BY 1 ORDER BY 1").fetchall()
    }
    city_variant_rows = {
        row[0]: int(row[1])
        for row in con.execute("SELECT city_raw, COUNT(*) FROM orders_standardized GROUP BY 1 ORDER BY 2 DESC").fetchall()
    }
    dupes_by_status = {
        row[0]: int(row[1])
        for row in con.execute(
            """
            SELECT status, COUNT(*) - COUNT(DISTINCT order_id) AS dupes
            FROM orders_standardized
            GROUP BY status
            ORDER BY status
            """
        ).fetchall()
    }

    deliv_summary = con.execute(
        """
        SELECT
            MIN(order_date_ist)::VARCHAR,
            MAX(order_date_ist)::VARCHAR,
            COUNT(DISTINCT order_date_ist),
            SUM(CASE WHEN since_launch THEN 1 ELSE 0 END),
            SUM(CASE WHEN since_launch AND is_night THEN 1 ELSE 0 END),
            SUM(CASE WHEN since_launch AND NOT is_night THEN 1 ELSE 0 END),
            SUM(CASE WHEN NOT since_launch AND is_night THEN 1 ELSE 0 END),
            SUM(CASE WHEN gmv <= discount THEN 1 ELSE 0 END)
        FROM delivered_orders
        """
    ).fetchone()

    sn_summary = con.execute(
        """
        SELECT
            COUNT(*) AS total_store_nights,
            SUM(CASE WHEN is_zero_order_store_night THEN 1 ELSE 0 END) AS zero_order_store_nights,
            COUNT(DISTINCT store_id) AS night_enabled_stores,
            COUNT(DISTINCT night_date) AS post_launch_nights,
            SUM(night_store_cost) AS total_night_store_cost
        FROM store_night_calendar
        """
    ).fetchone()

    export_tables = {
        "orders_clean": "orders_clean",
        "delivered_orders": "delivered_orders",
        "refunds_clean": "refunds_clean",
        "store_night_calendar": "store_night_calendar",
        "customers": "raw_customers",
        "stores": "raw_stores",
        "riders": "raw_riders",
        "experiment_assignment": "raw_experiment_assignment",
        "cost_rider_by_hour": "raw_cost_rider_by_hour",
    }
    for out_name, sql_table in export_tables.items():
        out_path = str((processed_dir / f"{out_name}.parquet").resolve()).replace("'", "''")
        con.execute(f"COPY {sql_table} TO '{out_path}' (FORMAT PARQUET, COMPRESSION ZSTD)")

    raw_cost_path = raw_dir / "cost_sheet.json"
    if raw_cost_path.exists():
        shutil.copyfile(raw_cost_path, processed_dir / "cost_sheet.json")

    audit: dict[str, Any] = {
        "raw_row_count": raw_row_count,
        "raw_status_counts": raw_status_counts,
        "duplicate_rows_removed": duplicate_rows_removed,
        "raw_exact_full_row_duplicates": raw_exact_full_row_dupes,
        "cross_system_or_city_variant_duplicates": cross_system_or_city_dupes,
        "conflicting_duplicate_order_ids": conflicting_duplicate_order_ids,
        "duplicates_removed_by_status": dupes_by_status,
        "dedup_row_count": dedup_row_count,
        "test_rows_raw": test_rows_raw,
        "test_rows_removed_after_dedup": test_rows_removed_after_dedup,
        "clean_row_count": clean_row_count,
        "clean_status_counts": status_counts,
        "final_delivered_order_count": status_counts.get("DELIVERED", 0),
        "refund_records_identified": status_counts.get("REFUNDED", 0),
        "orders_with_multiple_refunds": orders_with_multiple_refunds,
        "cancelled_records_excluded": status_counts.get("CANCELLED", 0),
        "utc_raw_rows": utc_raw_rows,
        "ist_raw_rows": ist_raw_rows,
        "unmapped_city_rows": unmapped_city_rows,
        "unparsed_timestamp_rows": unparsed_timestamp_rows,
        "unexpected_status_rows": unexpected_status_rows,
        "invalid_delivered_minutes": invalid_delivered_minutes,
        "invalid_gmv_rows": invalid_gmv_rows,
        "invalid_discount_rows": invalid_discount_rows,
        "invalid_delivery_fee_rows": invalid_delivery_fee_rows,
        "gmv_le_discount_rows": gmv_le_discount_rows,
        "unmatched_refund_rows": unmatched_refund_rows,
        "missing_rider_cost_rows": missing_rider_cost_rows,
        "missing_store_fk_rows": missing_store_fk_rows,
        "missing_rider_fk_rows": missing_rider_fk_rows,
        "missing_customer_fk_rows": missing_customer_fk_rows,
        "missing_experiment_fk_rows": missing_experiment_fk_rows,
        "duplicate_dimension_keys": duplicate_dimension_keys,
        "raw_city_variant_counts": city_variant_rows,
        "delivered_min_date_ist": deliv_summary[0],
        "delivered_max_date_ist": deliv_summary[1],
        "delivered_distinct_days": int(deliv_summary[2]),
        "post_launch_delivered_orders": int(deliv_summary[3]),
        "post_launch_night_delivered": int(deliv_summary[4]),
        "post_launch_day_delivered": int(deliv_summary[5]),
        "pre_launch_night_delivered": int(deliv_summary[6]),
        "delivered_gmv_le_discount": int(deliv_summary[7]),
        "total_store_nights": int(sn_summary[0]),
        "zero_order_store_nights": int(sn_summary[1]),
        "night_enabled_stores": int(sn_summary[2]),
        "post_launch_nights": int(sn_summary[3]),
        "total_night_store_cost_inr": float(sn_summary[4]),
        "cost_sheet": cost_sheet,
    }

    audit_path = processed_dir / "cleaning_audit.json"
    with audit_path.open("w", encoding="utf-8") as fh:
        json.dump(audit, fh, indent=2)

    con.close()
    return audit


if __name__ == "__main__":
    result = run_cleaning_pipeline()
    print("=== DATA CLEANING AUDIT ===")
    for k, v in result.items():
        if isinstance(v, dict):
            print(f"{k}: {json.dumps(v)}")
        else:
            print(f"{k}: {v}")
