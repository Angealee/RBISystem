"""Small helpers that create test records and inspect the audit trail.

Detailed:
    Test code keeps its own SQL on purpose: the tests check the database
    itself, independently of the application's repositories.
"""

import datetime
import secrets
import string
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field

import pymysql
import pytest

from app.core.database import Database
from app.core.security import hash_password
from app.models.forms import HouseholdForm, ResidentForm
from app.repositories.password_history_repository import PasswordHistoryRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository

# MariaDB error numbers used by the assertions
ACCESS_DENIED_TABLE = 1142
ACCESS_DENIED_ROUTINE = 1370
SIGNAL_RAISED = 1644
CHECK_FAILED = 4025
DUPLICATE_ENTRY = 1062
ROW_IS_REFERENCED = 1451
NO_REFERENCED_ROW = 1452
DATA_TRUNCATED = 1265
DATA_TOO_LONG = 1406


@contextmanager
def db_error(*codes: int, containing: str = ""):
    """Summary: Expect the enclosed statement to fail with one of the error numbers."""
    with pytest.raises(pymysql.err.MySQLError) as caught:
        yield
    assert caught.value.args[0] in codes, caught.value.args
    assert containing in str(caught.value.args[1]), caught.value.args


def unique(prefix: str) -> str:
    """Summary: Return a value that no other test uses."""
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def run(connection, sql: str, params=None) -> list[dict]:
    """Summary: Execute one statement and return all result rows."""
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return list(cursor.fetchall())


def insert(connection, table: str, values: dict) -> int:
    """Summary: Insert one row and return its new id.

    Detailed:
        Table and column names come only from the test code, never from input.
    """
    columns = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    with connection.cursor() as cursor:
        cursor.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", list(values.values()))
        return cursor.lastrowid


def first_id(connection, table: str) -> int:
    """Summary: Return the smallest id of a seeded lookup table."""
    return run(connection, f"SELECT MIN(id) AS id FROM {table}")[0]["id"]


def new_household(connection, **overrides) -> int:
    """Summary: Create a household with a unique number."""
    values = {
        "barangay_id": first_id(connection, "barangay_name"),
        "household_number": unique("HH"),
        "house_no": "1",
        "street_id": first_id(connection, "streets"),
        "zone_id": first_id(connection, "zone"),
    }
    values.update(overrides)
    return insert(connection, "households", values)


def person(**overrides) -> dict:
    """Summary: Column values for a valid, unique person."""
    values = {
        "relationship_to_head": "Head",
        "last_name": unique("Santos"),
        "first_name": "Maria",
        "date_of_birth": "1990-05-17",
        "place_of_birth": "Sample City",
        "sex": "Female",
        "marital_status": "Single",
        "citizenship": "Filipino",
    }
    values.update(overrides)
    return values


def new_inhabitant(connection, household_id: int, member_number: int = 1, **overrides) -> int:
    """Summary: Create a resident in a household."""
    return insert(
        connection,
        "inhabitants",
        {"household_id": household_id, "member_number": member_number, **person(**overrides)},
    )


def new_registration(connection, household_id: int, submitted_by: int, **overrides) -> int:
    """Summary: File a pending registration."""
    return insert(
        connection,
        "inhabitant_registrations",
        {"household_id": household_id, "submitted_by": submitted_by, **person(**overrides)},
    )


def archive(connection, table: str, record_id: int, user_id: int) -> None:
    """Summary: Soft delete a household or resident."""
    run(
        connection,
        f"UPDATE {table} SET archived_at = NOW(), archived_by = %s, archive_reason = %s "
        "WHERE id = %s",
        (user_id, "test", record_id),
    )


def set_context(connection, user_id: int | None, workstation: str = "TEST-PC") -> None:
    """Summary: Tell the audit triggers who is acting, as the application does after login."""
    run(connection, "SET @app_user_id = %s, @app_workstation = %s", (user_id, workstation))


@dataclass
class Account:
    """A test account and the password that opens it."""

    user_id: int
    username: str
    password: str = field(repr=False)


def temporary_password() -> str:
    """Summary: A random password that satisfies the policy."""
    return "Aa1!" + secrets.token_urlsafe(18)


def create_account(
    database: Database,
    *,
    role: str = "Standard User",
    must_change: bool = False,
    status: str = "Active",
) -> Account:
    """Summary: Add a new account through the application's repositories.

    Detailed:
        Do not create Administrators in the shared test database: another test
        relies on there being exactly one.
    """
    username = "u_" + uuid.uuid4().hex[:12]
    password = temporary_password()
    password_hash = hash_password(password)
    with database.transaction():
        user_id = UserRepository(database).insert(
            role_id=RoleRepository(database).find_by_name(role).role_id,
            username=username, password_hash=password_hash,
            email=f"{username}@example.test", last_name="Tester", first_name="Terry",
            middle_name=None, must_change_password=must_change,
        )
        PasswordHistoryRepository(database).add(user_id, password_hash)
        if status != "Active":
            database.execute(
                "UPDATE users SET account_status = %s WHERE user_id = %s", (status, user_id)
            )
    return Account(user_id, username, password)


def letters(length: int = 10) -> str:
    """Summary: Random letters, for unique names that pass the name rules."""
    return "".join(secrets.choice(string.ascii_lowercase) for _ in range(length))


def resident_form(**overrides) -> ResidentForm:
    """Summary: A valid form for a person nobody else has."""
    values = {
        "last_name": "Z" + letters(),
        "first_name": "Maria",
        "date_of_birth": datetime.date(1990, 5, 17),
        "place_of_birth": "Sample City",
        "sex": "Female",
        "marital_status": "Single",
        "citizenship": "Filipino",
        "relationship_to_head": "Spouse",
    }
    values.update(overrides)
    return ResidentForm(**values)


def household_form(database: Database, **overrides) -> HouseholdForm:
    """Summary: A valid form with an unused number and seeded address rows."""
    values = {
        "household_number": unique("HH"),
        "house_no": "12",
        "street_id": database.query_one("SELECT MIN(id) AS id FROM streets")["id"],
        "zone_id": database.query_one("SELECT MIN(id) AS id FROM zone")["id"],
    }
    values.update(overrides)
    return HouseholdForm(**values)


def events(database: Database, user_id: int) -> list[str]:
    """Summary: Application events recorded for a user, oldest first."""
    rows = database.query_all(
        "SELECT action FROM audit_trails WHERE user_id = %s AND source = 'APP' "
        "ORDER BY audit_id",
        (user_id,),
    )
    return [row["action"] for row in rows]


def audit_rows(connection, table: str, record_id: int) -> list[dict]:
    """Summary: Audit rows of one record, oldest first.

    Args:
        connection: A raw connection or the application's Database object.
    """
    sql = "SELECT * FROM audit_trails WHERE table_name = %s AND record_id = %s ORDER BY audit_id"
    if isinstance(connection, Database):
        return list(connection.query_all(sql, (table, record_id)))
    return run(connection, sql, (table, record_id))
