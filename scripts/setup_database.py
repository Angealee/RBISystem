"""Build (or rebuild) the RBI database from the SQL files.

Detailed:
    Runs database/01..07 in order with the official MariaDB command-line
    client, which understands DELIMITER blocks. It also:
      * backs up an existing database before replacing it,
      * generates the rbi_app and rbi_backup passwords and keeps them in
        Windows Credential Manager (they are reused on later runs),
      * records a DB_INITIALIZE audit event.

    The administrator (DBA) login is read from i.env in the project folder,
    or asked for interactively when that file is absent. Passwords are passed
    to the client through environment variables and standard input only,
    never on the command line, and are never printed.

Usage:
    .venv\\Scripts\\python.exe scripts\\setup_database.py
    .venv\\Scripts\\python.exe scripts\\setup_database.py --rebuild
    .venv\\Scripts\\python.exe scripts\\setup_database.py --database rbi_db_test --rebuild
"""

import argparse
import getpass
import os
import re
import secrets
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.credentials import get_database_password, set_database_password  # noqa: E402
from app.core.database import STRICT_SQL_MODE, server_address  # noqa: E402
from app.core.paths import bundle_directory, install_directory  # noqa: E402

# Run from source these are all the project folder. In RBISetup.exe the SQL files are
# inside the program and the user's files (i.env, backups) sit next to the .exe.
SQL_DIRECTORY = bundle_directory() / "database"
BACKUP_DIRECTORY = install_directory() / "backups"
DEFAULT_ENV_FILE = install_directory() / "i.env"
MYSQL_BIN = Path(os.environ.get("RBI_MYSQL_BIN", r"C:\xampp\mysql\bin"))

SQL_FILES = (
    "01_schema.sql",
    "02_seed.sql",
    "03_owner_account.sql",
    "04_procedures.sql",
    "05_triggers.sql",
    "06_views.sql",
    "07_accounts.sql",
)
SERVICE_ACCOUNTS = ("rbi_owner", "rbi_app", "rbi_backup")
DATABASE_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,60}$")
RESERVED_DATABASES = {"mysql", "information_schema", "performance_schema", "sys", "phpmyadmin"}


class SetupError(RuntimeError):
    """A setup step failed; the message is safe to show to the user."""


@dataclass
class DbaSettings:
    """Administrator login used only to build the database."""

    host: str
    port: int
    user: str
    password: str = field(repr=False)  # never appears in logs or tracebacks
    database: str = "rbi_db"


def load_dba_settings(env_file: Path = DEFAULT_ENV_FILE) -> DbaSettings:
    """Summary: Read the administrator login from i.env, or prompt for it.

    Args:
        env_file: File with DB_HOST, DB_PORT, DB_USERNAME, DB_PASSWORD, DB_DATABASE.

    Returns:
        The settings needed to administer the server.
    """
    values = {}
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith(("#", ";")):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    password = values.get("DB_PASSWORD")
    if password is None:
        password = getpass.getpass("MariaDB administrator (root) password: ")
    return DbaSettings(
        host=server_address(values.get("DB_HOST", "127.0.0.1")),
        port=int(values.get("DB_PORT", "3306")),
        user=values.get("DB_USERNAME", "root"),
        password=password,
        database=values.get("DB_DATABASE", "rbi_db"),
    )


def _client_tool(name: str) -> str:
    """Summary: Locate a MariaDB command-line program.

    Raises:
        SetupError: The program is not in the MariaDB bin folder.
    """
    path = MYSQL_BIN / name
    if not path.is_file():
        raise SetupError(f"{path} was not found. Set RBI_MYSQL_BIN to your MariaDB bin folder.")
    return str(path)


def run_sql(dba: DbaSettings, sql: str, database: str | None = None) -> str:
    """Summary: Execute SQL text with the mysql client and return its output.

    Detailed:
        The client stops at the first error. The password travels in the
        MYSQL_PWD environment variable of the child process only.

    Args:
        dba: Administrator settings.
        sql: One or more statements, DELIMITER blocks allowed.
        database: Schema to select first, if any.

    Returns:
        Tab-separated result rows without column headers.

    Raises:
        SetupError: Any statement failed.
    """
    command = [
        _client_tool("mysql.exe"), "--protocol=TCP", "-h", dba.host, "-P", str(dba.port),
        "-u", dba.user, "--default-character-set=utf8mb4", "--batch", "--skip-column-names",
    ]
    if database:
        command.append(f"--database={database}")
    completed = subprocess.run(
        command,
        input=sql.encode("utf-8"),
        capture_output=True,
        env={**os.environ, "MYSQL_PWD": dba.password},
        check=False,
    )
    if completed.returncode != 0:
        raise SetupError(completed.stderr.decode("utf-8", "replace").strip())
    return completed.stdout.decode("utf-8", "replace")


def backup_database(dba: DbaSettings, database: str) -> Path:
    """Summary: Dump a whole database (structure, data, triggers) before replacing it.

    Returns:
        Path of the backup file.

    Raises:
        SetupError: The dump program reported a failure.
    """
    BACKUP_DIRECTORY.mkdir(exist_ok=True)
    target = BACKUP_DIRECTORY / f"{database}_{datetime.now():%Y%m%d_%H%M%S}.sql"
    completed = subprocess.run(
        [
            _client_tool("mariadb-dump.exe"), "--protocol=TCP", "-h", dba.host, "-P", str(dba.port),
            "-u", dba.user, "--single-transaction", "--routines", "--triggers", "--events",
            "--default-character-set=utf8mb4", f"--result-file={target}", "--databases", database,
        ],
        capture_output=True,
        env={**os.environ, "MYSQL_PWD": dba.password},
        check=False,
    )
    if completed.returncode != 0:
        raise SetupError("Backup failed: " + completed.stderr.decode("utf-8", "replace").strip())
    return target


