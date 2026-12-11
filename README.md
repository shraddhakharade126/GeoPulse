# GeoPulse: Hyper-Local Retail Mobility Analytics

## 1. Project Overview

GeoPulse is a data analytics project designed to analyze local mobility patterns and retail activity to generate meaningful business insights.

The project focuses on understanding how people move within specific geographic areas, identifying high-traffic and low-traffic locations, and analyzing customer movement patterns around retail locations.

By collecting, cleaning, analyzing, and visualizing location-based data, GeoPulse aims to help businesses understand local customer activity and make better business decisions.

## 2. Problem Statement

Retail businesses need to understand where potential customers are located, how frequently people visit particular areas, and when specific locations experience higher activity.

Without proper data analysis, it can be difficult to identify suitable business locations, understand customer movement patterns, and recognize opportunities for business growth.

GeoPulse addresses this challenge through data analytics and interactive visualizations.

## 3. Project Objectives

- Collect relevant retail and mobility datasets.
- Clean and validate collected data.
- Analyze geographical and customer movement patterns.
- Identify high-activity and low-activity locations.
- Understand location-based trends and patterns.
- Create meaningful visualizations and interactive dashboards.
- Generate actionable insights to support retail business decisions.

## 4. Scope of the Project

The project covers the following areas:

1. **Data Collection:** Gather relevant datasets from different sources.
2. **Data Preprocessing:** Handle missing values, duplicate records, and inconsistent data.
3. **Exploratory Data Analysis:** Understand patterns, distributions, and trends.
4. **Geographical Analysis:** Analyze activity across different locations.
5. **Retail Mobility Analysis:** Study location-based activity and footfall patterns where data is available.
6. **Data Visualization:** Present findings through charts, graphs, and maps.
7. **Dashboard Development:** Build an interactive dashboard for exploring analytical results.
8. **Business Insights:** Generate findings that can support retail planning and decision-making.

## 5. Proposed Project Workflow

Data Collection
↓
Data Cleaning and Preprocessing
↓
Exploratory Data Analysis (EDA)
↓
Geographical and Mobility Analysis
↓
Data Visualization
↓
Interactive Dashboard Development
↓
Business Insights and Reporting

## 6. Technologies and Tools

The following tools are potential choices for implementation, subject to project requirements:

- Python – Data analysis and processing
- Pandas – Data manipulation
- NumPy – Numerical operations
- Matplotlib and Seaborn – Data visualization
- Jupyter Notebook – Exploratory data analysis
- Power BI – Interactive dashboard development
- SQL – Data querying and management
- Git and GitHub – Version control and project management

## 7. Expected Outcomes

- A cleaned and validated dataset.
- Exploratory data analysis results.
- Geographical and retail mobility insights.
- Meaningful charts and visualizations.
- An interactive analytical dashboard.
- A final project report and presentation.

## 8. Project Deliverables

- Source Code (if applicable)
- Project Documentation
- Project Report
- Presentation (PPT)
- Model Evaluation Results (if applicable)
- Final Project Demonstration (if applicable)

## 9. Project Information

| Detail | Information |
|---|---|
| Project Name | GeoPulse |
| Project Title | Hyper-Local Retail Mobility Analytics |
| Organization | Infotact Solutions |
| Internship Role | Data Associate L1 Intern |
| Domain | Data Analytics |
| Project Duration | 1 Month |
| Start Date | 10 November 2026 |
| End Date | 10 December 2026 |

## 10. Conclusion

GeoPulse aims to transform location-based retail and mobility data into useful analytical insights. By combining data processing, exploratory analysis, geographical visualization, and interactive dashboards, the project seeks to help businesses better understand local activity patterns and make informed decisions.

---

## 11. Initial Dashboard Design

The repository includes a responsive dashboard in `index.html` with values from
the independent local Haversine audit. On 15 November 2026, the calculation found
54,439 GPS pings within 500 m of at least one store, with Viman Nagar Square as
the busiest catchment (6,393 unique devices) and 18:00 as the peak matched hour
(4,654 pings). The map uses all 12 local store coordinates and 500 m catchment
circles. The report export downloads the corresponding verified local summary.

Open `index.html` in a browser with an internet connection to preview the map
and dashboard. Replace the sample values and markers with verified project data
before using the dashboard to make or communicate business decisions.
The sidebar switches between Overview, Locations, Mobility, and Reports views.
The selected view is reflected in the URL hash, so direct links and browser
Back/Forward navigation work as expected.

