# GeoPulse Final Project Report

**Project:** GeoPulse - Hyper-Local Retail Mobility Analytics  
**Report date:** 2026-12-11  
**Data scope:** Existing synthetic, anonymized Pune mobility dataset

## 1. Introduction

GeoPulse is an internship project that brings together data validation,
geospatial processing, warehouse analytics, workflow orchestration, a read-only
API, and an interactive map. It is intended to demonstrate how location
records can be transformed into local retail footfall and visitor-overlap
views.

The project data is synthetic. It does not describe real customers, visits, or
sales.

## 2. Problem statement

Retail mobility records are difficult to use without reliable validation,
spatial matching, aggregation, and visualization. Teams also need to
distinguish simple shared visitation from sales cannibalization. GeoPulse
provides a reproducible pipeline for examining where synthetic GPS pings fall
relative to store catchments and how activity varies by hour.

## 3. Project objectives

- Preserve the existing source datasets while validating their quality.
- Load raw sources into Snowflake using rerunnable keyed merges.
- Build and spatially match 500-meter store catchments using PySpark/Sedona.
- Create hourly footfall, unique-visitor, and store-pair overlap models with
  dbt.
- Aggregate activity into H3 cells and validate counts against the source.
- Orchestrate the workflows through an Airflow DAG.
- Serve analytics and local H3 files through a read-only API.
- Explore traffic using React and Kepler.gl, including a 24-hour timeline.

## 4. Proposed solution

The project uses the existing CSVs as sources. Python/Pandas validates those
files and supports the Snowflake loader. PySpark/Sedona prepares local spatial
data, catchments, and GPS-to-store matches. Snowflake and dbt provide
warehouse-backed store footfall and overlap models. A separate local H3
processor aggregates the original GPS rows for cell-level visualization.
Airflow coordinates the existing jobs, and a Flask API serves the dbt marts
and local H3 GeoJSON to the React/Kepler.gl dashboard.

The Sedona spatial-join output is not currently a dbt model input. The dbt
hourly model independently uses Snowflake `GEOGRAPHY` and `ST_DWITHIN`.

See [PROJECT_ARCHITECTURE.md](./PROJECT_ARCHITECTURE.md) for the architecture
diagram and component details.

## 5. Dataset description

| Dataset | Verified local size | Description |
|---|---:|---|
| `data/gps_pings.csv` | 100,000 rows, 10,000 device IDs | Synthetic GPS observations with coordinates, timestamps, and location type |
| `data/store_locations.csv` | 12 rows | Simulated retail store identifiers, names, and coordinates |
| `data/commercial_zones.csv` | 8 rows | Simulated commercial-zone coordinates and radii |

Timestamps represent Pune local wall time (`Asia/Kolkata`). The source
datasets were not regenerated for this report.

## 6. Data processing methodology

1. Validate source schemas, required columns, missing values, coordinates,
   timestamp format, duplicate GPS records, duplicate device/timestamp keys,
   and expected store/zone counts.
2. Load existing CSVs to Snowflake raw tables with keyed `MERGE` statements
   when authorized Snowflake access is configured.
3. Use PySpark/Sedona to create spatial Parquet data, project store points to
   UTM zone 43N, construct 500-meter buffers, and join points to catchments.
4. Build Snowflake/dbt models for hourly footfall and visitor overlap.
5. Aggregate GPS rows independently into H3 cell/time buckets and reconcile
   generated counts with the source.
6. Serve Snowflake marts and local H3 files through Flask for the dashboard.

## 7. Geospatial analysis

The catchment script defines a 500-meter buffer around each store in projected
UTM zone 43N and exports WGS84 GeoJSON. The Sedona join uses
`ST_Intersects`, including points on a catchment boundary. Overlapping
catchments may cause one ping to match multiple stores.

The Snowflake/dbt footfall model uses `ST_DWITHIN` on Snowflake `GEOGRAPHY`
with a 500-meter threshold. Since the Snowflake great-circle distance and the
Sedona projected planar buffer are different methods, pings near the boundary
can differ.

The implementation exists, but a successful Spark/Sedona execution was not
verified on this Windows host because Hadoop `winutils.exe` is missing.

## 8. Cannibalization and visitor-overlap analysis

