"""Aggregate the existing GPS dataset into H3 cells and traffic timelines."""

import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

try:
    import h3
except (ImportError, OSError) as exc:
    h3 = None
    H3_IMPORT_ERROR = exc
else:
    H3_IMPORT_ERROR = None


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GPS_PATH = PROJECT_ROOT / "data" / "gps_pings.csv"
STORES_PATH = PROJECT_ROOT / "data" / "store_locations.csv"
OUTPUT_DIRECTORY = PROJECT_ROOT / "output" / "h3"
NODE_SCRIPT = PROJECT_ROOT / "frontend" / "scripts" / "aggregate_h3_traffic.cjs"
H3_RESOLUTION = 8
EARTH_RADIUS_METERS = 6_371_008.8
STORE_RADIUS_METERS = 500.0
TIMEZONE = "Asia/Kolkata"


def haversine_distance_meters(
    latitudes: pd.Series,
    longitudes: pd.Series,
    store_latitude: float,
    store_longitude: float,
) -> pd.Series:
    lat1 = latitudes.to_numpy(dtype="float64")
    lon1 = longitudes.to_numpy(dtype="float64")
    lat1_rad = lat1 * math.pi / 180.0
    lat2_rad = store_latitude * math.pi / 180.0
    lat_delta = (store_latitude - lat1) * math.pi / 180.0
    lon_delta = lon1 * math.pi / 180.0 - store_longitude * math.pi / 180.0
    a = (
        np.sin(lat_delta / 2.0) ** 2
        + np.cos(lat1_rad)
        * np.cos(lat2_rad)
        * np.sin(lon_delta / 2.0) ** 2
    )
    return pd.Series(
        2.0 * EARTH_RADIUS_METERS * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0))),
        index=latitudes.index,
    )


def validate_gps(gps: pd.DataFrame) -> pd.DataFrame:
    required = {"DeviceID", "Latitude", "Longitude", "Timestamp", "Location_Type"}
    missing_columns = required - set(gps.columns)
    if missing_columns:
        raise ValueError(f"GPS dataset is missing columns: {sorted(missing_columns)}")
    if gps.empty:
        raise ValueError("GPS dataset is empty.")

    gps = gps.copy()
    gps["Latitude"] = pd.to_numeric(gps["Latitude"], errors="coerce")
    gps["Longitude"] = pd.to_numeric(gps["Longitude"], errors="coerce")
    gps["Timestamp"] = pd.to_datetime(
        gps["Timestamp"], format="%Y-%m-%d %H:%M:%S", errors="coerce"
    )
    missing_values = int(gps[list(required)].isna().sum().sum())
    blank_devices = int(gps["DeviceID"].astype("string").str.strip().eq("").sum())
    invalid_coordinates = int(
        (
            gps["Latitude"].isna()
            | gps["Longitude"].isna()
            | ~gps["Latitude"].between(-90, 90)
            | ~gps["Longitude"].between(-180, 180)
        ).sum()
    )
    duplicate_records = int(gps.duplicated(["DeviceID", "Timestamp"]).sum())
    validation_errors = []
    if missing_values or blank_devices:
        validation_errors.append(
            f"{missing_values} missing values and {blank_devices} blank device IDs"
        )
    if invalid_coordinates:
        validation_errors.append(f"{invalid_coordinates} invalid coordinates")
    if duplicate_records:
        validation_errors.append(
            f"{duplicate_records} duplicate device/timestamp records"
        )
    if validation_errors:
        raise ValueError("GPS validation failed: " + "; ".join(validation_errors))
    return gps


def geometry_for_cell(cell: str) -> dict:
    boundary = h3.cell_to_boundary(cell)
    coordinates = [[float(lon), float(lat)] for lat, lon in boundary]
    coordinates.append(coordinates[0])
    return {"type": "Polygon", "coordinates": [coordinates]}


def enrich_aggregates(aggregates: pd.DataFrame) -> pd.DataFrame:
    aggregates = aggregates.copy()
    cells = aggregates["h3_index"].drop_duplicates().tolist()
    if aggregates["h3_index"].isna().any():
        raise ValueError("H3 assignment produced missing cell indexes.")
    invalid_indexes = [cell for cell in cells if not h3.is_valid_cell(cell)]
    if invalid_indexes:
        raise ValueError(f"H3 assignment produced invalid cells: {invalid_indexes[:5]}")

    centers = {cell: h3.cell_to_latlng(cell) for cell in cells}
    geometries = {cell: geometry_for_cell(cell) for cell in cells}
    aggregates["latitude"] = aggregates["h3_index"].map(
        lambda cell: float(centers[cell][0])
    )
    aggregates["longitude"] = aggregates["h3_index"].map(
        lambda cell: float(centers[cell][1])
    )
    aggregates["geometry"] = aggregates["h3_index"].map(
        lambda cell: json.dumps(geometries[cell], separators=(",", ":"))
    )
    return aggregates