**Note:** The displayed footfall data comes from the synthetic GPS dataset. It
is a local independent calculation, not a Snowflake or dbt production result.

## Synthetic GPS data

The project includes a reproducible generator for fictional Pune mobility data.
It does not use real people's location data or external APIs. From the project
root, install the Python dependencies and run the script only when intentionally
regenerating the source datasets. Analytics pipelines read the existing files
and do not need the generator:

```powershell
python -m pip install -r requirements.txt
python generate_gps_data.py
```

In VS Code, open the project folder, select the Python interpreter you want to
use, and run those commands in the integrated terminal. The script creates the
`data` folder when needed and writes `gps_pings.csv`, `store_locations.csv`,
and `commercial_zones.csv` there. It generates 100,000 GPS pings for 10,000
devices for one simulated day and prints dataset validation summaries.
Running the generator overwrites all three current CSV files.

## Snowflake setup

The [Snowflake Week 1 guide](./snowflake/README.md) explains account access,
worksheet setup, table creation, loading, validation, and spatial SQL. Run
`snowflake/create_database.sql`, `snowflake/create_tables.sql`, and
`snowflake/file_format.sql` in your own Snowflake worksheet before running
`scripts/load_to_snowflake.py`. The Python loader has a local
`--validate-only` mode and does not regenerate the source CSVs.

Snowflake-side setup and query execution remain pending until run and verified
in the account. See [the Week 1 report](./reports/week1_progress.md) for the
actual local validation results and manual steps still required.

## Week 2 Day 2: Spark and Sedona preparation

The Day 2 pipeline reads the existing three CSVs, validates their headers,
Spark data types, row counts, and missing values, then saves them as Parquet
under `output/day2/`. GPS pings additionally receive a Sedona `geometry`
column. Point creation uses longitude as X and latitude as Y and checks those
coordinates before writing. The source CSVs and dashboard are not changed.
No buffers are created by this pipeline.

### Prerequisites

- Python 3.9 or later and Java 17 or 21. Spark 4.0 does not support Java 25;
  if your only installed Java is 25, install Temurin 21, then set `JAVA_HOME`
  to the installed JDK directory before starting the pipeline:

```powershell
winget install --id EclipseAdoptium.Temurin.21.JDK --exact
$env:JAVA_HOME = "C:\Program Files\Eclipse Adoptium\<installed-jdk-folder>"
$env:PATH = "$env:JAVA_HOME\bin;$env:PATH"
```

Replace `<installed-jdk-folder>` with the actual directory name created by the
installer. The script checks the selected Java version before starting Spark.
- From the project root, install the pinned PySpark/Sedona pair into the
  project's virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The pipeline fetches the matching Sedona JVM jar through Maven when Spark
starts, so Maven Central must be reachable the first time it runs.

### Run

```powershell
.\.venv\Scripts\python.exe scripts\prepare_spatial_data.py
```

The output folders are `output/day2/gps_pings/`,
`output/day2/store_locations/`, and `output/day2/commercial_zones/`.
Rerunning replaces only those three Day 2 Parquet folders. These generated
outputs are excluded from Git; rerun the pipeline to recreate them.

## Week 2 Day 3: Store catchments

Day 3 uses the prepared Day 2 GPS and store Parquet datasets. Run the Day 2
preparation command above first if those folders do not yet exist. The store
points are tagged EPSG:4326, transformed to UTM Zone 43N (EPSG:32643), buffered
by 500 meters in that projected CRS, and transformed back to EPSG:4326 for the
GeoJSON. Sedona validates the one-polygon-per-store count, validity, WGS84
SRID, boundary distance, and approximate circular area. The GPS Parquet is
loaded and checked as a prerequisite; this day does not perform spatial joins.

Run from the project root:

```powershell
.\.venv\Scripts\python.exe scripts\create_store_catchments.py
```

Outputs are `output/day3/store_catchments.geojson` (a WGS84 GeoJSON
FeatureCollection with all 12 stores) and
`output/day3/store_catchment_summary.csv` (store ID, name, and area in square
meters). No source CSVs or dashboard files are modified. This script uses the
GeoTools wrapper matching Sedona 1.8.1 for `ST_Transform`; Maven Central must
be reachable when Spark first resolves its JVM dependencies.

### Day 3 verification status

