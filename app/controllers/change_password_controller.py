"""Connects the change-password screen to the authentication service."""

from PySide6.QtCore import QObject, Signal

from app.controllers.common import busy_cursor, error_text
from app.core.exceptions import AccountUnavailableError, RbiError
from app.services.auth_service import AuthService
from app.views.change_password_view import ChangePasswordView


class ChangePasswordController(QObject):
    """Changes the signed-in user's password."""

    completed = Signal()
    cancelled = Signal()
    sign_out_required = Signal(str)  # reason

    def __init__(self, auth: AuthService, view: ChangePasswordView) -> None:
        super().__init__()
        self._auth = auth
        self.view = view
        view.submit_requested.connect(self.submit)
        view.close_requested.connect(self.cancelled)

    def submit(self, current: str, new: str, confirmation: str) -> None:
        """Summary: Apply the change or show why it was refused."""
        self.view.clear_message()
        try:
            with busy_cursor():
                self._auth.change_password(current, new, confirmation)
        except AccountUnavailableError as error:
            self.view.clear()
            self.sign_out_required.emit(error_text(error))
        except RbiError as error:
            self.view.show_error(error_text(error))
        else:
            self.view.clear()
            self.completed.emit()
