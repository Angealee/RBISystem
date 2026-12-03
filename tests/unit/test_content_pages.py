"""The content pages: segmented controls, status pills, report cards and the audit panel."""

import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QTabWidget

from app.models.audit_trail import AuditTrail
from app.models.backup import BackupInfo
from app.models.reports import AdminPanel, DashboardKpis, ReportInfo
from app.views.address_page import AddressPage
from app.views.audit_page import AuditPage
from app.views.backup_page import BackupPage, status
from app.views.dashboard_page import DashboardPage
from app.views.dialogs.report_dialogs import ResidentPickerDialog
from app.views.insights_page import InsightsPage
from app.views.reports_page import ReportsPage
from app.views.theme import ThemeManager, current_palette
from app.views.users_page import PermissionsTab
from app.views.widgets.record_table import PILL_ROLE
from app.views.widgets.segmented import SegmentedSwitch


def _settle(gui):
    for _ in range(4):
        gui.processEvents()


def _backup(checksum="ok", problem=""):
    return BackupInfo(
        path=Path("rbi.rbibackup"), created_at=datetime.datetime(2026, 12, 1, 9, 30),
        created_by="admin", size_bytes=2048, rows=12, tables={}, checksum=checksum,
        problem=problem)


def _kpis(**changes):
    values = dict(total_residents=200, total_households=60, average_household_size=3.33,
                  male_count=90, female_count=110, minor_count=40, voting_age_count=160,
                  senior_count=30, new_this_month=5, pending_registrations=0)
    return DashboardKpis(**{**values, **changes})


# ------------------------------------------------------------ segmented controls
def test_a_segmented_switch_has_exactly_one_choice(gui):
    switch = SegmentedSwitch(("Chart", "Table"), "Show as")
    chosen = []
    switch.changed.connect(chosen.append)
    assert switch.current() == 0
    switch.buttons[1].click()
    switch.buttons[1].click()                     # clicking it again keeps it chosen
    assert switch.current() == 1 and chosen == [1]
    assert [b.property("position") for b in switch.buttons] == ["first", "last"]
    assert switch.buttons[1].accessibleName() == "Show as: Table"


def test_address_and_insights_use_segmented_tabs(gui):
    for page in (AddressPage(), InsightsPage()):
        assert page.findChild(QTabWidget).objectName() == "segmented"


# ------------------------------------------------------------ dashboard
def test_four_headline_figures_each_with_one_line(gui):
    page = DashboardPage()
    page.set_kpis(_kpis())
    assert list(page.tiles) == [
        "total_residents", "total_households", "senior_count", "pending_registrations"]
    assert page.tiles["total_households"].detail.text() == "3.3 residents per household"
    assert page.tiles["senior_count"].detail.text() == "15% of residents"
    assert page.tiles["pending_registrations"].detail.text() == "Nothing to review"
    assert page.charts["months"].summary.text() == "5 added this month"


def test_an_empty_barangay_does_not_divide_by_zero(gui):
    page = DashboardPage()
    page.set_kpis(_kpis(total_residents=0, senior_count=0))
    assert page.tiles["senior_count"].detail.text() == "0% of residents"


def test_system_health_is_offered_to_the_administrator_only(gui):
    page = DashboardPage()
    assert not page.tabs.isTabVisible(1)
    page.set_admin(AdminPanel(3, 1, 0, None, ()))
    assert page.tabs.isTabVisible(1) and page.admin_tiles["last_backup"].value.text() == "never"
    page.tabs.setCurrentIndex(1)
    page.set_admin(None)
    assert not page.tabs.isTabVisible(1) and page.tabs.currentIndex() == 0


# ------------------------------------------------------------ backup
def test_a_backup_status_is_a_short_pill(gui):
    assert status(_backup()) == ("Verified", "success")
    assert status(_backup("changed")) == ("Changed", "danger")
    assert status(_backup("missing")) == ("No checksum", "warning")
    assert status(_backup("ok", "Table list is wrong")) == ("Damaged", "danger")
    page = BackupPage()
    page.set_backups([_backup("missing")])
    column = [c.header for c in page.table.records.columns].index("Status")
    index = page.table.records.index(0, column)
    assert index.data() == "No checksum" and index.data(PILL_ROLE) == "warning"
    assert ".sha256" in index.data(Qt.ItemDataRole.ToolTipRole)      # the full reason


def test_pills_are_painted_in_both_themes(gui):
    manager = ThemeManager(gui, "light")
    page = BackupPage()
    page.set_backups([_backup()])
    page.resize(900, 500)
    page.show()
    _settle(gui)
    light = current_palette().success_soft
    assert not page.grab().isNull()
    manager.toggle()
    _settle(gui)
    assert current_palette().success_soft != light and not page.grab().isNull()
    manager.toggle()


# ------------------------------------------------------------ reports
REPORTS = (
    ReportInfo("a", "First report", "One line.", ("pdf", "excel")),
    ReportInfo("b", "Second report", "One line.", ("excel",)),
)