The source store CSV has 12 locations. The pipeline enforces one output
polygon per unique store, polygon validity, EPSG:4326 output SRID, buffer-edge
distance within 1 meter of 500 meters, and area within 2% of a 500-meter
circle. A run was attempted with Java 21 and the matching Sedona 1.8.1 /
GeoTools 33.1 artifacts. On this Windows host Spark then failed before creating
its context because `HADOOP_HOME/bin/winutils.exe` is unavailable; the Day 2
and Day 3 outputs therefore remain ungenerated. See the
[mid-project review](./reports/mid_project_review.md) for the recorded
limitation and next steps.

## Week 2 Day 4: GPS-to-store spatial join

This pipeline requires the existing Day 2 GPS Parquet
(`output/day2/gps_pings/`) and Day 3 GeoJSON
(`output/day3/store_catchments.geojson`). It fails with an explicit prerequisite
message if either is missing and does not regenerate pings or catchments.
GeoJSON catchments and Day 2 GPS points are tagged with EPSG:4326 before Sedona
evaluates `ST_Intersects`. Matching rows preserve the original GPS fields and add
store ID/name. The CSV represents the GPS geometry as WKT; Parquet preserves it
as a geometry column.

Run from the project root after completing and validating Day 2 and Day 3:

```powershell
.\.venv\Scripts\python.exe scripts\prepare_spatial_data.py
.\.venv\Scripts\python.exe scripts\create_store_catchments.py
.\.venv\Scripts\python.exe scripts\join_gps_to_stores.py
```

Day 2 and Day 3 commands are prerequisites only when their outputs are absent;
the Day 4 script itself never reruns them. Outputs are
`outputs/gps_store_matches.parquet/`, `outputs/gps_store_matches.csv`, and
`outputs/gps_store_matches_summary.json`. The summary includes total, matched,
and unmatched points; total match rows; points within multiple catchments;
and ping counts for all 12 stores. A ping may match multiple stores when
500-meter catchments overlap, so total match rows can exceed distinct matched
GPS points. `ST_Intersects` includes points on a polygon boundary.

### Day 4 verification status

The Day 4 pipeline and prerequisite checks are implemented, and its predicate
uses `ST_Intersects` so boundary points are included. No Sedona join counts are
claimed: the same Windows `winutils.exe` prerequisite prevents Spark startup.
The separate million-point benchmark dataset is retained under
`output/benchmarks/spatial_join/`; its results file records the failed Spark
initialization. See the [mid-project review](./reports/mid_project_review.md).

## Week 1 and Week 2 architecture and run order

The project keeps synthetic source CSVs unchanged in `data/`, uses Snowflake
`GEOPULSE_DB.RAW` for the raw tables, uses PySpark/Sedona for local spatial
preparation and catchment joins, and uses dbt/Snowflake for staging and hourly
store footfall:

1. Validate the existing source files locally.
2. Configure Java 17 or 21, then prepare Day 2 Parquet, Day 3 catchments, and
   Day 4 GPS/store matches in sequence.
3. Configure Snowflake access locally, create the database/schema/tables/stage,
   and run the idempotent CSV loader.
4. Run dbt to build the hourly mart from the Snowflake raw tables.

### Project folders

```text
data/                       Existing synthetic CSV source datasets
scripts/                    CSV loader, Sedona pipelines, dbt and validation runners
snowflake/                  Idempotent setup, load, and validation SQL
dbt/models/staging/         Raw-source cleanup views
dbt/models/intermediate/    500-meter GPS-to-store matches
dbt/models/marts/           Hourly store footfall table
dbt/tests/                  Source, key, relationship, and mart checks
reports/                    Day and completion status reports
output/day2/                Generated Spark Parquet inputs (ignored by Git)
output/day3/                Generated store catchments (ignored by Git)
outputs/                    Generated GPS/store join and validation outputs
```

### Snowflake and dbt setup

1. Install project dependencies, which include `dbt-snowflake`:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

2. Copy `.env.example` to `.env` and set your own `SNOWFLAKE_ACCOUNT` and
   `SNOWFLAKE_USER`. Prefer browser SSO. Keep the file private and never commit
   credentials. The dbt profile uses environment variables and does not
   contain account secrets.
3. In Snowsight, execute `snowflake/create_database.sql`,
   `snowflake/create_tables.sql`, and `snowflake/file_format.sql` in that
   order. Then run the connector test and idempotent loader:

```powershell
.\.venv\Scripts\python.exe scripts\test_snowflake_connection.py
.\.venv\Scripts\python.exe scripts\load_to_snowflake.py
```

4. The dbt project in `dbt/` defines raw sources, staging views,
   `int_store_gps_matches`, and the `fct_hourly_store_footfall` table. Execute
   dbt through the helper so it loads the ignored `.env` into the process:

```powershell
.\.venv\Scripts\python.exe scripts\run_dbt.py parse
.\.venv\Scripts\python.exe scripts\run_dbt.py debug
.\.venv\Scripts\python.exe scripts\run_dbt.py compile
.\.venv\Scripts\python.exe scripts\run_dbt.py test
.\.venv\Scripts\python.exe scripts\run_dbt.py build
.\.venv\Scripts\python.exe scripts\validate_hourly_footfall.py
```

The output schema defaults to `ANALYTICS`; dbt's custom `MARTS` model schema
resolves to `ANALYTICS_MARTS`. The final model uses `ST_DWITHIN` on Snowflake
`GEOGRAPHY` values with a 500-meter great-circle distance threshold. Sedona's
catchments use projected UTM 43N planar buffers, so rare pings very close to a
catchment edge can differ slightly between the two CRS/distance methods. A ping
may contribute to more than one store when catchments overlap.
`UNIQUE_VISITORS` is distinct by device
within each store/hour; it must not be summed across stores as a citywide
distinct count. Source timestamps are `TIMESTAMP_NTZ` synthetic Pune local
wall-clock values; hourly buckets retain that local time and do not apply a
session-timezone conversion. `validate_hourly_footfall.py` independently
re-aggregates the dbt intermediate match rows with pandas and compares every
hourly grain and count to the mart.

### Completion status

The source-data and local hourly-integrity audits passed. The benchmark input
contains one million synthetic points in separate CSV batches, but its Sedona
join did not start because this Windows host lacks `HADOOP_HOME/bin/winutils.exe`.
dbt parsing passed; `dbt debug` and live compile/build/test require the missing
Snowflake account/user configuration. These items are not marked complete.
See the [mid-project review](./reports/mid_project_review.md) for actual
results, caveats, commands, and required manual steps.

## Mid-project review (2026-11-29)

**Status: incomplete.** Existing Sedona and dbt implementations were audited,
but this Windows host could not start Spark without Hadoop's Windows utilities,
and no Snowflake account was configured. The dashboard and original CSVs remain
untouched. See the [detailed review](./reports/mid_project_review.md) for
evidence, findings, and limitations.

The separate benchmark generator created 1,000,000 synthetic GPS rows in ten
100,000-row CSV batches in 6.433 seconds. The Sedona join itself did not run:
Spark failed during context initialization because `HADOOP_HOME` and
`hadoop.home.dir` were unset and `winutils.exe` was unavailable. The recorded
383,610,880-byte process-tree peak covers generation/startup only, not a join.
No join counts, Spark execution metrics, or join peak-memory measurements are
available. Benchmark files are isolated under the ignored
`output/benchmarks/spatial_join/` directory.

