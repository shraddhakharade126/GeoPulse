"""Daily GeoPulse pipeline orchestration using the existing project scripts."""

import os
import shlex
from pathlib import Path

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.utils.dates import days_ago


PROJECT_ROOT = Path(
    os.getenv("GEOPULSE_PROJECT_ROOT", str(Path(__file__).resolve().parents[1]))
)
PYTHON = os.getenv(
    "GEOPULSE_PYTHON_EXECUTABLE",
    str(PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"),
)


def command(*arguments: str) -> str:
    quoted = [shlex.quote(str(argument)) for argument in arguments]
    return " ".join([shlex.quote(PYTHON), *quoted])


with DAG(
    dag_id="geopulse_daily_pipeline",
    description="Validate, spatially process, transform, aggregate H3, and quality-check GeoPulse data",
    schedule_interval="30 2 * * *",
    start_date=days_ago(1),
    catchup=False,
    max_active_runs=1,
    tags=["geopulse", "snowflake", "dbt", "sedona", "h3"],
    default_args={
        "owner": "geopulse",
        "depends_on_past": False,
        "retries": 2,
        "retry_exponential_backoff": True,
        "retry_delay": 300,
    },
) as dag:
    validate_sources = BashOperator(
        task_id="validate_existing_sources",
        bash_command=command("scripts/load_to_snowflake.py", "--validate-only"),
        cwd=str(PROJECT_ROOT),
        env=os.environ.copy(),
    )
    prepare_sedona = BashOperator(
        task_id="prepare_sedona_data",
        bash_command=command("scripts/prepare_spatial_data.py"),
        cwd=str(PROJECT_ROOT),
        env=os.environ.copy(),
    )
    create_catchments = BashOperator(
        task_id="create_store_catchments",
        bash_command=command("scripts/create_store_catchments.py"),
        cwd=str(PROJECT_ROOT),
        env=os.environ.copy(),
    )
    spatial_join = BashOperator(
        task_id="join_gps_to_stores",
        bash_command=command("scripts/join_gps_to_stores.py"),
        cwd=str(PROJECT_ROOT),
        env=os.environ.copy(),
    )
    dbt_build = BashOperator(
        task_id="build_dbt_models",
        bash_command=command("scripts/run_dbt.py", "build"),
        cwd=str(PROJECT_ROOT),
        env=os.environ.copy(),
    )
    h3_aggregate = BashOperator(
        task_id="aggregate_h3_traffic",
        bash_command=command("scripts/aggregate_h3_traffic.py"),
        cwd=str(PROJECT_ROOT),
        env=os.environ.copy(),
    )
    quality_checks = BashOperator(
        task_id="run_data_quality_checks",
        bash_command=(
            command("scripts/validate_hourly_footfall.py")
            + " && "
            + command("scripts/validate_overlap_analysis.py")
        ),
        cwd=str(PROJECT_ROOT),
        env=os.environ.copy(),
    )

    (
        validate_sources
        >> prepare_sedona
        >> create_catchments
        >> spatial_join
        >> dbt_build
        >> h3_aggregate
        >> quality_checks
    )
