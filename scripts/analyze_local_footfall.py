"""Audit local hourly footfall independently of the dbt/Snowflake mart."""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIRECTORY = PROJECT_ROOT / "data"
OUTPUT_ROOT = PROJECT_ROOT / "output" / "benchmarks" / "footfall"
EARTH_RADIUS_METERS = 6_371_008.8
MORNING_HOURS = range(7, 11)
EVENING_HOURS = range(17, 21)
TIMEZONE = "Asia/Kolkata"


def build_hourly_rows(gps: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    """Calculate expected per-store/hour counts with an independent Haversine join."""
    latitudes = np.radians(gps["Latitude"].to_numpy(dtype="float64"))
    longitudes = np.radians(gps["Longitude"].to_numpy(dtype="float64"))
    hourly_frames = []

    for store in stores.itertuples(index=False):
        store_latitude = np.radians(float(store.Latitude))
        store_longitude = np.radians(float(store.Longitude))
        latitude_delta = latitudes - store_latitude
        longitude_delta = longitudes - store_longitude
        haversine = (
            np.sin(latitude_delta / 2) ** 2
            + np.cos(store_latitude)
            * np.cos(latitudes)
            * np.sin(longitude_delta / 2) ** 2
        )
        distance_meters = (
            2
            * EARTH_RADIUS_METERS
            * np.arcsin(np.sqrt(np.clip(haversine, 0, 1)))
        )
        matched = gps.loc[distance_meters <= 500, ["DeviceID", "Timestamp"]].copy()
        matched["StoreID"] = store.StoreID
        matched["StoreName"] = store.StoreName
        matched["VISIT_DATE"] = matched["Timestamp"].dt.date
        matched["VISIT_HOUR"] = matched["Timestamp"].dt.floor("h")
        hourly_frames.append(
            matched.groupby(
                ["StoreID", "StoreName", "VISIT_DATE", "VISIT_HOUR"],
                as_index=False,
                sort=True,
            ).agg(
                UNIQUE_VISITORS=("DeviceID", "nunique"),
                TOTAL_GPS_PINGS=("DeviceID", "size"),
            )
        )

    if not hourly_frames:
        raise ValueError("No stores were available for the independent join.")
    return pd.concat(hourly_frames, ignore_index=True)


def summarize_traffic(hourly: pd.DataFrame) -> dict[str, Any]:
    """Compare equal-width local morning/evening windows and rank store/hour peaks."""
    frame = hourly.copy()
    frame["LOCAL_HOUR"] = frame["VISIT_HOUR"].dt.hour
    windows = {
        "morning": frame[frame["LOCAL_HOUR"].isin(MORNING_HOURS)],
        "evening": frame[frame["LOCAL_HOUR"].isin(EVENING_HOURS)],
    }
    window_totals = {}
    for name, rows in windows.items():
        window_totals[name] = {
            "window_local": (
                "07:00-10:59" if name == "morning" else "17:00-20:59"
            ),
            "unique_visitor_hours": int(rows["UNIQUE_VISITORS"].sum()),
            "gps_pings": int(rows["TOTAL_GPS_PINGS"].sum()),
        }

    morning_count = window_totals["morning"]["unique_visitor_hours"]
    evening_count = window_totals["evening"]["unique_visitor_hours"]
    window_totals["evening_vs_morning_percent"] = (
        round((evening_count - morning_count) * 100 / morning_count, 2)
        if morning_count
        else None
    )

    store_summary = []
    for (store_id, store_name), rows in frame.groupby(
        ["StoreID", "StoreName"], sort=True
    ):
        peak_value = int(rows["UNIQUE_VISITORS"].max())
        peak_rows = rows[rows["UNIQUE_VISITORS"] == peak_value]
        store_summary.append(
            {
                "store_id": store_id,
                "store_name": store_name,
                "unique_visitors_for_day": int(
                    # The hourly grain is distinct within each hour; daily visitors
                    # are reconstructed from the independent source-point matches.
                    rows["_daily_unique_visitors"].iloc[0]
                ),
                "hourly_unique_visitor_sum": int(rows["UNIQUE_VISITORS"].sum()),
                "total_gps_pings": int(rows["TOTAL_GPS_PINGS"].sum()),
                "peak_unique_visitors_in_hour": peak_value,
                "peak_hours_local": [
                    row.strftime("%H:00") for row in peak_rows["VISIT_HOUR"]
                ],
                "morning_unique_visitor_hours": int(
                    windows["morning"].loc[
                        windows["morning"]["StoreID"] == store_id, "UNIQUE_VISITORS"
                    ].sum()
                ),
                "evening_unique_visitor_hours": int(
                    windows["evening"].loc[
                        windows["evening"]["StoreID"] == store_id, "UNIQUE_VISITORS"
                    ].sum()
                ),
            }
        )

    return {
        "morning_evening": window_totals,
        "busiest_stores_by_daily_unique_visitors": sorted(
            store_summary,
            key=lambda row: (-row["unique_visitors_for_day"], row["store_id"]),
        ),
        "store_hour_peaks": store_summary,
    }


def main() -> None:
    """Validate source quality, produce local expected counts, and save the audit."""
    gps_path = DATA_DIRECTORY / "gps_pings.csv"
    stores_path = DATA_DIRECTORY / "store_locations.csv"
    gps = pd.read_csv(gps_path)
    stores = pd.read_csv(stores_path)
    expected_gps_columns = [
        "DeviceID",
        "Latitude",
        "Longitude",
        "Timestamp",
        "Location_Type",
    ]
    expected_store_columns = ["StoreID", "StoreName", "Latitude", "Longitude"]
    if list(gps.columns) != expected_gps_columns:
        raise ValueError(f"Unexpected GPS columns: {list(gps.columns)}.")
    if list(stores.columns) != expected_store_columns:
        raise ValueError(f"Unexpected store columns: {list(stores.columns)}.")

    gps["Timestamp"] = pd.to_datetime(
        gps["Timestamp"], format="%Y-%m-%d %H:%M:%S", errors="raise"
    )
    missing_gps_values = int(gps.isna().sum().sum())
    duplicate_gps_rows = int(gps.duplicated().sum())
    duplicate_ping_keys = int(gps.duplicated(["DeviceID", "Timestamp"]).sum())
    duplicate_store_ids = int(stores["StoreID"].duplicated().sum())
    if missing_gps_values or duplicate_gps_rows or duplicate_ping_keys:
        raise ValueError(
            "Source GPS integrity failed: "
            f"missing={missing_gps_values}, duplicate_rows={duplicate_gps_rows}, "
            f"duplicate_device_timestamp={duplicate_ping_keys}."
        )
    if stores.isna().any().any() or duplicate_store_ids:
        raise ValueError(
            f"Store source integrity failed: duplicate_ids={duplicate_store_ids}."
        )
    if stores["StoreID"].nunique() != 12:
        raise ValueError(
            f"Expected 12 unique stores, found {stores['StoreID'].nunique()}."
        )

    hourly = build_hourly_rows(gps, stores)
    hourly["VISIT_HOUR"] = pd.to_datetime(hourly["VISIT_HOUR"])
    duplicate_aggregations = int(
        hourly.duplicated(["StoreID", "VISIT_DATE", "VISIT_HOUR"]).sum()
    )
    invalid_aggregations = int(
        (
            (hourly["UNIQUE_VISITORS"] < 0)
            | (hourly["TOTAL_GPS_PINGS"] < 0)
            | (hourly["UNIQUE_VISITORS"] > hourly["TOTAL_GPS_PINGS"])
            | hourly[
                [
                    "StoreID",
                    "StoreName",
                    "VISIT_DATE",
                    "VISIT_HOUR",
                    "UNIQUE_VISITORS",
                    "TOTAL_GPS_PINGS",
                ]
            ]
            .isna()
            .any(axis=1)
        ).sum()
    )
    if duplicate_aggregations or invalid_aggregations:
        raise ValueError(
            "Local hourly aggregation integrity failed: "
            f"duplicate_rows={duplicate_aggregations}, "
            f"invalid_rows={invalid_aggregations}."
        )

    daily_unique_visitors = {}
    matched_points = np.zeros(len(gps), dtype="bool")
    match_counts = np.zeros(len(gps), dtype="uint8")
    latitudes = np.radians(gps["Latitude"].to_numpy(dtype="float64"))
    longitudes = np.radians(gps["Longitude"].to_numpy(dtype="float64"))
    for store in stores.itertuples(index=False):
        store_latitude = np.radians(float(store.Latitude))
        store_longitude = np.radians(float(store.Longitude))
        latitude_delta = latitudes - store_latitude
        longitude_delta = longitudes - store_longitude
        haversine = (
            np.sin(latitude_delta / 2) ** 2
            + np.cos(store_latitude)
            * np.cos(latitudes)
            * np.sin(longitude_delta / 2) ** 2
        )
        distances = (
            2
            * EARTH_RADIUS_METERS
            * np.arcsin(np.sqrt(np.clip(haversine, 0, 1)))
        )
        match = distances <= 500
        matched_points |= match
        match_counts += match.astype("uint8")
        daily_unique_visitors[store.StoreID] = int(
            gps.loc[match, "DeviceID"].nunique()
        )

    hourly["_daily_unique_visitors"] = hourly["StoreID"].map(daily_unique_visitors)
    traffic = summarize_traffic(hourly)
    audit = {
        "status": "local_independent_calculation_only",
        "calculated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_gps_path": str(gps_path),
        "gps_points": int(len(gps)),
        "unique_devices": int(gps["DeviceID"].nunique()),
        "timestamps_local": {
            "timezone": TIMEZONE,
            "source_values_are_timezone_naive": True,
            "minimum": gps["Timestamp"].min().isoformat(),
            "maximum": gps["Timestamp"].max().isoformat(),
            "distinct_hours_covered": int(gps["Timestamp"].dt.hour.nunique()),
        },
        "source_integrity": {
            "missing_values": missing_gps_values,
            "duplicate_gps_rows": duplicate_gps_rows,
            "duplicate_device_timestamp_keys": duplicate_ping_keys,
            "duplicate_store_ids": duplicate_store_ids,
        },
        "spatial_calculation": {
            "method": "vectorized Haversine great-circle distance",
            "earth_radius_meters": EARTH_RADIUS_METERS,
            "threshold_meters": 500,
            "note": (
                "Independent local expectation; this is not a Snowflake/dbt run "
                "and can differ for points near the boundary."
            ),
            "matched_points": int(matched_points.sum()),
            "unmatched_points": int((~matched_points).sum()),
            "point_store_matches": int(match_counts.sum()),
            "points_matching_multiple_stores": int((match_counts > 1).sum()),
            "extra_matches_from_overlap": int(
                match_counts.sum() - matched_points.sum()
            ),
        },
        "hourly_integrity": {
            "aggregation_rows": int(len(hourly)),
            "missing_aggregation_values": int(hourly.isna().sum().sum()),
            "duplicate_aggregation_keys": duplicate_aggregations,
            "invalid_aggregation_rows": invalid_aggregations,
        },
        "traffic": traffic,
        "hourly_rows": [
            {
                "store_id": row.StoreID,
                "store_name": row.StoreName,
                "visit_date": row.VISIT_DATE.isoformat(),
                "visit_hour_local": row.VISIT_HOUR.isoformat(),
                "unique_visitors": int(row.UNIQUE_VISITORS),
                "total_gps_pings": int(row.TOTAL_GPS_PINGS),
            }
            for row in hourly.itertuples(index=False)
        ],
    }

    run_directory = OUTPUT_ROOT / (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + uuid.uuid4().hex[:8]
    )
    run_directory.mkdir(parents=True, exist_ok=False)
    result_path = run_directory / "local_footfall_audit.json"
    with result_path.open("w", encoding="utf-8") as result_file:
        json.dump(audit, result_file, indent=2)
        result_file.write("\n")
    print(f"Local footfall audit: {result_path}")
    print(
        "Haversine matches: "
        f"{audit['spatial_calculation']['matched_points']:,} matched, "
        f"{audit['spatial_calculation']['unmatched_points']:,} unmatched."
    )
    print(f"Hourly aggregation rows: {len(hourly):,}")
    print(
        "Morning visitor-hours: "
        f"{traffic['morning_evening']['morning']['unique_visitor_hours']:,}; "
        "evening visitor-hours: "
        f"{traffic['morning_evening']['evening']['unique_visitor_hours']:,}."
    )


if __name__ == "__main__":
    main()
