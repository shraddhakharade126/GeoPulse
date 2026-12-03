# GeoPulse Mid-Project Review

**Review date:** 2026-11-29  
**Status:** Incomplete — local dataset audits and dbt parsing passed, but the
Sedona benchmark join and Snowflake-backed dbt checks could not execute in the
available environment.

## Executive summary

The project already contains the core spatial and dbt implementations. The
existing flow builds 500-meter store catchments in projected UTM Zone 43N,
matches GPS points to stores with Sedona, and defines a dbt hourly footfall
mart. The mart SQL uses `COUNT(DISTINCT DEVICE_ID)` for hourly unique visitors
and `COUNT(*)` for GPS pings. These implementations were preserved rather than
recreated.

A separate dataset of 1,000,000 synthetic GPS points was generated and retained
without changing the original CSVs. The Sedona benchmark did not get past Spark
startup, so no benchmark join counts, join duration, Spark stage/task metrics,
or join peak memory are available. dbt parsed successfully, but account
configuration was absent, so warehouse debug, compile, build, tests, and the
Snowflake mart comparison remain unverified. This review is therefore not
marked complete.

## Existing implementation audit

| Component | Existing implementation | Audit result |
| --- | --- | --- |
| Store catchments | Store points are projected from EPSG:4326 to EPSG:32643, buffered by 500 meters, and transformed back for output. Validation checks polygon count, geometry validity, CRS, buffer distance, and area. | Correctly implements the requested planar 500-meter catchment in code. Catchment output generation was blocked by Spark startup. |
| PySpark/Sedona spatial join | GPS points and catchments use EPSG:4326; the join uses `ST_Intersects`, reports distinct matched/unmatched points and overlaps, and writes separate outputs. | Predicate and intended metrics were inspected. No production join executed in this environment. |
| Snowflake/dbt spatial model | `int_store_gps_matches` uses `ST_DWITHIN(..., 500)` against Snowflake `GEOGRAPHY`. | Existing model preserved. Snowflake execution was unavailable. Its great-circle distance can differ slightly from the projected Sedona polygon near the boundary. |
| Hourly dbt mart | `fct_hourly_store_footfall.sql` groups by store and local hour and computes `COUNT(DISTINCT DEVICE_ID)` and `COUNT(*)`. | Formula verified in SQL. Warehouse results could not be queried. |
| dbt tests | Project contains source, key, relationship, and hourly-grain checks. | dbt parse discovered 32 tests; no warehouse tests ran. |

## Spatial benchmark

### Dataset and execution

| Measurement | Actual result |
| --- | --- |
| Dataset | 1,000,000 deterministic synthetic points |
| Files and batching | 10 CSV files, 100,000 rows per generation batch |
| Dataset size | 88,735,718 bytes |
| Generation time | 6.433 seconds |
| Benchmark sizes configured | 100,000; 500,000; 1,000,000 |
| Spark partitions configured | 8 |
| Spatial predicate | `ST_Intersects(catchment_polygon, gps_point)` |
| Join execution time | Not measured; Spark context did not initialize |
| Matched/unmatched/overlapping benchmark points | Not measured; join did not execute |
| Peak process-tree RSS | 383,610,880 bytes (about 365.8 MiB) during data generation/startup attempt only; not a join measurement |
| Spark stage/task metrics | None; no Spark runtime was initialized |
| Memory error | None observed, but this does not demonstrate join memory safety because no join ran |

The benchmark dataset and failure record are separate from production data:

- Dataset: `output/benchmarks/spatial_join/20261129T154638Z-83786aeb/synthetic_gps_points/`
- Results: `output/benchmarks/spatial_join/20261129T154638Z-83786aeb/results.json`

The recorded startup failure states that both `HADOOP_HOME` and
`hadoop.home.dir` were unset and Hadoop's Windows `winutils.exe` was missing.
No 100k/500k/1M spatial join size completed. Therefore benchmark match counts
and join performance are explicitly unknown.

### How to rerun the spatial benchmark

1. Use Java 17 or 21. On Windows, configure `HADOOP_HOME` to a trusted,
   compatible Hadoop installation containing `bin\winutils.exe`, and make sure
   the Java and Hadoop environment variables are set in the same terminal.
   Alternatively, run the benchmark in Linux or WSL. Do not use an
   unverified executable.
2. From the repository root, run:

   ```powershell
   .\.venv\Scripts\python.exe scripts\benchmark_spatial_join.py --points 1000000 --sizes 100000,500000,1000000 --partitions 8
   ```

3. Inspect the new unique run folder under
   `output/benchmarks/spatial_join/`. A successful `results.json` contains
   per-size matched/unmatched/overlap counts, elapsed time, partition counts,
   sampled process-tree RSS, and Spark stages/tasks. Each run uses a unique
   folder; the generator refuses to overwrite a dataset.

## Source data and independent hourly audit

This section reports local calculations over the existing source CSVs, not a
Sedona benchmark or Snowflake/dbt result. The local script uses an independent
vectorized Haversine great-circle distance check at 500 meters; it is an
approximation to the Sedona projected polygon and Snowflake geography join and
may differ for points close to the boundary.

| Source integrity item | Result |
| --- | ---: |
| GPS pings | 100,000 |
| Unique devices | 10,000 |
| Stores | 12 |
| Missing GPS values | 0 |
| Duplicate GPS rows | 0 |
| Duplicate device/timestamp keys | 0 |
| Haversine matched GPS points | 54,439 |
| Haversine unmatched GPS points | 45,561 |
| Point-store matches | 62,781 |
| Points matching multiple stores | 8,342 |

