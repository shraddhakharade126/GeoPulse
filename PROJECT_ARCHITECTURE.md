# GeoPulse Project Architecture

## Overview

GeoPulse has two related but distinct processing paths: a Snowflake/dbt
analytics path for store-level marts and a local H3 path for cell-level map
traffic. PySpark/Sedona produces local spatial preparation, catchments, and
GPS-to-store matches. The existing dbt footfall model independently uses
Snowflake `GEOGRAPHY` and `ST_DWITHIN`; the Sedona match output is not currently
an input to the dbt models.

The Airflow DAG orchestrates these existing scripts in sequence. It does not
generate or replace GPS source data.

## Data-flow diagram

```mermaid
flowchart LR
    subgraph Sources["Existing source data"]
        GPS["data/gps_pings.csv"]
        STORES["data/store_locations.csv"]
        ZONES["data/commercial_zones.csv"]
    end

    subgraph Local["Local Python and spatial processing"]
        VALIDATE["Python + Pandas validation"]
        PREPARE["PySpark/Sedona preparation<br/>Parquet"]
        CATCHMENTS["500-meter store catchments<br/>UTM 43N buffer"]
        JOIN["Sedona GPS-to-store join"]
        H3["H3 resolution 8 aggregation<br/>hourly / daily / total"]
    end

    subgraph Warehouse["Snowflake analytics"]
        RAW["GEOPULSE_DB.RAW<br/>keyed MERGE load"]
        DBT["dbt staging and intermediate models"]
        MARTS["Hourly footfall and<br/>visitor-overlap marts"]
    end

    subgraph Serving["Serving and visualization"]
        API["Read-only Flask API"]
        REACT["React dashboard"]
        KEPLER["Kepler.gl map and timeline"]
    end

    GPS --> VALIDATE
    STORES --> VALIDATE
    ZONES --> VALIDATE
    VALIDATE --> PREPARE
    PREPARE --> CATCHMENTS
    CATCHMENTS --> JOIN
    GPS --> RAW
    STORES --> RAW
    ZONES --> RAW
    RAW --> DBT --> MARTS
    GPS --> H3

    subgraph Orchestration["Apache Airflow: geopulse_daily_pipeline"]
        DAG["Daily schedule, retries,<br/>timeouts, task dependencies"]
    end
    DAG -. "runs validation, spatial scripts, loader, dbt, H3, quality checks" .-> VALIDATE
    DAG -.-> PREPARE
    DAG -.-> CATCHMENTS
    DAG -.-> JOIN
    DAG -.-> RAW
    DAG -.-> DBT
    DAG -.-> H3

    MARTS --> API
    H3 --> API
    API --> REACT --> KEPLER
```

## Component responsibilities

### Source validation and Snowflake loading

`scripts/load_to_snowflake.py --validate-only` reads the three existing CSVs
with Pandas and checks required schemas, missing values, GPS duplicates,
device/timestamp keys, timestamps, coordinate ranges, location types, and
expected store and zone counts. This mode is local and read-only.

The normal loader uses the existing Snowflake stage and keyed `MERGE`
statements to refresh raw source tables. It is an authorized warehouse write;
it must not be described as executed until run against the intended Snowflake
account.

### PySpark and Sedona

`scripts/prepare_spatial_data.py` prepares the source data in Parquet and adds
point geometries. `scripts/create_store_catchments.py` transforms store
coordinates to UTM zone 43N (EPSG:32643), creates 500-meter buffers, and
exports WGS84 GeoJSON. `scripts/join_gps_to_stores.py` matches GPS points to
catchments with `ST_Intersects`.

These are local generated outputs under `output/day2/`, `output/day3/`, and
`outputs/`. They are a separate spatial processing path from dbt's Snowflake
distance model. The current Windows environment is missing
`HADOOP_HOME/bin/winutils.exe`, so a successful local Spark/Sedona run is not
claimed.

### Snowflake and dbt analytics

Raw GPS, store, and zone tables live in `GEOPULSE_DB.RAW`. dbt staging and
intermediate models feed the hourly store-footfall and visitor-overlap marts.
The Snowflake footfall matching logic uses `ST_DWITHIN` on Snowflake
`GEOGRAPHY` with a 500-meter distance. The Sedona catchments use a projected
planar buffer; small boundary differences are possible between the methods.

Visitor counts are deduplicated at device/store/date/period grain. Pairwise
overlap uses shared devices divided by each store's distinct visitor count;
the dbt summary also reports Jaccard similarity. These values describe
observed overlap in the synthetic source, not sales or causal cannibalization.

### H3 aggregation and API

`scripts/aggregate_h3_traffic.py` assigns every valid GPS coordinate to an
H3 resolution 8 cell and writes hourly, daily, and all-period CSV/GeoJSON
under `output/h3/`. The outputs contain ping counts, per-cell unique-device
counts, centroids, and cell polygons. The H3 path is local; it does not load an
H3 table into Snowflake or create a dbt H3 model.

The Flask API serves store, catchment, hourly, visitor, and overlap data from
Snowflake/dbt. Its `/api/h3/cells` and `/api/hexagons` routes read generated
local GeoJSON. Snowflake credentials remain on the server and are not passed
to the frontend.

### Airflow orchestration

`dags/geopulse_pipeline_dag.py` defines `geopulse_daily_pipeline`. It
orchestrates source validation, Sedona preparation/catchments/join, Snowflake
loading, dbt and cannibalization builds, H3 aggregation, and quality checks.
The DAG is configured for 02:30 UTC daily, no catch-up, one active run, two
retries, per-task timeouts, and sequential `all_success` dependencies.

Airflow uses a separate Linux/WSL2 Python 3.11 environment. The full DAG has
not been executed in this Windows workspace.

## Verified implementation and boundaries

- Existing source files: 100,000 GPS pings, 10,000 device IDs, 12 stores, and
  8 commercial zones. The local validation-only check passed with no missing
  values or duplicate GPS records.
- Local H3 output: 100,000 source pings reconcile to the hourly, daily, and
  total aggregates; the generated validation report found no invalid
  coordinates, invalid/missing H3 indexes, or duplicate device/timestamp
  records.
- API unit tests use mocked Snowflake query results; they validate response
  contracts, not warehouse connectivity.
- Dashboard production build succeeds. The existing Kepler bundle emits
  third-party and large-chunk warnings.
- Snowflake/dbt warehouse execution, Sedona execution on this Windows host,
  Airflow scheduler execution, and a Mapbox-backed basemap are not verified.

For exact validation dates and local results, see
[FINAL_PROJECT_REPORT.md](./FINAL_PROJECT_REPORT.md) and the dated files in
[`reports/`](./reports/).