def build_cell_aggregates(gps: pd.DataFrame) -> tuple[dict, dict, dict]:
    gps = gps.copy()
    gps["h3_index"] = [
        h3.latlng_to_cell(float(latitude), float(longitude), H3_RESOLUTION)
        for latitude, longitude in zip(gps["Latitude"], gps["Longitude"])
    ]
    if gps["h3_index"].isna().any():
        raise ValueError("H3 assignment produced missing cell indexes.")

    hourly = (
        gps.assign(
            timestamp=gps["Timestamp"].dt.floor("h"),
            date=gps["Timestamp"].dt.strftime("%Y-%m-%d"),
        )
        .groupby(["h3_index", "timestamp", "date"], as_index=False)
        .agg(total_pings=("DeviceID", "size"), unique_devices=("DeviceID", "nunique"))
    )
    hourly["hour"] = hourly["timestamp"].dt.hour
    hourly["timestamp"] = hourly["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")

    daily = (
        gps.assign(date=gps["Timestamp"].dt.strftime("%Y-%m-%d"))
        .groupby(["h3_index", "date"], as_index=False)
        .agg(total_pings=("DeviceID", "size"), unique_devices=("DeviceID", "nunique"))
    )
    daily["timestamp"] = ""
    daily["hour"] = ""

    total = (
        gps.groupby("h3_index", as_index=False)
        .agg(total_pings=("DeviceID", "size"), unique_devices=("DeviceID", "nunique"))
    )
    total["date"] = ""
    total["timestamp"] = ""
    total["hour"] = ""

    return (
        enrich_aggregates(hourly),
        enrich_aggregates(daily),
        enrich_aggregates(total),
    )


