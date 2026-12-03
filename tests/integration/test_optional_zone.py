"""A household may have no zone: it is still listed, drawn and counted."""

from app.models.forms import ListQuery
from app.models.reports import NO_ZONE
from scripts.setup_database import build_database, run_sql
from scripts.upgrade_database import upgrade_database
from tests.integration.helpers import household_form, resident_form

UPGRADE_DATABASE = "rbi_db_upgrade_test"


def test_a_household_without_a_zone_appears_everywhere(admin):
    form = household_form(admin.database, zone_id=None)
    created = admin.households.create(form, resident_form(relationship_to_head="Head"))
    number = form.household_number

    found = admin.households.search(ListQuery(search=number)).items
    assert [(item.household_number, item.zone_name) for item in found] == [(number, None)]
    assert admin.households.details(created.household_id).summary.zone_name is None
    residents = admin.inhabitants.search(ListQuery(search=number)).items
    assert len(residents) == 1 and "None" not in residents[0].address

    tree = admin.explorer.tree().tree
    assert any(node.label.startswith(NO_ZONE) for node in tree.root.children)

    snapshot = admin.dashboard.snapshot()
    unzoned = [row for row in snapshot.zones if row.zone_name is None]
    assert len(unzoned) == 1 and unzoned[0].label == NO_ZONE
    assert unzoned[0].household_count >= 1
    assert sum(row.inhabitant_count for row in snapshot.zones) == snapshot.kpis.total_residents


def test_reports_include_households_without_a_zone(admin, tmp_path):
    admin.households.create(household_form(admin.database, zone_id=None),
                            resident_form(relationship_to_head="Head"))
    for key in ("masterlist", "by_zone", "summary"):
        for file_format, suffix in (("pdf", ".pdf"), ("excel", ".xlsx")):
            target = tmp_path / f"{key}{suffix}"
            admin.reports.export(key, file_format, target)
            assert target.stat().st_size > 0


def _zone_nullable(dba) -> str:
    return run_sql(
        dba, "SELECT IS_NULLABLE FROM information_schema.COLUMNS "
             f"WHERE TABLE_SCHEMA = '{UPGRADE_DATABASE}' AND TABLE_NAME = 'households' "
             "AND COLUMN_NAME = 'zone_id';").strip()


def test_upgrading_an_older_database_keeps_its_records(dba_settings):
    quiet = {"report": lambda message: None}
    build_database(dba_settings, UPGRADE_DATABASE, rebuild=True, take_backup=False, **quiet)
    run_sql(dba_settings,
            "ALTER TABLE households MODIFY zone_id BIGINT UNSIGNED NOT NULL;"
            "INSERT INTO households (barangay_id, household_number, house_no, street_id, zone_id)"
            " VALUES ((SELECT MIN(id) FROM barangay_name), 'OLD-1', '1',"
            " (SELECT MIN(id) FROM streets), (SELECT MIN(id) FROM zone));",
            UPGRADE_DATABASE)

    assert upgrade_database(dba_settings, UPGRADE_DATABASE, take_backup=False, **quiet)
    assert _zone_nullable(dba_settings) == "YES"
    count = run_sql(dba_settings, "SELECT COUNT(*) FROM households;", UPGRADE_DATABASE)
    assert count.strip() == "1"
    assert not upgrade_database(dba_settings, UPGRADE_DATABASE, take_backup=False, **quiet)
