"""Phase 6: dashboard figures and report files, against a database of made-up households."""

import datetime

import pytest
from openpyxl import load_workbook

from app.core.exceptions import PermissionDeniedError, RecordNotFoundError, ValidationError
from app.models.forms import ListQuery
from tests.integration.helpers import run

ALL_REPORTS = [
    ("masterlist", "pdf"), ("masterlist", "excel"), ("by_zone", "pdf"), ("by_zone", "excel"),
    ("summary", "pdf"), ("summary", "excel"), ("resident", "pdf"), ("audit", "excel"),
    ("users", "excel"),
]


def _first_resident(services) -> int:
    return services.inhabitants.search(ListQuery(page_size=1)).items[0].id


def _export_events(connection, user_id, action):
    return run(connection, "SELECT * FROM audit_trails WHERE user_id = %s AND action = %s "
                           "ORDER BY audit_id DESC", (user_id, action))


# ------------------------------------------------------------
# Dashboard
# ------------------------------------------------------------
def test_dashboard_figures_match_the_database(demo, demo_db, demo_world):
    snapshot = demo.dashboard.snapshot()
    kpis = snapshot.kpis
    residents = run(demo_db, "SELECT COUNT(*) AS n FROM v_inhabitant_profile")[0]["n"]
    households = run(demo_db, "SELECT COUNT(*) AS n FROM households "
                              "WHERE archived_at IS NULL")[0]["n"]
    assert kpis.total_residents == residents and kpis.total_households == households == 60
    assert kpis.male_count + kpis.female_count == residents
    assert kpis.minor_count + kpis.voting_age_count == residents
    assert 0 < kpis.average_household_size < 10 and kpis.senior_count <= kpis.voting_age_count
    assert sum(r.inhabitant_count for r in snapshot.pyramid) == residents
    assert sum(z.inhabitant_count for z in snapshot.zones) == residents
    assert sum(c.inhabitant_count for c in snapshot.civil) == residents
    assert len(snapshot.months) == 12
    assert sum(m.registered_count for m in snapshot.months) == residents  # all added this year
    assert snapshot.months[-1].registered_count == kpis.new_this_month


def test_only_the_administrator_gets_the_monitoring_panel(demo, sign_in):
    panel = demo.dashboard.snapshot().admin
    assert panel.active_users >= 1 and panel.last_backup is None   # nothing was backed up yet
    assert panel.recent_events and panel.failed_logins_24h >= 0
    assert sign_in("staff").dashboard.snapshot().admin is None


def test_changes_made_outside_the_application_are_counted(demo, demo_db):
    before = demo.dashboard.snapshot().admin.direct_changes_24h
    run(demo_db, "UPDATE inhabitants SET occupation = 'Edited in Workbench' WHERE id = 1")
    try:
        assert demo.dashboard.snapshot().admin.direct_changes_24h == before + 1
        latest = demo.dashboard.snapshot().admin.recent_events[0]
        assert latest.username == "DIRECT_SQL"
    finally:
        run(demo_db, "UPDATE inhabitants SET occupation = NULL WHERE id = 1")


# ------------------------------------------------------------
# Who may produce what
# ------------------------------------------------------------
def test_administrator_is_offered_everything(demo):
    offered = {(r.key, f) for r in demo.reports.available() for f in r.formats}
    assert offered == set(ALL_REPORTS)


def test_standard_user_is_offered_pdf_only(staff):
    offered = staff.reports.available()
    assert {r.key for r in offered} == {"masterlist", "by_zone", "summary", "resident"}
    assert all(r.formats == ("pdf",) for r in offered)


def test_standard_user_cannot_export_excel_or_admin_reports(staff, tmp_path, records_dba):
    for key, fmt in (("masterlist", "excel"), ("audit", "excel"), ("users", "excel")):
        with pytest.raises(PermissionDeniedError):
            staff.reports.export(key, fmt, tmp_path / "x")
    assert list(tmp_path.iterdir()) == []
    user_id = staff.sessions.require().user_id
    denied = run(records_dba, "SELECT COUNT(*) AS n FROM audit_trails WHERE user_id = %s "
                              "AND action = 'ACCESS_DENIED'", (user_id,))[0]["n"]
    assert denied >= 3


def test_requests_that_make_no_sense_are_refused(demo, tmp_path):
    with pytest.raises(ValidationError, match="not available"):
        demo.reports.export("nonsense", "pdf", tmp_path / "a")
    with pytest.raises(ValidationError, match="not available"):
        demo.reports.export("audit", "pdf", tmp_path / "a")
    with pytest.raises(ValidationError, match="Choose a resident"):
        demo.reports.export("resident", "pdf", tmp_path / "a")
    with pytest.raises(ValidationError, match="folder"):
        demo.reports.export("masterlist", "pdf", tmp_path / "missing" / "a")
    with pytest.raises(RecordNotFoundError):
        demo.reports.export("resident", "pdf", tmp_path / "a", resident_id=999_999_999)
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------
# Files and the audit trail
# ------------------------------------------------------------
def test_every_report_is_produced_and_audited(demo, demo_db, demo_world, tmp_path):
    user_id = demo_world.admin.user_id
    resident = _first_resident(demo)
    seen = {a: len(_export_events(demo_db, user_id, a)) for a in ("EXPORT_PDF", "EXPORT_EXCEL")}
    for key, fmt in ALL_REPORTS:
        result = demo.reports.export(key, fmt, tmp_path / f"{key}_{fmt}",
                                     resident if key == "resident" else None)
        assert result.path.suffix == (".pdf" if fmt == "pdf" else ".xlsx")
        assert result.path.stat().st_size == result.size_bytes > 1000
        assert result.rows >= 1
    assert sorted(p.suffix for p in tmp_path.iterdir()).count(".part") == 0

    pdf_events = _export_events(demo_db, user_id, "EXPORT_PDF")
    excel_events = _export_events(demo_db, user_id, "EXPORT_EXCEL")
    assert len(pdf_events) - seen["EXPORT_PDF"] == 4
    assert len(excel_events) - seen["EXPORT_EXCEL"] == 5
    pdf_events, excel_events = pdf_events[:4], excel_events[:5]       # this test's, newest first
    assert all(e["module"] == "Reports" and e["source"] == "APP" for e in pdf_events + excel_events)
    titles = " ".join(e["description"] for e in pdf_events)
    assert "Masterlist by household" in titles and "Individual resident record" in titles
    assert not any(str(tmp_path) in e["description"] for e in pdf_events)   # only the file name
    individual = next(e for e in pdf_events if "Individual" in e["description"])
    assert (individual["table_name"], individual["record_id"]) == ("inhabitants", resident)


