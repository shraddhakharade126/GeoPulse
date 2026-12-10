# GeoPulse Apache Airflow

The repository already has an Airflow DAG and uses the existing GeoPulse
scripts/dbt models. Airflow is not installed with the regular project
requirements and is not supported natively on Windows. Run it in Linux or WSL2
with Python 3.11. Keep the Airflow environment separate from the Python
environment used by the Spark/Sedona and dbt tasks.

## What the daily DAG runs

The DAG is `geopulse_daily_pipeline`, scheduled daily at **02:30 UTC**
(08:00 Asia/Kolkata). It disables catch-up and allows one active run at a time.
All tasks are sequential and use Airflow's `all_success` trigger rule, so a
failed or timed-out task blocks every downstream task:

1. `validate_existing_sources` runs `scripts/load_to_snowflake.py
   --validate-only`; it validates the existing CSVs and does not connect to
   Snowflake or load data.
2. `prepare_sedona_data` runs `scripts/prepare_spatial_data.py`.
3. `create_store_catchments` runs `scripts/create_store_catchments.py` to
   build and validate the existing 500-meter catchments.
4. `join_gps_to_stores` runs `scripts/join_gps_to_stores.py`.
5. `load_snowflake_sources` runs `scripts/load_to_snowflake.py` to refresh
   Snowflake raw tables from the existing validated CSVs. The script stages
   each file and uses keyed `MERGE` operations; it does not append duplicate
   GPS rows or modify the local source files.
6. `build_dbt_models` runs `dbt build` for the dbt project except the dedicated
   cannibalization summary model.
7. `run_cannibalization_analysis` builds `mart_cannibalization_summary` and its
   selected dbt tests.
8. `aggregate_h3_traffic` processes every validated row in the existing GPS
   CSV into total, hourly, and daily H3 CSV/GeoJSON datasets plus a validation
   report. It also refreshes the legacy store-filtered GeoJSON consumed by
   `/api/hexagons`. Python `h3` is used in the project runtime; `h3-js` is the
   Windows fallback when application-control policy blocks the Python
   extension. H3 runs after Sedona spatial processing and dbt analytics.
9. `run_data_quality_checks` runs the hourly-footfall warehouse comparison and
   independent local overlap validation. dbt model/schema tests also run during
   the preceding build tasks.

The new H3 datasets are local derived files, not Snowflake tables or dbt models.
This DAG does not provision or alter an H3 warehouse table. H3 output remains
available to the existing Flask API and Kepler.gl dashboard without changing
the current store-filtered API contract.

Tasks retry twice, with a five-minute initial delay and exponential backoff.
Execution timeouts range from 20 minutes for source validation to two hours
for Spark/Sedona and the general dbt build. Commands run with strict Bash
failure handling and unbuffered Python output; stdout/stderr and the failure
status are recorded in the Airflow task logs. `catchup=False` means missed
historical schedule dates are not automatically backfilled.

The DAG never runs `generate_gps_data.py`. It only replaces its derived local
outputs (`output/day2`, `output/day3`, `output/h3`, and `outputs`); existing
source CSVs are read only. The Snowflake task refreshes the existing raw tables
from these CSVs, so ensure the target database, schema, stage, file format, and
role have been provisioned and authorized. dbt then rebuilds its configured
analytics models; ensure the target analytics schemas are authorized for those
writes.

## Install in WSL2/Linux

Install Python 3.11, its venv support, and Java 17 or 21 in the Linux
environment. The following commands assume the repository is available at
`$HOME/GeoPulse`; adjust `GEOPULSE_PROJECT_ROOT` if needed.

```bash
sudo apt update
sudo apt install -y python3.11 python3.11-venv openjdk-21-jdk

export GEOPULSE_PROJECT_ROOT="$HOME/GeoPulse"
cd "$GEOPULSE_PROJECT_ROOT"

python3.11 -m venv "$HOME/.venvs/geopulse-airflow"
source "$HOME/.venvs/geopulse-airflow/bin/activate"
python -m pip install --upgrade pip
export AIRFLOW_VERSION=2.10.5
export PYTHON_VERSION=3.11
python -m pip install -r requirements-airflow.txt \
  --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt"
```

