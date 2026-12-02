"""Constraint and business-rule tests, run with the application's privileges."""

import datetime

import pytest

from tests.integration.helpers import (
    CHECK_FAILED, DATA_TOO_LONG, DATA_TRUNCATED, DUPLICATE_ENTRY, ROW_IS_REFERENCED,
    SIGNAL_RAISED, archive, db_error, insert, new_household, new_inhabitant,
    new_registration, run, unique,
)

TOMORROW = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()


@pytest.mark.parametrize(("overrides", "error"), [
    ({"date_of_birth": TOMORROW}, SIGNAL_RAISED),
    ({"date_of_birth": "1879-12-31"}, CHECK_FAILED),
    ({"last_name": "   "}, CHECK_FAILED),
    ({"first_name": ""}, CHECK_FAILED),
    ({"middle_name": " "}, CHECK_FAILED),
    ({"sex": "Unknown"}, DATA_TRUNCATED),
    ({"last_name": "x" * 101}, DATA_TOO_LONG),
])
def test_invalid_resident_values_are_rejected(app_db, overrides, error):
    household_id = new_household(app_db)
    with db_error(error):
        new_inhabitant(app_db, household_id, **overrides)


def test_future_birth_date_is_rejected_on_update_and_registration(app_db, accounts):
    household_id = new_household(app_db)
    inhabitant_id = new_inhabitant(app_db, household_id)
    with db_error(SIGNAL_RAISED):
        run(app_db, "UPDATE inhabitants SET date_of_birth = %s WHERE id = %s",
            (TOMORROW, inhabitant_id))
    with db_error(SIGNAL_RAISED):
        new_registration(app_db, household_id, accounts.staff_id, date_of_birth=TOMORROW)


def test_only_one_active_head_per_household(app_db, accounts):
    household_id = new_household(app_db)
    first_head = new_inhabitant(app_db, household_id, 1)
    with db_error(DUPLICATE_ENTRY):
        new_inhabitant(app_db, household_id, 2)
    # Once the first head is archived, a new head is allowed.
    archive(app_db, "inhabitants", first_head, accounts.admin_id)
    new_inhabitant(app_db, household_id, 2)


def test_same_person_cannot_be_registered_twice(app_db):
    name = unique("Peña")
    new_inhabitant(app_db, new_household(app_db), last_name=name, first_name="Jose")
    for variant in (name.upper(), f"  {name.lower()} ", name.replace("ñ", "n")):
        with db_error(DUPLICATE_ENTRY):
            new_inhabitant(app_db, new_household(app_db), last_name=variant, first_name="jose")
    # A different birth date is a different person.
    new_inhabitant(app_db, new_household(app_db), last_name=name, first_name="Jose",
                   date_of_birth="1991-05-17")


def test_member_number_is_unique_in_a_household(app_db):
    household_id = new_household(app_db)
    new_inhabitant(app_db, household_id, 1)
    with db_error(DUPLICATE_ENTRY):
        new_inhabitant(app_db, household_id, 1, relationship_to_head="Spouse")


@pytest.mark.parametrize(("table", "column"), [
    ("streets", "street_id"), ("zone", "zone_id"), ("sitio", "sitio_id"),
])
def test_lookup_in_use_cannot_be_deleted(app_db, table, column):
    record_id = insert(app_db, table, {"name": unique("InUse")})
    new_household(app_db, **{column: record_id})
    with db_error(ROW_IS_REFERENCED):
        run(app_db, f"DELETE FROM {table} WHERE id = %s", (record_id,))


def test_archive_details_require_an_archived_row(app_db, accounts):
    household_id = new_household(app_db)
    with db_error(CHECK_FAILED):
        run(app_db, "UPDATE households SET archived_by = %s WHERE id = %s",
            (accounts.admin_id, household_id))


def test_household_with_active_members_cannot_be_archived(app_db, accounts):
    household_id = new_household(app_db)
    inhabitant_id = new_inhabitant(app_db, household_id)
    with db_error(SIGNAL_RAISED, containing="active members"):
        archive(app_db, "households", household_id, accounts.admin_id)
    archive(app_db, "inhabitants", inhabitant_id, accounts.admin_id)
    archive(app_db, "households", household_id, accounts.admin_id)


