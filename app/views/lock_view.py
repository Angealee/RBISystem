"""Screen shown after a period of inactivity."""

from PySide6.QtCore import Signal

from app.views.widgets.card_dialog import CardDialog
from app.views.widgets.password_field import PasswordField


class LockView(CardDialog):
    """Hides the application until the user types their password."""

    unlock_requested = Signal(str)
    sign_out_requested = Signal()

    def __init__(self, full_name: str) -> None:
        super().__init__(
            "Screen locked",
            f"Signed in as {full_name}. Enter your password to continue.",
            card_width=400,
        )
        self.set_size(960, 560)

        self.password_input = PasswordField()
        self.add_field("Password", self.password_input)

        self.sign_out_button = self.add_button("Sign out")
        self.sign_out_button.clicked.connect(self.sign_out_requested)
        self.unlock_button = self.add_button("Unlock", primary=True)
        self.unlock_button.clicked.connect(self._submit)
        self.close_requested.connect(self.sign_out_requested)
        self.password_input.setFocus()

    def clear_password(self) -> None:
        """Summary: Erase the password after an attempt."""
        self.password_input.clear()
        self.password_input.setFocus()

    def _submit(self) -> None:
        self.unlock_requested.emit(self.password_input.text())