To retry on Windows, use Java 17 or 21 and configure `HADOOP_HOME` to a trusted,
compatible Hadoop installation containing `bin\winutils.exe`; alternatively,
run the same commands in Linux/WSL. Do not fetch an untrusted executable. From
the project root, run:

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_spatial_join.py --points 1000000 --sizes 100000,500000,1000000 --partitions 8
```

Each run receives a unique output folder and refuses to overwrite an existing
benchmark dataset. Read its `results.json` for actual join counts, time,
process-tree RSS, and Spark stage/task metrics; failed Spark startup is recorded
there as well.

The dbt project parsed successfully (4 models, 3 sources, 32 discovered tests),
but no warehouse-backed debug, compile, build, or test completed. Configure
your own account/user values in the ignored `.env` using `.env.example`, then
run the dbt commands above. `externalbrowser` is the configured default
authenticator; never commit credentials. After a successful build, run
`scripts\validate_hourly_footfall.py` to compare the mart with an independent
aggregation of Snowflake intermediate rows.

The local Python audit is independent of both Sedona and Snowflake. It found
54,439 matched and 45,561 unmatched points in the existing 100,000-row source
using a Haversine 500-meter check; these are not benchmark or dbt counts. It
validated 287 hourly rows with no missing values, duplicate keys, or invalid
counts. One of 288 possible store-hour groups (`STORE008`, 02:00) had no
matching pings and is absent from the observed-row aggregation; it is not a
null count. For the simulated Pune-local day, the 17:00-20:59 window had
19,877 visitor-hours versus 13,758 in 07:00-10:59 (+44.48%). These
synthetic-data results are not claims about real-world traffic.

## Week 3: visitor overlap, Kepler.gl, and Snowflake API

The original Leaflet dashboard remains in the repository and is unchanged.
The new React application is isolated under `frontend/`; the read-only Flask
API is under `api/`. Neither application fabricates analytics: map and table
data are loaded from `RAW.STORE_LOCATIONS` and dbt-generated tables in
`ANALYTICS_MARTS`. Catchment polygons are returned as WGS84 GeoJSON by applying
Snowflake's 500-meter `ST_BUFFER` to the existing store GEOGRAPHY values; the
missing local Sedona GeoJSON is not regenerated or modified.

### Visitor-overlap dbt models

The new models deduplicate repeated pings at device/store/date/period grain:

- `int_store_visitor_periods` — inclusive configurable date range, local date,
  store and time-period visitor grain.
- `mart_store_unique_visitors` — daily visitors by store and `ALL_DAY`,
  `MORNING`, `EVENING`, or `OTHER` time period.
- `mart_multi_store_visitors` — anonymized device IDs observed at more than one
  store during the configured analysis window.
- `mart_store_overlap` — every store pair by date/time period, including
  zero-overlap pairs, visitor denominators, directional percentages and
  Jaccard similarity.
- `mart_cannibalization_summary` — unique visitors and pair overlap across the
  full configured date window, including the window boundaries.

Source `TIMESTAMP_NTZ` is treated as Pune local wall time (`Asia/Kolkata`);
morning is 07:00–10:59 and evening is 17:00–20:59. The inclusive window
defaults to all available source dates (`1900-01-01` through `2999-12-31`).
Pass explicit bounds to dbt to scope the analysis. These metrics measure
visitor overlap only and do not establish sales cannibalization.

```powershell
.\.venv\Scripts\python.exe scripts\run_dbt.py build --vars "{analysis_start_date: '2026-11-15', analysis_end_date: '2026-11-15'}"
```

The helper forwards additional arguments to dbt. `dbt build` includes model
tests; use `scripts\run_dbt.py test` to rerun tests separately after a
warehouse build.

### Start the new dashboard

1. Configure the root `.env` using `.env.example`; Snowflake credentials stay
   server-side. Complete the existing Snowflake/dbt setup and build the marts
   first.
2. An authorized Snowflake administrator should run
   `snowflake/create_api_role.sql` and grant `GEOPULSE_READ_ONLY` to the API
   service user. The API uses that least-privilege role by default; set
   `SNOWFLAKE_API_ROLE` if your role has a different approved name.
3. Start the API from the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe api\app.py
```

4. In a separate terminal, install and start the React app:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Set `VITE_MAPBOX_TOKEN` in `frontend/.env` to a public Mapbox access token for
Kepler.gl's basemap. It is a browser-visible map token, not a Snowflake
credential. Do not put Snowflake settings in any `VITE_*` variable. The date
filter initializes from the maximum date found in the hourly dbt mart; store,
time period and date filters query the API and refresh the map and tables.
Kepler.gl provides interactive layer visibility and legend controls.

API endpoints, environment settings, and deployment notes are documented in
[`api/README.md`](./api/README.md). Local endpoint tests and the React
production build can be run with:

```powershell
.\.venv\Scripts\python.exe -m unittest api.tests.test_app -v
cd frontend
npm run build
```

### Week 3 verification boundary

The new React bundle builds and API route/validation tests pass with mocked
Snowflake responses. An independent local Python-versus-SQL Haversine
calculation was run against the existing CSVs. No Snowflake account is
configured in this workspace, and Windows Application Control blocked the
local dbt executable/native connector import; dbt parse/compile/build/test and
live API/Kepler data checks are therefore still pending. See the
[Week 3 completion report](./reports/week3_completion.md) for the audit
checklist, exact local results, limitations, and manual completion steps.

## Week 4 Day 1: Apache Airflow orchestration

