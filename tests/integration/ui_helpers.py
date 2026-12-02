"""Helpers for tests that operate the screens like a user would."""

from PySide6.QtCore import Qt

from app.views.widgets.form_dialog import select_data


def go(app, module):
    """Summary: Open a module from the sidebar and return its controller."""
    app.window.nav_buttons[module].click()
    controller = app.controller.pages[module]
    assert controller.page.isVisible()
    message = getattr(controller.page, "message_line", None)
    assert message is None or message.objectName() != "error", message.text()
    return controller


def press(controller, action, page=None):
    """Summary: Click an action button and return the dialog it opened."""
    page = controller.page if page is None else page
    button = page.action_buttons[action]
    assert not button.isHidden() and button.isEnabled(), action
    button.click()
    return controller.dialog


def submit(controller, message, page=None):
    """Summary: Press the dialog's main button and expect it to close with a message."""
    page = controller.page if page is None else page
    dialog = controller.dialog
    dialog.submit_button.click()
    assert controller.dialog is None, dialog.message_label.text()
    assert message in page.message_line.text(), page.message_line.text()


def find(controller, text, archived=False, page=None):
    """Summary: Search for text, expect exactly one row, and select it."""
    page = controller.page if page is None else page
    page.status_filter.setCurrentIndex(1 if archived else 0)
    page.search_input.setText(text)
    page.search_input.returnPressed.emit()
    assert len(page.table.records.rows) == 1, (text, page.table.records.rows)
    page.table.selectRow(0)
    return page.selected()


def fill_person(fields, last_name, relationship=None):
    """Summary: Fill the resident fields with valid data."""
    fields.last_name.setText(last_name)
    fields.first_name.setText("Ana")
    fields.birth_date.setText("1992-03-04")
    fields.birth_place.setText("Sample City")
    select_data(fields.sex, "Female")
    select_data(fields.marital_status, "Married")
    if relationship:
        select_data(fields.relationship, relationship)


def choose_household(dialog, number):
    """Summary: Pick a household in a dialog by the start of its number."""
    position = dialog.household.findText(number, Qt.MatchFlag.MatchStartsWith)
    assert position >= 0, number
    dialog.household.setCurrentIndex(position)


def register_household(controller, number, head=None):
    """Summary: Register a household through the form."""
    dialog = press(controller, "add")
    dialog.number.setText(number)
    dialog.house_no.setText("5")
    dialog.street.setCurrentIndex(1)
    dialog.zone.setCurrentIndex(1)
    if head:
        dialog.add_head.setChecked(True)
        fill_person(dialog.head_fields, head)
    submit(controller, "household was registered")
