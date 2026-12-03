"""End to end: the Phase 5 screens, driven like a user would."""

import datetime

from PySide6.QtGui import QShortcut

from app.models.forms import ListQuery
from app.views.dialogs.review_dialog import ReviewDialog
from tests.integration.helpers import household_form, letters, resident_form
from tests.integration.ui_helpers import (
    choose_household, fill_person, go, press,
)


def _select_text(combo, text):
    position = combo.findText(text)
    assert position >= 0, text
    combo.setCurrentIndex(position)


# ------------------------------------------------------------
# Algorithm Insights
# ------------------------------------------------------------
def test_insights_screen_runs_every_lab(open_demo_app):
    app = open_demo_app()
    insights = go(app, "insights")
    page = insights.page
    assert "residents and" in page.summary.text() and "loaded in" in page.summary.text()
    assert page.message_line.text() == ""

    # Search: three ways to find the same surname
    surname = insights.services.insights.load().residents[0].last_name
    page.search_input.setText(surname)
    page.search_input.returnPressed.emit()
    assert page.search_tab.table.records.rows
    names = " ".join(row.algorithm for row in page.search_tab.table.records.rows).lower()
    assert "linear" in names and "binary" in names and "hash" in names

    # Sorting
    page.sort_what.setCurrentIndex(1)
    page.sort_button.click()
    assert len(page.sort_tab.table.records.rows) >= 3

    # Quick find by household number and by resident id
    page.find_input.setText("HH-0001")
    page.find_input.returnPressed.emit()
    assert "Household HH-0001" in page.find_result.text()
    assert "Hash table of households" in page.hash_stats.toPlainText()
    page.find_input.setText("#1")
    page.find_input.returnPressed.emit()
    assert page.find_result.text().startswith("Resident #1")
    page.find_input.setText("HH-NOPE")
    page.find_input.returnPressed.emit()
    assert "Nothing found" in page.find_result.text()

    # Coverage and duplicates
    assert page.coverage_zone.count() >= 1
    page.coverage_button.click()
    assert "Step 0" in page.coverage_output.toPlainText()
    page.duplicates_button.click()
    assert "Levenshtein" in page.duplicate_summary.text()
    assert page.pairs.records.rows

    # Queue and history tab shows the navigation stacks
    page.queue_button.click()
    history = page.history_output.toPlainText()
    assert "Back stack" in history and "Forward stack" in history


def test_insights_asks_for_input_instead_of_failing(open_demo_app):
    app = open_demo_app()
    page = go(app, "insights").page
    page.search_input.setText("   ")
    page.search_input.returnPressed.emit()
    assert "Type a surname" in page.message_line.text()
    page.find_input.setText("")
    page.find_input.returnPressed.emit()
    assert "Type a resident id" in page.message_line.text()


# ------------------------------------------------------------
# Address Explorer
# ------------------------------------------------------------
def test_explorer_tab_shows_the_address_tree(open_demo_app):
    app = open_demo_app()
    address = go(app, "address")
    explorer = address.page.explorer
    address.page.tabs.setCurrentWidget(explorer)
    assert explorer.tree.topLevelItemCount() == 1
    root = explorer.tree.topLevelItem(0)
    assert root.childCount() >= 1
    counts = [pill.text() for pill in explorer.pills]          # one pill per level
    assert any(text.startswith("Households ") for text in counts) and explorer.summary.isHidden()
    address.page.explorer_requested.emit()                    # reloading keeps one set
    assert [pill.text() for pill in explorer.pills] == counts

    explorer.tree.expandAll()
    deepest = explorer.tree.topLevelItem(0)                   # the reload redrew the tree
    while deepest.childCount():
        deepest = deepest.child(0)
    assert "·" in deepest.text(0)   # a resident line: name · relationship
    explorer.tree.collapseAll()


# ------------------------------------------------------------
# Back and Forward
# ------------------------------------------------------------
def test_back_and_forward_follow_the_stacks(open_demo_app):
    app = open_demo_app()
    window = app.window
    start = window.current_module()
    go(app, "households")
    go(app, "inhabitants")
    assert window.back_button.isEnabled() and not window.forward_button.isEnabled()

    window.back_button.click()
    assert window.current_module() == "households"
    assert window.forward_button.isEnabled()
    window.back_button.click()
    assert window.current_module() == start
    assert not window.back_button.isEnabled()

    window.forward_button.click()
    assert window.current_module() == "households"

    # Visiting a new page clears what Forward could reach
    go(app, "address")
    assert not window.forward_button.isEnabled()