def test_archived_household_cannot_receive_members(app_db, accounts):
    household_id = new_household(app_db)
    inhabitant_id = new_inhabitant(app_db, household_id)
    archive(app_db, "inhabitants", inhabitant_id, accounts.admin_id)
    archive(app_db, "households", household_id, accounts.admin_id)
    with db_error(SIGNAL_RAISED):
        new_inhabitant(app_db, household_id, 2, relationship_to_head="Son")
    with db_error(SIGNAL_RAISED):
        run(app_db, "UPDATE inhabitants SET archived_at = NULL, archived_by = NULL, "
                    "archive_reason = NULL WHERE id = %s", (inhabitant_id,))
    with db_error(SIGNAL_RAISED):
        new_registration(app_db, household_id, accounts.staff_id)


def test_household_with_pending_registration_cannot_be_archived(app_db, accounts):
    household_id = new_household(app_db)
    new_registration(app_db, household_id, accounts.staff_id)
    with db_error(SIGNAL_RAISED, containing="pending registrations"):
        archive(app_db, "households", household_id, accounts.admin_id)


def test_registration_must_start_pending(app_db, accounts):
    with db_error(SIGNAL_RAISED, containing="must be Pending"):
        new_registration(app_db, new_household(app_db), accounts.staff_id,
                         status="Approved", reviewed_by=accounts.admin_id,
                         reviewed_at="2026-01-01 00:00:00")


def test_person_cannot_be_queued_twice(app_db, accounts):
    household_id = new_household(app_db)
    name = unique("Queue")
    new_registration(app_db, household_id, accounts.staff_id, last_name=name)
    with db_error(DUPLICATE_ENTRY):
        new_registration(app_db, household_id, accounts.staff_id, last_name=name.upper())


def _decide(connection, request_id, status, reviewer_id, remarks=None):
    run(connection, "UPDATE inhabitant_registrations SET status = %s, reviewed_by = %s, "
                    "reviewed_at = NOW(), review_remarks = %s WHERE request_id = %s",
        (status, reviewer_id, remarks, request_id))


def test_standard_user_cannot_review(app_db, accounts):
    request_id = new_registration(app_db, new_household(app_db), accounts.staff_id)
    with db_error(SIGNAL_RAISED, containing="registration.review"):
        _decide(app_db, request_id, "Approved", accounts.staff_id)


def test_rejection_requires_a_reason(app_db, accounts):
    request_id = new_registration(app_db, new_household(app_db), accounts.staff_id)
    with db_error(CHECK_FAILED):
        _decide(app_db, request_id, "Rejected", accounts.admin_id)
    _decide(app_db, request_id, "Rejected", accounts.admin_id, "Incomplete documents")


def test_a_decision_is_final(app_db, accounts):
    request_id = new_registration(app_db, new_household(app_db), accounts.staff_id)
    _decide(app_db, request_id, "Rejected", accounts.admin_id, "Wrong household")
    for statement in (
        "UPDATE inhabitant_registrations SET status = 'Approved' WHERE request_id = %s",
        "UPDATE inhabitant_registrations SET review_remarks = 'changed' WHERE request_id = %s",
        "UPDATE inhabitant_registrations SET last_name = 'Changed' WHERE request_id = %s",
    ):
        with db_error(SIGNAL_RAISED, containing="cannot be changed"):
            run(app_db, statement, (request_id,))


def test_last_active_administrator_is_protected(app_db, accounts):
    with db_error(SIGNAL_RAISED, containing="last active Administrator"):
        run(app_db, "UPDATE users SET account_status = 'Inactive' WHERE user_id = %s",
            (accounts.admin_id,))
    with db_error(SIGNAL_RAISED, containing="last active Administrator"):
        run(app_db, "UPDATE users u JOIN roles r ON r.role_name = 'Standard User' "
                    "SET u.role_id = r.role_id WHERE u.user_id = %s", (accounts.admin_id,))


def test_plain_text_password_cannot_be_stored(app_db, accounts):
    with db_error(CHECK_FAILED):
        run(app_db, "UPDATE users SET password_hash = 'plaintext' WHERE user_id = %s",
            (accounts.staff_id,))


@pytest.mark.parametrize("statement", [
    "DELETE FROM users WHERE username = 'test_staff'",
    "UPDATE audit_trails SET action = 'MODIFIED'",
    "DELETE FROM audit_trails",
])
def test_protected_rows_resist_even_the_database_administrator(root_db, statement):
    with db_error(SIGNAL_RAISED):
        run(root_db, statement)
