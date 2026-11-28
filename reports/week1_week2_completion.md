# GeoPulse Week 1 and Week 2 audit and completion status

**Audit date:** 2026-11-27  
**Status:** Local synthetic-data validation passed. Snowflake, Spark/Sedona,
spatial-output, and dbt execution remain pending required credentials,
prerequisite outputs, and a compatible Java runtime.

## Audit checklist

| Requirement | Status | Evidence / remaining work |
| --- | --- | --- |
| Synthetic GPS and reference data | Complete locally | Existing CSVs validated: 100,000 GPS pings, 10,000 devices, 12 unique stores, and 8 unique zones. |
| Missing, duplicate, timestamp, coordinate checks | Complete locally | Zero missing GPS values, zero full-row duplicates, zero duplicate device/timestamp keys, zero invalid timestamps; all 24 hours covered. |
| Realistic synthetic movement patterns | Implemented | Generator uses seeded, anonymized device IDs, Pune residential/office/transit/store-zone clusters, time-of-day activity probabilities, and bounded geographic jitter. Generator was not rerun. |
| Snowflake database, schema, tables, stage, file format | Implemented; account-side state unverified | Idempotent setup SQL exists. No `.env` or `SNOWFLAKE_ACCOUNT`; connection check fails before connecting. |
| Snowflake COPY/MERGE loading and geography | Implemented; not executed | Loader uses existing CSVs, `COPY INTO`, idempotent `MERGE`, and longitude-first `ST_MAKEPOINT`. Counts in Snowflake are unknown. |
| Snowflake count/geography validation | Implemented | Loader and SQL validation now check row counts, non-NULL geography, coordinate order/consistency, and Pune coordinate bounds. Not run against a warehouse. |
| PySpark/Apache Sedona and projected buffers | Implemented; outputs absent | PySpark 4.0.1 and Sedona 1.7.1 are installed. Java 25 is present; these scripts require Java 17 or 21. No Day 2/3 Parquet/GeoJSON outputs exist. |
| Sedona GPS-to-store join | Implemented; outputs absent | The Day 4 script validates CRS, preserves GPS fields, reports overlaps/unmatched counts, and writes Parquet/CSV/JSON. Required Day 2/3 inputs do not exist. |
| dbt/Snowflake models and tests | Implemented; local parse passed, warehouse execution pending | dbt parsed 4 models, 3 sources, and 32 tests with dbt-core 1.12.7/dbt-snowflake 1.12.5. Debug/test/build require account access. |
| Independent hourly-result comparison | Implemented; sample logic passed, warehouse comparison pending | `scripts/validate_hourly_footfall.py` independently re-aggregates intermediate matches with pandas and compares them with the dbt mart. A local repeated-device hourly test passed; live comparison needs Snowflake model outputs. |
| Dashboard | Preserved | Dashboard files were not changed during this audit. |

## Verified local source results

| Dataset | Rows | Unique IDs | Missing / duplicates |
| --- | ---: | ---: | --- |
| `gps_pings.csv` | 100,000 | 10,000 devices | 0 missing; 0 duplicate rows or device/timestamp keys |
| `store_locations.csv` | 12 | 12 StoreIDs | No missing values |
| `commercial_zones.csv` | 8 | 8 ZoneIDs | No missing values |

GPS timestamps parse as `%Y-%m-%d %H:%M:%S`, cover 2026-11-15 00:00:01
through 23:59:56, and include all 24 hours. GPS latitude ranges 18.496731 to
18.597246 and longitude 73.753871 to 73.943401, inside the configured Pune
bounds. The location-type and hourly distributions show the generator's
time-varying clustered sampling; they are synthetic, not real-person traces.

## Remaining-work checklist

1. Install/select a JDK 17 or 21 and set `JAVA_HOME`; Java 25 fails the local
   Spark context initialization.
2. Run Day 2 `scripts/prepare_spatial_data.py`, then Day 3
   `scripts/create_store_catchments.py`, then Day 4
   `scripts/join_gps_to_stores.py`. This creates the missing prerequisites and
   local outputs from the existing CSVs; no CSV regeneration is needed.
3. Configure an authorized Snowflake account in a local, ignored `.env` based
   on `.env.example`. No account values or credentials were available during
   this audit.
4. Run the Snowflake SQL setup scripts in Snowsight, then the Python loader,
   SQL validation, and connection check. Record the actual table counts and
   validation results here after successful execution.
5. Run dbt parse/debug/test/build and record actual Snowflake model/test
   results after configuring access.
6. Run `scripts/validate_hourly_footfall.py` after dbt build to compare the
   mart with the independent pandas aggregation.

No Snowflake counts, Sedona join counts, dbt outputs, or warehouse test results
are claimed as complete until those commands have run successfully.
