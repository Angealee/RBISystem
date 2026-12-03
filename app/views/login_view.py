"""Sign-in screen."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLineEdit

from app.views.widgets.card_dialog import CardDialog
from app.views.widgets.password_field import PasswordField


class LoginView(CardDialog):
    """Asks for a username and password."""

    sign_in_requested = Signal(str, str)

    def __init__(self) -> None:
        super().__init__("Sign in", "Use your username and password.",
                         card_width=400, theme_button=True)
        self.set_size(960, 600)

        self.username_input = QLineEdit()
        self.username_input.setMaxLength(50)
        self.add_field("Username", self.username_input)
        self.password_input = PasswordField()
        self.add_field("Password", self.password_input)

        self.sign_in_button = self.add_button("Sign in", primary=True)
        self.sign_in_button.clicked.connect(self._submit)
        self.username_input.setFocus()

    def clear_password(self) -> None:
        """Summary: Erase the password after an attempt."""
        self.password_input.clear()
        self.password_input.setFocus()

    def _submit(self) -> None:
        self.sign_in_requested.emit(self.username_input.text(), self.password_input.text())
