"""Run dbt with the project's .env settings and local profile."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DBT_PROJECT = PROJECT_ROOT / "dbt"
LOCAL_DBT = Path(sys.executable).with_name(
    "dbt.exe" if os.name == "nt" else "dbt"
)
COMMANDS = ("debug", "parse", "compile", "test", "build")


def main() -> None:
    """Load environment settings and forward the selected dbt command's exit code."""
    parser = argparse.ArgumentParser(
        description="Run dbt using GeoPulse's local Snowflake profile."
    )
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument(
        "dbt_args",
        nargs=argparse.REMAINDER,
        help="Additional arguments forwarded to dbt, such as --vars.",
    )
    arguments = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")
    if arguments.command == "parse":
        # Parsing needs a valid profile shape but must not connect to a warehouse.
        os.environ.setdefault("SNOWFLAKE_ACCOUNT", "parse_only")
        os.environ.setdefault("SNOWFLAKE_USER", "parse_only")
    else:
        placeholders = {"your-account-identifier", "your-login-name"}
        missing_settings = []
        for name in ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER"):
            value = os.getenv(name, "").strip()
            if not value or value.lower() in placeholders:
                missing_settings.append(name)
        if missing_settings:
            raise RuntimeError(
                "Set the required Snowflake environment variables in .env "
                f"before dbt {arguments.command}: {', '.join(missing_settings)}."
            )

    if not LOCAL_DBT.is_file():
        raise FileNotFoundError(
            "The dbt CLI beside the selected Python interpreter was not found. "
            "Install requirements.txt in the GeoPulse project environment and "
            "set GEOPULSE_PYTHON_EXECUTABLE to that environment's Python."
        )

    result = subprocess.run(
        [
            str(LOCAL_DBT),
            arguments.command,
            "--project-dir",
            str(DBT_PROJECT),
            "--profiles-dir",
            str(DBT_PROJECT),
            *arguments.dbt_args,
        ],
        cwd=PROJECT_ROOT,
        check=False,
    )
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
