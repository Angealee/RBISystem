"""Phase 4 widgets and helpers that need no database."""

import datetime

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QComboBox, QLineEdit, QPushButton

from app.core.exceptions import ValidationError
from app.core.security import generate_temporary_password, password_policy_violations
from app.models.forms import AccountForm
from app.models.inhabitant_registration import InhabitantRegistration
from app.models.listings import PermissionMatrix, PossibleMatch, RegistrationDetails
from app.models.permission import Permission as PermissionRow
from app.models.role import Role
from app.utils.validators import (
    account_details_problems, validate_account_details, validate_remarks,
)
from app.views.dialogs.account_dialogs import TemporaryPasswordDialog, UserDialog
from app.views.dialogs.review_dialog import ReviewDialog
from app.views.main_window import MainWindow
from app.views.registrations_page import ALL_POSITION, PENDING_POSITION, RegistrationsPage
from app.views.theme import ThemeManager
from app.views.users_page import PermissionsTab

NOW = datetime.datetime(2026, 12, 2, 9, 30)


def _role(role_id, name):
    return Role(role_id, name, NOW, NOW)


def _permission(permission_id, code, module):
    return PermissionRow(permission_id, code, module, f"Do {code}", NOW)


def _matrix():
    return PermissionMatrix(
        roles=(_role(1, "Administrator"), _role(2, "Standard User")),
        permissions=(_permission(10, "user.manage", "Users"),
                     _permission(11, "report.pdf", "Reports"),
                     _permission(12, "report.excel", "Reports")),
        granted=frozenset({(1, 10), (1, 11), (1, 12), (2, 11)}),
        locked=frozenset({(1, 10)}),
    )


def test_generated_passwords_satisfy_the_policy_and_differ():
    passwords = {generate_temporary_password("clerk") for _ in range(40)}
    assert len(passwords) == 40
    for password in passwords:
        assert len(password) == 14
        assert password_policy_violations(password, "clerk") == []
        assert not set(password) & set("0O1lI")


def test_account_details_are_checked_and_cleaned():
    details = validate_account_details(
        " clerk.one ", " Clerk@Example.test ", " Cora  Ann ", "dela Cruz", " ")
    assert details == ("clerk.one", "Clerk@Example.test", "Cora Ann", "dela Cruz", None)
    _, problems = account_details_problems("x", "mail", "", "R2D2", None)
    assert len(problems) == 4
    with pytest.raises(ValidationError, match="Remarks is required"):
        validate_remarks("  ")
    assert validate_remarks(" Wrong   household ") == "Wrong household"


def test_permission_tab_tracks_changes(gui):
    ThemeManager(gui, "light")
    tab = PermissionsTab()
    tab.set_matrix(_matrix())
    assert tab.requested() == _matrix().granted
    assert not tab.save_button.isEnabled()

    cell = tab._cells[(2, 12)]
    cell.setCheckState(Qt.CheckState.Checked)
    assert tab.has_changes() and tab.save_button.isEnabled()
    assert tab.requested() == _matrix().granted | {(2, 12)}
    cell.setCheckState(Qt.CheckState.Unchecked)
    assert not tab.has_changes()

    locked = tab._cells[(1, 10)]
    assert not locked.flags() & Qt.ItemFlag.ItemIsUserCheckable
    assert locked.checkState() == Qt.CheckState.Checked


def test_user_dialog_round_trip(gui):
    roles = (_role(1, "Administrator"), _role(2, "Standard User"))
    dialog = UserDialog(roles)
    assert dialog.form().role_id is None and dialog.admin_password() == ""
    dialog.username.setText("clerk")
    dialog.email.setText("c@example.test")
    dialog.first_name.setText("Cora")
    dialog.last_name.setText("Reyes")
    dialog.role.setCurrentIndex(2)
    assert dialog.form() == AccountForm(
        "clerk", "c@example.test", "Cora", "Reyes", 2, middle_name="")