The dbt models deduplicate devices by store, date, and time period. Pairwise
overlap is shared devices divided by each store's own unique visitor count;
Jaccard similarity is also calculated. Morning is 07:00-10:59 and evening is
17:00-20:59 in the configured Pune local-time convention.

An independent local Python/Haversine calculation and SQLite SQL calculation
reported the same GPS/store match set for the 500-meter check. On the existing
synthetic dataset:

- 54,439 distinct GPS pings were within 500 meters of at least one store.
- The local store-match dataset contained 62,781 ping/store match rows. This
  is higher because a ping can be within multiple store catchments.
- 9,684 distinct devices appeared at more than one store during the day.
- 66 store pairs were evaluated; the pairwise sum of shared-device counts was
  62,970. Pairwise counts can count one device in multiple pairs.
- The maximum directional pair overlap was 92.248% for the independent local
  calculation.

These are local calculations on synthetic GPS and simulated store locations.
They are not dbt/Snowflake execution results and do not establish sales
cannibalization.

## 9. H3 hexagonal visualization

The local H3 processor uses resolution 8 and creates hourly, daily, and
all-period cell summaries from the existing GPS file. The resolution has an
average edge length of about 461 meters and average area of about 0.737 km2,
which provides a retail-scale display comparable in scale to the catchments.

The generated validation report records:

| H3 check | Actual result |
|---|---:|
| Source GPS rows | 100,000 |
| Distinct devices in source | 10,000 |
| Invalid coordinates | 0 |
| Missing/invalid H3 indexes | 0 |
| Duplicate device/timestamp records | 0 |
| Hourly H3 cell/time rows | 1,448 |
| Daily H3 cell rows | 87 |
| All-period H3 cell rows | 87 |
| Hourly, daily, and total ping counts | 100,000 each |
| Store-matched H3 source rows | 62,781 |

The generated hourly output covers all 24 hours for 2026-11-15. For hour 00,
the previously tested dashboard data contained 53 cells and 1,240 pings. The
sum of per-cell unique-device counts is not a globally deduplicated visitor
count. H3 outputs are local files and are not loaded into Snowflake or modeled
by dbt.

## 10. Airflow automation

`geopulse_daily_pipeline` is configured for 02:30 UTC daily, with catch-up
disabled, one active run, two retries with exponential backoff, task timeouts,
and sequential `all_success` dependencies. It runs source validation,
spatial preparation and matching, Snowflake loading, dbt and cannibalization
builds, H3 aggregation, and final quality checks. It does not run the GPS data
generator. The loader's keyed `MERGE` is intended to make source refreshes
idempotent.

The DAG structure and dependency configuration were inspected previously
using an Airflow test stub, and are documented in
[reports/week4_day2_completion.md](./reports/week4_day2_completion.md). This
is not an Airflow runtime execution. Airflow is not installed in the current
Windows workspace; task statuses, retries, failure behavior, and daily
scheduler operation have not been verified by a live run.

## 11. Dashboard and API

The Flask API exposes Snowflake-backed store, catchment, hourly footfall,
unique visitor, and overlap data. Separate H3 routes read local generated
GeoJSON. The React dashboard uses Kepler.gl for store/catchment/footfall/H3
layers and includes date/store/time filters, traffic threshold, H3 hourly
slider, Play/Pause/Reset controls, and overlap tables.

The Week 4 Day 4 report records browser interaction checks against the actual
local H3 output: 24 slider positions, playback, pause, reset, minimum-ping
filtering, and a store-matched H3 filter. Snowflake-backed locations and dbt
tables were not live; test-only local store/catchment responses were used for
those checks. No Mapbox token is configured, so a rendered external basemap is
not verified.

Three genuine screenshots were captured from the existing local Leaflet audit
dashboard and saved in [`screenshots/`](./screenshots/): the local overview,
store locations with rendered 500-meter circles, and hourly mobility. They
display the synthetic Haversine snapshot, not warehouse results, and are not
screenshots of the React/Kepler dashboard. Cannibalization, 3D H3,
24-hour React playback, and Airflow execution screenshots remain pending.

## 12. Testing and validation

Executed locally on 2026-12-11:

