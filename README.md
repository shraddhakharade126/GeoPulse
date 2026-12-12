# GeoPulse: Hyper-Local Retail Mobility Analytics

GeoPulse is an internship project for exploring synthetic, anonymized mobility
data around retail stores. It combines local Python processing, Snowflake/dbt
analytics, PySpark/Sedona spatial workflows, Apache Airflow orchestration, a
read-only Flask API, and a React/Kepler.gl dashboard.

> **Data and verification note:** The included GPS data is synthetic and
> represents simulated Pune activity. Local H3 generation and frontend/API
> checks have been exercised. Snowflake-backed results, a full Sedona run on
> this Windows host, and an Airflow scheduler/DAG run are not verified here.
> See [FINAL_PROJECT_REPORT.md](./FINAL_PROJECT_REPORT.md) and the dated
> [implementation reports](./reports/) for evidence and limitations.

## Problem statement

Retail teams need to understand when and where anonymized devices appear near
stores, how foot traffic changes over a day, and which store catchments share
visitors. Raw location records are difficult to validate, aggregate, and
explore spatially. GeoPulse provides a reproducible pipeline and map-based
interface for analyzing these patterns. Visitor overlap is an indicator for
further investigation, not proof of sales cannibalization.

## Objectives and features

- Validate the existing GPS, store, and commercial-zone CSV files without
  regenerating them.
- Load raw sources into Snowflake with keyed, rerunnable `MERGE` operations.
- Prepare points, build 500-meter store catchments, and spatially match GPS
  records using PySpark and Apache Sedona.
- Model hourly footfall, unique visitors, store-pair overlap, and
  cannibalization summaries using dbt.
- Aggregate source GPS records into H3 resolution 8 hourly, daily, and
  all-period datasets with count reconciliation.
- Orchestrate the existing scripts and dbt tasks with a daily Airflow DAG.
- Serve read-only Snowflake marts and local H3 GeoJSON through Flask.
- Explore H3 traffic in React and Kepler.gl, including a 24-hour slider,
  playback controls, map layers, and traffic filters.
- Retain the original Leaflet dashboard and project datasets.

## Technology stack

| Area | Technologies |
|---|---|
| Data and validation | Python, Pandas, NumPy |
| Spatial processing | PySpark 4.0.1, Apache Sedona 1.8.1, GeoPandas |
| Warehouse | Snowflake Python Connector, Snowflake SQL |
| Analytics | dbt Core, dbt-snowflake |
| Orchestration | Apache Airflow 2.10.5 (separate Linux/WSL2 environment) |
| H3 processing | Python `h3` 4.x; existing `h3-js` fallback |
| API | Flask |
| Dashboard | React 18, Vite, Kepler.gl, Mapbox GL |

## Architecture

```mermaid
flowchart LR
    CSV["Existing GPS / store / zone CSVs"] --> VALIDATE["Python + Pandas validation"]
    VALIDATE --> LOAD["Snowflake RAW tables<br/>idempotent MERGE"]
    VALIDATE --> SPARK["PySpark + Sedona"]
    SPARK --> CATCH["500 m catchments"]
    CATCH --> JOIN["GPS-to-store spatial join"]
    LOAD --> DBT["dbt staging / intermediate / marts"]
    JOIN --> DBT
    DBT --> ANALYSIS["Footfall + visitor overlap"]
    VALIDATE --> H3["H3 resolution 8 aggregation"]
    AIRFLOW["Airflow daily DAG"] -. "orchestrates existing tasks" .-> VALIDATE
    AIRFLOW -.-> SPARK
    AIRFLOW -.-> LOAD
    AIRFLOW -.-> DBT
    AIRFLOW -.-> H3
    ANALYSIS --> API["Flask read-only API"]
    H3 --> API
    API --> DASH["React + Kepler.gl"]
```

See [PROJECT_ARCHITECTURE.md](./PROJECT_ARCHITECTURE.md) for the full data
flow, component responsibilities, and verification boundaries.

## Repository structure

```text
api/                 Flask API, endpoint tests, and API setup/reference
dags/                Daily Airflow pipeline definition
data/                Existing synthetic GPS, store, and zone CSV datasets
dbt/                 Snowflake sources, models, and data-quality tests
frontend/            React/Vite/Kepler.gl dashboard and H3 JS fallback
output/h3/           Generated local H3 files (ignored by Git)
reports/             Dated implementation and validation evidence
scripts/             Data validation, loading, spatial, H3, and dbt runners
snowflake/            SQL setup, loading, validation, and role scripts
AIRFLOW.md            Linux/WSL2 Airflow installation and run instructions
requirements.txt      Project Python dependencies
requirements-airflow.txt
                     Separate, pinned Airflow dependency
```

