"""Least-privilege tests: what each database account may and may not do."""

import os
import subprocess

import pytest

from app.core.credentials import get_database_password
from app.core.database import connect_database
from scripts.setup_database import MYSQL_BIN, PROJECT_ROOT
from tests.integration.helpers import (
    ACCESS_DENIED_ROUTINE, ACCESS_DENIED_TABLE, db_error, insert, run, unique,
)

FORBIDDEN_FOR_APPLICATION = [
    "INSERT INTO audit_trails (action, module, description, source, db_account) "
    "VALUES ('X', 'X', 'X', 'APP', 'x')",
    "UPDATE audit_trails SET action = 'MODIFIED'",
    "DELETE FROM audit_trails",
    "TRUNCATE TABLE audit_trails",
    "DROP TABLE audit_trails",
    "ALTER TABLE audit_trails ADD COLUMN test_column VARCHAR(50)",
    "CREATE TABLE intruder (id INT)",
    "DROP TRIGGER prevent_audit_delete",
    "DELETE FROM users",
    "DELETE FROM households",
    "DELETE FROM inhabitants",
    "DELETE FROM inhabitant_registrations",
    "DELETE FROM password_history",
    "INSERT INTO roles (role_name) VALUES ('Intruder')",
    "UPDATE permissions SET code = 'x'",
    "UPDATE barangay_name SET barangay = 'x'",
    "SELECT * FROM mysql.user",
]


@pytest.mark.parametrize("statement", FORBIDDEN_FOR_APPLICATION)
def test_application_account_is_denied(app_db, statement):
    with db_error(ACCESS_DENIED_TABLE):
        run(app_db, statement)


@pytest.mark.parametrize("statement", [
    "CALL sp_write_audit('DELETE', 'X', 'forged', 'x', 1, NULL, NULL, NULL)",
    "CALL sp_require_permission(1, 'x')",
])
def test_application_cannot_call_internal_procedures(app_db, statement):
    with db_error(ACCESS_DENIED_ROUTINE):
        run(app_db, statement)


def test_application_can_read_the_audit_trail(app_db):
    assert run(app_db, "SELECT COUNT(*) AS total FROM audit_trails")[0]["total"] > 0


@pytest.mark.parametrize("table", ["streets", "zone", "sitio"])
def test_application_can_fully_manage_unused_lookups(app_db, table):
    record_id = insert(app_db, table, {"name": unique("Lookup")})
    run(app_db, f"UPDATE {table} SET name = %s WHERE id = %s", (unique("Renamed"), record_id))
    run(app_db, f"DELETE FROM {table} WHERE id = %s", (record_id,))
    assert run(app_db, f"SELECT id FROM {table} WHERE id = %s", (record_id,)) == []


def test_every_stored_program_is_owned_by_the_locked_account(root_db, database_name):
    rows = run(root_db, """
        SELECT DEFINER AS definer FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = %s
        UNION ALL SELECT DEFINER FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = %s
        UNION ALL SELECT DEFINER FROM information_schema.VIEWS WHERE TABLE_SCHEMA = %s
    """, (database_name,) * 3)
    assert rows
    assert {row["definer"] for row in rows} == {"rbi_owner@localhost"}
    create_user = run(root_db, "SHOW CREATE USER 'rbi_owner'@'localhost'")[0]
    assert "ACCOUNT LOCK" in " ".join(str(value) for value in create_user.values())


def test_old_audit_account_is_removed(root_db):
    assert run(root_db, "SELECT User FROM mysql.user WHERE User = 'rbi_audit'") == []


def test_backup_account_is_read_only(dba_settings, database_name):
    connection = connect_database(
        "rbi_backup", get_database_password("rbi_backup"), database_name,
        dba_settings.host, dba_settings.port,
    )
    try:
        for statement in (
            "INSERT INTO streets (name) VALUES ('x')",
            "UPDATE streets SET name = 'x'",
            "DROP TABLE streets",
            "DROP TRIGGER prevent_audit_delete",
        ):
            with db_error(ACCESS_DENIED_TABLE):
                run(connection, statement)
    finally:
        connection.close()


def test_backup_account_can_dump_the_data(dba_settings, database_name):
    completed = subprocess.run(
        [
            str(MYSQL_BIN / "mariadb-dump.exe"), "--protocol=TCP", "-h", dba_settings.host,
            "-P", str(dba_settings.port), "-u", "rbi_backup", "--single-transaction",
            "--skip-triggers", database_name,
        ],
        capture_output=True,
        env={**os.environ, "MYSQL_PWD": get_database_password("rbi_backup")},
        check=False,
    )
    assert completed.returncode == 0, completed.stderr.decode("utf-8", "replace")
    dump = completed.stdout.decode("utf-8", "replace")
    assert "CREATE TABLE `inhabitants`" in dump
    assert "INSERT INTO `permissions`" in dump


def test_manual_verification_script_fails_exactly_where_expected(dba_settings, database_name):
    """database/99_verify_tests.sql must produce one error for each of its 10 tests."""
    completed = subprocess.run(
        [
            str(MYSQL_BIN / "mysql.exe"), "--protocol=TCP", "-h", dba_settings.host,
            "-P", str(dba_settings.port), "-u", dba_settings.user, "--force", "--table",
            f"--database={database_name}",
        ],
        input=(PROJECT_ROOT / "database" / "99_verify_tests.sql").read_bytes(),
        capture_output=True,
        env={**os.environ, "MYSQL_PWD": dba_settings.password},
        check=False,
    )
    errors = [
        line for line in completed.stderr.decode("utf-8", "replace").splitlines()
        if line.startswith("ERROR")
    ]
    assert len(errors) == 10, errors
    assert "All test data was rolled back" in completed.stdout.decode("utf-8", "replace")
