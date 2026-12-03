r"""Bring an existing database up to date without losing its records.

Detailed:
    setup_database.py builds a database from nothing. This script changes one that
    already holds records:
      * a household may now be saved without a zone,
      * the report views are recreated so such households are still listed.
    A backup is written first, and running it again changes nothing.

Usage:
    .venv\Scripts\python.exe scripts\upgrade_database.py
"""

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.database import STRICT_SQL_MODE  # noqa: E402
from scripts.setup_database import (  # noqa: E402
    DATABASE_NAME_PATTERN, DEFAULT_ENV_FILE, SQL_DIRECTORY, DbaSettings, SetupError,
    backup_database, load_dba_settings, run_sql,
)

OPTIONAL_ZONE_SQL = "ALTER TABLE households MODIFY zone_id BIGINT UNSIGNED NULL;"


def upgrade_database(dba: DbaSettings, database: str, take_backup: bool = True,
                     report=print) -> bool:
    """Summary: Apply the changes an older database is missing.

    Args:
        dba: Administrator settings.
        database: Name of the schema to upgrade.
        take_backup: Dump the database first. May be turned off only for
            databases whose name ends in "_test".
        report: Function that receives progress messages.

    Returns:
        True when something was changed, False when it was already up to date.

    Raises:
        SetupError: Unsafe request, not an RBI database, or a failed statement.
    """
    if not DATABASE_NAME_PATTERN.match(database):
        raise SetupError(f"'{database}' is not an allowed database name.")
    if not take_backup and not database.endswith("_test"):
        raise SetupError("Backups can only be skipped for a *_test database.")

    nullable = run_sql(
        dba,
        "SELECT IS_NULLABLE FROM information_schema.COLUMNS "
        f"WHERE TABLE_SCHEMA = '{database}' AND TABLE_NAME = 'households' "
        "AND COLUMN_NAME = 'zone_id';",
    ).strip()
    if not nullable:
        raise SetupError(f"{database} is not an RBI database. Build it with setup_database.py.")
    if nullable == "YES":
        report(f"{database} is already up to date.")
        return False

    if take_backup:
        report(f"Backup written: {backup_database(dba, database)}")
    # The views first: they work with either column, so a failure leaves a usable database.
    run_sql(dba, (SQL_DIRECTORY / "06_views.sql").read_text(encoding="utf-8"), database)
    report("Recreated the report views")
    run_sql(dba, OPTIONAL_ZONE_SQL, database)
    report("A household's zone is now optional")
    run_sql(
        dba,
        f"SET SESSION sql_mode = '{STRICT_SQL_MODE}';"
        "CALL sp_log_event(NULL, 'SYSTEM_SETUP', 'DB_INITIALIZE', 'Database', "
        f"'Database {database} was upgraded: the household zone is optional', NULL, NULL);",
        database,
    )
    return True


def main() -> int:
    """Summary: Command-line entry point.

    Returns:
        Process exit code: 0 on success.
    """
    parser = argparse.ArgumentParser(description="Upgrade an existing RBI database.")
    parser.add_argument("--database", help="database name (default: DB_DATABASE or rbi_db)")
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    arguments = parser.parse_args()

    dba = load_dba_settings(arguments.env_file)
    try:
        upgrade_database(dba, arguments.database or dba.database)
    except SetupError as error:
        print(f"Upgrade failed: {error}")
        return 1
    print("Done. Close the application and start it again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
