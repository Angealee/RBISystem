"""The models and permission constants must agree with the database."""

from dataclasses import fields

import pytest

from app.core.permissions import Permission
from app.models import MODELS_BY_TABLE, AuditTrail, User

TABLES_WITH_ROWS = (
    "roles", "permissions", "role_permissions", "users", "password_history",
    "barangay_name", "streets", "zone", "sitio", "audit_trails",
)


def test_every_table_has_a_model(db, database_name):
    rows = db.query_all(
        "SELECT table_name AS name FROM information_schema.tables "
        "WHERE table_schema = %s AND table_type = 'BASE TABLE'",
        (database_name,),
    )
    assert {row["name"] for row in rows} == set(MODELS_BY_TABLE)


@pytest.mark.parametrize("table", MODELS_BY_TABLE)
def test_model_fields_equal_table_columns(db, database_name, table):
    rows = db.query_all(
        "SELECT column_name AS name FROM information_schema.columns "
        "WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
        (database_name, table),
    )
    assert [field.name for field in fields(MODELS_BY_TABLE[table])] == [
        row["name"] for row in rows
    ]


@pytest.mark.parametrize("table", TABLES_WITH_ROWS)
def test_real_rows_load_into_models(db, table):
    row = db.query_one(f"SELECT * FROM {table} LIMIT 1")
    assert isinstance(MODELS_BY_TABLE[table].from_row(row), MODELS_BY_TABLE[table])


def test_converted_columns_have_rich_types(db, accounts):
    user = User.from_row(
        db.query_one("SELECT * FROM users WHERE user_id = %s", (accounts.admin_id,))
    )
    assert user.must_change_password is True
    assert user.account_status.value == "Active"
    assert user.password_hash not in repr(user)
    entry = AuditTrail.from_row(db.query_one(
        "SELECT * FROM audit_trails WHERE table_name = 'users' AND record_id = %s "
        "ORDER BY audit_id LIMIT 1", (accounts.admin_id,),
    ))
    assert entry.new_values["username"] == "test_admin"


def test_permission_constants_equal_the_database(db):
    rows = db.query_all("SELECT code FROM permissions")
    assert Permission.all_codes() == {row["code"] for row in rows}
