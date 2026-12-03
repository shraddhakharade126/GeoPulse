"""Generate and benchmark a separate synthetic GPS dataset with Sedona."""

import argparse
import csv
import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import psutil
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import (
    broadcast,
    coalesce,
    col,
    count,
    countDistinct,
    expr,
    lit,
    pmod,
    sum as spark_sum,
    when,
)
from pyspark.sql.types import (
    DoubleType,
    LongType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)
from sedona.spark import SedonaContext

from create_store_catchments import build_catchments, validate_catchments
from prepare_spatial_data import (
    DATASETS,
    PROJECT_ROOT,
    create_sedona_session,
    read_dataset,
)


OUTPUT_ROOT = PROJECT_ROOT / "output" / "benchmarks" / "spatial_join"
GPS_COLUMNS = [
    "DeviceID",
    "Latitude",
    "Longitude",
    "Timestamp",
    "Location_Type",
    "benchmark_id",
    "geometry",
]
GPS_FILE_COLUMNS = [
    "DeviceID",
    "Latitude",
    "Longitude",
    "Timestamp",
    "Location_Type",
    "benchmark_id",
]
PING_KEY = ["DeviceID", "Timestamp"]
DEFAULT_POINTS = 1_000_000
DEFAULT_SIZES = (100_000, 500_000, 1_000_000)
GENERATION_BATCH_SIZE = 100_000
LATITUDE_BOUNDS = (18.40, 18.65)
LONGITUDE_BOUNDS = (73.75, 74.00)


class ProcessTreeMemoryMonitor:
    """Sample the Python driver and its child processes' combined resident memory."""

    def __init__(self, interval_seconds: float = 0.25) -> None:
        self._root = psutil.Process(os.getpid())
        self._interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.peak_rss_bytes = 0
        self.peak_process_count = 0
        self._sampling_error: psutil.AccessDenied | None = None

    def _sample(self) -> None:
        processes = [self._root]
        try:
            processes.extend(self._root.children(recursive=True))
        except psutil.NoSuchProcess:
            return
        except psutil.AccessDenied as error:
            self._sampling_error = error

        rss_bytes = 0
        active_processes = 0
        for process in processes:
            try:
                rss_bytes += process.memory_info().rss
                active_processes += 1
            except psutil.NoSuchProcess:
                continue
            except psutil.AccessDenied as error:
                self._sampling_error = error
        self.peak_rss_bytes = max(self.peak_rss_bytes, rss_bytes)
        self.peak_process_count = max(self.peak_process_count, active_processes)

    def _sample_until_stopped(self) -> None:
        while not self._stop_event.wait(self._interval_seconds):
            self._sample()

    def start(self) -> None:
        self._sample()
        self._thread = threading.Thread(
            target=self._sample_until_stopped,
            name="geopulse-process-memory-monitor",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join()
        self._sample()
        if self._sampling_error is not None:
            raise RuntimeError(
                "Could not sample memory for every Spark process."
            ) from self._sampling_error


def parse_sizes(value: str) -> tuple[int, ...]:
    """Parse comma-separated point counts and reject invalid benchmark sizes."""
    try:
        sizes = tuple(int(part.strip()) for part in value.split(","))
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "sizes must be comma-separated positive integers."
        ) from error
    if not sizes or any(size < 1 for size in sizes):
        raise argparse.ArgumentTypeError(
            "sizes must be comma-separated positive integers."
        )
    if tuple(sorted(set(sizes))) != sizes:
        raise argparse.ArgumentTypeError(
            "sizes must be unique and in increasing order."
        )
    return sizes


def create_benchmark_dataset(output_path: Path, point_count: int) -> int:
    """Write deterministic, partitioned CSV batches without retaining all points."""
    if output_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite benchmark dataset: {output_path}"
        )
    output_path.mkdir(parents=True, exist_ok=False)

    latitude_min, latitude_max = LATITUDE_BOUNDS
    longitude_min, longitude_max = LONGITUDE_BOUNDS
    generator = np.random.default_rng(seed=42)
    batch_count = 0
    for start in range(0, point_count, GENERATION_BATCH_SIZE):
        end = min(start + GENERATION_BATCH_SIZE, point_count)
        benchmark_ids = np.arange(start, end, dtype=np.int64)
        size = end - start
        latitudes = latitude_min + generator.random(size) * (
            latitude_max - latitude_min
        )
        longitudes = longitude_min + generator.random(size) * (
            longitude_max - longitude_min
        )
        timestamps = np.datetime_as_string(
            np.datetime64("2026-11-15T00:00:00", "s")
            + (benchmark_ids % 86_400).astype("timedelta64[s]"),
            unit="s",
        )
        timestamps = np.char.replace(timestamps, "T", " ")
        device_ids = np.char.add(
            "BENCH", np.char.zfill(benchmark_ids.astype(str), 10)
        )
        location_types = generator.choice(
            ["Shopping", "Commercial", "Residential", "Office", "Transit"],
            size=size,
        )
        batch_path = output_path / f"part-{batch_count:05d}.csv"
        with batch_path.open("w", encoding="utf-8", newline="") as batch_file:
            writer = csv.writer(batch_file, lineterminator="\n")
            writer.writerow(GPS_FILE_COLUMNS)
            writer.writerows(
                zip(
                    device_ids,
                    latitudes,
                    longitudes,
                    timestamps,
                    location_types,
                    benchmark_ids,
                )
            )
        batch_count += 1
    return batch_count


