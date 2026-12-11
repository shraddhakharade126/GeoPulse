"""Read-only GeoPulse API backed by Snowflake and dbt marts."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import snowflake.connector
from dotenv import load_dotenv
from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"))
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
LOGGER = logging.getLogger("geopulse.api")

app = Flask(__name__)
IDENTIFIER_PATTERN = re.compile(r"^[A-Z_][A-Z0-9_$]*$")
TIME_PERIODS = {"ALL_DAY", "MORNING", "EVENING", "OTHER"}
_connection_lock = threading.RLock()
_snowflake_connection: Any | None = None


class InvalidRequest(ValueError):
    """Request parameter failed API validation."""


class ApiConfigurationError(RuntimeError):
    """Required server-side settings are absent or invalid."""


def _identifier(name: str, default: str) -> str:
    value = os.getenv(name, default).upper()
    if not IDENTIFIER_PATTERN.fullmatch(value):
        raise ApiConfigurationError(f"{name} must be a valid Snowflake identifier.")
    return value


def _table(schema: str, table: str) -> str:
    database = _identifier("SNOWFLAKE_DATABASE", "GEOPULSE_DB")
    return f"{database}.{schema}.{table}"


def _connect() -> Any:
    global _snowflake_connection
    with _connection_lock:
        if (
            _snowflake_connection is not None
            and not _snowflake_connection.is_closed()
        ):
            return _snowflake_connection

        _snowflake_connection = None
        required = ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER")
        missing = [key for key in required if not os.getenv(key, "").strip()]
        if missing:
            raise ApiConfigurationError(
                "Missing server-side Snowflake settings: " + ", ".join(missing)
            )

        options: dict[str, Any] = {
            "account": os.environ["SNOWFLAKE_ACCOUNT"],
            "user": os.environ["SNOWFLAKE_USER"],
            "authenticator": os.getenv(
                "SNOWFLAKE_AUTHENTICATOR", "externalbrowser"
            ),
            "role": os.getenv("SNOWFLAKE_API_ROLE", "GEOPULSE_READ_ONLY"),
            "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "GEOPULSE_WH"),
            "database": _identifier("SNOWFLAKE_DATABASE", "GEOPULSE_DB"),
        }
        password = os.getenv("SNOWFLAKE_PASSWORD")
        if password:
            options["password"] = password
        _snowflake_connection = snowflake.connector.connect(**options)
        return _snowflake_connection


def _query_rows(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    global _snowflake_connection
    with _connection_lock:
        connection = _connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                columns = [column[0].lower() for column in cursor.description]
                return [
                    {
                        column: (
                            value.isoformat()
                            if isinstance(value, (date, datetime))
                            else float(value)
                            if isinstance(value, Decimal)
                            else value
                        )
                        for column, value in zip(columns, row)
                    }
                    for row in cursor.fetchall()
                ]
        except snowflake.connector.errors.Error:
            LOGGER.exception("Snowflake query failed; closing the cached session")
            connection.close()
            _snowflake_connection = None
            raise


def _date_range() -> tuple[str | None, str | None]:
    start = request.args.get("start_date")
    end = request.args.get("end_date")
    if bool(start) != bool(end):
        raise InvalidRequest("Provide both start_date and end_date.")
    if not start:
        return None, None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", start) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}", end
    ):
        raise InvalidRequest("Dates must use YYYY-MM-DD format.")
    try:
        start_day = date.fromisoformat(start)
        end_day = date.fromisoformat(end)
    except ValueError as exc:
        raise InvalidRequest("Dates must use YYYY-MM-DD format.") from exc
    if start_day > end_day:
        raise InvalidRequest("start_date must be on or before end_date.")
    return start_day.isoformat(), end_day.isoformat()


def _filters(
    date_column: str = "VISIT_DATE",
    store_column: str | None = "STORE_ID",
    period_column: str | None = "TIME_PERIOD",
) -> tuple[list[str], list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    start, end = _date_range()
    if start:
        clauses.append(f"{date_column} BETWEEN TO_DATE(%s) AND TO_DATE(%s)")
        params.extend([start, end])
    store_id = request.args.get("store_id", "").strip()
    if store_id and store_column:
        if len(store_id) > 20 or not re.fullmatch(r"[A-Za-z0-9_-]+", store_id):
            raise InvalidRequest("store_id contains invalid characters.")
        clauses.append(f"{store_column} = %s")
        params.append(store_id.upper())
    period = request.args.get("time_period", "").strip().upper()
    if period and period_column:
        if period not in TIME_PERIODS:
            raise InvalidRequest(
                "time_period must be ALL_DAY, MORNING, EVENING, or OTHER."
            )
        if period_column == "__HOUR_PERIOD__":
            if period != "ALL_DAY":
                clauses.append(
                    "CASE "
                    "WHEN DATE_PART('HOUR', f.VISIT_HOUR) >= 7 "
                    "AND DATE_PART('HOUR', f.VISIT_HOUR) < 11 THEN 'MORNING' "
                    "WHEN DATE_PART('HOUR', f.VISIT_HOUR) >= 17 "
                    "AND DATE_PART('HOUR', f.VISIT_HOUR) < 21 THEN 'EVENING' "
                    "ELSE 'OTHER' END = %s"
                )
                params.append(period)
        else:
            clauses.append(f"{period_column} = %s")
            params.append(period)
    return clauses, params


def _where(clauses: list[str]) -> str:
    return " WHERE " + " AND ".join(clauses) if clauses else ""


@app.after_request
def add_cors_headers(response: Any) -> Any:
    allowed_origins = {
        origin.strip()
        for origin in os.getenv(
            "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    }
    origin = request.headers.get("Origin")
    if origin in allowed_origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
    return response


@app.errorhandler(InvalidRequest)
def handle_bad_request(error: InvalidRequest) -> tuple[Any, int]:
    return jsonify({"error": str(error)}), 400


@app.errorhandler(ApiConfigurationError)
def handle_configuration_error(error: ApiConfigurationError) -> tuple[Any, int]:
    LOGGER.error("GeoPulse API configuration error: %s", error)
    return jsonify({"error": str(error)}), 503


@app.errorhandler(Exception)
def handle_server_error(error: Exception) -> tuple[Any, int]:
    if isinstance(error, HTTPException):
        return jsonify({"error": error.description}), error.code or 500
    LOGGER.exception("GeoPulse API request failed")
    return jsonify({"error": "The data request failed. Check the API server logs."}), 503


@app.get("/api/date-range")
def date_range() -> Any:
    table = _table(
        _identifier("SNOWFLAKE_MARTS_SCHEMA", "ANALYTICS_MARTS"),
        "FCT_HOURLY_STORE_FOOTFALL",
    )
    rows = _query_rows(
        f"SELECT MIN(VISIT_DATE) AS MIN_DATE, MAX(VISIT_DATE) AS MAX_DATE FROM {table}"
    )
    row = rows[0] if rows else {"min_date": None, "max_date": None}
    return jsonify({"data": row, "timezone": "Asia/Kolkata"})


@app.get("/api/stores")
def stores() -> Any:
    table = _table("RAW", "STORE_LOCATIONS")
    rows = _query_rows(
        "SELECT STORE_ID, STORE_NAME, LATITUDE, LONGITUDE "
        f"FROM {table} ORDER BY STORE_ID"
    )
    return jsonify({"data": rows})


@app.get("/api/catchments")
def catchments() -> Any:
    table = _table("RAW", "STORE_LOCATIONS")
    rows = _query_rows(
        "SELECT STORE_ID, STORE_NAME, "
        "ST_ASGEOJSON(ST_BUFFER(GEO_LOCATION, 500)) AS GEOJSON "
        f"FROM {table} ORDER BY STORE_ID"
    )
    features = []
    for row in rows:
        geometry = json.loads(row.pop("geojson"))
        features.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": row,
            }
        )
    return jsonify(
        {
            "type": "FeatureCollection",
            "features": features,
            "metadata": {"radius_meters": 500, "crs": "EPSG:4326"},
        }
    )


@app.get("/api/footfall/hourly")
def hourly_footfall() -> Any:
    marts = _identifier("SNOWFLAKE_MARTS_SCHEMA", "ANALYTICS_MARTS")
    raw = _table("RAW", "STORE_LOCATIONS")
    table = _table(marts, "FCT_HOURLY_STORE_FOOTFALL")
    clauses, params = _filters("VISIT_DATE", "f.STORE_ID", "__HOUR_PERIOD__")
    rows = _query_rows(
        "SELECT f.STORE_ID, f.STORE_NAME, s.LATITUDE, s.LONGITUDE, "
        "f.VISIT_DATE, f.VISIT_HOUR, f.UNIQUE_VISITORS, f.TOTAL_GPS_PINGS "
        f"FROM {table} AS f INNER JOIN {raw} AS s ON f.STORE_ID = s.STORE_ID"
        f"{_where(clauses)} ORDER BY f.VISIT_DATE, f.VISIT_HOUR, f.STORE_ID",
        tuple(params),
    )
    return jsonify({"data": rows, "timezone": "Asia/Kolkata"})


@app.get("/api/visitors/unique")
def unique_visitors() -> Any:
    table = _table(
        _identifier("SNOWFLAKE_MARTS_SCHEMA", "ANALYTICS_MARTS"),
        "MART_STORE_UNIQUE_VISITORS",
    )
    clauses, params = _filters()
    rows = _query_rows(
        "SELECT STORE_ID, STORE_NAME, VISIT_DATE, TIME_PERIOD, UNIQUE_VISITORS "
        f"FROM {table}{_where(clauses)} "
        "ORDER BY VISIT_DATE, TIME_PERIOD, STORE_ID",
        tuple(params),
    )
    return jsonify({"data": rows, "timezone": "Asia/Kolkata"})


@app.get("/api/overlap")
def store_overlap() -> Any:
    table = _table(
        _identifier("SNOWFLAKE_MARTS_SCHEMA", "ANALYTICS_MARTS"),
        "MART_STORE_OVERLAP",
    )
    clauses, params = _filters(store_column=None)
    store_id = request.args.get("store_id", "").strip()
    if store_id:
        if len(store_id) > 20 or not re.fullmatch(r"[A-Za-z0-9_-]+", store_id):
            raise InvalidRequest("store_id contains invalid characters.")
        clauses.append("(STORE_ID_A = %s OR STORE_ID_B = %s)")
        params.extend([store_id.upper(), store_id.upper()])
    rows = _query_rows(
        "SELECT STORE_ID_A, STORE_NAME_A, STORE_ID_B, STORE_NAME_B, "
        "VISIT_DATE, TIME_PERIOD, UNIQUE_VISITORS_A, UNIQUE_VISITORS_B, "
        "OVERLAPPING_VISITORS, OVERLAP_PERCENT_A, OVERLAP_PERCENT_B, "
        f"JACCARD_SIMILARITY FROM {table}{_where(clauses)} "
        "ORDER BY VISIT_DATE, TIME_PERIOD, OVERLAPPING_VISITORS DESC",
        tuple(params),
    )
    return jsonify(
        {
            "data": rows,
            "interpretation": "Visitor overlap is not evidence of sales cannibalization.",
            "timezone": "Asia/Kolkata",
        }
    )


@app.get("/api/cannibalization")
def cannibalization() -> Any:
    """Return the configured daily pairwise overlap under the public API name."""
    return store_overlap()


@app.get("/api/overlap/summary")
def cannibalization_summary() -> Any:
    table = _table(
        _identifier("SNOWFLAKE_MARTS_SCHEMA", "ANALYTICS_MARTS"),
        "MART_CANNIBALIZATION_SUMMARY",
    )
    if request.args:
        raise InvalidRequest(
            "The configured analysis-window summary does not accept query filters."
        )
    rows = _query_rows(
        "SELECT STORE_ID_A, STORE_NAME_A, STORE_ID_B, STORE_NAME_B, "
        "UNIQUE_VISITORS_A, UNIQUE_VISITORS_B, OVERLAPPING_VISITORS, "
        "ANALYSIS_START_DATE, ANALYSIS_END_DATE, "
        "OVERLAP_PERCENT_A, OVERLAP_PERCENT_B, JACCARD_SIMILARITY "
        f"FROM {table} ORDER BY OVERLAPPING_VISITORS DESC"
    )
    return jsonify(
        {
            "data": rows,
            "interpretation": "Visitor overlap is not evidence of sales cannibalization.",
            "timezone": "Asia/Kolkata",
        }
    )


@app.get("/api/hexagons")
def hexagons() -> Any:
    """Return processed H3 GeoJSON generated from the existing GPS/ store data."""
    hexagon_path = os.path.join(ROOT, "output", "h3", "h3_hourly_traffic.geojson")
    date_value = request.args.get("date", "").strip()
    hour_value = request.args.get("hour", "").strip()
    store_id = request.args.get("store_id", "").strip()
    if date_value:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_value):
            raise InvalidRequest("date must use YYYY-MM-DD format.")
        try:
            date.fromisoformat(date_value)
        except ValueError as exc:
            raise InvalidRequest("date must use YYYY-MM-DD format.") from exc
    if hour_value:
        if not re.fullmatch(r"\d{1,2}", hour_value):
            raise InvalidRequest("hour must be an integer from 0 to 23.")
        hour = int(hour_value)
        if hour < 0 or hour > 23:
            raise InvalidRequest("hour must be an integer from 0 to 23.")
    if store_id and (
        len(store_id) > 20 or not re.fullmatch(r"[A-Za-z0-9_-]+", store_id)
    ):
        raise InvalidRequest("store_id contains invalid characters.")
    if not os.path.isfile(hexagon_path):
        raise ApiConfigurationError(
            "Processed H3 traffic data is missing. Run "
            "scripts/aggregate_h3_traffic.py or "
            "node frontend/scripts/aggregate_h3_traffic.cjs."
        )

    try:
        with open(hexagon_path, "r", encoding="utf-8") as source:
            feature_collection = json.load(source)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.exception("Could not read processed H3 GeoJSON")
        raise RuntimeError("The processed H3 data is unavailable.") from exc

    features = feature_collection.get("features", [])
    filtered = []
    for feature in features:
        properties = feature.get("properties", {})
        if date_value and properties.get("visit_date") != date_value:
            continue
        if hour_value and int(properties.get("hour", -1)) != int(hour_value):
            continue
        if store_id and properties.get("store_id") != store_id.upper():
            continue
        filtered.append(feature)

    return jsonify(
        {
            "type": "FeatureCollection",
            "features": filtered,
            "metadata": {
                **feature_collection.get("metadata", {}),
                "filtered_feature_count": len(filtered),
            },
            "timezone": "Asia/Kolkata",
        }
    )


@app.get("/api/h3/cells")
def h3_cells() -> Any:
    """Return whole-dataset hourly H3 cells generated from the existing GPS CSV."""
    cell_path = os.path.join(ROOT, "output", "h3", "h3_cell_hourly_traffic.geojson")
    date_value = request.args.get("date", "").strip()
    hour_value = request.args.get("hour", "").strip()
    if date_value:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_value):
            raise InvalidRequest("date must use YYYY-MM-DD format.")
        try:
            date.fromisoformat(date_value)
        except ValueError as exc:
            raise InvalidRequest("date must use YYYY-MM-DD format.") from exc
    if hour_value:
        if not re.fullmatch(r"\d{1,2}", hour_value):
            raise InvalidRequest("hour must be an integer from 0 to 23.")
        if not 0 <= int(hour_value) <= 23:
            raise InvalidRequest("hour must be an integer from 0 to 23.")
    if not os.path.isfile(cell_path):
        raise ApiConfigurationError(
            "Whole-dataset H3 traffic is missing. Run "
            "scripts/aggregate_h3_traffic.py to generate it."
        )

    try:
        with open(cell_path, "r", encoding="utf-8") as source:
            feature_collection = json.load(source)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.exception("Could not read whole-dataset H3 GeoJSON")
        raise RuntimeError("The whole-dataset H3 data is unavailable.") from exc

    filtered = []
    for feature in feature_collection.get("features", []):
        properties = feature.get("properties", {})
        if date_value and properties.get("date") != date_value:
            continue
        if hour_value and properties.get("hour") != int(hour_value):
            continue
        filtered.append(feature)

    return jsonify(
        {
            "type": "FeatureCollection",
            "features": filtered,
            "metadata": {
                **feature_collection.get("metadata", {}),
                "filtered_feature_count": len(filtered),
            },
            "timezone": "Asia/Kolkata",
        }
    )


if __name__ == "__main__":
    app.run(
        host=os.getenv("API_HOST", "127.0.0.1"),
        port=int(os.getenv("API_PORT", "8000")),
        debug=False,
    )