def test_temporary_password_dialog_copies_to_the_clipboard(gui):
    dialog = TemporaryPasswordDialog("Account created", "clerk", "Abc-123-secret")
    assert dialog.password_box.isReadOnly() and dialog.submit_button is None
    dialog.copy_button.click()
    assert QGuiApplication.clipboard().text() == "Abc-123-secret"
    assert not dialog.copy_note.isHidden()


def _details(status="Pending", remarks=None, matches=()):
    request = InhabitantRegistration.from_row({
        "request_id": 7, "household_id": 3, "relationship_to_head": "Son",
        "last_name": "Cruz", "first_name": "Ana", "middle_name": None, "ext": None,
        "date_of_birth": datetime.date(2000, 1, 2), "place_of_birth": "Sample City",
        "sex": "Female", "marital_status": "Single", "citizenship": "Filipino",
        "occupation": None, "status": status, "submitted_by": 5, "submitted_at": NOW,
        "reviewed_by": None, "reviewed_at": None, "review_remarks": remarks,
        "approved_inhabitant_id": None, "pending_identity_key": None, "updated_at": NOW,
    })
    return RegistrationDetails(request, "HH-0003", "5 Sample Street, Zone 1", "Staff, Sam",
                               matches)


def test_review_dialog_for_a_reviewer(gui):
    match = PossibleMatch.from_row({
        "id": 1, "full_name": "Cruz, Ana", "date_of_birth": datetime.date(2000, 1, 2),
        "household_number": "HH-0001", "archived": 0, "reason": "Same name and birth date"})
    dialog = ReviewDialog(_details(matches=(match,)), can_decide=True)
    assert dialog.submit_button.text() == "Approve" and dialog.reject_button is not None
    assert [m.reason for m in dialog.matches.records.rows] == ["Same name and birth date"]
    asked = []
    dialog.reject_requested.connect(asked.clear)  # a plain list method, not a widget
    asked.append("waiting")
    dialog.remarks.setText("Not this household")
    dialog.reject_button.click()
    assert asked == [] and dialog.remarks_text() == "Not this household"


def test_review_dialog_for_a_submitter_is_read_only(gui):
    dialog = ReviewDialog(_details("Rejected", "Wrong household"), can_decide=False)
    assert dialog.submit_button is None and dialog.reject_button is None
    assert dialog.remarks is None


def test_registration_page_status_filter(gui):
    page = RegistrationsPage()
    assert page.group_filter.isHidden()
    page.show_status(PENDING_POSITION)
    assert page.query().status == "Pending"
    page.show_status(ALL_POSITION)
    assert page.query().status is None and not page.query().archived


def test_badge_on_a_sidebar_item(gui):
    window = MainWindow("Rey Admin", "Administrator", [
        ("dashboard", "Dashboard", 6), ("registrations", "Registrations", 4)])
    window.show()
    window.set_badge("registrations", 3)
    button = window.nav_buttons["registrations"]
    assert button.pill.text() == "3" and not button.pill.isHidden()
    assert "3 waiting" in button.accessibleName()          # the title is also its accessible name
    window.set_badge("registrations", 0)
    assert button.pill.isHidden() and button.accessibleName() == "Registrations"
    window.select_module("registrations")
    assert window.page_title.text() == "Registrations"


@pytest.mark.parametrize("make_dialog", [
    lambda: UserDialog((_role(1, "Administrator"),)),
    lambda: ReviewDialog(_details(), can_decide=True),
], ids=["user", "review"])
def test_error_messages_never_squash_these_forms(gui, make_dialog):
    ThemeManager(gui, "light")
    dialog = make_dialog()
    dialog.show()
    dialog.show_error("\n".join(f"Problem number {n} with a field." for n in range(6)))
    for _ in range(3):
        gui.processEvents()
    for widget in dialog.findChildren(QLineEdit) + dialog.findChildren(QComboBox):
        if widget.isVisible() and not isinstance(widget.parent(), QComboBox):
            assert widget.height() >= 30, (widget, widget.height())
    for button in dialog.findChildren(QPushButton):
        if button.isVisible():
            assert button.height() >= 28, (button.text(), button.height())
