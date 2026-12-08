# GeoPulse Week 3 completion report

**Audit date:** 2026-12-06  
**Status:** Implementation added; warehouse-backed and live-map verification
remain pending Snowflake credentials and local Windows execution policy.

## Initial audit checklist

| Component | Audit result |
| --- | --- |
| Existing source data | Present: 100,000 synthetic GPS pings, 10,000 anonymized device IDs, 12 store locations and commercial zones. Existing CSVs were not regenerated or changed. |
| Existing dashboard | Present: responsive Leaflet dashboard with a local synthetic Haversine snapshot. Original `index.html`, `app.js`, and `styles.css` are preserved. |
| Existing dbt/Snowflake structure | Present: raw source declarations, GPS/store staging, 500-meter match model, hourly footfall mart, table/load SQL, and quality tests. |
| Existing store catchment/spatial outputs | Spark/Sedona scripts are present; generated Day 2/3/4 outputs are absent because Spark cannot start without the Windows Hadoop utility. The Week 3 API does not regenerate or overwrite them. |
| Cannibalization analysis | Missing at audit start; Week 3 dbt models and singular tests have now been added. |
| React + Kepler.gl | Missing at audit start; a separate Vite React application has now been added and its production bundle builds. |
| Secure Snowflake API | Missing at audit start; a read-only Flask API, role grants, input validation, and endpoint tests have now been added. |
| Snowflake access | Not configured: no root `.env` is present. Live warehouse state and credentials were not available. |

## Implemented

### Cannibalization/visitor overlap models

- Added `int_store_visitor_periods`, `mart_store_unique_visitors`,
  `mart_multi_store_visitors`, `mart_store_overlap`, and
  `mart_cannibalization_summary`.
- Each visitor is deduplicated at device/store/date/time-period grain, so
  repeated pings do not inflate unique visitors.
- Detailed overlap returns all store pairs for each available date/time
  period, including zero-overlap pairs. Directional overlap is shared devices
  divided by each store's distinct visitor count; Jaccard similarity is also
  provided.
- `MORNING` is 07:00–10:59 and `EVENING` is 17:00–20:59. The source
  `TIMESTAMP_NTZ` values are interpreted as Pune local wall time
  (`Asia/Kolkata`), without session-timezone conversion.
- The inclusive analysis date range is configurable using dbt vars
  `analysis_start_date` and `analysis_end_date`. Defaults encompass all
  available dates. The helper now forwards extra dbt CLI arguments.
- Tests cover visitor grain uniqueness, multi-store classification, overlap
  grain, pair uniqueness, and valid directional percentages/Jaccard bounds.
- Descriptions explicitly characterize the result as visitor overlap or
  potential cannibalization, not proof of sales cannibalization.

### React + Kepler.gl dashboard

- Added the independent `frontend/` application; the existing Leaflet
  dashboard was not replaced or edited.
- The app requests actual stores, catchments, hourly counts, unique visitor
  rows, and pairwise overlap from the API. It contains no sample analytics.
- Store/date/time filters refresh results; Kepler.gl provides layer controls,
  with responsive layout, chart, legend, and loading/error states.
- Store locations and 500-meter catchments are derived from Snowflake source
  geometry. Map footfall points are store/hour aggregates from the existing
  dbt hourly mart, not raw GPS ping coordinates.
- Build verified with `npm run build`. A public Mapbox token must be configured
  for the Kepler basemap; this token is not a Snowflake credential.

### API and Snowflake

- Added read-only endpoints for date coverage, store points, catchment
  GeoJSON, hourly footfall, unique visitors, daily overlaps, and configured
  analysis-window summary.
- Snowflake account settings are read only by the Python server from root
  `.env`/server environment. Dynamic identifiers are constrained, query values
  are parameterized, filters are validated, and server errors do not return
  database details to the browser.
- Added `snowflake/create_api_role.sql` for an administrator to configure a
  separate `GEOPULSE_READ_ONLY` role.
- Eight Flask endpoint/input tests pass with mocked query results. These tests
  validate response contracts and filters; they do not prove Snowflake
  connectivity or live data.

