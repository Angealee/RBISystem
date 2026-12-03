"""The action bar and "More" menu, filter chips, keys and the column chooser."""

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidgetAction

from app.core.config import AppSettings, load_settings, save_settings
from app.models.backup import FacetOptions
from app.views.audit_page import AuditPage
from app.views.households_page import HouseholdsPage
from app.views.inhabitants_page import InhabitantsPage
from app.views.main_window import MainWindow
from app.views.registrations_page import RegistrationsPage
from app.views.widgets.action_bar import ActionBar, DangerItem
from app.views.widgets.record_table import ROW_HEIGHT


def _settle(gui):
    for _ in range(3):
        gui.processEvents()


def _resident(number=1):
    return type("Row", (), {
        "id": number, "full_name": "Santos, Ana", "household_number": "HH-1", "age": 30,
        "sex": "Female", "relationship_to_head": "Head", "marital_status": "Single",
        "address": "1 Rizal", "archived_at": None})()


def _entries(menu):
    """The visible entries of a menu, with "-" for a separator line."""
    return ["-" if a.isSeparator() else a.text() for a in menu.actions() if a.isVisible()]


def _chosen(page):
    asked = []
    page.action_requested.connect(asked.append)
    return asked


# ------------------------------------------------------------ action bar
def test_one_primary_button_and_the_rest_in_the_menu(gui):
    page = InhabitantsPage()
    bar = page.action_bar
    assert bar.primary.text() == "+ Add resident" and bar.primary.objectName() == "primary"
    assert page.action_buttons["add"] is bar.primary
    entries = _entries(bar.menu)
    assert entries[:3] == ["Edit", "Transfer", "Restore"]
    assert entries[-2:] == ["Archive", "Delete permanently"]       # destructive actions last
    assert entries[-3] == "-" and "Columns" in entries


def test_destructive_entries_are_red_items_that_work(gui):
    bar = ActionBar((("add", "Add"), ("edit", "Edit"), ("purge", "Delete permanently")),
                    danger=("purge",))
    asked = []
    bar.triggered.connect(asked.append)
    action = bar.handles["purge"].action
    assert isinstance(action, QWidgetAction)
    item = action.defaultWidget()
    assert isinstance(item, DangerItem) and item.objectName() == "menuDanger"
    item.click()
    bar.handles["edit"].click()
    bar.primary.click()
    assert asked == ["purge", "edit", "add"]


def test_hidden_or_disabled_actions_do_nothing(gui):
    page = InhabitantsPage()
    asked = _chosen(page)
    page.set_action("edit", True, False)
    page.set_action("purge", False)
    assert not page.action_buttons["edit"].isEnabled() and page.action_buttons["purge"].isHidden()
    page.action_buttons["edit"].click()
    page.action_buttons["purge"].click()
    assert asked == []


def test_the_more_button_disappears_when_it_would_be_empty(gui):
    bar = ActionBar((("add", "Add"), ("edit", "Edit")))
    assert not bar.more.isHidden()
    bar.set_action("edit", False)
    assert bar.more.isHidden() and not bar.popup_at(QPoint(0, 0))


def test_registrations_lead_with_review_next(gui):
    page = RegistrationsPage()
    assert page.action_bar.primary.text() == "Review next"
    assert page.action_buttons["oldest"] is page.action_bar.primary


# ------------------------------------------------------------ keys and mouse
def test_enter_opens_and_delete_archives_the_selected_row(gui):
    page = InhabitantsPage()
    page.show()
    page.table.set_rows([_resident()])
    asked, opened = _chosen(page), []
    page.table.open_requested.connect(lambda: opened.append(True))
    page.set_action("archive", True, True)

    QTest.keyClick(page.table, Qt.Key.Key_Delete)             # nothing selected yet
    assert asked == []
    page.table.selectRow(0)
    QTest.keyClick(page.table, Qt.Key.Key_Return)
    QTest.keyClick(page.table, Qt.Key.Key_Delete)
    assert opened == [True] and asked == ["archive"]


def test_delete_does_nothing_when_archiving_is_not_offered(gui):
    page = InhabitantsPage()
    page.table.set_rows([_resident()])
    page.table.selectRow(0)
    asked = _chosen(page)
    page.set_action("archive", False)
    QTest.keyClick(page.table, Qt.Key.Key_Delete)
    assert asked == []


def test_right_click_selects_the_row_and_opens_the_same_menu(gui):
    page = InhabitantsPage()
    page.resize(900, 500)
    page.show()
    page.table.set_rows([_resident(1), _resident(2)])
    _settle(gui)
    point = page.table.visualRect(page.table.records.index(1, 0)).center()
    page.table.customContextMenuRequested.emit(point)
    _settle(gui)
    assert page.selected().id == 2 and page.action_bar.menu.isVisible()
    page.action_bar.menu.close()