Generated artifacts such as `output/day2/`, `output/day3/`, `output/h3/`,
`outputs/`, `dbt/target/`, and `frontend/dist/` are not source datasets.
Do not delete or regenerate source CSVs as part of routine testing.

## Requirements

- Python 3.11 is recommended for the project and is required by the documented
  Airflow 2.10.5 setup.
- Java 17 or 21 for Spark/Sedona; Java 25 is not supported by the configured
  Spark version.
- Node.js 20 LTS (or a Vite 6-compatible Node release) and npm for the
  dashboard.
- A Snowflake account, authorized role, warehouse, database, schema, stage,
  and file format for warehouse-backed operations.
- A public Mapbox token for the Kepler.gl basemap. It is not a Snowflake
  credential and is browser-visible.
- Linux/WSL2 is recommended for Spark/Sedona and is required for the documented
  Airflow installation. This Windows workspace lacks Hadoop `winutils.exe`.

## Installation and configuration

From the repository root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` locally and provide the Snowflake account identifier and user.
`SNOWFLAKE_AUTHENTICATOR=externalbrowser` is the documented default. Set
optional role, warehouse, database, schema, API role, mart schema, and
`FRONTEND_ORIGINS` values as required by your account. For password
authentication, use an approved secret store or protected environment setting;
never commit `.env` or put Snowflake credentials in frontend `VITE_*` values.

The `.env.example` contains placeholders only. The API reads its configuration
on the server. `frontend/.env.example` contains the public
`VITE_MAPBOX_TOKEN` placeholder; copy it to `frontend/.env` only when a
basemap token is available.

## Run the data workflows

### 1. Validate source CSVs (local, read-only)

Run from the repository root:

```powershell
.\.venv\Scripts\python.exe scripts\load_to_snowflake.py --validate-only
```

This checks schemas, missing data, duplicate GPS records and device/timestamp
keys, timestamps, coordinate bounds, location types, and expected store/zone
counts. Validation-only mode does not connect to Snowflake.

### 2. PySpark/Sedona processing

Run the following from the repository root in Linux/WSL2 with Java 17 or 21
and the project Python environment:

```bash
python scripts/prepare_spatial_data.py
python scripts/create_store_catchments.py
python scripts/join_gps_to_stores.py
```

The preparation step writes Parquet under `output/day2/`; catchment creation
builds 500-meter buffers in projected UTM zone 43N and exports
`output/day3/store_catchments.geojson`; the join writes match files under
`outputs/`. These are generated outputs and can be replaced when their
individual scripts are rerun. They do not overwrite source CSVs. On Windows,
Spark may fail to start without a trusted compatible Hadoop
`HADOOP_HOME/bin/winutils.exe`; use Linux/WSL2 rather than downloading an
untrusted executable.

### 3. Snowflake setup and loading

In an authorized Snowsight worksheet, run the SQL setup scripts in this order:

1. `snowflake/create_database.sql`
2. `snowflake/create_tables.sql`
3. `snowflake/file_format.sql`

After configuring `.env`, test connectivity and load the existing source files:

```powershell
.\.venv\Scripts\python.exe scripts\test_snowflake_connection.py
.\.venv\Scripts\python.exe scripts\load_to_snowflake.py
```

The loader uses the existing internal stage and keyed `MERGE` statements to
make reruns idempotent for the source keys. It writes to Snowflake; run only
with the intended account and permissions. Do not combine a manual Snowsight
CSV upload with the Python loader for the same rows.

### 4. dbt models

The dbt profile is configured through environment variables. Run the wrapper
from the repository root so it can load `.env`:

```powershell
.\.venv\Scripts\python.exe scripts\run_dbt.py debug
.\.venv\Scripts\python.exe scripts\run_dbt.py parse
.\.venv\Scripts\python.exe scripts\run_dbt.py build
.\.venv\Scripts\python.exe scripts\validate_hourly_footfall.py
.\.venv\Scripts\python.exe scripts\validate_overlap_analysis.py
```

`build` writes configured dbt relations to Snowflake. Staging and intermediate
models feed hourly footfall and visitor-overlap marts. To limit the
cannibalization summary to a date window, pass for example:

```powershell
.\.venv\Scripts\python.exe scripts\run_dbt.py build --vars "{analysis_start_date: '2026-11-15', analysis_end_date: '2026-11-15'}"
```

### 5. H3 aggregation (local)

Run from the repository root to process the existing GPS CSV:

```powershell
.\.venv\Scripts\python.exe scripts\aggregate_h3_traffic.py
```

This writes hourly, daily, and all-period H3 CSV/GeoJSON files plus a
validation report under `output/h3/`. The processor validates coordinates,
timestamps, duplicate device/timestamp keys, H3 cell indexes, and aggregate
ping totals. On Windows only, if application-control policy blocks Python's
H3 native extension, the existing Node fallback can be used:

```powershell
node frontend\scripts\aggregate_h3_traffic.cjs
```

The fallback and Python implementation process the existing data; neither
regenerates GPS source files. H3 outputs are local files, not Snowflake/dbt
tables. The legacy store-filtered GeoJSON is also used by `/api/hexagons`.

## Airflow setup and execution

Airflow is intentionally separate from `requirements.txt` and is documented
for Linux/WSL2 with Python 3.11. The DAG
`geopulse_daily_pipeline` is scheduled at 02:30 UTC, disables catch-up, allows
one active run, and retries tasks twice. It validates sources, runs the
existing spatial steps, refreshes Snowflake raw tables, builds dbt models and
the cannibalization summary, aggregates local H3 files, and runs quality
checks. The DAG does not run the GPS generator.

Use the isolated environment, Snowflake access, and authorization described in
[AIRFLOW.md](./AIRFLOW.md). Before a full manual run, test the read-only source
validation task. A full DAG run writes to Snowflake and must be authorized.
The DAG and setup instructions exist, but an Airflow runtime execution is not
claimed for this Windows workspace.

## Backend API

The read-only Flask API serves store/catchment and dbt data from Snowflake,
plus local processed H3 GeoJSON. Start it from the repository root after
installing project requirements and configuring server-side Snowflake access:

```powershell
.\.venv\Scripts\python.exe api\app.py
```

The default local URL is `http://127.0.0.1:8000`. Endpoint details, query
filters, environment values, least-privilege role setup, and deployment
guidance are in [api/README.md](./api/README.md). Snowflake-backed routes will
return an unavailable response until the account and marts are configured.
The H3 routes read generated local GeoJSON and do not require Snowflake.