## Independent local overlap validation

The existing source CSVs were compared without regenerating or persisting
derived datasets. Python's vectorized Haversine matching and an independent
SQLite SQL query using a scalar Haversine function produced identical
ping/store match sets for the 500-meter threshold.

| Local-only check | Result |
| --- | ---: |
| Window | 2026-11-15, Pune local wall time |
| Matched ping/store rows | 62,781 |
| Distinct devices seen at multiple stores in the day | 9,684 |
| Store pairs evaluated | 66 |
| Pairs with at least one shared device | 66 |
| Sum of pairwise shared-device counts | 62,970 |
| Maximum directional percentage (either store denominator) | 92.248% |

Pairwise overlap sums can exceed the number of multi-store devices because one
device can contribute to multiple store pairs. These are independent local
expectations over synthetic data—not dbt/Snowflake results, real-world
visitation, or sales cannibalization claims.

The same comparison also validated each local time-period bucket. Visitor
counts below are device/store/date-period rows after deduplication; the
multi-store column counts distinct device IDs appearing at more than one store
in that period.

| Period | Device/store visitor rows | Multi-store devices | Pairs with overlap |
| --- | ---: | ---: | ---: |
| All day | 38,281 | 9,684 | 66 / 66 |
| Morning (07:00–10:59) | 12,150 | 3,583 | 65 / 66 |
| Evening (17:00–20:59) | 17,252 | 5,576 | 66 / 66 |
| Other | 21,895 | 7,062 | 66 / 66 |

## Verification and remaining work

| Validation | Result |
| --- | --- |
| API unit tests | Passed: 11 tests, mocked Snowflake query layer. |
| Python API syntax compilation | Passed. |
| React production build | Passed with Vite; the Kepler bundle is large and emitted package peer/deprecation warnings. |
| npm dependency advisory status | `npm install` reported 55 dependency advisories (2 low, 13 moderate, 34 high, 6 critical); these transitive/Kepler dependency advisories were not resolved or fully triaged. Review `npm audit` before deployment. |
| Independent spatial/overlap SQL comparison | Passed against existing local CSVs as described above. |
| dbt parse/compile/build/test | Not completed. Direct dbt execution was blocked by Windows Application Control rejecting the dbt executable and `cygrpc` native import. |
| Live Snowflake API endpoints | Not tested. No Snowflake account/user settings or root `.env` were configured. |
| Actual Snowflake map rendering/filter behavior | Not tested. Requires live dbt marts and a public Mapbox token. |
| Spark/Sedona catchments and spatial join | Still pending the existing Windows `winutils.exe` prerequisite; no generated output was changed. |

## Manual steps to complete the live integration

1. Set authorized Snowflake account/user values in the ignored root `.env`;
   keep passwords and tokens out of source control.
2. Run the existing Snowflake setup/loader as documented in the root README.
   Build dbt with the desired inclusive window, for example:

   ```powershell
   .\.venv\Scripts\python.exe scripts\run_dbt.py build --vars "{analysis_start_date: '2026-11-15', analysis_end_date: '2026-11-15'}"
   ```

3. Verify mart tables and tests in Snowflake. Run the authorized
   `snowflake/create_api_role.sql`, then grant `GEOPULSE_READ_ONLY` to the API
   user using your Snowflake account's approved role-management process.
4. Start `api\app.py`; in a second terminal configure `frontend\.env` from
   `frontend\.env.example`, add a public Mapbox token, run `npm install`, and
   start Vite. Never expose Snowflake environment values to the frontend.
5. Verify `/api/date-range`, `/api/stores`, `/api/catchments`,
   `/api/footfall/hourly`, `/api/visitors/unique`, `/api/overlap`, and
   `/api/overlap/summary` against the real warehouse, then exercise the map and
   date/store/time filters in the browser.
6. Retry dbt validation in an environment where the installed dbt CLI and
   Snowflake connector native libraries are permitted. Do not mark the
   warehouse-backed tasks complete until those commands pass.
7. Review and resolve the npm dependency advisories reported during install
   before production deployment; upgrades must be checked against Kepler.gl
   compatibility and the frontend production build.
