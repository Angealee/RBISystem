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
    assert page.tabs.isTabVisible(1) and page.tabs.currentIndex() == 0
    page.tabs.setCurrentWidget(page.admin_box)
    assert page.admin_tiles["last_backup"].value.text() == "never"
    assert any(e.username == "demo_admin" or e.action == "CREATE" for e in page.events.records.rows)
    assert "residents per household" in page.tiles["total_households"].detail.text()
    assert "under 18" in page.charts["pyramid"].summary.text()
    for card in page.charts.values():
        assert card.picture.pixmap() is not None and not card.picture.pixmap().isNull()
    assert page.message_line.text() == ""


def test_charts_can_be_read_as_numbers(open_demo_app):
    app = open_demo_app()
    card = go(app, "dashboard").page.charts["pyramid"]
    assert card.stack.currentWidget() is card.picture
    card.view.buttons[1].click()                       # Table
    assert card.stack.currentWidget() is card.table and card.view.current() == 1
    assert card.table.rowCount() == 17 and card.table.columnCount() == 3
    assert card.table.horizontalHeaderItem(1).text() == "Male"
    card.view.buttons[0].click()                       # Chart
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
    assert not page.tabs.isTabVisible(1) and page.tabs.tabBar().isHidden()
    assert page.tiles["total_residents"].value.text() != "—"


# ------------------------------------------------------------
# Reports
# ------------------------------------------------------------
def _card(reports, title):
    return next(card for card in reports.page.cards.values() if card.report.title == title)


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
    assert len(page.cards) == 6

    masterlist = _card(reports, "Masterlist by household")
    assert set(masterlist.buttons) == {"pdf", "excel"} and masterlist.description.text()
    asked = _save_to(reports, monkeypatch, tmp_path / "masterlist")
    masterlist.buttons["pdf"].click()
    assert asked[0][1] == "pdf" and asked[0][0].startswith("Masterlist_by_household_")
    assert (tmp_path / "masterlist.pdf").read_bytes().startswith(b"%PDF")
    assert "Saved" in page.message_line.text() and "audit trail" in page.message_line.text()

    masterlist.buttons["excel"].click()
    assert load_workbook(tmp_path / "masterlist.xlsx")["Residents"].max_row > 100

    assert set(_card(reports, "Audit trail").buttons) == {"excel"}
    _save_to(reports, monkeypatch, None)
    _card(reports, "Demographic summary").buttons["pdf"].click()
    assert page.message_line.text() == ""                 # an old message is cleared
    exported = run(demo_db, "SELECT action FROM audit_trails WHERE user_id = %s "
                            "AND action LIKE 'EXPORT_%%'", (demo_world.admin.user_id,))
    assert sorted(row["action"] for row in exported) == ["EXPORT_EXCEL", "EXPORT_PDF"]


def test_cancelling_the_save_dialog_does_nothing(open_demo_app, tmp_path, monkeypatch):
    app = open_demo_app()
    reports = go(app, "reports")
    _save_to(reports, monkeypatch, None)
    _card(reports, "Masterlist by household").buttons["pdf"].click()
    assert reports.page.message_line.text() == "" and list(tmp_path.glob("*.pdf")) == []


def test_individual_record_asks_whose_it_is(open_demo_app, tmp_path, monkeypatch):
    app = open_demo_app()
    reports = go(app, "reports")
    card = _card(reports, "Individual resident record")
    assert set(card.buttons) == {"pdf"}
    asked = _save_to(reports, monkeypatch, tmp_path / "person")

    card.buttons["pdf"].click()
    dialog = reports.dialog
    assert 0 < dialog.results.count() <= 20 and not asked          # nothing saved yet

    dialog.search.setText("zzzzzzzz")
    dialog.search.returnPressed.emit()
    assert "No resident matches" in dialog.status.text() and not dialog.submit_button.isEnabled()

    dialog.search.setText("a")
    dialog.search.returnPressed.emit()
    assert 0 < dialog.results.count() <= 20 and dialog.submit_button.isEnabled()
    dialog.submit_button.click()
    assert reports.dialog is None and (tmp_path / "person.pdf").read_bytes().startswith(b"%PDF")
    assert "Saved" in reports.page.message_line.text()


def test_a_problem_is_shown_not_raised(open_demo_app, tmp_path, monkeypatch):
    app = open_demo_app()
    reports = go(app, "reports")
    _save_to(reports, monkeypatch, tmp_path / "missing" / "file")
    _card(reports, "Masterlist by household").buttons["pdf"].click()
    assert "folder you chose does not exist" in reports.page.message_line.text()


def test_standard_user_sees_only_pdf_reports(open_app, tmp_path, monkeypatch):
    app = open_app("staff")
    reports = go(app, "reports")
    page = reports.page
    assert [card.report.title for card in page.cards.values()] == [
        "Masterlist by household", "Residents by zone", "Demographic summary",
        "Individual resident record"]
    assert all(set(card.buttons) == {"pdf"} for card in page.cards.values())
    _save_to(reports, monkeypatch, tmp_path / "zones")
    _card(reports, "Residents by zone").buttons["pdf"].click()
    assert (tmp_path / "zones.pdf").exists()