| Check | Result | Scope |
|---|---|---|
| `scripts/load_to_snowflake.py --validate-only` | **Passed** | Existing CSVs; 100,000 GPS rows, 10,000 devices, 12 stores, 8 zones; no missing values or duplicate GPS records |
| `python -m py_compile generate_gps_data.py` | **Passed** | Syntax only; generator was deliberately not run to preserve the existing datasets |
| `python -m unittest discover -s api\tests` | **Passed: 18 tests** | Flask response/filter behavior with mocked Snowflake query results |
| `python -m unittest discover -s scripts\tests` | **Passed: 4 tests** | H3 processor input validation |
| `npm run build` in `frontend/` | **Passed** | Vite production build; warnings remain for upstream dependencies and large output bundles |
| Existing H3 CSV reconciliation | **Passed** | Re-read current hourly, daily, and total CSVs; each reconciled to 100,000 pings |
| Previously recorded H3 independent reconciliation | **Passed** | Source-to-hour/day/total ping count reconciliation; details in Week 4 Day 3 report |
| Previously recorded local overlap SQL/Python comparison | **Passed** | Local synthetic Haversine match calculation |

Not verified in this environment:

- Snowflake connectivity, source load, warehouse table state, dbt
  compile/build/tests, or live API responses. No Snowflake account/user
  configuration is present.
- PySpark/Sedona runtime output. Windows Hadoop `winutils.exe` prerequisite
  is missing.
- Airflow scheduler or DAG execution. Airflow is not installed here.
- A Mapbox-backed Kepler basemap. `VITE_MAPBOX_TOKEN` is not configured.
- The full React/Kepler and Airflow screenshot set. Three genuine screenshots
  from the local Leaflet audit dashboard are available, but live React,
  warehouse, and Airflow captures remain pending.

## 13. Results and limitations

The local CSV validation, local H3 aggregation reconciliation, API unit tests,
H3 validation tests, frontend production build, and documented local overlap
comparison have passed. The project includes end-to-end integrations and
setup instructions, but the warehouse-backed and scheduled end-to-end
pipeline is not complete until it is run and verified with authorized
Snowflake credentials on a compatible Linux/WSL2 environment.

The frontend build succeeds but currently emits upstream module warnings and
large-chunk warnings. Its latest local build took approximately 3 minutes 32
seconds; this is a single environment-specific build observation, not an
optimized performance benchmark. No Spark execution time, warehouse query
latency, or application memory benchmark is claimed.

## 14. Future improvements

- Run the full DAG in a configured Linux/WSL2 or managed Airflow environment
  and record task statuses, retries, logs, and idempotent rerun evidence.
- Configure Snowflake and verify raw table counts, dbt tests, mart counts, and
  API responses against independent SQL/Python calculations.
- Validate the Sedona outputs and compare projected-buffer results with
  Snowflake distance results near catchment boundaries.
- Capture the remaining React/Kepler and Airflow screenshots after those live
  services and required map configuration are available.
- Review the Kepler dependency advisories and large bundle; evaluate
  dependency-safe code splitting before production use.
- Extend the H3 data date range and evaluate multiple H3 resolutions only
  when the source coverage and analytical requirements justify them.
- Treat visitor overlap as a hypothesis for further commercial analysis; add
  verified sales data and an appropriate causal design before making
  cannibalization claims.

## 15. Conclusion

GeoPulse demonstrates a practical architecture for validating and exploring
synthetic retail mobility data. Local validation and H3 results are
reproducible, and the dashboard/API code builds and passes its focused unit
tests. Snowflake, Sedona runtime, Airflow execution, and the complete live map
remain pending environment configuration and direct verification. Those
boundaries are retained in this report rather than represented as completed
results.

## Supporting documentation

- [Project architecture](./PROJECT_ARCHITECTURE.md)
- [README and setup commands](./README.md)
- [API setup and endpoints](./api/README.md)
- [Airflow setup and run instructions](./AIRFLOW.md)
- [Week 4 Day 2 Airflow status](./reports/week4_day2_completion.md)
- [Week 4 Day 3 H3 results](./reports/week4_day3_completion.md)
- [Week 4 Day 4 dashboard checks](./reports/week4_day4_completion.md)
- [Captured local dashboard screenshots](./screenshots/)
- [Documentation and screenshot checklist](./FINAL_DOCUMENTATION_CHECKLIST.md)
