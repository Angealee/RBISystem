"""Seed data and dashboard view tests."""

import datetime

from tests.integration.helpers import (
    archive, first_id, new_household, new_inhabitant, new_registration, run,
)

STANDARD_PERMISSIONS = {
    "dashboard.view",
    "inhabitant.view", "inhabitant.update", "inhabitant.archive", "inhabitant.restore",
    "household.view", "household.create", "household.update", "household.archive",
    "household.restore",
    "registration.submit", "address.view", "report.pdf", "audit.view_own", "insights.view",
}
ADMIN_ONLY_PERMISSIONS = {
    "dashboard.view_admin", "inhabitant.create", "inhabitant.purge", "household.purge",
    "registration.review", "address.manage", "report.excel", "user.manage", "role.manage",
    "audit.view_all", "backup.create", "backup.restore",
}


def _permissions(connection, role_name):
    rows = run(connection, "SELECT p.code FROM role_permissions rp "
                           "JOIN roles r ON r.role_id = rp.role_id "
                           "JOIN permissions p ON p.permission_id = rp.permission_id "
                           "WHERE r.role_name = %s", (role_name,))
    return {row["code"] for row in rows}


def test_permission_matrix(app_db):
    assert _permissions(app_db, "Standard User") == STANDARD_PERMISSIONS
    assert _permissions(app_db, "Administrator") == STANDARD_PERMISSIONS | ADMIN_ONLY_PERMISSIONS


def _born(years_ago: int) -> str:
    today = datetime.date.today()
    return datetime.date(today.year - years_ago, 1, 1).isoformat()


def _kpis(connection):
    return run(connection, "SELECT * FROM v_dashboard_kpis")[0]


def test_dashboard_counts_only_active_records(app_db, accounts):
    before = _kpis(app_db)
    zone_id = first_id(app_db, "zone")
    zone_before = run(app_db, "SELECT * FROM v_population_by_zone WHERE zone_id = %s",
                      (zone_id,))[0]

    household_id = new_household(app_db)
    new_inhabitant(app_db, household_id, 1, sex="Male", date_of_birth=_born(85))
    new_inhabitant(app_db, household_id, 2, relationship_to_head="Son",
                   date_of_birth=_born(10))
    hidden = new_inhabitant(app_db, household_id, 3, relationship_to_head="Daughter",
                            date_of_birth=_born(30))
    archive(app_db, "inhabitants", hidden, accounts.admin_id)
    new_registration(app_db, household_id, accounts.staff_id)

    after = _kpis(app_db)
    changes = {key: after[key] - before[key] for key in before if key != "average_household_size"}
    assert changes == {
        "total_residents": 2, "total_households": 1, "male_count": 1, "female_count": 1,
        "minor_count": 1, "voting_age_count": 1, "senior_count": 1, "new_this_month": 2,
        "pending_registrations": 1,
    }
    zone_after = run(app_db, "SELECT * FROM v_population_by_zone WHERE zone_id = %s",
                     (zone_id,))[0]
    assert zone_after["inhabitant_count"] - zone_before["inhabitant_count"] == 2
    assert zone_after["household_count"] - zone_before["household_count"] == 1


def test_views_compute_age_and_address(app_db):
    inhabitant_id = new_inhabitant(app_db, new_household(app_db), date_of_birth=_born(85),
                                   middle_name="Cruz", ext="Jr.")
    profile = run(app_db, "SELECT * FROM v_inhabitant_profile WHERE inhabitant_id = %s",
                  (inhabitant_id,))[0]
    assert profile["age"] == 85
    assert profile["age_group"] == "Senior (60+)"
    assert profile["full_name"].endswith("Maria Cruz Jr.")
    assert "SAMPLE BARANGAY" in profile["full_address"]
    bands = {row["age_band"] for row in run(app_db, "SELECT * FROM v_age_sex_pyramid")}
    assert "80+" in bands


def test_every_view_is_readable_by_the_application(app_db):
    for view in (
        "v_inhabitant_profile", "v_population_by_zone", "v_age_sex_pyramid", "v_civil_status",
        "v_household_size", "v_dashboard_kpis", "v_monthly_registrations",
        "v_audit_summary_daily",
    ):
        run(app_db, f"SELECT * FROM {view} LIMIT 1")
