"""Aggregate existing GPS points into H3 hexagons and a 24-hour timeline."""

import csv
import json
import math
from pathlib import Path

import h3
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GPS_PATH = PROJECT_ROOT / "data" / "gps_pings.csv"
STORES_PATH = PROJECT_ROOT / "data" / "store_locations.csv"
OUTPUT_DIRECTORY = PROJECT_ROOT / "output" / "h3"
H3_RESOLUTION = 8
EARTH_RADIUS_METERS = 6_371_008.8
STORE_RADIUS_METERS = 500.0


def haversine_distance_meters(
    latitudes: pd.Series, longitudes: pd.Series, store_latitude: float,
    store_longitude: float,
) -> pd.Series:
    lat1 = latitudes.to_numpy(dtype="float64")
    lon1 = longitudes.to_numpy(dtype="float64")
    lat1_rad = lat1 * math.pi / 180.0
    lat2_rad = store_latitude * math.pi / 180.0
    lat_delta = (store_latitude - lat1) * math.pi / 180.0
    lon_delta = (store_longitude - lon1) * math.pi / 180.0
    haversine = (
        (lat_delta / 2.0).clip(min=None)
        ** 2
    )
    haversine = (
        math.sin((store_latitude - lat1).max() * math.pi / 360.0) ** 2
        if False
        else None
    )
    del haversine
    import numpy as np
    lat_delta = (lat2_rad - lat1_rad)
    lon_delta = (lon1 * math.pi / 180.0 - lon2 if False else lon_delta)
    del lon_delta
    lon_delta = (lon1 * math.pi / 180.0 - store_longitude * math.pi / 180.0)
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


def validate_coordinates(gps: pd.DataFrame) -> None:
    if gps.empty:
        raise ValueError("GPS dataset is empty.")
    required = {"DeviceID", "Latitude", "Longitude", "Timestamp", "Location_Type"}
    missing = required - set(gps.columns)
    if missing:
        raise ValueError(f"GPS dataset is missing columns: {sorted(missing)}")
    if gps[list(required)].isna().any().any():
        raise ValueError("GPS dataset contains missing values.")
    duplicate_keys = gps.duplicated(["DeviceID", "Timestamp"]).sum()
    if duplicate_keys:
        raise ValueError(f"GPS dataset contains {duplicate_keys} duplicate device/timestamp keys.")


def assign_store_matches(gps: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for store in stores.itertuples(index=False):
        distances = haversine_distance_meters(
            gps["Latitude"],
            gps["Longitude"],
            float(store.Latitude),
            float(store.Longitude),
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
    matches = pd.concat(frames, ignore_index=True)
    matches["Timestamp"] = pd.to_datetime(
        matches["Timestamp"], format="%Y-%m-%d %H:%M:%S", errors="raise"
    )
    return matches


def build_aggregates(matches: pd.DataFrame) -> pd.DataFrame:
    matches = matches.copy()
    matches["VisitDate"] = matches["Timestamp"].dt.strftime("%Y-%m-%d")
    matches["Hour"] = matches["Timestamp"].dt.hour
    matches["H3Index"] = matches.apply(
        lambda row: h3.latlng_to_cell(
            float(row["Latitude"]), float(row["Longitude"]), H3_RESOLUTION
        ),
        axis=1,
    )
    return (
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


def build_feature_collection(aggregates: pd.DataFrame) -> dict:
    features = []
    for row in aggregates.itertuples(index=False):
        boundary = h3.cell_to_boundary(row.H3Index)
        coordinates = [
            [float(longitude), float(latitude)]
            for latitude, longitude in boundary
        ]
        if coordinates:
            coordinates.append(coordinates[0])
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [coordinates],
                },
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
    return {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {
            "h3_resolution": H3_RESOLUTION,
            "store_radius_meters": STORE_RADIUS_METERS,
            "timezone": "Asia/Kolkata",
            "source": "Existing synthetic GPS CSV",
        },
    }


def main() -> None:
    gps = pd.read_csv(GPS_PATH)
    stores = pd.read_csv(STORES_PATH)
    validate_coordinates(gps)
    required_store_columns = {"StoreID", "StoreName", "Latitude", "Longitude"}
    if not required_store_columns.issubset(stores.columns):
        raise ValueError("Store dataset does not contain the required columns.")

    matches = assign_store_matches(gps, stores)
    aggregates = build_aggregates(matches)
    if aggregates.empty:
        raise ValueError("No H3 aggregates were produced.")

    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    csv_path = OUTPUT_DIRECTORY / "h3_hourly_traffic.csv"
    aggregates.to_csv(csv_path, index=False)

    geojson_path = OUTPUT_DIRECTORY / "h3_hourly_traffic.geojson"
    feature_collection = build_feature_collection(aggregates)
    with geojson_path.open("w", encoding="utf-8") as output:
        json.dump(feature_collection, output, ensure_ascii=False, indent=2)
        output.write("\n")

    print(
        "H3 resolution 8 selected: average edge length is approximately 460 meters "
        "and is appropriate for 500-meter store catchments."
    )
    print(f"Matched GPS/store points: {len(matches):,}")
    print(f"Hourly H3 aggregates: {len(aggregates):,}")
    print(f"CSV: {csv_path}")
    print(f"GeoJSON: {geojson_path}")


if __name__ == "__main__":
    main()
