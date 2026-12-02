"""End to end: the dashboard and the reports screen, driven like a user would."""

from PySide6.QtGui import QColor
from openpyxl import load_workbook

from tests.integration.helpers import run
from tests.integration.ui_helpers import go


def _background(card) -> QColor:
    """The colour of the top-left corner of a chart picture."""
    return card.picture.pixmap().toImage().pixelColor(2, 2)


# ------------------------------------------------------------
# Dashboard
# ------------------------------------------------------------
def test_dashboard_shows_the_figures_and_the_admin_panel(open_demo_app, demo_db):
    app = open_demo_app()
    dashboard = go(app, "dashboard")
    page = dashboard.page
    total = run(demo_db, "SELECT COUNT(*) AS n FROM v_inhabitant_profile")[0]["n"]
    assert page.tiles["total_residents"].value.text() == f"{total:,}"
    assert page.tiles["total_households"].value.text() == "60"
    assert page.updated.text().startswith("Updated ")
    assert not page.admin_box.isHidden()
    assert page.admin_tiles["last_backup"].value.text() == "never"
    assert "demo_admin" in page.events.toPlainText() or "CREATE" in page.events.toPlainText()
    for card in page.charts.values():
        assert card.picture.pixmap() is not None and not card.picture.pixmap().isNull()
    assert page.message_line.text() == ""


def test_charts_can_be_read_as_numbers(open_demo_app):
    app = open_demo_app()
    card = go(app, "dashboard").page.charts["pyramid"]
    assert card.stack.currentWidget() is card.picture
    card.toggle.setChecked(True)
    assert card.stack.currentWidget() is card.table and card.toggle.text() == "Show chart"
    assert card.table.rowCount() == 17 and card.table.columnCount() == 3
    assert card.table.horizontalHeaderItem(1).text() == "Male"
    card.toggle.setChecked(False)
    assert card.stack.currentWidget() is card.picture


def test_charts_follow_the_theme_switch(open_demo_app):
    app = open_demo_app()
    dashboard = go(app, "dashboard")
    card = dashboard.page.charts["zones"]
    light = _background(card)
    app.toggle_theme()
    assert dashboard.theme == "dark" and app.theme.theme == "dark"
    dark = _background(card)
    assert light.lightness() > 200 and dark.lightness() < 80
    app.toggle_theme()
    assert dashboard.theme == "light" and _background(card).lightness() > 200


def test_refresh_reloads_the_figures(open_demo_app, demo_db):
    app = open_demo_app()
    dashboard = go(app, "dashboard")
    before = dashboard.page.admin_tiles["direct_changes_24h"].value.text()
    run(demo_db, "UPDATE inhabitants SET occupation = 'Refresh test' WHERE id = 2")
    try:
        dashboard.page.refresh_button.click()
        after = dashboard.page.admin_tiles["direct_changes_24h"].value.text()
        assert int(after) == int(before) + 1
    finally:
        run(demo_db, "UPDATE inhabitants SET occupation = NULL WHERE id = 2")


def test_standard_user_dashboard_has_no_admin_panel(open_app):
    app = open_app("staff")
    page = go(app, "dashboard").page
    assert page.admin_box.isHidden()
    assert page.tiles["total_residents"].value.text() != "—"


# ------------------------------------------------------------
# Reports
# ------------------------------------------------------------
def _choose(reports, title):
    titles = [report.title for report in reports.page._reports]
    reports.page.list.setCurrentRow(titles.index(title))


def _save_to(reports, monkeypatch, path):
    asked = []

    def ask(default_name, fmt):
        asked.append((default_name, fmt))
        return str(path) if path else ""

    monkeypatch.setattr(reports.page, "ask_save_path", ask)
    return asked


def test_administrator_saves_pdf_and_excel_reports(open_demo_app, demo_db, demo_world,
                                                   tmp_path, monkeypatch):
    app = open_demo_app()
    reports = go(app, "reports")
    page = reports.page
    assert page.list.count() == 6

    _choose(reports, "Masterlist by household")
    assert not page.pdf_button.isHidden() and page.pdf_button.isEnabled()
    assert not page.excel_button.isHidden() and page.excel_button.isEnabled()
    assert page.description.text()
    asked = _save_to(reports, monkeypatch, tmp_path / "masterlist")
    page.pdf_button.click()
    assert asked[0][1] == "pdf" and asked[0][0].startswith("Masterlist_by_household_")
    assert (tmp_path / "masterlist.pdf").read_bytes().startswith(b"%PDF")
    assert "Saved" in page.message_line.text() and "audit trail" in page.message_line.text()

    page.excel_button.click()
    assert load_workbook(tmp_path / "masterlist.xlsx")["Residents"].max_row > 100

    _choose(reports, "Audit trail")                       # Excel only
    assert page.pdf_button.isHidden() and not page.excel_button.isHidden()
    _choose(reports, "Demographic summary")
    assert page.message_line.text() == ""                 # an old message is cleared
    exported = run(demo_db, "SELECT action FROM audit_trails WHERE user_id = %s "
                            "AND action LIKE 'EXPORT_%%'", (demo_world.admin.user_id,))
    assert sorted(row["action"] for row in exported) == ["EXPORT_EXCEL", "EXPORT_PDF"]


def test_cancelling_the_save_dialog_does_nothing(open_demo_app, tmp_path, monkeypatch):
    app = open_demo_app()
    reports = go(app, "reports")
    _save_to(reports, monkeypatch, None)
    reports.page.pdf_button.click()
    assert reports.page.message_line.text() == "" and list(tmp_path.glob("*.pdf")) == []


def test_individual_record_needs_a_chosen_resident(open_demo_app, tmp_path, monkeypatch):
    app = open_demo_app()
    reports = go(app, "reports")
    page = reports.page
    _choose(reports, "Individual resident record")
    assert not page.resident_box.isHidden() and page.excel_button.isHidden()
    _save_to(reports, monkeypatch, tmp_path / "person")

    page.pdf_button.click()
    assert "Search for a resident" in page.message_line.text() and list(tmp_path.glob("*.pdf")) == []

    page.resident_search.setText("zzzzzzzz")
    page.resident_search.returnPressed.emit()
    assert "No resident matches" in page.message_line.text()

    page.resident_search.setText("a")
    page.resident_search.returnPressed.emit()
    assert 0 < page.resident_choice.count() <= 20
    page.pdf_button.click()
    assert (tmp_path / "person.pdf").read_bytes().startswith(b"%PDF")


def test_a_problem_is_shown_not_raised(open_demo_app, tmp_path, monkeypatch):
    app = open_demo_app()
    reports = go(app, "reports")
    _save_to(reports, monkeypatch, tmp_path / "missing" / "file")
    reports.page.pdf_button.click()
    assert "folder you chose does not exist" in reports.page.message_line.text()


def test_standard_user_sees_only_pdf_reports(open_app, tmp_path, monkeypatch):
    app = open_app("staff")
    reports = go(app, "reports")
    page = reports.page
    assert [r.title for r in page._reports] == [
        "Masterlist by household", "Residents by zone", "Demographic summary",
        "Individual resident record"]
    _choose(reports, "Residents by zone")
    assert page.excel_button.isHidden() and not page.pdf_button.isHidden()
    _save_to(reports, monkeypatch, tmp_path / "zones")
    page.pdf_button.click()
    assert (tmp_path / "zones.pdf").exists()
