# Week 4 Day 2: Complete Pipeline Automation

**Status:** DAG automation implemented; full execution is pending the Linux/WSL
Airflow environment and Snowflake configuration.  
**Audit date:** 2026-12-09

## Existing implementation reused

- `scripts/load_to_snowflake.py` validates the existing CSVs and refreshes the
  three Snowflake raw tables using keyed `MERGE` statements.
- `scripts/aggregate_h3_traffic.py` processes existing GPS rows into local H3
  hourly outputs. The generator is deliberately not called.
- `scripts/prepare_spatial_data.py`, `scripts/create_store_catchments.py`, and
  `scripts/join_gps_to_stores.py` perform the existing Spark/Sedona preparation,
  500-meter catchment construction, and spatial join.
- `scripts/run_dbt.py` builds dbt models; the cannibalization summary is selected
  separately and its dbt tests run with it.
- `scripts/validate_hourly_footfall.py` and
  `scripts/validate_overlap_analysis.py` provide the final warehouse-backed and
  independent local checks.

The DAG order is source validation, H3 processing, Sedona preparation,
catchments, spatial join, Snowflake raw refresh, dbt build, cannibalization
build, and final data quality. The DAG runs daily at 02:30 UTC, allows one
active run, retries failed tasks twice with exponential backoff, sets a timeout
for every task, and explicitly uses `all_success` dependencies. Bash errors
fail the task; Python output is unbuffered into Airflow logs.

The Snowflake loader's `MERGE` keys make reruns idempotent for the current
validated source data. The loader and dbt write to Snowflake when executed;
confirm the configured account, role, and schemas are authorized. Source CSVs
are only read and were not regenerated or modified during this work.

## Verification results

| Check | Result | Evidence / limitation |
| --- | --- | --- |
| Existing source CSV validation | **Passed locally** | `scripts/load_to_snowflake.py --validate-only`: 100,000 GPS rows, 10,000 devices, 12 stores, 8 zones; no missing values or duplicate GPS records. Elapsed time: 8.026 seconds. No Snowflake connection was attempted. |
| Changed Python syntax | **Passed** | `py_compile` passed for the DAG and dbt wrapper. |
| DAG definition and dependencies | **Passed structurally** | Loaded with an Airflow test stub; checked task order, daily schedule, retries, timeouts, strict shell behavior, task logging environment, Snowflake-load command, and absence of the GPS generator. This is not an Airflow runtime parse. |
| Diff whitespace check | **Passed** | `git diff --check`. |
| Airflow manual DAG run | **Pending / not run** | Airflow is not installed and the `airflow` command is unavailable in this Windows workspace. |
| PySpark/Sedona execution | **Pending / not run** | Java 21 is available; the Windows host lacks `winutils.exe`. Run in the documented Linux/WSL environment. |
| Snowflake connectivity and raw-table refresh | **Pending / not run** | No `.env` or Snowflake account/user/password environment values are configured. No warehouse changes were made. |
| dbt profile/build/tests | **Pending / not run** | `dbt/profiles.yml` reads credentials/settings from environment variables. A local parse attempt was blocked while loading `cygrpc`: `DLL load failed while importing cygrpc: An Application Control policy has blocked this file.` No live dbt command was verified. |
| Cannibalization model and final quality checks | **Pending / not run** | Require a successful Snowflake load and dbt build. |
| Airflow run duration and task-level error logs | **Unavailable** | The DAG has not run, so no task execution timings, task statuses, or Airflow logs exist. |
| Expected Snowflake table updates | **Not checked** | No warehouse connection was available. |

## Required before a full run

1. Follow [AIRFLOW.md](../AIRFLOW.md) to install Airflow and the project
   dependencies in separate Python 3.11 environments under Linux/WSL2.
2. Provide `GEOPULSE_PROJECT_ROOT`, `GEOPULSE_PYTHON_EXECUTABLE`, Java 17/21,
   and the required Snowflake environment values to the Airflow scheduler and
   task processes. Use an approved non-interactive authentication method for
   unattended runs.
3. Ensure the Snowflake database, raw schema, upload stage, CSV file format,
   role grants, and dbt target schemas exist and are authorized.
4. Test the read-only validation task, then manually trigger the full DAG once.
   The full run refreshes Snowflake raw tables using `MERGE`; authorize that
   operation before running it.
5. Inspect every task status and log, confirm raw and dbt table counts, and run
   the dbt/quality checks before calling the pipeline complete.