## React and Kepler.gl dashboard

With the API running, open a second terminal:

```powershell
Set-Location frontend
Copy-Item .env.example .env
npm ci
npm run dev
```

Set `VITE_MAPBOX_TOKEN` in `frontend/.env` for the external basemap. The
dashboard uses the API for stores, catchments, hourly footfall, visitor
overlap, and H3 features. Without a working Snowflake/API configuration, the
warehouse-backed dashboard cannot be presented as live. The H3 API can be
checked separately at `http://127.0.0.1:8000/api/h3/cells?date=2026-11-15`.
The slider selects actual hourly buckets; Play/Pause/Reset do not interpolate
or fabricate traffic.

## Testing

Run the local tests and frontend production build:

```powershell
.\.venv\Scripts\python.exe scripts\load_to_snowflake.py --validate-only
.\.venv\Scripts\python.exe -m unittest discover -s api\tests
.\.venv\Scripts\python.exe -m unittest discover -s scripts\tests
Set-Location frontend
npm ci
npm run build
```

These local checks do not prove Snowflake connectivity, warehouse dbt results,
Sedona execution, Airflow execution, or a token-backed basemap. Current
results and limitations are summarized in
[FINAL_PROJECT_REPORT.md](./FINAL_PROJECT_REPORT.md). For the internship
presentation plan, see [PRESENTATION_OUTLINE.md](./PRESENTATION_OUTLINE.md);
for deliverable readiness, see
[FINAL_DOCUMENTATION_CHECKLIST.md](./FINAL_DOCUMENTATION_CHECKLIST.md).

## Captured screenshots

The `screenshots/` folder contains three real captures from the existing
local Leaflet audit dashboard: the overview, locations with rendered 500-meter
circles, and local hourly mobility. They show synthetic local calculations,
not live Snowflake data. React/Kepler H3, animation, cannibalization, and
Airflow screenshots remain pending the configured services; see the
[screenshot checklist](./FINAL_DOCUMENTATION_CHECKLIST.md).

## Documentation and project information

- [Project architecture and Mermaid data-flow diagram](./PROJECT_ARCHITECTURE.md)
- [Final project report and verified results](./FINAL_PROJECT_REPORT.md)
- [Final submission verification and checklist](./FINAL_SUBMISSION_REPORT.md)
- [Live demonstration sequence](./DEMONSTRATION_GUIDE.md)
- [Reviewer questions and answers](./REVIEWER_QA.md)
- [API documentation](./api/README.md)
- [Airflow setup and operating guide](./AIRFLOW.md)
- [Dated implementation and validation reports](./reports/)

GeoPulse was prepared as a one-month Data Associate L1 internship project for
Infotact Solutions. Its included location dataset is fictional; outputs are
not real-world customer visits, sales, or proof of store cannibalization.
