"""End to end: drive the record screens against a real database."""

from app.models.listings import LookupKind
from app.views.login_view import LoginView
from app.views.widgets.form_dialog import select_data
from tests.integration.helpers import letters
from tests.integration.ui_helpers import (
    choose_household as _choose_household,
    fill_person as _fill_person,
    find as _find,
    go as _go,
    press as _press,
    register_household as _register_household,
    submit as _submit,
)

WRONG = "Wrong-Passphrase-000!"


def test_administrator_full_record_journey(open_app, records_world):
    app = open_app("admin")
    password = records_world.admin.password
    suffix = letters(6)
    first_number, second_number = f"UI-{suffix}-1", f"UI-{suffix}-2"
    head_name, member_name = "Head" + suffix, "Member" + suffix

    # Address: add, rename, delete a zone
    address = _go(app, "address")
    tab = address.page.lists[LookupKind.ZONE]
    assert not tab.buttons["delete"].isHidden() and not tab.buttons["delete"].isEnabled()
    tab.buttons["add"].click()
    address.dialog.name.setText(f"Zone {suffix}")
    address.dialog.submit_button.click()
    row = [item.name for item in tab.table.records.rows].index(f"Zone {suffix}")
    tab.table.selectRow(row)
    tab.buttons["delete"].click()
    address.dialog.submit_button.click()
    assert f"Zone {suffix}" not in [item.name for item in tab.table.records.rows]
    assert "deleted" in address.page.message_line.text()

    # Households: invalid entry stays open, then two households
    households = _go(app, "households")
    dialog = _press(households, "add")
    assert dialog.number.text().startswith("HH-")
    dialog.submit_button.click()
    assert households.dialog is dialog and "House number is required" in \
        dialog.message_label.text()
    _register_household(households, first_number, head_name)
    _register_household(households, second_number)
    assert _find(households, first_number).member_count == 1

    # Residents: add, edit, name a new head
    residents = _go(app, "inhabitants")
    dialog = _press(residents, "add")
    _choose_household(dialog, first_number)
    _fill_person(dialog.fields, member_name, "Spouse")
    _submit(residents, "resident was added")
    _find(residents, member_name)
    dialog = _press(residents, "edit")
    dialog.fields.occupation.setText("Engineer")
    _submit(residents, "changes were saved")

    households = _go(app, "households")
    _find(households, first_number)
    members = _press(households, "members")
    names = [m.last_name for m in members.table.records.rows]
    members.table.selectRow(names.index(member_name))
    members.head_button.click()
    question = households.head_dialog
    question.submit_button.click()  # nothing chosen yet
    assert "relationship" in question.message_label.text()
    select_data(question.relationship, "Spouse")
    question.submit_button.click()
    assert households.head_dialog is None
    roles = {m.last_name: m.relationship_to_head.value for m in members.table.records.rows}
    assert roles == {member_name: "Head", head_name: "Spouse"}
    members.cancel_button.click()

    # Transfer, history, archive, restore, purge
    residents = _go(app, "inhabitants")
    _find(residents, member_name)
    dialog = _press(residents, "transfer")
    _choose_household(dialog, second_number)
    _submit(residents, "transferred")
    assert _find(residents, member_name).household_number == second_number

    history = _press(residents, "history")
    assert [e.action for e in history.table.records.rows] == [
        "UPDATE", "UPDATE", "UPDATE", "CREATE"]
    assert "household id" in history.details.toPlainText()
    history.cancel_button.click()

    dialog = _press(residents, "archive")
    dialog.reason.setText("Moved away")
    _submit(residents, "archived")
    _find(residents, member_name, archived=True)
    assert residents.page.action_buttons["edit"].isHidden()
    _press(residents, "restore")
    _submit(residents, "restored")
    _find(residents, member_name)
    dialog = _press(residents, "archive")
    dialog.reason.setText("Entered twice")
    _submit(residents, "archived")
    _find(residents, member_name, archived=True)
    dialog = _press(residents, "purge")
    dialog.password.set_text(WRONG)
    dialog.submit_button.click()
    assert residents.dialog is dialog and "Incorrect password" in dialog.message_label.text()
    assert dialog.password.text() == ""
    dialog.password.set_text(password)
    _submit(residents, "permanently deleted")
    assert residents.page.table.records.rows == ()


def test_standard_user_screens(open_app):
    app = open_app("staff")
    suffix = letters(6)

    address = _go(app, "address")
    tab = address.page.lists[LookupKind.STREET]
    assert tab.buttons["add"].isHidden() and not tab.read_only_note.isHidden()

    households = _go(app, "households")
    dialog = _press(households, "add")
    assert "approval" in dialog.add_head.text()
    dialog.cancel_button.click()
    _register_household(households, f"ST-{suffix}")
    _find(households, f"ST-{suffix}")
    assert households.page.action_buttons["purge"].isHidden()

    residents = _go(app, "inhabitants")
    dialog = _press(residents, "add")
    assert dialog.submit_button.text() == "Submit for approval"
    _choose_household(dialog, f"ST-{suffix}")
    _fill_person(dialog.fields, "Queued" + suffix, "Daughter")
    _submit(residents, "sent to the Administrator")
    assert residents.page.action_buttons["purge"].isHidden()


def test_lock_and_sign_out_close_record_forms(open_app):
    app = open_app("admin")
    households = _go(app, "households")
    dialog = _press(households, "add")
    assert dialog.isVisible()
    app.controller.lock()
    assert not dialog.isVisible() and not app.window.isVisible()
    app.controller.lock_controller.view.sign_out_button.click()
    assert isinstance(app.window, LoginView)


def test_sign_out_closes_an_open_form(open_app):
    app = open_app("admin")
    dialog = _press(_go(app, "households"), "add")
    app.window.account_menu.sign_out_action.trigger()
    assert not dialog.isVisible()


def test_losing_access_is_shown_on_the_page(open_app, records_world, root_db_records):
    app = open_app("staff")
    root_db_records("Inactive", records_world.staff.user_id)
    try:
        app.window.nav_buttons["households"].click()
        page = app.controller.pages["households"].page
        assert "not allowed" in page.message_line.text()
    finally:
        root_db_records("Active", records_world.staff.user_id)


def test_archiving_offers_undo_that_restores_the_record(open_app, admin):
    from tests.integration.helpers import household_form, resident_form
    household_id = admin.households.create(household_form(admin.database)).household_id
    resident_id = admin.inhabitants.add(household_id, resident_form(
        last_name="Undo" + letters(6), relationship_to_head="Head")).record_id
    name = admin.inhabitants.get(resident_id).last_name

    app = open_app("admin")
    residents = _go(app, "inhabitants")
    _find(residents, name)
    dialog = _press(residents, "archive")
    dialog.reason.setText("Undo test")
    dialog.submit_button.click()
    toast = app.window.toasts.toasts[-1]
    assert toast.action_button.text() == "Undo" and "was archived" in toast.text
    assert admin.inhabitants.get(resident_id).archived_at is not None

    toast.action_button.click()
    assert admin.inhabitants.get(resident_id).archived_at is None
    assert "was restored" in residents.page.message_line.text()
