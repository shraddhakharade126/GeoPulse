# GeoPulse Apache Airflow

Airflow executes the existing GeoPulse scripts in a rerunnable daily pipeline.
Run Airflow in Linux or WSL; Apache Airflow is not officially supported natively
on Windows.

## Setup

Create a dedicated Airflow virtual environment and install the optional
dependency file:

```powershell
python -m venv .venv-airflow
.\.venv-airflow\Scripts\python.exe -m pip install -r requirements-airflow.txt
```

Configure project and Python paths as environment variables:

```text
GEOPULSE_PROJECT_ROOT=/path/to/GeoPulse
GEOPULSE_PYTHON_EXECUTABLE=/path/to/GeoPulse/.venv/bin/python
SNOWFLAKE_ACCOUNT=...
SNOWFLAKE_USER=...
SNOWFLAKE_AUTHENTICATOR=externalbrowser
SNOWFLAKE_ROLE=SYSADMIN
SNOWFLAKE_WAREHOUSE=GEOPULSE_WH
SNOWFLAKE_DATABASE=GEOPULSE_DB
SNOWFLAKE_SCHEMA=RAW
DBT_SCHEMA=ANALYTICS
```

For a local Docker or WSL deployment, set `AIRFLOW_HOME` to a persistent
directory and add the GeoPulse repository to the `PYTHONPATH` or Airflow
`dags_folder`.

```powershell
$env:AIRFLOW_HOME="$PWD\.airflow"
```

Copy or link `dags/geopulse_pipeline_dag.py` under the Airflow `dags_folder`.
Start the standalone development scheduler/UI:

```powershell
airflow db migrate
airflow standalone
```

## DAG

`geopulse_daily_pipeline` runs daily at `02:30` UTC. It does not catch up missed
historical runs and allows only one active run at a time.

Task order:

1. Validate existing source CSVs.
2. Prepare PySpark/Sedona Parquet data.
3. Create 500-meter store catchments.
4. Join GPS points to stores.
5. Build dbt models and run dbt tests.
6. Generate H3 hourly traffic.
7. Run independent hourly and overlap quality checks.

The DAG reuses existing scripts and never executes the GPS generator. Existing
spatial outputs and warehouse objects are updated through the scripts'
idempotent or overwrite-only behavior. It retries failed tasks twice with
exponential backoff.

## Manual execution

```powershell
airflow dags trigger geopulse_daily_pipeline
airflow tasks test geopulse_daily_pipeline validate_existing_sources 2026-12-08
airflow tasks test geopulse_daily_pipeline run_data_quality_checks 2026-12-08
```