def validate_benchmark_dataset(
    spark: SparkSession, dataset_path: Path, expected_count: int
) -> DataFrame:
    """Validate benchmark row count, unique IDs, coordinates, and geometry."""
    schema = StructType(
        [
            StructField("DeviceID", StringType(), nullable=False),
            StructField("Latitude", DoubleType(), nullable=False),
            StructField("Longitude", DoubleType(), nullable=False),
            StructField("Timestamp", TimestampType(), nullable=False),
            StructField("Location_Type", StringType(), nullable=False),
            StructField("benchmark_id", LongType(), nullable=False),
        ]
    )
    gps = (
        spark.read.option("header", "true")
        .option("mode", "FAILFAST")
        .option("timestampFormat", "yyyy-MM-dd HH:mm:ss")
        .schema(schema)
        .csv(str(dataset_path))
        .withColumn(
            "geometry",
            expr("ST_SetSRID(ST_Point(Longitude, Latitude), 4326)"),
        )
        .select(*GPS_COLUMNS)
    )
    missing_columns = set(GPS_COLUMNS) - set(gps.columns)
    if missing_columns:
        raise ValueError(f"Benchmark dataset is missing {sorted(missing_columns)}.")

    latitude_min, latitude_max = LATITUDE_BOUNDS
    longitude_min, longitude_max = LONGITUDE_BOUNDS
    checks = gps.agg(
        count(lit(1)).alias("point_count"),
        countDistinct("DeviceID").alias("unique_devices"),
        spark_sum(
            when(
                col("Latitude").isNull()
                | col("Longitude").isNull()
                | col("Timestamp").isNull()
                | col("geometry").isNull()
                | (col("Latitude") < latitude_min)
                | (col("Latitude") > latitude_max)
                | (col("Longitude") < longitude_min)
                | (col("Longitude") > longitude_max)
                | (expr("ST_SRID(geometry)") != 4326)
                | (expr("ST_X(geometry) - Longitude") != 0)
                | (expr("ST_Y(geometry) - Latitude") != 0),
                1,
            ).otherwise(0)
        ).alias("invalid_points"),
    ).first()
    if checks is None:
        raise RuntimeError("Spark returned no benchmark validation results.")
    if int(checks["point_count"]) != expected_count:
        raise RuntimeError(
            f"Expected {expected_count:,} benchmark points, "
            f"found {checks['point_count']:,}."
        )
    if int(checks["unique_devices"]) != expected_count:
        raise RuntimeError(
            "Synthetic benchmark DeviceID values are not unique."
        )
    if int(checks["invalid_points"] or 0):
        raise RuntimeError(
            f"Benchmark dataset has {checks['invalid_points']} invalid points."
        )
    return gps


def collect_spark_metrics(spark: SparkSession, group_id: str) -> dict[str, Any]:
    """Collect completed Spark stage and task counts for one benchmark size."""
    tracker = spark.sparkContext.statusTracker()
    stage_ids: set[int] = set()
    for job_id in tracker.getJobIdsForGroup(group_id):
        job_info = tracker.getJobInfo(job_id)
        if job_info is not None:
            stage_ids.update(int(stage_id) for stage_id in job_info.stageIds)

    stages = []
    for stage_id in sorted(stage_ids):
        info = tracker.getStageInfo(stage_id)
        if info is not None:
            stages.append(
                {
                    "stage_id": int(info.stageId),
                    "tasks": int(info.numTasks),
                    "completed_tasks": int(info.numCompletedTasks),
                    "failed_tasks": int(info.numFailedTasks),
                }
            )
    return {
        "spark_application_id": spark.sparkContext.applicationId,
        "spark_version": spark.version,
        "default_parallelism": spark.sparkContext.defaultParallelism,
        "shuffle_partitions": spark.conf.get("spark.sql.shuffle.partitions"),
        "stages": stages,
        "stage_count": len(stages),
        "task_count": sum(stage["tasks"] for stage in stages),
        "completed_task_count": sum(stage["completed_tasks"] for stage in stages),
        "failed_task_count": sum(stage["failed_tasks"] for stage in stages),
    }


