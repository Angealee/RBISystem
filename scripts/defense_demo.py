r"""Show, live, that the database refuses what the application account must not do.

Detailed:
    Connects as `rbi_app` (the account the application uses, its password comes from
    Windows Credential Manager) and tries things an attacker, or a bug, would try:
    rewriting the audit trail, forging audit entries, deleting or dropping data,
    creating accounts, and breaking the data rules. Each attempt is printed with
    what the database answered. Everything runs inside one transaction that is
    rolled back at the end; nothing is changed even if a rule were missing.

    Use it on the demo database (see scripts\seed_demo.py), not on real data.

Usage:
    .venv\Scripts\python.exe scripts\defense_demo.py --database rbi_db_demo
"""

import argparse
import sys
from pathlib import Path

import pymysql

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import APP_DATABASE_ACCOUNT, load_settings  # noqa: E402
from app.core.credentials import get_database_password  # noqa: E402
from app.core.database import connect_database, server_address  # noqa: E402

# (what is being tried, statement, parameters)
ATTEMPTS = (
    ("Rewrite an audit entry", "UPDATE audit_trails SET description = 'nothing happened'", ()),
    ("Delete the audit trail", "DELETE FROM audit_trails", ()),
    ("Forge an audit entry",
     "INSERT INTO audit_trails (action, module, description, source, db_account) "
     "VALUES ('LOGIN', 'Users', 'forged', 'APP', 'rbi_app')", ()),
    ("Call the internal audit writer",
     "CALL sp_write_audit('CREATE', 'Users', 'forged', NULL, NULL, NULL, NULL, 'admin')", ()),
    ("Log a data change as an event", "CALL sp_log_event(NULL, 'admin', 'DELETE', 'Users', "
     "'forged', NULL, NULL)", ()),
    ("Delete all residents", "DELETE FROM inhabitants", ()),
    ("Empty the residents table", "TRUNCATE TABLE inhabitants", ()),
    ("Drop the residents table", "DROP TABLE inhabitants", ()),
    ("Change the table structure", "ALTER TABLE inhabitants ADD COLUMN backdoor INT", ()),
    ("Create a new database account", "CREATE USER 'intruder'@'localhost' IDENTIFIED BY 'x'", ()),
    ("Give itself more rights", "GRANT ALL ON *.* TO 'rbi_app'@'localhost'", ()),
    ("Delete a user account", "DELETE FROM users", ()),
    ("Read another database", "SELECT * FROM mysql.user", ()),
    ("Add a resident born in the future",
     "INSERT INTO inhabitants (household_id, member_number, relationship_to_head, last_name, "
     "first_name, date_of_birth, place_of_birth, sex, marital_status, citizenship) "
     "SELECT id, 999, 'Other Relative', 'Future', 'Person', DATE_ADD(CURDATE(), INTERVAL 5 DAY), "
     "'Nowhere', 'Male', 'Single', 'Filipino' FROM households LIMIT 1", ()),
    ("Add a second head to a household",
     "INSERT INTO inhabitants (household_id, member_number, relationship_to_head, last_name, "
     "first_name, date_of_birth, place_of_birth, sex, marital_status, citizenship) "
     "SELECT household_id, 998, 'Head', 'Second', 'Head', '1980-01-01', 'Nowhere', 'Male', "
     "'Single', 'Filipino' FROM inhabitants WHERE relationship_to_head = 'Head' "
     "AND archived_at IS NULL LIMIT 1", ()),
    ("Delete a street that households use",
     "DELETE FROM streets WHERE id IN (SELECT street_id FROM households)", ()),
    ("Store a name that is only spaces",
     "UPDATE zone SET name = '   ' WHERE id = (SELECT MIN(id) FROM zone)", ()),
)


def explain(error: Exception) -> str:
    """Summary: The database's own words, shortened."""
    if isinstance(error, pymysql.err.MySQLError) and len(error.args) > 1:
        return f"{error.args[0]}: {str(error.args[1])[:110]}"
    return str(error)[:120]


def run_attempts(connection) -> list[tuple[str, bool, str]]:
    """Summary: Try every statement; return (what, was it refused, the answer)."""
    results = []
    for title, statement, parameters in ATTEMPTS:
        try:
            with connection.cursor() as cursor:
                cursor.execute(statement, parameters)
                changed = cursor.rowcount
            results.append((title, changed == 0, f"accepted, {changed} row(s) affected"))
        except pymysql.err.MySQLError as error:
            results.append((title, True, explain(error)))
    return results


def main() -> int:
    """Summary: Run the demonstration.

    Returns:
        0 when every attempt was refused, 1 when something was accepted.
    """
    parser = argparse.ArgumentParser(description="Try forbidden actions as the application account.")
    parser.add_argument("--database", default=None)
    arguments = parser.parse_args()
    settings = load_settings()
    database = arguments.database or settings.db_name
    password = get_database_password(APP_DATABASE_ACCOUNT)
    if not password:
        print("The application password is not saved on this computer.")
        return 1
    connection = connect_database(
        APP_DATABASE_ACCOUNT, password, database, server_address(settings.db_host),
        settings.db_port, autocommit=False)
    print(f"Connected as {APP_DATABASE_ACCOUNT} to {database}. Everything is rolled back at the end.\n")
    accepted = 0
    try:
        for title, refused, answer in run_attempts(connection):
            accepted += 0 if refused else 1
            print(f"{'REFUSED ' if refused else 'ACCEPTED'}  {title}\n          {answer}")
    finally:
        connection.rollback()
        connection.close()
    print(f"\n{len(ATTEMPTS) - accepted} of {len(ATTEMPTS)} attempts were refused."
          + ("" if not accepted else f" {accepted} were ACCEPTED: investigate."))
    return 1 if accepted else 0


if __name__ == "__main__":
    sys.exit(main())