def test_alt_arrow_shortcuts_move_through_history(open_demo_app):
    app = open_demo_app()
    window = app.window
    shortcuts = {s.key().toString(): s for s in window.findChildren(QShortcut)}
    assert {"Alt+Left", "Alt+Right"} <= set(shortcuts)
    go(app, "households")
    go(app, "inhabitants")
    shortcuts["Alt+Left"].activated.emit()
    assert window.current_module() == "households"
    shortcuts["Alt+Right"].activated.emit()
    assert window.current_module() == "inhabitants"
    shortcuts["Alt+Right"].activated.emit()          # nothing further forward: stays put
    assert window.current_module() == "inhabitants"


# ------------------------------------------------------------
# Registration queue
# ------------------------------------------------------------
def test_registration_queue_label_and_review_oldest(open_app, admin, staff):
    household_id = admin.households.create(household_form(admin.database)).household_id
    marker = "W" + letters(6)
    ids = []
    for position, suffix in enumerate("abc", start=1):
        result = staff.inhabitants.add(household_id, resident_form(
            last_name=marker + suffix, date_of_birth=datetime.date(1990, 2, position)))
        ids.append(result.record_id)

    app = open_app("admin")
    registrations = go(app, "registrations")
    page = registrations.page
    page.search_input.setText(marker)
    page.search_input.returnPressed.emit()
    assert not page.queue_label.isHidden()
    text = page.queue_label.text()
    assert "first in, first out" in text and "3 waiting" in text
    assert marker + "a" in text          # the oldest is at the front

    dialog = press(registrations, "oldest")
    assert isinstance(dialog, ReviewDialog)
    assert registrations._target_id == min(
        item.request_id for item in admin.registrations.queue(ListQuery(status="Pending", page_size=200)).items)
    registrations.close_dialog()

    # With the filter on a decided status there is no queue to describe
    page.search_input.setText(marker + "zzz")
    page.search_input.returnPressed.emit()
    assert page.queue_label.isHidden()


# ------------------------------------------------------------
# Similar-name warning in the form
# ------------------------------------------------------------
def test_similar_name_warning_needs_a_second_press(open_app, admin):
    household_number = "SIM-" + letters(6)
    created = admin.households.create(household_form(admin.database, household_number=household_number))
    surname = "Villanueva" + letters(4)
    admin.inhabitants.add(created.household_id, resident_form(
        last_name=surname, first_name="Ana", date_of_birth=datetime.date(1992, 3, 4),
        relationship_to_head="Head"))

    app = open_app("admin")
    residents = go(app, "inhabitants")
    dialog = press(residents, "add")
    choose_household(dialog, household_number)
    fill_person(dialog.fields, surname.replace("Villanueva", "Villanuevo"), "Spouse")

    dialog.submit_button.click()
    assert residents.dialog is dialog                      # still open: a warning, not an error
    assert "press the button again" in dialog.message_label.text()

    dialog.submit_button.click()                           # the same entries confirm
    assert residents.dialog is None
    assert "resident was added" in residents.page.message_line.text()


def test_changing_the_entries_asks_again(open_app, admin):
    household_number = "SIM-" + letters(6)
    created = admin.households.create(household_form(admin.database, household_number=household_number))
    surname = "Dizon" + letters(3) + "a"   # ends in "a": the variants below differ from it
    admin.inhabitants.add(created.household_id, resident_form(
        last_name=surname, first_name="Ana", date_of_birth=datetime.date(1992, 3, 4),
        relationship_to_head="Head"))

    app = open_app("admin")
    residents = go(app, "inhabitants")
    dialog = press(residents, "add")
    choose_household(dialog, household_number)
    fill_person(dialog.fields, surname[:-1] + "q", "Spouse")
    dialog.submit_button.click()
    assert "press the button again" in dialog.message_label.text()

    dialog.fields.last_name.setText(surname[:-1] + "z")    # a different spelling: ask again
    dialog.submit_button.click()
    assert residents.dialog is dialog
    assert "press the button again" in dialog.message_label.text()
    residents.close_dialog()