def benchmark_size(
    spark: SparkSession,
    all_gps: DataFrame,
    catchments: DataFrame,
    point_count: int,
    partitions: int,
) -> dict[str, Any]:
    """Run and reconcile one partitioned point-in-polygon join."""
    group_id = f"geopulse-spatial-benchmark-{point_count}"
    spark.sparkContext.setJobGroup(
        group_id,
        f"GeoPulse Sedona benchmark for {point_count:,} points",
        interruptOnCancel=True,
    )
    gps = all_gps.filter(col("benchmark_id") < point_count).repartition(partitions)
    actual_count = gps.count()
    if actual_count != point_count:
        raise RuntimeError(
            f"Expected {point_count:,} input points, found {actual_count:,}."
        )

    started = time.perf_counter()
    matches = (
        gps.alias("gps")
        .join(
            broadcast(catchments).alias("store"),
            expr("ST_Intersects(store.catchment_geometry, gps.geometry)"),
            "inner",
        )
        .select(
            col("gps.DeviceID"),
            col("gps.Timestamp"),
            col("store.StoreID"),
            col("store.StoreName"),
        )
    )

    point_match_counts = matches.groupBy(*PING_KEY).agg(
        count(lit(1)).alias("store_match_count")
    )
    summary = point_match_counts.agg(
        count(lit(1)).alias("matched_points"),
        coalesce(spark_sum("store_match_count"), lit(0)).alias("total_matches"),
        coalesce(
            spark_sum(when(col("store_match_count") > 1, 1).otherwise(0)),
            lit(0),
        ).alias("overlapping_points"),
    ).first()
    if summary is None:
        raise RuntimeError("Spark returned no spatial join summary.")

    matched_points = int(summary["matched_points"])
    total_matches = int(summary["total_matches"])
    overlapping_points = int(summary["overlapping_points"])
    unmatched_points = actual_count - matched_points
    unmatched_check = (
        gps.alias("gps")
        .join(
            catchments.alias("store"),
            expr("ST_Intersects(store.catchment_geometry, gps.geometry)"),
            "left_anti",
        )
        .count()
    )
    if unmatched_check != unmatched_points:
        raise RuntimeError(
            "Unmatched counts do not reconcile: "
            f"left-anti={unmatched_check:,}, total-minus-matched={unmatched_points:,}."
        )

    store_counts = (
        catchments.select("StoreID", "StoreName")
        .join(
            matches.groupBy("StoreID", "StoreName")
            .agg(count(lit(1)).alias("matched_pings")),
            ["StoreID", "StoreName"],
            "left",
        )
        .fillna({"matched_pings": 0})
        .orderBy("StoreID")
        .collect()
    )
    elapsed_seconds = time.perf_counter() - started
    spark_metrics = collect_spark_metrics(spark, group_id)
    spark.sparkContext.clearJobGroup()

    return {
        "input_points": actual_count,
        "input_partitions": gps.rdd.getNumPartitions(),
        "catchment_partitions": catchments.rdd.getNumPartitions(),
        "matched_points": matched_points,
        "unmatched_points": unmatched_points,
        "total_point_store_matches": total_matches,
        "points_matching_multiple_stores": overlapping_points,
        "extra_matches_from_overlapping_catchments": total_matches - matched_points,
        "unmatched_left_anti_check": unmatched_check,
        "execution_seconds": round(elapsed_seconds, 3),
        "points_per_second": round(actual_count / elapsed_seconds, 2),
        "store_counts": [
            {
                "store_id": row["StoreID"],
                "store_name": row["StoreName"],
                "matched_pings": int(row["matched_pings"]),
            }
            for row in store_counts
        ],
        **spark_metrics,
    }


def write_results(path: Path, results: dict[str, Any]) -> None:
    """Write benchmark summaries without touching source or production outputs."""
    with path.open("w", encoding="utf-8") as result_file:
        json.dump(results, result_file, indent=2)
        result_file.write("\n")


