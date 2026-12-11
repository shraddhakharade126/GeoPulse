# Week 4 Day 4: Interactive Kepler.gl traffic map

**Status:** Frontend interaction and local H3 integration verified. Snowflake
backing services and the Mapbox basemap are not verified.  
**Validation date:** 2026-12-10

## Implementation

- Added `GET /api/h3/cells`, serving the whole-dataset hourly H3 GeoJSON from
  the existing Day 3 output, with date/hour filters. The existing
  store-matched `/api/hexagons` endpoint remains available.
- The React dashboard selects whole-dataset or store-matched H3 traffic,
  filters the loaded day by hour, and offers Play, Pause, Reset, and a
  minimum-pings filter. Store/date controls remain in place.
- The Kepler GeoJSON polygon layer uses the actual `total_pings` field for
  quantile color and linear 3D height. Non-polygon auto-created layers for the
  same H3 dataset are hidden so the boundary polygons are the displayed H3
  representation.
- Added selected-hour KPIs, selected-cell details, layer legend, and
  responsive controls. Snowflake settings remain server-side.

## Actual H3 data

The browser used the existing Day 3 output generated from the project GPS
dataset; no source files were regenerated.

| Check | Result |
| --- | ---: |
| Date in the hourly H3 output | 2026-11-15 |
| Hourly H3 features for the date | 1,448 |
| Populated hour buckets | 24 (00–23) |
| H3 resolution | 8 |
| Hour 00 cells / ping total | 53 / 1,240 |
| Hour 00 unique-device sum across cells | 1,240 |
| Store-matched check: Koregaon Park Market, hour 00 | 3 cells / 17 pings |

The unique-device KPI is a sum of per-cell distinct-device counts; it is not a
deduplicated total across cells.

## Executed validation

- Browser loaded actual `/api/h3/cells?date=2026-11-15` records. The API
  returned 1,448 hourly features; the rendered hour 00 KPIs showed 53 cells
  and 1,240 pings.
- Traversed all 24 slider positions (0 through 23).
- Playback advanced from 00:00; Pause held at the selected hour; Reset
  returned to 00:00.
- Setting the minimum pings threshold to 1,165 reduced visible hour 00 cells
  from 53 to 0; Reset restored all 53.
- Selecting **Store-matched pings** and **Koregaon Park Market** returned
  3 hour-00 cells and 17 pings from the existing processed H3 endpoint.
- The Kepler layer panel confirmed `total_pings` for both color (Quantile) and
  height (Linear), with the 3D height configuration enabled.
- Flask API tests: **18 passed**.
- `npm run build`: **passed**. Existing third-party bundling and large-chunk
  warnings remain.
- `git diff --check`: **passed**.

## Remaining limitations

- Snowflake account settings are absent in this workspace. The regular
  Snowflake-backed store, catchment, and dbt endpoints return HTTP 503; no
  live warehouse data was verified. Browser interaction checks used the actual
  local H3 output, with test-only local store/catchment responses for the
  other map layers.
- `VITE_MAPBOX_TOKEN` is not configured. Kepler confirms the H3 layer setup,
  but the external Mapbox style request fails and a basemap/fully rendered
  map cannot be claimed as verified.
- The project has only resolution 8 and one H3 date, so multi-resolution
  controls and comparisons across dates are not available in the data.
- The Day 3 report documents the remaining Airflow, Python H3 native-extension,
  and Snowflake/dbt integration limitations.
