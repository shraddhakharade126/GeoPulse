# GeoPulse Repository Instructions

## Permanent project rules

- Preserve existing working code and datasets.
- Do not regenerate `data/gps_pings.csv`, `data/store_locations.csv`, or
  `data/commercial_zones.csv` unless the user explicitly requests it.
- Reuse the existing Python, Snowflake, dbt, Spark/Sedona, Flask, Leaflet,
  React, and Kepler.gl architecture instead of creating duplicate systems.
- Dashboards and reports must use actual Snowflake or successfully processed
  local data. Never add or present hardcoded business metrics as live results.
- Never expose Snowflake credentials, passwords, Mapbox tokens, or other API
  keys in source code, logs, dashboards, or responses. Never commit `.env`
  files; use environment variables for configuration.
- Follow the existing naming conventions and configuration patterns in SQL,
  Python, JavaScript, dbt, and documentation.
- Add clear error handling and logging. Do not expose database or credential
  details to users or clients.
- Test every important implementation with the smallest relevant test, build,
  or live validation command. Fix failures before completion.
- Do not claim a feature works unless it was executed successfully and the
  result was verified. Label local synthetic checks separately from
  warehouse-backed results.
- Document important configuration values and exact setup, execution, validation,
  and test commands.
- Avoid unnecessary dependencies and duplicate files.
- Ask for approval before destructive operations, database or warehouse
  changes, overwriting datasets, or generating replacement GPS data.

## Required implementation workflow

For every implementation task:

1. **Inspect**: read relevant files and existing reports, logs, tests, and
   execution evidence.
2. **Plan**: identify reused components, approval boundaries, risks, and the
   smallest verification steps.
3. **Modify**: make precise changes without changing unrelated working code or
   source datasets.
4. **Execute**: run only the commands needed for implementation and verification.
5. **Test**: run targeted tests/builds and validate live or local results as
   applicable.
6. **Fix**: investigate failures and correct root causes.
7. **Document**: update directly relevant README/report/configuration content
   with commands and actual status.