Install the project's runtime dependencies in a second environment. This is
the interpreter that Airflow will use to execute existing project scripts:

```bash
python3.11 -m venv "$HOME/.venvs/geopulse-project"
source "$HOME/.venvs/geopulse-project/bin/activate"
python -m pip install --upgrade pip
python -m pip install -r "$GEOPULSE_PROJECT_ROOT/requirements.txt"
```

Configure the worker environment without putting credentials in source code:

```bash
export GEOPULSE_PROJECT_ROOT="$HOME/GeoPulse"
export GEOPULSE_PYTHON_EXECUTABLE="$HOME/.venvs/geopulse-project/bin/python"
export AIRFLOW_HOME="$HOME/airflow-geopulse"
export AIRFLOW__CORE__DAGS_FOLDER="$GEOPULSE_PROJECT_ROOT/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False

export SNOWFLAKE_ACCOUNT="your-account-identifier"
export SNOWFLAKE_USER="your-login-name"
export SNOWFLAKE_AUTHENTICATOR="externalbrowser"
export SNOWFLAKE_ROLE="SYSADMIN"
export SNOWFLAKE_WAREHOUSE="GEOPULSE_WH"
export SNOWFLAKE_DATABASE="GEOPULSE_DB"
export SNOWFLAKE_SCHEMA="RAW"
export DBT_SCHEMA="ANALYTICS"
```

Use the authentication method approved for unattended execution. Existing
scripts support browser SSO by default and password authentication when
`SNOWFLAKE_AUTHENTICATOR=snowflake` and `SNOWFLAKE_PASSWORD` are set. Do not
commit secrets or put them in the DAG. Prefer an Airflow secrets backend or
protected worker environment for credentials. Browser SSO may require an
interactive browser and is not suitable for unattended scheduling.

For Airflow tasks to succeed, configure a Linux-compatible Java 17/21 runtime
and make sure Spark can download its Sedona/GeoTools JARs. Install both
environments in the same Linux/WSL deployment that runs the scheduler and
workers. Do not point the Linux DAG at the Windows `.venv` or its `.exe`
programs.

## Initialize, start, and monitor

Activate the Airflow environment, export the settings above (and the required
Snowflake settings), and run:

```bash
source "$HOME/.venvs/geopulse-airflow/bin/activate"
cd "$GEOPULSE_PROJECT_ROOT"
airflow db migrate
airflow dags list
airflow dags show geopulse_daily_pipeline
airflow standalone
```

`airflow standalone` starts the local development services and prints the UI
URL and generated login details. Keep its terminal open and use the credentials
it prints; do not commit them. For production, use a managed Airflow deployment
and its supported secret backend instead of `standalone`.

In another terminal with the same Airflow configuration, test the read-only
local validation task. Once Snowflake credentials and permissions are
configured, run the full DAG manually and monitor it:

```bash
airflow tasks test geopulse_daily_pipeline validate_existing_sources "$(date -u +%F)"
airflow dags trigger geopulse_daily_pipeline
airflow dags list-runs -d geopulse_daily_pipeline
```

The full DAG test and trigger both execute the Snowflake `MERGE` task; only
trigger the full run once, and only when that refresh is authorized. The
`airflow dags test geopulse_daily_pipeline "$(date -u +%F)"` command is an
alternative for directly executing the DAG without relying on the scheduler;
do not run it as well as the trigger for the same manual test. Monitor each
task in the Airflow UI's Graph/Grid view and inspect its task log.
Logs are also retained beneath `$AIRFLOW_HOME/logs`. To verify Snowflake access
separately before a full run, configure the same Snowflake environment values
and execute `"$GEOPULSE_PYTHON_EXECUTABLE"
scripts/test_snowflake_connection.py` from the project root.

## Current verification boundary

In the current Windows workspace, the existing GPS/store/zone CSVs passed the
local `--validate-only` check. Airflow is not installed here, Snowflake
credentials are not configured, and the Spark/Sedona run has not been verified
on this host (its Windows Hadoop `winutils.exe` prerequisite is missing).
The Airflow run, Snowflake connectivity/load, dbt build/tests, and final
warehouse checks remain pending until run in the configured Linux/WSL
environment; no warehouse-backed execution is claimed.