The existing Airflow DAG is `geopulse_daily_pipeline` in
[`dags/geopulse_pipeline_dag.py`](./dags/geopulse_pipeline_dag.py). It runs
daily at 02:30 UTC and reuses the project CSV validator, PySpark/Sedona
preparation, 500-meter catchments, spatial join, H3 aggregation, dbt models,
cannibalization summary, and quality checks. It does not regenerate the GPS
CSV files. After local processing, it refreshes Snowflake raw tables by calling
the existing idempotent CSV loader, then builds dbt models. Derived outputs are
rewritten by their existing scripts; raw source CSVs are not written.

Airflow requires Linux/WSL2 and is kept out of the main project dependency
set. Install and start it, configure the Linux Python executable and
Snowflake environment variables, provision the Snowflake stage/file format and
schemas, and confirm the configured identity is authorized to refresh raw data
and build the dbt target schemas. Follow the run/monitor instructions in
[`AIRFLOW.md`](./AIRFLOW.md). Airflow is not installed and Snowflake
connectivity has not been verified in this Windows workspace; the full DAG has
not been executed here. See the [Week 4 Day 2 execution report](./reports/week4_day2_completion.md)
for the checks that passed, exact blockers, and remaining run steps.

### Week 4 Day 3: H3 hexagonal traffic

The existing dependency declaration `h3>=4,<5` in `requirements.txt` is used
by [`scripts/aggregate_h3_traffic.py`](./scripts/aggregate_h3_traffic.py).
Resolution 8 (average edge length about 461 m; average area about 0.737 km²)
provides local retail-scale cells and is comparable to the existing 500-meter
store catchments. GPS timestamps are treated as Pune local wall time
(`Asia/Kolkata`), matching the existing project convention.

Run the processor from the project root:

```powershell
.\.venv\Scripts\python.exe scripts\aggregate_h3_traffic.py
```

The project interpreter uses Python `h3` when available. On Windows hosts where
application-control policy blocks its native extension, the processor falls
back to the already-installed frontend `h3-js` dependency:

```powershell
node frontend\scripts\aggregate_h3_traffic.cjs
```

Under `output/h3/`, the processor writes all-period, hourly, and daily cell
CSV/GeoJSON files (`h3_cell_{total,hourly,daily}_traffic.*`) and
`h3_validation_report.json`. Cell CSVs contain the H3 index, cell centroid,
hour/date fields, ping and unique-device counts, and polygon geometry. Hourly
timestamps are preserved as the local hour-start value. The legacy
`h3_hourly_traffic.geojson` remains store-radius-filtered for the current
`/api/hexagons` endpoint and dashboard. Validation rejects missing values,
invalid coordinates, duplicate device/timestamp records, invalid H3 indexes,
and any mismatch between source and aggregate ping totals.

The Airflow task runs after the Sedona spatial joins and dbt analytics, before
final checks. These new derived files are not currently loaded into Snowflake
or modeled by dbt; no warehouse table changes are performed by this task.
Executed local counts and any runtime limitations are recorded in the
[Week 4 Day 3 report](./reports/week4_day3_completion.md).

### Week 4 Day 4: Interactive Kepler.gl traffic map

The existing React/Kepler application now loads complete hourly H3 polygons
from `GET /api/h3/cells?date=YYYY-MM-DD`; selecting **Store-matched pings**
continues to use `GET /api/hexagons`. The Day 3 H3 results are read through
Flask and remain separate from Snowflake credentials. Store locations,
catchments, and existing hourly dbt summaries still use the current API.

The 00:00–23:00 slider filters the already-loaded hourly H3 records locally.
Play advances through the actual hour buckets, Pause stops, and Reset returns
to 00:00. Minimum pings per cell is derived from the returned H3 values.
Resolution 8 is the only resolution in the current dataset. The map uses
Kepler's extruded GeoJSON polygons with ping count controlling both color and
height; hover/click tooltips and the selected-cell panel expose the H3 index,
ping count, and cell-level unique devices. The unique-device KPI is explicitly
a sum of per-cell counts, since one device can appear in more than one cell.

The date controls keep the existing date-range API behavior; the H3 map uses
the selected **From** date. A Mapbox public token is still required for the
basemap. Snowflake/API credentials remain server-side. Run the existing
frontend build and API tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest api.tests.test_app -v
cd frontend
npm run build
```

The actual browser/API validation and any limits caused by local configuration
are recorded in the [Week 4 Day 4 report](./reports/week4_day4_completion.md).