def write_cell_dataset(aggregates: pd.DataFrame, name: str) -> tuple[Path, Path]:
    columns = [
        "h3_index",
        "latitude",
        "longitude",
        "timestamp",
        "date",
        "hour",
        "total_pings",
        "unique_devices",
        "geometry",
    ]
    csv_path = OUTPUT_DIRECTORY / f"h3_cell_{name}_traffic.csv"
    aggregates[columns].to_csv(csv_path, index=False)

    features = []
    for row in aggregates.itertuples(index=False):
        geometry = json.loads(row.geometry)
        properties = {
            "h3_index": row.h3_index,
            "h3_resolution": H3_RESOLUTION,
            "latitude": float(row.latitude),
            "longitude": float(row.longitude),
            "timestamp": row.timestamp or None,
            "date": row.date or None,
            "hour": int(row.hour) if row.hour != "" else None,
            "total_pings": int(row.total_pings),
            "unique_devices": int(row.unique_devices),
        }
        features.append(
            {"type": "Feature", "geometry": geometry, "properties": properties}
        )
    geojson_path = OUTPUT_DIRECTORY / f"h3_cell_{name}_traffic.geojson"
    with geojson_path.open("w", encoding="utf-8") as output:
        json.dump(
            {
                "type": "FeatureCollection",
                "features": features,
                "metadata": {
                    "h3_resolution": H3_RESOLUTION,
                    "timezone": TIMEZONE,
                    "source": "Existing GPS CSV",
                },
            },
            output,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        output.write("\n")
    return csv_path, geojson_path


def assign_store_matches(gps: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    required = {"StoreID", "StoreName", "Latitude", "Longitude"}
    missing = required - set(stores.columns)
    if missing:
        raise ValueError(f"Store dataset is missing columns: {sorted(missing)}")
    frames = []
    for store in stores.itertuples(index=False):
        latitude = float(store.Latitude)
        longitude = float(store.Longitude)
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError(f"Store {store.StoreID} has invalid coordinates.")
        distances = haversine_distance_meters(
            gps["Latitude"], gps["Longitude"], latitude, longitude
        )
        matched = gps.loc[
            distances <= STORE_RADIUS_METERS,
            ["DeviceID", "Latitude", "Longitude", "Timestamp"],
        ].copy()
        matched["StoreID"] = store.StoreID
        matched["StoreName"] = store.StoreName
        frames.append(matched)
    if not frames:
        raise ValueError("No stores are available for H3 aggregation.")
    return pd.concat(frames, ignore_index=True)


def write_dashboard_outputs(gps: pd.DataFrame, stores: pd.DataFrame) -> int:
    matches = assign_store_matches(gps, stores)
    matches["VisitDate"] = matches["Timestamp"].dt.strftime("%Y-%m-%d")
    matches["Hour"] = matches["Timestamp"].dt.hour
    matches["H3Index"] = [
        h3.latlng_to_cell(float(latitude), float(longitude), H3_RESOLUTION)
        for latitude, longitude in zip(matches["Latitude"], matches["Longitude"])
    ]
    aggregates = (
        matches.groupby(
            ["VisitDate", "Hour", "StoreID", "StoreName", "H3Index"],
            as_index=False,
        )
        .agg(
            TotalGPSPings=("DeviceID", "size"),
            UniqueDevices=("DeviceID", "nunique"),
        )
        .sort_values(["VisitDate", "Hour", "StoreID", "H3Index"])
        .reset_index(drop=True)
    )
    if aggregates.empty:
        raise ValueError("No store-filtered H3 dashboard aggregates were produced.")

    aggregates.to_csv(OUTPUT_DIRECTORY / "h3_hourly_traffic.csv", index=False)
    features = []
    for row in aggregates.itertuples(index=False):
        features.append(
            {
                "type": "Feature",
                "geometry": geometry_for_cell(row.H3Index),
                "properties": {
                    "h3_index": row.H3Index,
                    "h3_resolution": H3_RESOLUTION,
                    "visit_date": row.VisitDate,
                    "hour": int(row.Hour),
                    "store_id": row.StoreID,
                    "store_name": row.StoreName,
                    "total_gps_pings": int(row.TotalGPSPings),
                    "unique_devices": int(row.UniqueDevices),
                },
            }
        )
    with (OUTPUT_DIRECTORY / "h3_hourly_traffic.geojson").open(
        "w", encoding="utf-8"
    ) as output:
        json.dump(
            {
                "type": "FeatureCollection",
                "features": features,
                "metadata": {
                    "h3_resolution": H3_RESOLUTION,
                    "store_radius_meters": STORE_RADIUS_METERS,
                    "timezone": TIMEZONE,
                    "source": "Existing synthetic GPS CSV",
                },
            },
            output,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        output.write("\n")
    return len(matches)


def run_node_fallback() -> None:
    if not NODE_SCRIPT.is_file():
        raise RuntimeError(
            "Python H3 could not be loaded and the Node H3 fallback is missing."
        ) from H3_IMPORT_ERROR
    print(
        f"Python H3 unavailable ({H3_IMPORT_ERROR}); using the existing "
        "h3-js runtime for this run.",
        file=sys.stderr,
    )
    subprocess.run(
        ["node", str(NODE_SCRIPT)],
        cwd=PROJECT_ROOT,
        check=True,
    )


def main() -> None:
    if h3 is None:
        run_node_fallback()
        return

    gps = validate_gps(pd.read_csv(GPS_PATH))
    stores = pd.read_csv(STORES_PATH)
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    hourly, daily, total = build_cell_aggregates(gps)
    expected_pings = len(gps)
    hourly_pings = int(hourly["total_pings"].sum())
    daily_pings = int(daily["total_pings"].sum())
    total_pings = int(total["total_pings"].sum())
    if not (hourly_pings == daily_pings == total_pings == expected_pings):
        raise ValueError(
            "H3 aggregate counts do not match the source GPS row count: "
            f"source={expected_pings}, hourly={hourly_pings}, "
            f"daily={daily_pings}, total={total_pings}."
        )

    cell_files = {
        "hourly": write_cell_dataset(hourly, "hourly"),
        "daily": write_cell_dataset(daily, "daily"),
        "total": write_cell_dataset(total, "total"),
    }
    matched_rows = write_dashboard_outputs(gps, stores)

    report = {
        "status": "passed",
        "source": str(GPS_PATH.relative_to(PROJECT_ROOT)),
        "source_rows": expected_pings,
        "unique_devices": int(gps["DeviceID"].nunique()),
        "invalid_coordinates": 0,
        "missing_h3_indexes": 0,
        "duplicate_device_timestamp_records": 0,
        "hourly_aggregate_rows": len(hourly),
        "daily_aggregate_rows": len(daily),
        "total_cell_rows": len(total),
        "hourly_total_pings": hourly_pings,
        "daily_total_pings": daily_pings,
        "total_pings": total_pings,
        "h3_resolution": H3_RESOLUTION,
        "resolution_rationale": (
            "Resolution 8 has an average edge length of about 461 m and average "
            "cell area of about 0.737 km2; it provides local retail-scale "
            "visualization while remaining comparable to the existing 500 m "
            "store catchments."
        ),
        "timezone": TIMEZONE,
        "dashboard_store_matched_rows": matched_rows,
        "outputs": {
            name: [str(path.relative_to(PROJECT_ROOT)) for path in paths]
            for name, paths in cell_files.items()
        },
    }
    report_path = OUTPUT_DIRECTORY / "h3_validation_report.json"
    with report_path.open("w", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")

    print(f"H3 resolution {H3_RESOLUTION}: {report['resolution_rationale']}")
    print(
        f"Validated GPS rows: {expected_pings:,}; "
        f"hourly={len(hourly):,}, daily={len(daily):,}, "
        f"total cells={len(total):,}; input count reconciliation passed."
    )
    print(f"Store-filtered dashboard rows preserved: {matched_rows:,}")
    print(f"Validation report: {report_path}")


if __name__ == "__main__":
    main()
