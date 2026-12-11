# GeoPulse Internship Presentation Outline

**Audience:** Internship review  
**Length:** 12 slides  
**Presentation note:** Describe all reported traffic as results from the
synthetic dataset. Do not present pending Snowflake/Airflow integrations as
live results.

## Slide 1 - GeoPulse

- Hyper-Local Retail Mobility Analytics
- Internship project: Data Associate L1
- Infotact Solutions
- Presenter name and review date

## Slide 2 - Problem statement

- Raw location records are difficult to interpret spatially.
- Retail teams need a view of nearby activity by store and time.
- Shared visits can be measured, but they do not prove sales cannibalization.

## Slide 3 - Project objectives

- Validate and preserve the existing source data.
- Process store catchments and nearby GPS pings.
- Summarize footfall and visitor overlap.
- Explore spatial patterns through an interactive map.
- Automate repeatable processing steps.

## Slide 4 - Proposed solution

- Validate CSV data with Python and Pandas.
- Use Snowflake/dbt for warehouse analytics.
- Use PySpark/Sedona for local spatial processing.
- Aggregate cell-level traffic with H3.
- Serve the results through Flask and React/Kepler.gl.
- Coordinate existing tasks through Airflow.

## Slide 5 - Technology stack

- Python, Pandas, NumPy
- Snowflake and dbt
- PySpark and Apache Sedona
- H3 and Apache Airflow
- Flask, React, Vite, Kepler.gl, Mapbox GL

## Slide 6 - Data generation and Snowflake

- Source data is synthetic and simulates Pune mobility.
- Existing source size: 100,000 GPS rows, 10,000 devices, 12 stores, 8 zones.
- Source validation checks schema, coordinates, timestamps, missing rows, and
  duplicates.
- Snowflake loader uses keyed `MERGE`; live warehouse execution is pending.

## Slide 7 - Spatial analysis with PySpark and Sedona

- Prepare data as spatial Parquet.
- Project store points to UTM zone 43N.
- Generate 500-meter catchments.
- Match GPS points to catchment polygons.
- Explain that Windows `winutils.exe` prevented a successful local Spark run.

## Slide 8 - dbt analytics and visitor overlap

- Stage raw sources and model hourly footfall.
- Deduplicate devices at store/date/time-period grain.
- Calculate shared visitors, directional overlap, and Jaccard similarity.
- Local SQL/Python checks are not Snowflake/dbt results.
- Overlap is not proof of sales cannibalization.

## Slide 9 - H3 and Kepler.gl visualization

- H3 resolution 8 aggregates source pings into hourly, daily, and total cells.
- Local outputs reconciled 100,000 pings across aggregate grains.
- Kepler.gl uses cell ping counts for color and 3D height.
- The 24-hour controls filter actual hourly records.
- Mapbox basemap and Snowflake layers still need configuration.

## Slide 10 - Airflow automation

- Daily DAG schedule: 02:30 UTC.
- Sequential dependencies, two retries, timeouts, no catch-up.
- Reuses existing scripts; it does not generate source GPS data.
- DAG structure was inspected; live Airflow execution remains pending.

## Slide 11 - Results and testing

- Local source validation passed.
- API tests: 18 passed; H3 validation tests: 4 passed.
- React/Kepler production build passed with upstream bundle warnings.
- Local H3 and overlap comparisons passed as documented.
- Snowflake, Sedona runtime, Airflow, and full live-map verification remain
  pending.

## Slide 12 - Conclusion and future scope

- GeoPulse connects validation, spatial workflows, analytics, and
  visualization.
- Complete live verification in configured Snowflake and Linux/WSL2 Airflow
  environments.
- Capture screenshots from the live dashboard and Airflow UI.
- Review frontend dependencies and optimize the large dashboard bundle.
- Explore verified sales data only before making commercial cannibalization
  claims.

## Suggested demo order

1. Show the data validation command and explain the synthetic dataset.
2. Show the architecture diagram and distinguish Snowflake/dbt from local H3.
3. If configured, show the live dashboard and Airflow task graph.
4. State unverified dependencies and limitations clearly.
