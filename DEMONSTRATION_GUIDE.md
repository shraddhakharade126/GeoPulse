# GeoPulse Final Demonstration Guide

**Audience:** Internship reviewer  
**Suggested length:** 7-10 minutes  
**Data warning:** The included data is synthetic. Show screenshots or outputs
only with their local/test/warehouse status stated.

## Readiness before presenting

The current environment can demonstrate local source validation, H3
aggregates, and three screenshots from the legacy Leaflet local-audit
dashboard. It cannot run the complete Snowflake-to-Airflow pipeline:
Snowflake settings, Airflow, and a Mapbox token are absent, and the Windows
host lacks the documented Spark `winutils.exe` prerequisite.

The React/Kepler production build passed. Earlier browser checks exercised its
24-hour controls against actual local H3 output, but used test-only local
responses for Snowflake-backed store/catchment services. Do not describe that
as a current live warehouse demonstration.

## Demonstration sequence

### 1. Introduce GeoPulse

Explain the problem: explore where synthetic mobility pings fall around
simulated retail locations and how activity changes during a day. Clarify that
visitor overlap is not evidence of sales cannibalization.

### 2. Explain the synthetic GPS dataset

Show the three files under `data/`. The current local validation reports
100,000 GPS pings, 10,000 device IDs, 12 stores, and 8 commercial zones.
Emphasize that the source is fictional and has not been regenerated for this
submission.

Safe command:

```powershell
.\.venv\Scripts\python.exe scripts\load_to_snowflake.py --validate-only
```

Do not run `generate_gps_data.py` during the demonstration; it overwrites the
existing source CSVs.

### 3. Show Snowflake data storage

If the reviewer has authorized account access, show the existing raw tables
and verified counts from Snowsight. No such credentials are configured in the
current environment. Otherwise, show the SQL and loader code, and clearly say
that Snowflake storage/loading was not verified here. Do not show credentials
or suggest that the local validation-only command connected to Snowflake.

### 4. Explain PySpark/Sedona spatial processing

Walk through `prepare_spatial_data.py`, `create_store_catchments.py`, and
`join_gps_to_stores.py`. Explain Parquet preparation, EPSG:32643 projection,
500-meter buffers, and `ST_Intersects`. State that these scripts are
implemented but a successful run is pending the missing Windows Hadoop
utility; do not present generated Sedona results unless a compatible Linux or
WSL2 run has been completed.

### 5. Show 500-meter store catchment areas

The saved
[local locations screenshot](./screenshots/geopulse-store-catchments-local.png)
shows 500-meter circles on the legacy Leaflet dashboard, based on the local
synthetic audit. These are rendered map circles, not proof that the separate
Sedona catchment polygons were generated or validated. Show GeoJSON polygons
only after a successful Sedona or authorized API run.

### 6. Explain dbt hourly foot-traffic analytics

Describe the staging/intermediate/mart structure and the Snowflake
`GEOGRAPHY`/`ST_DWITHIN` 500-meter match. The local screenshot
[shows hourly synthetic mobility](./screenshots/geopulse-mobility-local.png),
not a dbt warehouse result. State that live dbt build/tests require Snowflake
access and have not been completed in this environment.

### 7. Demonstrate cannibalization analysis

Explain device deduplication by store/date/time period and the directional
overlap formula. The local Python/SQLite comparison is independently
validated, but dbt/Snowflake execution is pending. Do not label shared
visitation as lost sales or causal cannibalization.

### 8. Show H3 hexagonal foot traffic

The existing local H3 files can be inspected under `output/h3/`. The current
CSV reconciliation reports 1,448 hourly rows, 87 daily rows, 87 total-cell
rows, and 100,000 pings in each aggregate grain. Explain that H3 is currently
local-file output, not a Snowflake table. A live 3D Kepler screenshot is not
available in this submission.

### 9. Demonstrate the 24-hour animation

The Week 4 Day 4 report records testing all 24 hours and Play/Pause/Reset
against the actual local H3 data. A current live React session is not
available because the Snowflake-backed bootstrap API has no configured
credentials and the Mapbox token is missing. Describe the recorded test and
mark the live demonstration pending; do not claim a running animation now.

### 10. Show Apache Airflow DAG automation

Show `dags/geopulse_pipeline_dag.py` and the setup in `AIRFLOW.md`. Point out
the 02:30 UTC schedule, sequential dependencies, two retries, timeouts, and
`catchup=False`. Airflow is not installed here and no DAG run/task status
screenshots exist. Do not present DAG structure inspection as a successful
execution.

### 11. Explain the business value

GeoPulse can help analysts investigate local activity, compare store
catchments, and identify patterns worth validating with commercial data. The
current results are synthetic and are not business recommendations. Real
location planning would require authorized real-world data, privacy controls,
verified store/sales context, and measured end-to-end performance.

## Supporting materials

- [Local overview screenshot](./screenshots/geopulse-overview-local.png)
- [Local store locations screenshot](./screenshots/geopulse-store-catchments-local.png)
- [Local hourly mobility screenshot](./screenshots/geopulse-mobility-local.png)
- [Presentation outline](./PRESENTATION_OUTLINE.md)
- [Final project report](./FINAL_PROJECT_REPORT.md)
- [Airflow run guide](./AIRFLOW.md)
