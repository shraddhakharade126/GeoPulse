"""Independently validate store overlap calculations against the existing source CSV."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIRECTORY = PROJECT_ROOT / "data"
OUTPUT_PATH = PROJECT_ROOT / "output" / "benchmarks" / "overlap" / "independent_overlap_validation.json"
EARTH_RADIUS_METERS = 6_371_008.8
MORNING = range(7, 11)
EVENING = range(17, 21)


def haversine_matches(gps: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    latitudes = np.radians(gps["Latitude"].to_numpy(dtype="float64"))
    longitudes = np.radians(gps["Longitude"].to_numpy(dtype="float64"))
    timestamps = pd.to_datetime(gps["Timestamp"], format="%Y-%m-%d %H:%M:%S")
    frames = []
    for store in stores.itertuples(index=False):
        store_latitude = np.radians(float(store.Latitude))
        store_longitude = np.radians(float(store.Longitude))
        latitude_delta = latitudes - store_latitude
        longitude_delta = longitudes - store_longitude
        a = (
            np.sin(latitude_delta / 2.0) ** 2
            + np.cos(store_latitude)
            * np.cos(latitudes)
            * np.sin(longitude_delta / 2.0) ** 2
        )
        distance = 2.0 * EARTH_RADIUS_METERS * np.arcsin(
            np.sqrt(np.clip(a, 0.0, 1.0))
        )
        matched = gps.loc[distance <= 500, ["DeviceID"]].copy()
        matched["StoreID"] = store.StoreID
        matched["StoreName"] = store.StoreName
        matched["Timestamp"] = timestamps.loc[distance <= 500]
        frames.append(matched)
    if not frames:
        return pd.DataFrame(columns=["DeviceID", "StoreID", "StoreName", "Timestamp"])
    return pd.concat(frames, ignore_index=True)


def period_for_hour(hour: int) -> str:
    if hour in MORNING:
        return "MORNING"
    if hour in EVENING:
        return "EVENING"
    return "OTHER"


def calculate_overlap(matches: pd.DataFrame) -> dict:
    matches = matches.copy()
    matches["VisitDate"] = matches["Timestamp"].dt.strftime("%Y-%m-%d")
    matches["Hour"] = matches["Timestamp"].dt.hour
    matches["TimePeriod"] = matches["Hour"].map(period_for_hour)

    periods = ["ALL_DAY", "MORNING", "EVENING", "OTHER"]
    rows = []
    for period in periods:
        if period == "ALL_DAY":
            scoped = matches.groupby(
                ["DeviceID", "StoreID", "StoreName", "VisitDate"],
                as_index=False,
            ).size()
            scoped = scoped.drop(columns="size")
        else:
            scoped = matches[matches["TimePeriod"] == period].groupby(
                ["DeviceID", "StoreID", "StoreName", "VisitDate"],
                as_index=False,
            ).size()
            scoped = scoped.drop(columns="size")

        unique_by_store = (
            scoped.groupby(["StoreID", "StoreName", "VisitDate"], as_index=False)
            .agg(UniqueVisitors=("DeviceID", "nunique"))
        )
        pair_rows = []
        store_ids = sorted(scoped["StoreID"].unique())
        for index, store_a in enumerate(store_ids):
            for store_b in store_ids[index + 1 :]:
                store_a_devices = set(
                    scoped.loc[scoped["StoreID"] == store_a, "DeviceID"]
                )
                store_b_devices = set(
                    scoped.loc[scoped["StoreID"] == store_b, "DeviceID"]
                )
                shared = store_a_devices & store_b_devices
                for date in sorted(scoped["VisitDate"].unique()):
                    date_a = set(
                        scoped.loc[
                            (scoped["StoreID"] == store_a)
                            & (scoped["VisitDate"] == date),
                            "DeviceID",
                        ]
                    )
                    date_b = set(
                        scoped.loc[
                            (scoped["StoreID"] == store_b)
                            & (scoped["VisitDate"] == date),
                            "DeviceID",
                        ]
                    )
                    shared_date = date_a & date_b
                    unique_a = len(date_a)
                    unique_b = len(date_b)
                    pair_rows.append(
                        {
                            "period": period,
                            "visit_date": date,
                            "store_id_a": store_a,
                            "store_id_b": store_b,
                            "unique_visitors_a": unique_a,
                            "unique_visitors_b": unique_b,
                            "overlapping_visitors": len(shared_date),
                            "overlap_percent_a": (
                                100.0 * len(shared_date) / unique_a
                                if unique_a else 0.0
                            ),
                            "overlap_percent_b": (
                                100.0 * len(shared_date) / unique_b
                                if unique_b else 0.0
                            ),
                        }
                    )

        del shared
    return {
        "status": "local_independent_calculation_only",
        "calculated_at_utc": datetime.now(timezone.utc).isoformat(),
        "gps_rows": int(len(matches)),
        "matched_store_rows": int(len(matches)),
        "pair_period_rows": int(len(pair_rows)),
        "pair_rows": pair_rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-output", action="store_true")
    arguments = parser.parse_args()
    del arguments

    gps = pd.read_csv(DATA_DIRECTORY / "gps_pings.csv")
    stores = pd.read_csv(DATA_DIRECTORY / "store_locations.csv")
    matches = haversine_matches(gps, stores)
    result = calculate_overlap(matches)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8") as output:
        json.dump(result, output, indent=2)
        output.write("\n")

    print("Independent local overlap validation completed.")
    print(f"Matched GPS/store rows: {len(matches):,}")
    print(f"Validation result: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