The source timestamps are timezone-naive local wall-clock values for
`Asia/Kolkata`, covering 2026-11-15 00:00:01 through 23:59:56 and all 24 hours.
The dbt profile/model uses `TIMESTAMP_NTZ` local buckets, so the hourly query
does not convert the timestamps to another timezone.

The independently calculated hourly audit found 287 store-hour rows, with
zero missing aggregate values, duplicate store/date/hour keys, or invalid
counts. Of the 288 possible store-hour combinations (12 stores x 24 hours),
`STORE008` at 02:00 has no output row because no source point matched that
store's catchment in that hour; the group-by emits observed groups only. This
is an absent zero-activity group, not a null aggregate. Consumers needing a
complete grid would need to generate the store-hour scaffold and zero-fill it.
The Python aggregation uses per-hour device `nunique` for unique visitors and
row counts for total pings. It is not a comparison against the Snowflake mart;
`scripts/validate_hourly_footfall.py` could not connect because
`SNOWFLAKE_ACCOUNT` is unset.

### Morning and evening traffic

The windows are equal-width and defined in local `Asia/Kolkata` time:

- Morning: 07:00-10:59
- Evening: 17:00-20:59

| Local window | Sum of hourly unique-visitor counts | GPS pings |
| --- | ---: | ---: |
| Morning | 13,758 | 13,758 |
| Evening | 19,877 | 19,877 |

Evening visitor-hours were 44.48% higher than morning visitor-hours in this
simulated dataset. This reflects the provided synthetic day only and should not
be presented as real-world traffic evidence.

Top five stores by independently calculated daily unique visitors:

| Store | Daily unique visitors |
| --- | ---: |
| STORE012 — Viman Nagar Square | 6,393 |
| STORE011 — Seasons Market | 5,934 |
| STORE006 — Amanora Retail Park | 4,734 |
| STORE002 — Camp Central Shops | 4,300 |
| STORE010 — Baner High Street | 3,906 |

Peak hourly unique visitors for every store:

| Store | Peak local hour | Unique visitors in peak hour |
| --- | ---: | ---: |
| STORE001 — Koregaon Park Market | 19:00 | 344 |
| STORE002 — Camp Central Shops | 18:00 | 560 |
| STORE003 — FC Road Plaza | 19:00 | 217 |
| STORE004 — Deccan Square | 19:00 | 195 |
| STORE005 — Phoenix East Market | 18:00 | 436 |
| STORE006 — Amanora Retail Park | 09:00 | 681 |
| STORE007 — Westend Mall | 18:00 | 260 |
| STORE008 — Pavilion Market | 19:00 | 180 |
| STORE009 — Kothrud Arcade | 06:00 | 416 |
| STORE010 — Baner High Street | 13:00 | 584 |
| STORE011 — Seasons Market | 08:00 | 1,035 |
| STORE012 — Viman Nagar Square | 18:00 | 1,038 |

These are observed values from generated data, not evidence of actual store
traffic or a statistically validated real-world spike.

## dbt and Snowflake integrity

| Check | Result |
| --- | --- |
| `dbt parse` | Passed locally; 4 models, 3 sources, 32 tests discovered |
| `dbt debug` | Not passed; no real `SNOWFLAKE_ACCOUNT`/`SNOWFLAKE_USER` configured |
| `dbt compile` | Not verified against the warehouse; a valid Snowflake connection is unavailable |
| `dbt build` | Not run; runner correctly refused to proceed without Snowflake account/user settings |
| `dbt test` | Not run; runner correctly refused to proceed without Snowflake account/user settings |
| Snowflake hourly mart comparison | Not run; the independent validator failed before connection because `SNOWFLAKE_ACCOUNT` is unset |
| Aggregation SQL definitions | Verified statically: `COUNT(DISTINCT DEVICE_ID)` for unique visitors and `COUNT(*)` for total pings |

The dbt command helper now accepts `compile`; it still requires the user's real
Snowflake account configuration for commands other than `parse`. No
credentials were added or changed. Set values in the ignored `.env` file using
`.env.example`, preferably with the configured `externalbrowser`
authenticator, then run:

```powershell
Copy-Item .env.example .env
# Edit .env with your authorized Snowflake account and user.
.\.venv\Scripts\python.exe scripts\run_dbt.py debug
.\.venv\Scripts\python.exe scripts\run_dbt.py compile
.\.venv\Scripts\python.exe scripts\run_dbt.py build
.\.venv\Scripts\python.exe scripts\run_dbt.py test
.\.venv\Scripts\python.exe scripts\validate_hourly_footfall.py
```

The final validator re-aggregates Snowflake intermediate matches independently
and compares every store/date/hour key and both count columns to the mart. Keep
the actual command outputs and update this report only after those commands
complete successfully.

## Changes and preservation

- Changed the Sedona/GeoTools pair to 1.8.1/33.1 to match Spark 4.0.1 and Scala
  2.13; the previously pinned Sedona 1.7.1 artifact was unavailable at the
  required Spark/Scala coordinates.
- Added a partitioned, batch-writing benchmark that keeps synthetic inputs and
  results under `output/benchmarks/`, samples process-tree RSS, and records
  Spark stage/task metrics when Spark successfully starts.
- Added a local independent source/hourly audit and expanded the dbt runner to
  support `compile`.
- Updated the spatial predicate to `ST_Intersects`, so points on polygon
  boundaries are included.
- Original datasets in `data/` and the dashboard were not regenerated or
  modified. No Snowflake credentials were stored.

Python syntax checks passed for the changed Python scripts, and
`benchmark_spatial_join.py --help` completed. The separate runtime blockers
above remain unresolved; successful Spark or Snowflake execution is not
claimed.
