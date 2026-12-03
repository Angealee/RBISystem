"""The split-screen sign-in screens, form conventions and the info button."""

import datetime
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QLineEdit, QMainWindow

from app.models.backup import BackupInfo
from app.views.change_password_view import ChangePasswordView
from app.views.connection_view import ConnectionView
from app.views.dialogs.record_dialogs import ConfirmDialog, NameDialog, PasswordConfirmDialog
from app.views.dialogs.resident_dialog import ResidentDialog
from app.views.dialogs.restore_dialog import RestoreDialog
from app.views.first_admin_view import FirstAdminView
from app.views.lock_view import LockView
from app.views.login_view import LoginView
from app.views.theme import ThemeManager
from app.views.widgets.form_dialog import FormDialog
from app.views.widgets.info_button import InfoButton

SCREENS = {
    "login": LoginView,
    "first-admin": FirstAdminView,
    "change-password": lambda: ChangePasswordView("clerk", forced=True),
    "lock": lambda: LockView("Juana Dela Cruz"),
    "connection": lambda: ConnectionView("127.0.0.1", 3306, "rbi_db"),
}


def _settle(gui):
    for _ in range(4):
        gui.processEvents()


def _labels(widget):
    return [label.text() for label in widget.findChildren(QLabel)
            if label.objectName() == "fieldLabel"]


# ------------------------------------------------------------ sign-in screens
@pytest.mark.parametrize("make_view", SCREENS.values(), ids=SCREENS.keys())
def test_wide_screens_show_the_brand_panel_and_narrow_ones_do_not(gui, monkeypatch, make_view):
    ThemeManager(gui, "light")
    view = make_view()
    view.show()
    view.resize(1100, 700)
    _settle(gui)
    assert view.brand_panel.isVisible() and view.product_caption.isHidden()
    assert view.brand_panel.geometry().right() < view.card.mapTo(view, view.card.rect().topLeft()).x()

    view.resize(700, 600)                      # the panel must not stop the window narrowing
    _settle(gui)
    assert view.width() == 700
    assert view.brand_panel.isHidden() and not view.product_caption.isHidden()


def test_the_panel_names_the_barangay_when_it_is_known(gui):
    view = LoginView()
    assert view.brand_panel.place_label.isHidden()
    view.set_place("Sample Barangay, Sample City")
    assert view.brand_panel.place_label.text() == "Sample Barangay, Sample City"
    assert not view.brand_panel.place_label.isHidden()
    view.set_place("")
    assert view.brand_panel.place_label.isHidden()


def test_a_password_change_over_the_application_has_no_panel(gui):
    window = QMainWindow()
    view = ChangePasswordView("clerk", forced=False, parent=window)
    assert view.brand_panel is None and view.product_caption.isHidden()
    view.set_place("ignored")


def test_secondary_buttons_on_sign_in_screens_are_quiet(gui):
    view = LockView("Juana Dela Cruz")
    assert view.unlock_button.objectName() == "primary"
    assert view.sign_out_button.objectName() == "ghost"


# ------------------------------------------------------------ forms
def test_cancel_is_quiet_and_sits_left_of_the_main_button(gui):
    dialog = NameDialog("Add street", 50)
    dialog.show()
    _settle(gui)
    assert dialog.cancel_button.objectName() == "ghost"
    assert dialog.cancel_button.x() < dialog.submit_button.x()
    information = FormDialog("History", None)
    assert information.cancel_button.text() == "Close"
    assert information.cancel_button.objectName() == ""           # a lone button keeps its outline


@pytest.mark.parametrize(("make_dialog", "first"), [
    (lambda: NameDialog("Add street", 50), lambda d: d.name),
    (lambda: ResidentDialog(()), lambda d: d.household),
    (lambda: PasswordConfirmDialog("Delete", "Sure?"), lambda d: d.password.input),
], ids=["name", "resident", "password"])
def test_the_first_field_has_the_cursor(gui, make_dialog, first):
    dialog = make_dialog()
    dialog.show()
    dialog.activateWindow()
    _settle(gui)
    assert gui.focusWidget() is first(dialog)


def test_enter_submits_and_escape_cancels(gui):
    dialog = NameDialog("Add street", 50)
    submitted = []
    dialog.submitted.connect(lambda: submitted.append(True))
    dialog.show()
    dialog.activateWindow()
    _settle(gui)
    QTest.keyClick(dialog.name, Qt.Key.Key_Return)
    assert submitted == [True] and dialog.isVisible()
    QTest.keyClick(dialog.name, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


def test_optional_fields_say_so_in_their_label(gui):
    dialog = ResidentDialog(())
    labels = _labels(dialog)
    for name in ("Middle name", "Name extension", "Occupation"):
        assert f"{name} (optional)" in labels
    assert all(line.placeholderText() != "Optional" for line in dialog.findChildren(QLineEdit))
    assert dialog.fields.middle_name.field_label == "Middle name"   # problems still find it


def test_password_inputs_are_named_for_screen_readers(gui):
    assert LoginView().password_input.input.accessibleName() == "Password"
    assert PasswordConfirmDialog("Delete", "Sure?").password.input.accessibleName() == "Your password"


def test_a_plain_confirmation_still_works(gui):
    dialog = ConfirmDialog("Restore resident", "Return Santos, Ana?", "Restore")
    dialog.show()
    _settle(gui)
    assert dialog.submit_button.isDefault()


# ------------------------------------------------------------ shorter texts
def test_the_restore_window_is_two_lines_with_the_rest_behind_i(gui):
    backup = BackupInfo(
        path=Path("rbi.rbibackup"), created_at=datetime.datetime(2026, 12, 1, 9, 30),
        created_by="admin", size_bytes=1024, rows=1200, tables={}, checksum="ok")
    dialog = RestoreDialog(backup)
    assert dialog.summary.text().count("\n") == 1
    assert "rbi.rbibackup (1,200 rows, 2026-12-01 09:30)" in dialog.summary.text()
    assert "audit trail" in dialog.info.text_label.text()
    dialog.show()
    _settle(gui)
    dialog.info.click()
    assert dialog.info.popover.isVisible()
    dialog.info.click()
    assert not dialog.info.popover.isVisible()
    dialog.confirm.setText("RESTORE")
    assert dialog.confirmed()


def test_the_info_button_is_described(gui):
    button = InfoButton("Long explanation.", "backups")
    assert button.accessibleName() == "More information about backups"
    assert button.accessibleDescription() == "Long explanation." and button.toolTip()
    assert not button.autoDefault()
