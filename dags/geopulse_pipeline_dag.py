"""Daily GeoPulse pipeline orchestration using the existing project scripts."""

import os
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.utils.trigger_rule import TriggerRule


PROJECT_ROOT = Path(
    os.getenv("GEOPULSE_PROJECT_ROOT", str(Path(__file__).resolve().parents[1]))
)
PYTHON = os.getenv(
    "GEOPULSE_PYTHON_EXECUTABLE",
    str(PROJECT_ROOT / ".venv-geopulse" / "bin" / "python"),
)


def command(*arguments: str) -> str:
    quoted = [shlex.quote(str(argument)) for argument in arguments]
    return " ".join([shlex.quote(PYTHON), *quoted])


def script_task(
    task_id: str,
    timeout: timedelta,
    *arguments: str,
) -> BashOperator:
    """Run one existing project script with streamed logs and strict failure."""
    return BashOperator(
        task_id=task_id,
        bash_command=f"set -euo pipefail\n{command(*arguments)}",
        cwd=str(PROJECT_ROOT),
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
        execution_timeout=timeout,
        do_xcom_push=False,
        trigger_rule=TriggerRule.ALL_SUCCESS,
    )


with DAG(
    dag_id="geopulse_daily_pipeline",
    description=(
        "Validate existing data, process spatial outputs, refresh Snowflake, "
        "build dbt analytics, aggregate H3 traffic, and check quality"
    ),
    schedule="30 2 * * *",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    tags=["geopulse", "snowflake", "dbt", "sedona", "h3"],
    default_args={
        "owner": "geopulse",
        "depends_on_past": False,
        "email_on_failure": False,
        "email_on_retry": False,
        "retries": 2,
        "retry_exponential_backoff": True,
        "retry_delay": timedelta(minutes=5),
    },
) as dag:
    validate_sources = script_task(
        "validate_existing_sources",
        timedelta(minutes=20),
        "scripts/load_to_snowflake.py",
        "--validate-only",
    )
    prepare_sedona = script_task(
        "prepare_sedona_data",
        timedelta(hours=2),
        "scripts/prepare_spatial_data.py",
    )
    create_catchments = script_task(
        "create_store_catchments",
        timedelta(minutes=90),
        "scripts/create_store_catchments.py",
    )
    spatial_join = script_task(
        "join_gps_to_stores",
        timedelta(hours=2),
        "scripts/join_gps_to_stores.py",
    )
    load_snowflake = script_task(
        "load_snowflake_sources",
        timedelta(minutes=60),
        "scripts/load_to_snowflake.py",
    )
    dbt_build = script_task(
        "build_dbt_models",
        timedelta(hours=2),
        "scripts/run_dbt.py",
        "build",
        "--exclude",
        "mart_cannibalization_summary",
    )
    cannibalization = script_task(
        "run_cannibalization_analysis",
        timedelta(minutes=90),
        "scripts/run_dbt.py",
        "build",
        "--select",
        "mart_cannibalization_summary",
    )
    process_h3 = script_task(
        "aggregate_h3_traffic",
        timedelta(minutes=45),
        "scripts/aggregate_h3_traffic.py",
    )
    quality_checks = BashOperator(
        task_id="run_data_quality_checks",
        bash_command=(
            "set -euo pipefail\n"
            + command("scripts/validate_hourly_footfall.py")
            + " && "
            + command("scripts/validate_overlap_analysis.py")
        ),
        cwd=str(PROJECT_ROOT),
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
        execution_timeout=timedelta(minutes=45),
        do_xcom_push=False,
        trigger_rule=TriggerRule.ALL_SUCCESS,
    )

    (
        validate_sources
        >> prepare_sedona
        >> create_catchments
        >> spatial_join
        >> load_snowflake
        >> dbt_build
        >> cannibalization
        >> process_h3
        >> quality_checks
    )
