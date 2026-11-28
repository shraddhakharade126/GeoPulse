"""Compare the dbt hourly mart with a Python aggregation of its match model."""

import os
import re
from pathlib import Path
from typing import Any

import pandas as pd
import snowflake.connector
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE = "GEOPULSE_DB"
DEFAULT_DBT_SCHEMA = "ANALYTICS"


def quote_identifier(value: str) -> str:
    """Allow only simple Snowflake identifiers before interpolating SQL names."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError(f"Invalid Snowflake identifier: {value!r}")
    return value.upper()


def read_query(
    cursor: snowflake.connector.cursor.SnowflakeCursor, query: str
) -> pd.DataFrame:
    """Return query rows as a DataFrame without Arrow-specific connector paths."""
    cursor.execute(query)
    if cursor.description is None:
        raise RuntimeError("Snowflake returned no result-set metadata.")
    columns = [description[0] for description in cursor.description]
    return pd.DataFrame(cursor.fetchall(), columns=columns)


def aggregation_rows(frame: pd.DataFrame) -> dict[tuple[Any, ...], tuple[int, int]]:
    """Build the expected hourly grain with pandas, independent of dbt SQL."""
    if frame.empty:
        return {}
    timestamps = pd.to_datetime(frame["EVENT_TIMESTAMP"], errors="raise")
    frame = frame.copy()
    frame["VISIT_DATE"] = timestamps.dt.date
    frame["VISIT_HOUR"] = timestamps.dt.floor("h")
    aggregated = (
        frame.groupby(
            ["STORE_ID", "STORE_NAME", "VISIT_DATE", "VISIT_HOUR"],
            dropna=False,
        )
        .agg(
            UNIQUE_VISITORS=("DEVICE_ID", "nunique"),
            TOTAL_GPS_PINGS=("DEVICE_ID", "size"),
        )
        .reset_index()
    )
    return {
        (
            row.STORE_ID,
            row.STORE_NAME,
            row.VISIT_DATE,
            pd.Timestamp(row.VISIT_HOUR).to_pydatetime(),
        ): (int(row.UNIQUE_VISITORS), int(row.TOTAL_GPS_PINGS))
        for row in aggregated.itertuples(index=False)
    }


def main() -> None:
    """Fetch dbt matches/mart, compare all hourly rows, and fail on any difference."""
    load_dotenv(PROJECT_ROOT / ".env")
    from load_to_snowflake import create_connection

    database = quote_identifier(os.getenv("SNOWFLAKE_DATABASE", DATABASE))
    schema = quote_identifier(os.getenv("DBT_SCHEMA", DEFAULT_DBT_SCHEMA))
    mart_schema = quote_identifier(f"{schema}_MARTS")

    connection = create_connection()
    try:
        cursor = connection.cursor()
        try:
            match_rows = read_query(
                cursor,
                f"""
                SELECT DEVICE_ID, STORE_ID, STORE_NAME, EVENT_TIMESTAMP
                FROM {database}.{schema}.INT_STORE_GPS_MATCHES
                """,
            )
            mart_rows = read_query(
                cursor,
                f"""
                SELECT STORE_ID, STORE_NAME, VISIT_DATE, VISIT_HOUR,
                       UNIQUE_VISITORS, TOTAL_GPS_PINGS
                FROM {database}.{mart_schema}.FCT_HOURLY_STORE_FOOTFALL
                """,
            )
        finally:
            cursor.close()
    finally:
        connection.close()

    if match_rows.empty:
        raise ValueError("dbt intermediate match model returned no GPS/store rows.")
    if mart_rows.empty:
        raise ValueError("dbt hourly footfall mart returned no aggregate rows.")

    expected = aggregation_rows(match_rows)
    actual = {
        (
            row.STORE_ID,
            row.STORE_NAME,
            pd.Timestamp(row.VISIT_DATE).date(),
            pd.Timestamp(row.VISIT_HOUR).to_pydatetime(),
        ): (int(row.UNIQUE_VISITORS), int(row.TOTAL_GPS_PINGS))
        for row in mart_rows.itertuples(index=False)
    }
    if expected != actual:
        differences = [
            (key, expected.get(key), actual.get(key))
            for key in sorted(set(expected) | set(actual), key=str)
            if expected.get(key) != actual.get(key)
        ]
        raise RuntimeError(
            "Python and dbt hourly aggregations differ. "
            f"Different hourly rows: {len(differences)}; first differences: "
            f"{differences[:10]}"
        )

    print("Independent Python/dbt hourly aggregation comparison passed.")
    print(f"Matched ping/store rows checked: {len(match_rows):,}")
    print(f"Hourly store rows checked: {len(actual):,}")


if __name__ == "__main__":
    main()
