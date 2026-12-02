r"""Replace the sample barangay name with the real one.

Detailed:
    The sample location (SAMPLE BARANGAY, SAMPLE CITY ...) is printed on every
    report. The application cannot change it (the application account has read
    access only), so the database administrator does it here. The change is
    recorded in the audit trail; with --as-user it is attributed to that account,
    otherwise it shows as a change made outside the application.

Usage:
    .venv\Scripts\python.exe scripts\set_barangay.py
    .venv\Scripts\python.exe scripts\set_barangay.py --region "Region III" ^
        --province Bulacan --city Malolos --barangay Sumapang --as-user jdelacruz
"""

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.database import Database  # noqa: E402
from app.core.exceptions import DatabaseUnavailableError  # noqa: E402
from app.repositories.barangay_repository import BarangayRepository  # noqa: E402
from app.repositories.user_repository import UserRepository  # noqa: E402
from scripts.setup_database import load_dba_settings  # noqa: E402

LENGTH = 150
FIELDS = (("region", "Region (for example Region III)"), ("province", "Province"),
          ("city", "City or municipality"), ("barangay", "Barangay"))


def clean(value: str, label: str) -> str:
    """Summary: Trim a value and make sure it can be stored.

    Raises:
        ValueError: Empty or longer than the column.
    """
    value = " ".join(value.split())
    if not value:
        raise ValueError(f"{label} is required.")
    if len(value) > LENGTH:
        raise ValueError(f"{label} must be at most {LENGTH} characters.")
    return value


def set_barangay(database: Database, region: str, province: str, city: str, barangay: str,
                 as_user: str | None = None) -> None:
    """Summary: Write the real barangay name.

    Args:
        database: A connection that may update barangay_name (the administrator's).
        as_user: User name to attribute the change to, or None.

    Raises:
        ValueError: A value is empty or too long, or the user is unknown.
    """
    values = [clean(v, label) for v, (_, label) in zip((region, province, city, barangay), FIELDS)]
    if as_user:
        user = UserRepository(database).find_by_username(as_user)
        if user is None:
            raise ValueError(f"There is no account named {as_user}.")
        database.set_audit_user(user.user_id)
    repository = BarangayRepository(database)
    with database.transaction():
        current = repository.current()
        if current is None:
            raise ValueError("The database has no barangay row. Run the database setup first.")
        repository.update(current.id, *values)


def main() -> int:
    """Summary: Ask for (or take) the location and save it.

    Returns:
        Process exit code: 0 on success.
    """
    parser = argparse.ArgumentParser(description="Set the real barangay name.")
    for name, label in FIELDS:
        parser.add_argument(f"--{name}", help=label)
    parser.add_argument("--as-user", help="attribute the change to this account")
    parser.add_argument("--database", help="database name (default: DB_DATABASE or rbi_db)")
    arguments = parser.parse_args()

    values = [getattr(arguments, name) or input(f"{label}: ") for name, label in FIELDS]
    dba = load_dba_settings()
    try:
        database = Database.open(
            dba.user, dba.password, arguments.database or dba.database, dba.host, dba.port)
    except DatabaseUnavailableError as error:
        print(error)
        return 1
    try:
        set_barangay(database, *values, as_user=arguments.as_user)
    except ValueError as error:
        print(error)
        return 1
    finally:
        database.close()
    print("The barangay name was saved. Reports show it from now on.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