def test_each_report_is_a_card_with_its_formats(gui):
    page = ReportsPage()
    asked = []
    page.export_requested.connect(lambda key, fmt: asked.append((key, fmt)))
    page.set_reports(REPORTS)
    first = page.cards["a"]
    page.set_reports(REPORTS)                       # unchanged: cards are kept
    assert page.cards["a"] is first
    first.buttons["excel"].click()
    page.cards["b"].buttons["excel"].click()
    assert asked == [("a", "excel"), ("b", "excel")]
    assert not any(b.objectName() == "primary" for c in page.cards.values()
                   for b in c.buttons.values())
    assert "audit trail" in page.info.text_label.text()


def test_report_cards_stack_in_a_narrow_page(gui):
    page = ReportsPage()
    page.set_reports(REPORTS)
    page.show()
    page.resize(1000, 600)
    _settle(gui)
    assert page.cards["a"].y() == page.cards["b"].y()
    page.resize(600, 600)
    _settle(gui)
    assert page.cards["a"].y() < page.cards["b"].y()


def test_the_resident_picker_searches_as_you_type(gui):
    dialog = ResidentPickerDialog()
    searched = []
    dialog.search_requested.connect(searched.append)
    assert not dialog.submit_button.isEnabled()
    dialog.search.setText("san")
    QTest.qWait(450)
    assert searched == ["san"]
    dialog.set_residents([(7, "Santos, Ana"), (9, "Santos, Ben")])
    assert dialog.resident_id() == 7 and dialog.submit_button.isEnabled()
    dialog.set_residents([])
    assert dialog.resident_id() is None and not dialog.submit_button.isEnabled()
    assert "No resident matches" in dialog.status.text()


# ------------------------------------------------------------ audit log
def _entry(**changes):
    values = dict(
        audit_id=1, user_id=1, username="admin", action="UPDATE", module="inhabitants",
        description="Updated a resident", table_name="inhabitants", record_id=4,
        old_values={"id": 4, "occupation": "Driver", "sex": "Male"},
        new_values={"id": 4, "occupation": None, "sex": "Male"}, source="TRIGGER",
        workstation="PC-1", db_account="rbi_app@localhost",
        created_at=datetime.datetime(2026, 12, 3, 8, 15))
    return AuditTrail(**{**values, **changes})


def test_the_audit_panel_lists_only_what_changed(gui):
    page = AuditPage()
    page.show()
    page.resize(1100, 600)
    _settle(gui)
    page.table.set_rows([_entry()])
    assert page.details.isHidden()
    page.table.selectRow(0)
    _settle(gui)
    assert page.details.title.text() == "UPDATE · inhabitants #4"
    assert page.details.rows() == [("occupation", "Driver", "—")]
    assert page.details.x() > page.table.x()                      # to the right of the list
    QTest.keyClick(page.details, Qt.Key.Key_Escape)
    assert page.details.isHidden() and page.table.selected() is None


def test_backup_contents_use_the_words_of_the_screens(gui):
    page = BackupPage()
    backup = BackupInfo(
        path=Path("a.rbibackup"), created_at=None, created_by="admin", size_bytes=1, rows=3,
        tables={"zone": 1, "inhabitants": 2}, checksum="ok")
    page.set_backups([backup])
    page.table.selectRow(0)
    assert page.detail.text() == "1 zones · 2 residents"


def test_the_audit_panel_stays_beside_the_list_in_the_smallest_window(gui):
    page = AuditPage()
    page.show()
    page.resize(830, 480)
    _settle(gui)
    page.table.set_rows([_entry()])
    page.table.selectRow(0)
    _settle(gui)
    assert page.splitter.orientation() == Qt.Orientation.Horizontal
    assert 300 <= page.details.width() <= 400 < page.table.width()


def test_an_open_audit_panel_narrows_with_the_window(gui):
    page = AuditPage()
    page.show()
    page.resize(1200, 600)
    _settle(gui)
    page.table.set_rows([_entry()])
    page.table.selectRow(0)
    _settle(gui)
    assert page.details.width() >= 390
    page.resize(830, 480)
    _settle(gui)
    assert page.details.width() <= 340


def test_the_audit_panel_moves_below_in_a_narrow_page(gui):
    page = AuditPage()
    page.show()
    page.resize(700, 600)
    _settle(gui)
    page.table.set_rows([_entry(old_values=None, new_values=None, action="LOGIN",
                                table_name=None, record_id=None)])
    page.table.selectRow(0)
    _settle(gui)
    assert page.splitter.orientation() == Qt.Orientation.Vertical
    assert page.details.title.text() == "LOGIN"
    assert page.details.changes.isHidden() and not page.details.no_changes.isHidden()


# ------------------------------------------------------------ long text behind "i"
def test_long_explanations_sit_behind_the_info_button(gui):
    insights = InsightsPage()
    assert "indexes" in insights.info.text_label.text()
    for tab in (insights.search_tab, insights.sort_tab, insights.find_tab,
                insights.coverage_tab, insights.duplicates_tab, insights.queue_tab):
        assert len(tab.info.text_label.text()) > 60
    assert "merge sort" in AddressPage().explorer.info.text_label.text()
    matrix = PermissionsTab()
    assert "sign in" in matrix.info.text_label.text()
    for page in (insights, matrix, BackupPage(), ReportsPage()):
        assert all(len(label.text()) < 90 for label in page.findChildren(QLabel)
                   if label.objectName() == "muted")
