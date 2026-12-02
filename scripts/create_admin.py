"""Create the first Administrator account from a terminal.

Detailed:
    The application offers the same step on screen when no account exists;
    this script is the backup. You type a temporary password (hidden while
    typing), only its bcrypt hash is stored, and the application requires a
    new password at the first sign-in. It refuses to run when an active
    Administrator already exists, and connects as the limited rbi_app account.

Usage:
    .venv\\Scripts\\python.exe scripts\\create_admin.py
"""

import argparse
import getpass
import sys
from pathlib import Path

import pymysql

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import APP_DATABASE_ACCOUNT, load_settings  # noqa: E402
from app.core.credentials import get_database_password  # noqa: E402
from app.core.database import Database  # noqa: E402
from app.core.exceptions import RbiError  # noqa: E402
from app.services.account_setup_service import AccountSetupService  # noqa: E402


def main() -> int:
    """Summary: Ask for the account details and create the Administrator.

    Returns:
        Process exit code: 0 on success.
    """
    settings = load_settings()
    parser = argparse.ArgumentParser(description="Create the first Administrator.")
    parser.add_argument("--database", default=settings.db_name)
    parser.add_argument("--host", default=settings.db_host)
    parser.add_argument("--port", type=int, default=settings.db_port)
    arguments = parser.parse_args()

    app_password = get_database_password(APP_DATABASE_ACCOUNT)
    if not app_password:
        print("No database password is stored. Run scripts\\setup_database.py first.")
        return 1

    print("Create the first Administrator account")
    username = input("Username: ")
    email = input("E-mail: ")
    first_name = input("First name: ")
    middle_name = input("Middle name (optional): ")
    last_name = input("Last name: ")
    print("Password: 12+ characters with upper, lower, number and symbol. Typing is hidden.")
    password = getpass.getpass("Temporary password: ")
    if password != getpass.getpass("Repeat password: "):
        print("The passwords do not match. Nothing was created.")
        return 1

    try:
        database = Database.open(
            APP_DATABASE_ACCOUNT, app_password, arguments.database,
            arguments.host, arguments.port,
        )
        try:
            AccountSetupService(database).create_first_administrator(
                username=username, email=email, first_name=first_name, last_name=last_name,
                middle_name=middle_name, password=password, require_password_change=True,
            )
        finally:
            database.close()
    except (RbiError, pymysql.err.MySQLError) as error:
        print(f"Not created: {error}")
        return 1

    print(f"Administrator '{username.strip()}' created. "
          "A new password is required at first sign-in.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
