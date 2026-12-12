# GeoPulse Reviewer Questions and Answers

Use these short answers during an internship review. Results refer to the
synthetic local dataset unless explicitly identified as warehouse-backed.

## Data and architecture

### 1. Why did you use synthetic GPS data?

It lets us build and test the pipeline without collecting or exposing real
people's location histories. The data simulates Pune activity and must not be
presented as real customer behavior.

### 2. What is Snowflake?

Snowflake is a cloud data warehouse. GeoPulse's intended warehouse layer holds
raw source tables and dbt analytics tables; this environment did not have
Snowflake credentials for a live test.

### 3. What is Apache Spark?

Apache Spark is a distributed data-processing engine. PySpark is its Python
interface and is used here for spatial data preparation and joins.

### 4. What is Apache Sedona?

Apache Sedona extends Spark with spatial data types and operations such as
geometry creation, buffering, and spatial predicates.

### 5. What is a spatial join?

A spatial join matches records according to geometry relationships or
distances. Here, GPS points are tested against store catchment polygons.

### 6. Why use 500-meter catchments?

It is the project's selected local retail-analysis radius and is comparable
in scale to H3 resolution 8. It is an assumption for this demonstration, not
a universally correct business distance; a real deployment should validate
it for the use case.

### 7. How are the catchments generated?

The Sedona script projects store coordinates to UTM zone 43N, buffers them by
500 meters, then exports WGS84 GeoJSON. A successful Sedona runtime output is
still pending on this host.

### 8. Why can a ping match more than one store?

Store catchments can overlap. A GPS ping inside two catchments creates two
ping/store match rows, while a distinct-ping total counts that original point
once.

## Analytics

### 9. What is dbt?

dbt transforms warehouse data using version-controlled SQL models and tests.
GeoPulse uses it for staging, intermediate spatial matching, hourly footfall,
unique visitors, and store-pair overlap.

### 10. What is cannibalization?

Retail cannibalization usually means one store reduces sales that another
store would otherwise receive. GeoPulse measures visitor overlap only; it
does not establish sales loss or causation.

### 11. How is visitor overlap calculated?

Devices are deduplicated at store/date/time-period grain. For a pair of stores,
shared visitors are divided by each store's distinct visitor count to produce
two directional percentages. Jaccard similarity is also calculated as shared
visitors divided by the union of the two visitor sets.

### 12. How do you avoid counting repeated pings as repeat visitors?

The visitor models count a device once per store, date, and time period, even
if it produced multiple GPS pings there.

### 13. What is H3?

H3 is a hierarchical hexagonal spatial indexing system. GeoPulse assigns each
GPS point to a resolution-8 cell and aggregates pings by hour, day, and overall.

### 14. Why use hexagonal grids?

Hexagons provide consistent neighboring cells and are useful for aggregating
and displaying spatial activity. They do not remove location uncertainty or
make synthetic data representative.

### 15. What do the current H3 counts show?

The existing local H3 outputs contain 1,448 hourly cell/time rows, 87 daily
cell rows, and 87 all-period cells. Each grain reconciles to the 100,000 GPS
source rows. These are local results, not Snowflake results.

### 16. Why is the per-cell unique-device sum not the total unique visitors?

One device can appear in more than one H3 cell during the day. Adding the
cell-level distinct counts can count that device multiple times.

### 17. How are timestamps interpreted?

Source timestamps are synthetic Pune local wall-clock times
(`Asia/Kolkata`). The dbt conventions define morning as 07:00-10:59 and evening
as 17:00-20:59.

## Visualization and API

### 18. What is Kepler.gl?

Kepler.gl is a geospatial visualization framework. The React dashboard uses
it for map layers and configures H3 cell ping totals for color and 3D height.

### 19. How does the 24-hour slider work?

It filters the already-loaded H3 features to the selected hour. Play advances
through hours, Pause stops, and Reset returns to hour 00. It does not
interpolate or invent records.

### 20. Was the 24-hour dashboard tested?

The Week 4 Day 4 report records testing all 24 slider positions and playback
controls against actual local H3 output. Store/catchment API data in that
browser test was test-only; the current live Snowflake-backed dashboard is
not verified.

### 21. What does the Flask API serve?

It serves stores, catchments, hourly footfall, unique visitors, and overlap
from Snowflake/dbt, and it serves H3 GeoJSON from local generated files.
Current API unit tests mock Snowflake queries, so they do not prove live
warehouse connectivity.

### 22. Why is a Mapbox token mentioned?

Kepler.gl uses a public Mapbox access token for its external basemap. It is
browser-visible and is separate from Snowflake credentials. No token is
configured in this environment, so a rendered Mapbox basemap is not claimed.

## Operations, testing, and limitations

### 23. What is Apache Airflow?

Airflow is a workflow scheduler and orchestrator. GeoPulse defines a daily DAG
to run validation, spatial scripts, Snowflake loading, dbt builds, H3
aggregation, and quality checks.

### 24. Has the Airflow DAG run successfully?

No. Its structure and dependencies were inspected with a test stub, but
Airflow is not installed in this Windows workspace. There are no live task
statuses or execution logs to report.

### 25. How is data quality maintained?

The source validator checks schemas, missing values, coordinates, timestamps,
and duplicate GPS keys. H3 output is reconciled to source ping counts, and
dbt defines tests for model grain and valid values. Warehouse-backed dbt
tests still need a configured Snowflake run.

### 26. How can this project scale to millions of GPS records?

The architecture could use partitioned Parquet, date-based incremental
processing, Spark partition tuning, predicate pushdown, and warehouse
scaling. This is a proposed path, not a measured result: a successful
large-scale Sedona benchmark has not been recorded.

### 27. Are reruns idempotent?

The Snowflake loader uses keyed `MERGE` statements to avoid appending duplicate
source keys. Some local scripts replace their derived output folders/files.
An end-to-end Airflow rerun has not been executed to verify the whole system.

### 28. Why not run the GPS generator as part of the final verification?

It overwrites the existing GPS, store, and zone CSV files. The task requires
preserving those datasets, so the generator was syntax-checked but not
executed.

### 29. What is the current biggest limitation?

The end-to-end services are not configured here: there are no Snowflake
credentials, Airflow runtime, Mapbox token, or Windows Hadoop `winutils.exe`.
Therefore the full warehouse-to-dashboard pipeline cannot be claimed as
live-tested.

### 30. What is required before production use?

Configure authorized Snowflake access and secret handling, run Spark/Sedona
and Airflow on a supported environment, verify dbt and API outputs, provide
appropriate map configuration, review frontend dependencies, and test with
approved real data under privacy and governance controls.
