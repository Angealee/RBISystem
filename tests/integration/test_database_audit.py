"""Audit trail and purge tests."""

import json

from app.core.security import hash_password
from tests.integration.helpers import (
    NO_REFERENCED_ROW, SIGNAL_RAISED, archive, audit_rows, db_error, new_household,
    new_inhabitant, new_registration, run, set_context, unique,
)


def test_change_records_who_what_and_where(app_db, accounts):
    set_context(app_db, accounts.staff_id)
    household_id = new_household(app_db)
    [row] = audit_rows(app_db, "households", household_id)
    assert (row["user_id"], row["username"]) == (accounts.staff_id, "test_staff")
    assert (row["action"], row["source"], row["workstation"]) == ("CREATE", "TRIGGER", "TEST-PC")
    assert row["db_account"].startswith("rbi_app@")
    assert row["old_values"] is None
    assert json.loads(row["new_values"])["id"] == household_id
    assert row["created_at"] is not None


def test_username_cannot_be_faked_by_the_client(app_db, accounts):
    set_context(app_db, accounts.staff_id)
    run(app_db, "SET @app_username = 'test_admin'")
    [row] = audit_rows(app_db, "households", new_household(app_db))
    assert row["username"] == "test_staff"


def test_unknown_user_id_blocks_the_change(app_db):
    set_context(app_db, 999999)
    with db_error(NO_REFERENCED_ROW):
        new_household(app_db)


def test_change_outside_the_application_is_labelled(root_db):
    [row] = audit_rows(root_db, "households", new_household(root_db))
    assert (row["user_id"], row["username"]) == (None, "DIRECT_SQL")
    assert not row["db_account"].startswith("rbi_app@")


def test_update_keeps_old_and_new_values(app_db, accounts):
    set_context(app_db, accounts.admin_id)
    inhabitant_id = new_inhabitant(app_db, new_household(app_db), first_name="maria")
    run(app_db, "UPDATE inhabitants SET first_name = 'Maria' WHERE id = %s", (inhabitant_id,))
    run(app_db, "UPDATE inhabitants SET first_name = 'Maria' WHERE id = %s", (inhabitant_id,))
    rows = audit_rows(app_db, "inhabitants", inhabitant_id)
    # The case-only correction is recorded; the repeated no-op update is not.
    assert [row["action"] for row in rows] == ["CREATE", "UPDATE"]
    assert json.loads(rows[1]["old_values"])["first_name"] == "maria"
    assert json.loads(rows[1]["new_values"])["first_name"] == "Maria"


def test_archive_and_restore_are_named(app_db, accounts):
    set_context(app_db, accounts.staff_id)
    inhabitant_id = new_inhabitant(app_db, new_household(app_db))
    archive(app_db, "inhabitants", inhabitant_id, accounts.staff_id)
    run(app_db, "UPDATE inhabitants SET archived_at = NULL, archived_by = NULL, "
                "archive_reason = NULL WHERE id = %s", (inhabitant_id,))
    actions = [row["action"] for row in audit_rows(app_db, "inhabitants", inhabitant_id)]
    assert actions == ["CREATE", "ARCHIVE", "RESTORE_RECORD"]


def test_password_hashes_never_reach_the_audit_trail(app_db, accounts):
    set_context(app_db, accounts.staff_id)
    before = len(audit_rows(app_db, "users", accounts.staff_id))
    run(app_db, "UPDATE users SET failed_login_attempts = 2, last_login_at = NOW() "
                "WHERE user_id = %s", (accounts.staff_id,))
    assert len(audit_rows(app_db, "users", accounts.staff_id)) == before

    run(app_db, "UPDATE users SET password_hash = %s WHERE user_id = %s",
        (hash_password("Another-Passphrase-77!"), accounts.staff_id))
    latest = audit_rows(app_db, "users", accounts.staff_id)[-1]
    assert json.loads(latest["new_values"])["password_changed"] == "yes"
    leaks = run(app_db, "SELECT COUNT(*) AS total FROM audit_trails "
                        "WHERE old_values LIKE %s OR new_values LIKE %s",
                ("%$2b$%", "%$2b$%"))
    assert leaks[0]["total"] == 0


def test_first_account_is_attributed_to_setup(app_db, accounts):
    assert audit_rows(app_db, "users", accounts.admin_id)[0]["username"] == "SYSTEM_SETUP"
    assert audit_rows(app_db, "users", accounts.staff_id)[0]["username"] == "DIRECT_SQL"


def test_permission_changes_are_audited(app_db, accounts):
    set_context(app_db, accounts.admin_id)
    ids = run(app_db, "SELECT r.role_id, p.permission_id FROM roles r JOIN permissions p "
                      "WHERE r.role_name = 'Standard User' AND p.code = 'report.excel'")[0]
    pair = (ids["role_id"], ids["permission_id"])
    run(app_db, "INSERT INTO role_permissions (role_id, permission_id) VALUES (%s, %s)", pair)
    run(app_db, "DELETE FROM role_permissions WHERE role_id = %s AND permission_id = %s", pair)
    rows = audit_rows(app_db, "role_permissions", ids["role_id"])[-2:]
    assert [row["action"] for row in rows] == ["GRANT_PERMISSION", "REVOKE_PERMISSION"]
    assert "report.excel" in rows[0]["description"]


