"""Connects the lock screen to the authentication service."""

from PySide6.QtCore import QObject, Signal

from app.controllers.common import busy_cursor, error_text
from app.core.exceptions import AccountUnavailableError, RbiError
from app.services.auth_service import AuthService
from app.views.lock_view import LockView


class LockController(QObject):
    """Unlocks the application or ends the session."""

    unlocked = Signal()
    sign_out_requested = Signal(object)  # reason, or None when the user chose it

    def __init__(self, auth: AuthService, view: LockView) -> None:
        super().__init__()
        self._auth = auth
        self.view = view
        view.unlock_requested.connect(self.unlock)
        view.sign_out_requested.connect(self.request_sign_out)

    def request_sign_out(self) -> None:
        """Summary: The user chose to sign out instead of unlocking."""
        self.sign_out_requested.emit(None)

    def unlock(self, password: str) -> None:
        """Summary: Check the password and unlock."""
        self.view.clear_message()
        try:
            with busy_cursor():
                self._auth.unlock_session(password)
        except AccountUnavailableError as error:
            self.view.clear_password()
            self.sign_out_requested.emit(error_text(error))
        except RbiError as error:
            self.view.clear_password()
            self.view.show_error(error_text(error))
        else:
            self.view.clear_password()
            self.unlocked.emit()