def _revoke_old_grants(dba: DbaSettings, database: str) -> None:
    """Summary: Remove earlier service-account privileges on one database.

    Detailed:
        MariaDB keeps grants after a database is dropped. Revoking them first
        guarantees the accounts end up with exactly what the SQL files grant,
        without touching their privileges on other databases.
    """
    grantees = ", ".join(f"\"'{name}'@'localhost'\"" for name in SERVICE_ACCOUNTS)
    statements = run_sql(dba, f"""
        SELECT DISTINCT CONCAT('REVOKE ALL PRIVILEGES ON `', TABLE_SCHEMA, '`.`', TABLE_NAME,
                               '` FROM ', GRANTEE, ';')
        FROM information_schema.TABLE_PRIVILEGES
        WHERE TABLE_SCHEMA = '{database}' AND GRANTEE IN ({grantees});
        SELECT DISTINCT CONCAT('REVOKE ALL PRIVILEGES ON `', TABLE_SCHEMA, '`.* FROM ', GRANTEE, ';')
        FROM information_schema.SCHEMA_PRIVILEGES
        WHERE TABLE_SCHEMA = '{database}' AND GRANTEE IN ({grantees});
    """)
    if statements.strip():
        run_sql(dba, statements)


def _service_password(account: str) -> str:
    """Summary: Return the stored password of an account, creating it on first use."""
    password = get_database_password(account)
    if not password:
        password = secrets.token_urlsafe(24)
        set_database_password(account, password)
    return password


def build_database(
    dba: DbaSettings,
    database: str,
    rebuild: bool = False,
    take_backup: bool = True,
    report=print,
) -> Path | None:
    """Summary: Create the database and run every SQL file against it.

    Args:
        dba: Administrator settings.
        database: Name of the schema to build.
        rebuild: Replace an existing database that already has tables.
        take_backup: Dump the existing database first. May be turned off
            only for databases whose name ends in "_test".
        report: Function that receives progress messages.

    Returns:
        The backup file created, or None when there was nothing to back up.

    Raises:
        SetupError: Unsafe request or a failed statement.
    """
    if not DATABASE_NAME_PATTERN.match(database) or database in RESERVED_DATABASES:
        raise SetupError(f"'{database}' is not an allowed database name.")
    if not take_backup and not database.endswith("_test"):
        raise SetupError("Backups can only be skipped for a *_test database.")

    version = run_sql(dba, "SELECT VERSION();").strip()
    if "MariaDB" not in version:
        raise SetupError(f"These scripts require MariaDB; this server reports {version}.")
    report(f"Server: {version}")
    if "STRICT" not in run_sql(dba, "SELECT @@GLOBAL.sql_mode;"):
        report("Warning: the server's global sql_mode is not strict. Restart MariaDB after "
               "editing my.ini. These scripts and the app set strict mode themselves.")

    table_count = int(run_sql(
        dba,
        "SELECT COUNT(*) FROM information_schema.TABLES "
        f"WHERE TABLE_SCHEMA = '{database}';",
    ).strip())

    backup_file = None
    if table_count:
        if not rebuild:
            raise SetupError(
                f"{database} already contains {table_count} tables and views. "
                "Use --rebuild to replace it."
            )
        if take_backup:
            backup_file = backup_database(dba, database)
            report(f"Backup written: {backup_file}")

    run_sql(dba, f"""
        DROP DATABASE IF EXISTS `{database}`;
        CREATE DATABASE `{database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
    """)
    report(f"Created empty database {database}")
    _revoke_old_grants(dba, database)

    passwords = {name: _service_password(name) for name in ("rbi_app", "rbi_backup")}
    # token_urlsafe produces only letters, digits, "-" and "_", so quoting is safe.
    password_prelude = (
        f"SET @app_password = '{passwords['rbi_app']}', "
        f"@backup_password = '{passwords['rbi_backup']}';\n"
    )

    for file_name in SQL_FILES:
        sql = (SQL_DIRECTORY / file_name).read_text(encoding="utf-8")
        if file_name == "07_accounts.sql":
            sql = password_prelude + sql
        try:
            run_sql(dba, sql, database)
        except SetupError as error:
            raise SetupError(f"{file_name} failed: {error}") from None
        report(f"Applied {file_name}")

    run_sql(
        dba,
        f"SET SESSION sql_mode = '{STRICT_SQL_MODE}';"
        "CALL sp_log_event(NULL, 'SYSTEM_SETUP', 'DB_INITIALIZE', 'Database', "
        f"'Database {database} was built from the SQL scripts', NULL, NULL);",
        database,
    )
    report("Recorded the DB_INITIALIZE audit event")
    return backup_file


def main() -> int:
    """Summary: Command-line entry point.

    Returns:
        Process exit code: 0 on success.
    """
    parser = argparse.ArgumentParser(description="Build the RBI database.")
    parser.add_argument("--database", help="database name (default: DB_DATABASE or rbi_db)")
    parser.add_argument("--rebuild", action="store_true", help="replace an existing database")
    parser.add_argument("--yes", action="store_true", help="do not ask before replacing data")
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV_FILE)
    arguments = parser.parse_args()

    dba = load_dba_settings(arguments.env_file)
    database = arguments.database or dba.database

    if arguments.rebuild and not arguments.yes:
        print(f"This replaces every record in '{database}' (a backup is written first).")
        if input("Type the database name to continue: ").strip() != database:
            print("Cancelled. Nothing was changed.")
            return 1
    try:
        build_database(dba, database, rebuild=arguments.rebuild)
    except SetupError as error:
        print(f"Setup failed: {error}")
        return 1
    print("Done. Start the application and create the first Administrator on screen "
          "(or run: rbi_setup admin).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