def test_page_shortcuts(gui):
    window = MainWindow("Ana Admin", "Administrator",
                        [("dashboard", "Dashboard", 6), ("inhabitants", "Residents", 3)])
    page = InhabitantsPage()
    window.set_page("inhabitants", page)
    window.show()
    window.select_module("inhabitants")
    window.activateWindow()
    _settle(gui)
    asked, reloaded = _chosen(page), []
    page.query_changed.connect(lambda: reloaded.append(True))
    QTest.keyClick(window, Qt.Key.Key_N, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClick(window, Qt.Key.Key_F5)
    QTest.keyClick(window, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
    _settle(gui)
    assert asked == ["add"] and reloaded == [True] and page.search_input.hasFocus()

    window.select_module("dashboard")                       # a hidden page keeps quiet
    _settle(gui)
    QTest.keyClick(window, Qt.Key.Key_N, Qt.KeyboardModifier.ControlModifier)
    assert asked == ["add"]


# ------------------------------------------------------------ filters
def test_set_filters_show_as_chips_that_remove_them(gui):
    page = HouseholdsPage()
    bar = page.filter_bar
    page.set_group_options([("Zone 1", 1), ("Zone 2", 2)])
    assert bar.button.text() == "Filters" and bar.chips == [] and bar.chip_area.isHidden()
    page.group_filter.setCurrentIndex(1)
    page.status_filter.setCurrentIndex(1)
    assert bar.button.text() == "Filters (2)"
    assert [c.text() for c in bar.chips] == ["Zone 1  ×", "Archived records  ×"]
    assert bar.chips[0].accessibleName() == "Remove filter Zone 1"

    changes = []
    page.query_changed.connect(lambda: changes.append(True))
    bar.chips[0].click()
    assert page.query().zone_id is None and page.query().archived and changes == [True]
    assert bar.button.text() == "Filters (1)" and bar.clear_button.isHidden()


def test_clear_all_resets_everything_with_one_reload(gui):
    page = HouseholdsPage()
    page.set_group_options([("Zone 1", 1)])
    page.search_input.setText("rizal")
    page.group_filter.setCurrentIndex(1)
    page.status_filter.setCurrentIndex(1)
    changes = []
    page.query_changed.connect(lambda: changes.append(True))
    page.filter_bar.clear_button.click()
    query = page.query()
    assert (query.search, query.zone_id, query.archived) == ("", None, False)
    assert changes == [True] and page.filter_bar.chips == []


def test_a_single_filter_stays_in_the_row_and_keeps_its_view(gui):
    page = RegistrationsPage()
    assert page.filter_bar.inline and page.filter_bar.button is None
    page.show_status(3)
    page.clear_filters()
    assert page.status_filter.currentIndex() == 3 and page.filter_bar.chips == []


def test_audit_filters_live_in_the_panel(gui):
    page = AuditPage()
    page.set_facets(FacetOptions(actions=("LOGIN",), modules=("auth",), tables=()))
    page.action_filter.setCurrentIndex(1)
    page.record_input.setText("7")
    assert [c.text() for c in page.filter_bar.chips] == ["LOGIN  ×", "Record id: 7  ×"]
    assert page.action_filter.window() is page.filter_bar.popover
    page.set_scope(False)                                   # no user filter for staff
    assert page.user_input.isHidden() and not page.scope_note.isHidden()
    page.clear_filters()
    assert page.filter_bar.chips == [] and page.filter_bar.button.text() == "Filters"


def test_the_filter_panel_opens_and_closes(gui):
    page = HouseholdsPage()
    page.show()
    page.filter_bar.button.click()
    assert page.filter_bar.popover.isVisible() and page.status_filter.isVisible()
    page.filter_bar.button.click()
    assert not page.filter_bar.popover.isVisible()


# ------------------------------------------------------------ rows and columns
def test_comfortable_rows_and_fewer_columns(gui):
    page = InhabitantsPage()
    assert page.table.verticalHeader().defaultSectionSize() == ROW_HEIGHT == 40
    assert page.table.visible_columns() == ["Name", "Household", "Age", "Relationship"]
    assert HouseholdsPage().table.visible_columns() == [
        "Household", "Street", "Zone", "Head", "Members"]


def test_choosing_columns(gui):
    page = InhabitantsPage()
    table, saved = page.table, []
    page.columns_changed.connect(lambda name, shown: saved.append((name, shown)))
    by_name = {a.text(): a for a in table.column_actions}
    assert not by_name["Name"].isEnabled()                  # the first column always stays
    by_name["Address"].trigger()
    assert "Address" in table.visible_columns()
    assert saved[-1] == ("residents", ["Name", "Household", "Age", "Relationship", "Address"])
    by_name["Household"].trigger()
    assert "Household" not in table.visible_columns()
    table.reset_columns_action.trigger()
    assert table.visible_columns() == table.default_columns()


def test_saved_columns_are_restored_and_unknown_names_ignored(gui):
    page = InhabitantsPage()
    page.restore_columns({"residents": ("Sex", "Gone")})
    assert page.table.visible_columns() == ["Name", "Sex"]
    page.restore_columns({"residents": ("Gone",)})
    assert page.table.visible_columns() == page.table.default_columns()
    page.restore_columns({})
    assert page.table.visible_columns() == page.table.default_columns()


def test_column_choices_are_kept_in_the_settings_file(tmp_path):
    path = tmp_path / "config.ini"
    assert load_settings(path).columns == {}
    save_settings(AppSettings(columns={"residents": ("Name", "Civil status"),
                                       "audit": ("When",)}), path)
    assert load_settings(path).columns == {
        "residents": ("Name", "Civil status"), "audit": ("When",)}


def test_the_menu_works_with_the_keyboard_including_red_items(gui):
    page = InhabitantsPage()
    page.show()
    for key in ("restore", "purge"):
        page.set_action(key, False)
    asked = _chosen(page)
    menu = page.action_bar.menu

    def press(key):
        QTest.keyClick(gui.focusWidget() if menu.isAncestorOf(gui.focusWidget()) else menu, key)
        _settle(gui)

    menu.popup(QPoint(10, 10))
    _settle(gui)
    for _ in range(5):                     # Edit, Transfer, History, Columns, Archive
        press(Qt.Key.Key_Down)
    item = page.action_buttons["archive"].action.defaultWidget()
    assert item.hasFocus()
    press(Qt.Key.Key_Up)                   # and back out of the red item
    assert not item.hasFocus() and menu.activeAction().text() == "Columns"
    press(Qt.Key.Key_Down)
    press(Qt.Key.Key_Return)
    assert asked == ["archive"] and not menu.isVisible()