def test_extension_is_added_and_an_existing_file_is_replaced(demo, tmp_path):
    target = tmp_path / "list"
    first = demo.reports.export("summary", "pdf", target)
    assert first.path == tmp_path / "list.pdf"
    target.with_suffix(".pdf").write_bytes(b"old")
    second = demo.reports.export("summary", "pdf", tmp_path / "list.PDF")
    assert second.path.read_bytes().startswith(b"%PDF")


def test_an_unaudited_export_leaves_no_file(demo, tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise RuntimeError("audit trail unavailable")

    monkeypatch.setattr(demo.reports._audit, "log_event", refuse)
    with pytest.raises(RuntimeError):
        demo.reports.export("masterlist", "pdf", tmp_path / "x.pdf")
    assert list(tmp_path.iterdir()) == []


def test_a_locked_destination_is_reported_kindly(demo, tmp_path):
    target = tmp_path / "busy.pdf"
    target.mkdir()                       # a folder with that name: the file cannot be replaced
    with pytest.raises(ValidationError, match="could not be saved"):
        demo.reports.export("summary", "pdf", target)
    assert [p.name for p in tmp_path.iterdir()] == ["busy.pdf"]


def test_excel_masterlist_holds_every_resident_in_address_order(demo, tmp_path):
    result = demo.reports.export("masterlist", "excel", tmp_path / "m")
    sheet = load_workbook(result.path)["Residents"]
    rows = list(sheet.iter_rows(min_row=2, values_only=True))
    assert len(rows) == result.rows == len(demo.insights.load().residents)
    keys = [(r[0].casefold(), (r[1] or "").casefold(), r[2].casefold(), r[4], r[5]) for r in rows]
    assert keys == sorted(keys)
    assert sheet.freeze_panes == "A2" and sheet.cell(1, 8).value == "Full name"


def test_a_name_that_looks_like_a_formula_becomes_text(demo, demo_db, tmp_path):
    run(demo_db, "UPDATE inhabitants SET last_name = '=2+2' WHERE id = 3")
    try:
        result = demo.reports.export("masterlist", "excel", tmp_path / "m")
        names = [r[7] for r in load_workbook(result.path)["Residents"].iter_rows(
            min_row=2, values_only=True)]
        hostile = [n for n in names if "=2+2" in n]
        assert hostile and all(n.startswith("'=2+2") for n in hostile)
        demo.reports.export("masterlist", "pdf", tmp_path / "m")        # the PDF copes too
    finally:
        run(demo_db, "UPDATE inhabitants SET last_name = 'Restored' WHERE id = 3")


def test_audit_and_account_sheets_hold_no_secrets(demo, tmp_path):
    audit = load_workbook(demo.reports.export("audit", "excel", tmp_path / "a").path)
    headers = [c.value for c in audit["Audit trail"][1]]
    assert "Description" in headers and not any("value" in h.lower() for h in headers)
    users = load_workbook(demo.reports.export("users", "excel", tmp_path / "u").path)
    headers = [c.value.lower() for c in users["Accounts"][1]]
    assert "username" in headers and not any("password" in h or "hash" in h for h in headers)
    rows = list(users["Accounts"].iter_rows(min_row=2, values_only=True))
    assert any(r[0] == "demo_admin" for r in rows)


def test_summary_workbook_has_one_sheet_per_table(demo, tmp_path):
    book = load_workbook(demo.reports.export("summary", "excel", tmp_path / "s").path)
    assert book.sheetnames == ["About", "Key figures", "Age and sex", "Zones", "Civil status",
                               "Monthly"]
    figures = dict(book["Key figures"].iter_rows(min_row=2, values_only=True))
    assert figures["Residents"] == demo.dashboard.snapshot().kpis.total_residents
    assert len(list(book["Monthly"].iter_rows(min_row=2))) == 12


def test_archived_resident_has_no_individual_record(admin, tmp_path):
    household = admin.households.create(_household(admin)).household_id
    resident = admin.inhabitants.add(household, _person()).record_id
    assert admin.reports.export("resident", "pdf", tmp_path / "a", resident_id=resident).rows == 1
    admin.inhabitants.archive(resident, "Moved away")
    with pytest.raises(RecordNotFoundError):
        admin.reports.export("resident", "pdf", tmp_path / "b", resident_id=resident)


def _household(services):
    from tests.integration.helpers import household_form
    return household_form(services.database)


def _person():
    from tests.integration.helpers import resident_form
    return resident_form(date_of_birth=datetime.date(1975, 4, 4), relationship_to_head="Head")