def test_application_events_are_logged(app_db, accounts):
    marker = unique("login")
    run(app_db, "CALL sp_log_event(%s, %s, 'LOGIN', 'Authentication', %s, NULL, NULL)",
        (accounts.admin_id, "ignored-name", marker))
    run(app_db, "CALL sp_log_event(NULL, %s, 'LOGIN_FAILED', 'Authentication', %s, NULL, NULL)",
        ("' OR '1'='1", marker))
    rows = run(app_db, "SELECT * FROM audit_trails WHERE description = %s ORDER BY audit_id",
               (marker,))
    assert [(row["username"], row["source"]) for row in rows] == [
        ("test_admin", "APP"), ("' OR '1'='1", "APP"),
    ]


def test_data_change_events_cannot_be_forged(app_db):
    for action in ("CREATE", "UPDATE", "DELETE", "PURGE"):
        with db_error(SIGNAL_RAISED, containing="triggers only"):
            run(app_db, "CALL sp_log_event(NULL, 'x', %s, 'Inhabitants', 'forged', NULL, NULL)",
                (action,))


# ------------------------------------------------------------
# Purge (the procedures manage their own transaction, so these
# tests leave data behind in the disposable test database)
# ------------------------------------------------------------

def _archived_resident(connection, user_id):
    household_id = new_household(connection)
    inhabitant_id = new_inhabitant(connection, household_id)
    archive(connection, "inhabitants", inhabitant_id, user_id)
    connection.commit()
    return household_id, inhabitant_id


def _exists(connection, table, record_id):
    return bool(run(connection, f"SELECT id FROM {table} WHERE id = %s", (record_id,)))


def test_standard_user_cannot_purge(app_db, accounts):
    _, inhabitant_id = _archived_resident(app_db, accounts.admin_id)
    with db_error(SIGNAL_RAISED, containing="inhabitant.purge"):
        run(app_db, "CALL sp_purge_inhabitant(%s, %s)", (inhabitant_id, accounts.staff_id))
    assert _exists(app_db, "inhabitants", inhabitant_id)


def test_active_resident_cannot_be_purged(app_db, accounts):
    inhabitant_id = new_inhabitant(app_db, new_household(app_db))
    app_db.commit()
    with db_error(SIGNAL_RAISED, containing="Only an archived"):
        run(app_db, "CALL sp_purge_inhabitant(%s, %s)", (inhabitant_id, accounts.admin_id))
    assert _exists(app_db, "inhabitants", inhabitant_id)


def test_administrator_purges_an_approved_resident(app_db, accounts):
    set_context(app_db, accounts.admin_id)
    household_id = new_household(app_db)
    request_id = new_registration(app_db, household_id, accounts.staff_id)
    inhabitant_id = new_inhabitant(app_db, household_id)
    run(app_db, "UPDATE inhabitant_registrations SET status = 'Approved', reviewed_by = %s, "
                "reviewed_at = NOW(), approved_inhabitant_id = %s WHERE request_id = %s",
        (accounts.admin_id, inhabitant_id, request_id))
    archive(app_db, "inhabitants", inhabitant_id, accounts.admin_id)
    app_db.commit()
    set_context(app_db, accounts.staff_id)

    run(app_db, "CALL sp_purge_inhabitant(%s, %s)", (inhabitant_id, accounts.admin_id))

    assert not _exists(app_db, "inhabitants", inhabitant_id)
    purge_row = audit_rows(app_db, "inhabitants", inhabitant_id)[-1]
    assert (purge_row["action"], purge_row["user_id"]) == ("PURGE", accounts.admin_id)
    assert json.loads(purge_row["old_values"])["id"] == inhabitant_id
    link = run(app_db, "SELECT approved_inhabitant_id AS link FROM inhabitant_registrations "
                       "WHERE request_id = %s", (request_id,))
    assert link[0]["link"] is None
    # The procedure restores the caller's audit context.
    assert run(app_db, "SELECT @app_user_id AS id")[0]["id"] == accounts.staff_id


def test_household_purge_needs_an_empty_archived_household(app_db, accounts):
    set_context(app_db, accounts.admin_id)
    household_id, inhabitant_id = _archived_resident(app_db, accounts.admin_id)
    request_id = new_registration(app_db, household_id, accounts.staff_id)
    run(app_db, "UPDATE inhabitant_registrations SET status = 'Rejected', reviewed_by = %s, "
                "reviewed_at = NOW(), review_remarks = 'test' WHERE request_id = %s",
        (accounts.admin_id, request_id))
    archive(app_db, "households", household_id, accounts.admin_id)
    app_db.commit()

    call = "CALL sp_purge_household(%s, %s)"
    with db_error(SIGNAL_RAISED, containing="every member record"):
        run(app_db, call, (household_id, accounts.admin_id))
    run(app_db, "CALL sp_purge_inhabitant(%s, %s)", (inhabitant_id, accounts.admin_id))
    with db_error(SIGNAL_RAISED, containing="household.purge"):
        run(app_db, call, (household_id, accounts.staff_id))
    run(app_db, call, (household_id, accounts.admin_id))

    assert not _exists(app_db, "households", household_id)
    assert audit_rows(app_db, "households", household_id)[-1]["action"] == "PURGE"
    assert audit_rows(app_db, "inhabitant_registrations", request_id)[-1]["action"] == "PURGE"
