"""Change-password screen, used both when forced and on request."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from app.views.widgets.card_dialog import CardDialog
from app.views.widgets.password_checklist import PasswordChecklist
from app.views.widgets.password_field import PasswordField


class ChangePasswordView(CardDialog):
    """Asks for the current password and a new one."""

    submit_requested = Signal(str, str, str)

    def __init__(self, username: str, forced: bool, parent: QWidget | None = None) -> None:
        subtitle = (
            "Your password is temporary. Set your own before continuing."
            if forced else "Your new password must differ from your last three."
        )
        super().__init__(
            "Change password", subtitle, card_width=520, theme_button=forced, parent=parent
        )
        if parent is None:
            self.set_size(1040, 660)
        else:
            self.resize(600, 600)
        self._username = username

        self.current_input = PasswordField()
        self.add_field("Current password", self.current_input)
        self.new_input = PasswordField()
        self.add_field("New password", self.new_input)
        self.confirmation_input = PasswordField()
        self.add_field("Repeat new password", self.confirmation_input)
        self.checklist = PasswordChecklist()
        self.body.addWidget(self.checklist)
        self.new_input.text_changed.connect(self._update_checklist)

        self.cancel_button = self.add_button("Sign out" if forced else "Cancel")
        self.cancel_button.clicked.connect(self.close_requested)
        self.save_button = self.add_button("Save password", primary=True)
        self.save_button.clicked.connect(self._submit)
        self.current_input.setFocus()

    def clear(self) -> None:
        """Summary: Erase all three passwords."""
        for field in (self.current_input, self.new_input, self.confirmation_input):
            field.clear()

    def _update_checklist(self, password: str) -> None:
        self.checklist.update_for(password, self._username)

    def _submit(self) -> None:
        self.submit_requested.emit(
            self.current_input.text(), self.new_input.text(), self.confirmation_input.text()
        )
