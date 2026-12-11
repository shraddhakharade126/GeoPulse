# GeoPulse Snowflake API

This read-only Flask API serves the existing Snowflake `RAW.STORE_LOCATIONS`
table and dbt models in `ANALYTICS_MARTS`. Snowflake account settings are read
only by the Python server from the ignored project-root `.env` file or server
environment; never add them to frontend variables.

## Run

From the project root, install the Python requirements and start the API:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe api\app.py
```

Set `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, and optional role, warehouse,
authenticator, database, and password in `.env`. The default authenticator is
`externalbrowser`. The API uses the least-privilege `GEOPULSE_READ_ONLY` role
by default, separately from dbt's role setting. An authorized administrator
can run `snowflake/create_api_role.sql` after creating the dbt tables, then
grant the role to the API service user through the account's approved process.
The development server reuses one Snowflake connection and serializes
warehouse queries rather than starting an SSO browser flow for every API
request. On a Snowflake connector error it closes the cached session, reports
the failed request, and reconnects on the next request.
The dbt mart schema defaults to `ANALYTICS_MARTS` and may be overridden with
`SNOWFLAKE_MARTS_SCHEMA`. Configure `FRONTEND_ORIGINS` as a
comma-separated allowlist when hosting the frontend outside the local Vite
development origin.

## Read-only endpoints

- `GET /api/date-range` — date coverage of the hourly mart.
- `GET /api/stores` — store coordinates from `RAW.STORE_LOCATIONS`.
- `GET /api/catchments` — 500-meter WGS84 GeoJSON buffers made from the same
  Snowflake store points.
- `GET /api/footfall/hourly?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD`
  — store/hour counts from `FCT_HOURLY_STORE_FOOTFALL`.
- `GET /api/visitors/unique` — daily unique visitors; accepts date, store, and
  `ALL_DAY`, `MORNING`, `EVENING`, or `OTHER` filters.
- `GET /api/overlap` — daily pairwise overlap; accepts the same filters.
- `GET /api/overlap/summary` — analysis-window pair summary from
  `MART_CANNIBALIZATION_SUMMARY`, including its inclusive start/end dates.
- `GET /api/cannibalization` — public-name alias for the filtered daily
  pairwise overlap endpoint.
- `GET /api/hexagons` — processed H3 GeoJSON with optional `date`, `hour`
  (`0`-`23`), and `store_id` filters. H3 resolution 8 aggregates use the
  existing GPS CSV and 500-meter store matching.
- `GET /api/h3/cells` — whole-dataset H3 GeoJSON from
  `output/h3/h3_cell_hourly_traffic.geojson`, with optional `date` and `hour`
  (`0`-`23`) filters. This endpoint reads locally generated Day 3 H3 results
  and does not connect to Snowflake.

The optional `store_id` and `time_period` query filters are validated and SQL
values are parameterized. Server errors are logged locally and returned without
database details. For deployment, run behind a production WSGI server and use
the platform's secret manager instead of a developer `.env` file.
