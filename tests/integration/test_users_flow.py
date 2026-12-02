"""End to end: user management, the permission matrix and the approval queue on screen."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QLabel

from app.core.permissions import Permission
from app.models.forms import ListQuery
from app.views.change_password_view import ChangePasswordView
from app.views.dialogs.account_dialogs import StatusDialog, TemporaryPasswordDialog
from app.views.dialogs.review_dialog import ReviewDialog
from app.views.main_window import MainWindow
from app.views.users_page import notes
from app.views.widgets.form_dialog import select_data
from tests.integration.helpers import Account, household_form, letters, temporary_password
from tests.integration.ui_helpers import choose_household, fill_person, go, press, submit

WRONG = "Wrong-Passphrase-000!"


def _select_user(accounts, username):
    page = accounts.page
    page.status_filter.setCurrentIndex(0)
    page.search_input.setText(username)
    page.search_input.returnPressed.emit()
    assert [row.username for row in page.table.records.rows] == [username]
    page.table.selectRow(0)
    return page.selected()


def _wrong_password_then_right(controller, dialog, password):
    dialog.password.set_text(WRONG)
    dialog.submit_button.click()
    assert controller.dialog is dialog and "Incorrect password" in dialog.message_label.text()
    dialog.password.set_text(password)
    dialog.submit_button.click()


def test_administrator_creates_and_manages_an_account(open_app, records_world):
    app = open_app("admin")
    accounts = go(app, "users").accounts
    page = accounts.page

    # Your own row cannot be deactivated or reset
    _select_user(accounts, "records_admin")
    assert not page.action_buttons["status"].isEnabled()
    assert not page.action_buttons["reset"].isEnabled()
    assert page.action_buttons["edit"].isEnabled()

    # Add an account: a temporary password is shown once
    username = "ui" + letters(8)
    dialog = press(accounts, "add")
    dialog.username.setText(username)
    dialog.email.setText(f"{username}@example.test")
    dialog.first_name.setText("Nina")
    dialog.last_name.setText("Ramos")
    dialog.submit_button.click()
    assert "Choose a role" in dialog.message_label.text()
    select_data(dialog.role, dialog.role.itemData(dialog.role.findText("Standard User")))
    dialog.submit_button.click()
    shown = accounts.dialog
    assert isinstance(shown, TemporaryPasswordDialog)
    assert username in page.message_line.text()
    temporary = shown.shown_password
    shown.copy_button.click()
    assert QGuiApplication.clipboard().text() == temporary
    accounts.close_dialog()
    assert "Temporary password" in notes(_select_user(accounts, username))

    # The new person must choose their own password before anything else
    newcomer = open_app(Account(0, username, temporary))
    assert isinstance(newcomer.window, ChangePasswordView)
    chosen = temporary_password()
    newcomer.window.current_input.set_text(temporary)
    newcomer.window.new_input.set_text(chosen)
    newcomer.window.confirmation_input.set_text(chosen)
    newcomer.window.save_button.click()
    assert isinstance(newcomer.window, MainWindow)
    assert "users" not in newcomer.window.nav_buttons
    assert "registrations" in newcomer.window.nav_buttons

    # Suspend the account
    _select_user(accounts, username)
    dialog = press(accounts, "status")
    assert isinstance(dialog, StatusDialog)
    select_data(dialog.status, "Suspended")
    dialog.submit_button.click()
    assert accounts.dialog is None
    assert _select_user(accounts, username).account_status.value == "Suspended"
    assert not page.action_buttons["unlock"].isEnabled()

    # Reset the password: the Administrator's password is needed
    dialog = press(accounts, "reset")
    _wrong_password_then_right(accounts, dialog, records_world.admin.password)
    reset = accounts.dialog
    assert isinstance(reset, TemporaryPasswordDialog) and reset.shown_password != temporary
    accounts.close_dialog()

    # History of the account is available to an Administrator
    history = press(accounts, "history")
    assert "CREATE" in [entry.action for entry in history.table.records.rows]


def test_editing_a_role_needs_the_password(open_app, new_account, records_world):
    target = new_account()
    app = open_app("admin")
    accounts = go(app, "users").accounts
    _select_user(accounts, target.username)
    dialog = press(accounts, "edit")
    assert dialog.username.isReadOnly()
    select_data(dialog.role, dialog.role.itemData(dialog.role.findText("Administrator")))
    _wrong_password_then_right(accounts, dialog, records_world.admin.password)
    assert accounts.dialog is None
    assert _select_user(accounts, target.username).role_name == "Administrator"


def test_permission_matrix_screen(open_app, records_world):
    app = open_app("admin")
    users = go(app, "users")
    tab = users.page.permissions
    controller = users.permissions
    assert users.page.tabs.isTabVisible(0) and users.page.tabs.isTabVisible(1)
    assert not tab.save_button.isEnabled()

    matrix = controller._matrix
    staff_role = next(r for r in matrix.roles if r.role_name == "Standard User")
    excel = next(p for p in matrix.permissions if p.code == Permission.REPORT_EXCEL)
    pair = (staff_role.role_id, excel.permission_id)
    assert tab._cells[pair].checkState() == Qt.CheckState.Unchecked

    # The two protected Administrator permissions cannot be switched off
    for locked in matrix.locked:
        assert not tab._cells[locked].flags() & Qt.ItemFlag.ItemIsUserCheckable

    # Ticking enables Save; Discard puts everything back
    tab._cells[pair].setCheckState(Qt.CheckState.Checked)
    assert tab.save_button.isEnabled()
    tab.discard_button.click()
    assert tab._cells[pair].checkState() == Qt.CheckState.Unchecked
    assert not tab.save_button.isEnabled()

    try:
        tab._cells[pair].setCheckState(Qt.CheckState.Checked)
        tab.save_button.click()
        _wrong_password_then_right(controller, controller.dialog, records_world.admin.password)
        assert controller.dialog is None
        assert "1 granted" in tab.message_line.text()
        assert pair in controller._matrix.granted
    finally:  # leave the shared test database as it was
        tab._cells[pair].setCheckState(Qt.CheckState.Unchecked)
        if tab.has_changes():
            tab.save_button.click()
            controller.dialog.password.set_text(records_world.admin.password)
            controller.dialog.submit_button.click()
    assert not tab.has_changes()


def _queue_a_registration(open_app, admin, last_name):
    """A Standard User files a registration through the resident form."""
    household = admin.households.create(household_form(admin.database))
    number = admin.households.get(household.household_id).household_number
    staff_app = open_app("staff")
    residents = go(staff_app, "inhabitants")
    dialog = press(residents, "add")
    choose_household(dialog, number)
    fill_person(dialog.fields, last_name, "Son")
    submit(residents, "sent to the Administrator")
    return staff_app


def _show_only(page, text):
    page.search_input.setText(text)
    page.search_input.returnPressed.emit()
    page.table.selectRow(0)


def test_registration_review_on_screen(open_app, admin):
    suffix = letters(6)
    approved_name, rejected_name = f"Okay{suffix}", f"Nope{suffix}"
    staff_app = _queue_a_registration(open_app, admin, approved_name)
    _queue_a_registration(open_app, admin, rejected_name)

    app = open_app("admin")
    badge = app.window.nav_buttons["registrations"].text()
    assert badge.startswith("Registrations (")
    waiting = int(badge.split("(")[1].rstrip(")"))
    registrations = go(app, "registrations")
    page = registrations.page
    assert page.status_filter.currentData() == "Pending"

    # A rejection needs remarks, and lowers the number beside the menu item
    _show_only(page, rejected_name)
    dialog = press(registrations, "review")
    assert isinstance(dialog, ReviewDialog)
    dialog.reject_button.click()
    assert registrations.dialog is dialog
    assert "Remarks is required" in dialog.message_label.text()
    dialog.remarks.setText("Wrong household")
    dialog.reject_button.click()
    assert registrations.dialog is None and "was rejected" in page.message_line.text()
    assert app.window.nav_buttons["registrations"].text() == f"Registrations ({waiting - 1})"

    # An approval creates the resident
    _show_only(page, approved_name)
    dialog = press(registrations, "review")
    dialog.submit_button.click()
    assert registrations.dialog is None
    assert "resident was added" in page.message_line.text()
    assert admin.inhabitants.search(ListQuery(search=approved_name)).total == 1

    # "Review oldest" opens whichever pending request has waited longest
    page.search_input.setText("")
    page.search_input.returnPressed.emit()
    if page.table.records.rows:
        assert isinstance(press(registrations, "oldest"), ReviewDialog)
        registrations.close_dialog()

    # The person who filed them sees the decisions, but cannot decide
    mine = go(staff_app, "registrations")
    assert mine.page.status_filter.currentData() is None
    assert mine.page.action_buttons["review"].isHidden()
    assert mine.page.action_buttons["oldest"].isHidden()
    _show_only(mine.page, rejected_name)
    assert mine.page.selected().status == "Rejected"
    details = press(mine, "details")
    assert isinstance(details, ReviewDialog) and details.submit_button is None
    assert any("Wrong household" in label.text() for label in details.findChildren(QLabel))
