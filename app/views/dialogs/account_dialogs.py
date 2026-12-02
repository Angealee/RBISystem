"""Forms and windows of user account management."""

from collections.abc import Sequence

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QFont, QGuiApplication, QRegularExpressionValidator
from PySide6.QtWidgets import QComboBox, QLineEdit, QWidget

from app.models.forms import AccountForm
from app.models.role import Role
from app.models.user import AccountStatus, User
from app.utils.validators import LIMITS
from app.views.widgets.form_dialog import FormDialog, select_data
from app.views.widgets.password_field import PasswordField

STATUS_HELP = {
    AccountStatus.ACTIVE: "Can sign in and work.",
    AccountStatus.INACTIVE: "Cannot sign in. Use this when someone leaves.",
    AccountStatus.SUSPENDED: "Cannot sign in until an Administrator reactivates the account.",
}


def _line(key: str, placeholder: str = "") -> QLineEdit:
    line = QLineEdit()
    line.setMaxLength(LIMITS[key])
    line.setPlaceholderText(placeholder)
    return line


class UserDialog(FormDialog):
    """Creates an account (with a temporary password) or edits one."""

    def __init__(self, roles: Sequence[Role], record: User | None = None,
                 parent: QWidget | None = None) -> None:
        editing = record is not None
        super().__init__(
            "Edit user" if editing else "Add user", "Save" if editing else "Create account",
            parent, width=600)
        if not editing:
            self.add_note("A temporary password is created and shown once. The person "
                          "must choose their own password at the first sign-in.")

        self.username = _line("username", "Letters, numbers, . and _")
        self.username.setValidator(QRegularExpressionValidator(
            QRegularExpression("[A-Za-z0-9_.]*"), self.username))
        self.email = _line("email", "name@example.com")
        self.first_name = _line("first_name")
        self.middle_name = _line("middle_name", "Optional")
        self.last_name = _line("last_name")
        self.role = QComboBox()
        self.role.addItem("Select a role…", None)
        for role in roles:
            self.role.addItem(role.role_name, role.role_id)

        self.add_row(("Username", self.username), ("E-mail", self.email))
        self.add_row(("First name", self.first_name), ("Middle name", self.middle_name),
                     ("Last name", self.last_name))
        self.add_row(("Role", self.role))

        self.password: PasswordField | None = None
        if editing:
            self.username.setText(record.username)
            self.username.setReadOnly(True)  # the username never changes
            self.email.setText(record.email)
            self.first_name.setText(record.first_name)
            self.middle_name.setText(record.middle_name or "")
            self.last_name.setText(record.last_name)
            select_data(self.role, record.role_id)
            self.password = PasswordField("Only needed to change the role")
            self.add_row(("Your password", self.password))

    def form(self) -> AccountForm:
        """Summary: What was typed."""
        return AccountForm(
            username=self.username.text(), email=self.email.text(),
            first_name=self.first_name.text(), last_name=self.last_name.text(),
            role_id=self.role.currentData(), middle_name=self.middle_name.text(),
        )

    def admin_password(self) -> str:
        """Summary: The Administrator's password (edit mode), cleared after reading."""
        if self.password is None:
            return ""
        value = self.password.text()
        self.password.clear()
        return value


class StatusDialog(FormDialog):
    """Chooses whether an account is active, inactive or suspended."""

    def __init__(self, person: str, current: AccountStatus, parent: QWidget | None = None) -> None:
        super().__init__("Change account status", "Save", parent, width=480)
        self.add_note(f"Account of {person}. The change applies immediately: the person's "
                      "next action is refused.")
        self.status = QComboBox()
        for status in AccountStatus:
            self.status.addItem(f"{status.value} — {STATUS_HELP[status]}", status.value)
        select_data(self.status, current.value)
        self.add_row(("Status", self.status))
        # Blocking an account is shown as a destructive change.
        self.status.currentIndexChanged.connect(self._status_changed)
        self._status_changed()

    def _status_changed(self) -> None:
        self.set_danger(self.status.currentData() != AccountStatus.ACTIVE.value)

    def chosen_status(self) -> str:
        """Summary: The chosen status value."""
        return self.status.currentData()


class TemporaryPasswordDialog(FormDialog):
    """Shows a temporary password once."""

    def __init__(self, heading: str, person: str, password: str,
                 parent: QWidget | None = None) -> None:
        super().__init__(heading, None, parent, width=500)
        self.shown_password = password
        self.add_note(f"Temporary password for {person}. It is shown only now and is not "
                      "stored anywhere. Hand it over in person; the account must "
                      "change it at the next sign-in.")
        self.password_box = QLineEdit(password)
        self.password_box.setReadOnly(True)
        font = QFont("Consolas", 14)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.password_box.setFont(font)
        self.password_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body.addWidget(self.password_box)
        self.copy_button = self.add_action_button("Copy")
        self.copy_button.clicked.connect(self._copy)
        self.copy_note = self.add_note("")
        self.copy_note.hide()

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.shown_password)
        self.copy_note.setText("Copied to the clipboard.")
        self.copy_note.show()
