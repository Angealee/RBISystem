"""Connects the sign-in screen to the authentication service."""

from PySide6.QtCore import QObject, Signal

from app.controllers.common import busy_cursor, error_text
from app.core.exceptions import RbiError
from app.services.auth_service import AuthService
from app.views.login_view import LoginView


class LoginController(QObject):
    """Signs the user in."""

    signed_in = Signal(object)  # Session
    quit_requested = Signal()

    def __init__(self, auth: AuthService, view: LoginView) -> None:
        super().__init__()
        self._auth = auth
        self.view = view
        view.sign_in_requested.connect(self.sign_in)
        view.close_requested.connect(self.quit_requested)

    def sign_in(self, username: str, password: str) -> None:
        """Summary: Try the credentials and report the outcome."""
        self.view.clear_message()
        try:
            with busy_cursor():
                session = self._auth.sign_in(username, password)
        except RbiError as error:
            self.view.clear_password()
            self.view.show_error(error_text(error))
            return
        self.view.clear_password()
        self.signed_in.emit(session)