def main() -> None:
    """Generate one isolated dataset and run increasing Sedona join sizes."""
    parser = argparse.ArgumentParser(
        description="Generate and benchmark synthetic GPS points with Sedona."
    )
    parser.add_argument("--points", type=int, default=DEFAULT_POINTS)
    parser.add_argument("--sizes", type=parse_sizes, default=DEFAULT_SIZES)
    parser.add_argument(
        "--partitions",
        type=int,
        default=max(4, min(16, os.cpu_count() or 4)),
    )
    arguments = parser.parse_args()
    if arguments.points < 1 or arguments.partitions < 1:
        parser.error("--points and --partitions must be positive.")
    if arguments.points < max(arguments.sizes):
        parser.error("--points must be at least the largest requested --sizes value.")

    run_id = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + uuid.uuid4().hex[:8]
    )
    run_directory = OUTPUT_ROOT / run_id
    run_directory.mkdir(parents=True, exist_ok=False)
    dataset_path = run_directory / "synthetic_gps_points"
    results_path = run_directory / "results.json"
    results: dict[str, Any] = {
        "status": "running",
        "run_id": run_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_path": str(dataset_path),
        "dataset_points": arguments.points,
        "dataset_format": "CSV, one file per 100,000-point generation batch",
        "benchmark_sizes": list(arguments.sizes),
        "partitions": arguments.partitions,
        "spark_runtime_initialized": False,
        "coordinate_bounds": {
            "latitude": list(LATITUDE_BOUNDS),
            "longitude": list(LONGITUDE_BOUNDS),
        },
        "coordinate_reference_system": "EPSG:4326",
        "catchment_buffer_meters": 500,
        "spatial_predicate": "ST_Intersects(catchment_polygon, gps_point)",
        "results": [],
    }
    write_results(results_path, results)

    spark: SparkSession | None = None
    memory_monitor = ProcessTreeMemoryMonitor()
    try:
        memory_monitor.start()
        generation_started = time.perf_counter()
        batch_count = create_benchmark_dataset(dataset_path, arguments.points)
        results["dataset_generation_seconds"] = round(
            time.perf_counter() - generation_started, 3
        )
        results["dataset_file_count"] = batch_count
        results["dataset_bytes"] = sum(
            path.stat().st_size for path in dataset_path.glob("part-*.csv")
        )
        write_results(results_path, results)
        spark = create_sedona_session(
            "GeoPulse-Spatial-Benchmark",
            shuffle_partitions=arguments.partitions,
        )
        SedonaContext.create(spark)
        results["spark_runtime_initialized"] = True
        write_results(results_path, results)

        store_file, store_schema = DATASETS["store_locations"]
        stores = read_dataset(spark, store_file, store_schema)
        catchments = build_catchments(stores)
        catchment_rows = validate_catchments(catchments)
        if len(catchment_rows) != 12:
            raise RuntimeError(
                f"Expected 12 validated store catchments, found {len(catchment_rows)}."
            )

        all_gps = validate_benchmark_dataset(spark, dataset_path, arguments.points)
        results["validated_catchments"] = len(catchment_rows)
        results["results"] = []

        for point_count in arguments.sizes:
            result = benchmark_size(
                spark,
                all_gps,
                catchments,
                point_count,
                arguments.partitions,
            )
            result["sampled_process_tree_peak_rss_bytes"] = (
                memory_monitor.peak_rss_bytes
            )
            result["sampled_process_tree_peak_process_count"] = (
                memory_monitor.peak_process_count
            )
            results["results"].append(result)
            write_results(results_path, results)
            print(
                f"{point_count:,} points: "
                f"{result['matched_points']:,} matched, "
                f"{result['unmatched_points']:,} unmatched, "
                f"{result['points_matching_multiple_stores']:,} overlapping; "
                f"{result['execution_seconds']:.3f}s"
            )

        memory_monitor.stop()
        results["status"] = "completed"
        results["sampled_process_tree_peak_rss_bytes"] = (
            memory_monitor.peak_rss_bytes
        )
        results["sampled_process_tree_peak_process_count"] = (
            memory_monitor.peak_process_count
        )
        write_results(results_path, results)
        print(f"Benchmark dataset: {dataset_path}")
        print(f"Benchmark results: {results_path}")
    except Exception as error:
        results["status"] = "failed"
        results["sampled_process_tree_peak_rss_bytes"] = (
            memory_monitor.peak_rss_bytes
        )
        results["sampled_process_tree_peak_process_count"] = (
            memory_monitor.peak_process_count
        )
        results["error"] = {
            "type": type(error).__name__,
            "message": str(error),
        }
        write_results(results_path, results)
        raise
    finally:
        memory_monitor.stop()
        if spark is not None:
            spark.stop()


if __name__ == "__main__":
    main()
