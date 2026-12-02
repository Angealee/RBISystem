"""Connects the first-run screen to the account setup service."""

from PySide6.QtCore import QObject, Signal

from app.controllers.common import busy_cursor, error_text
from app.core.exceptions import RbiError, SetupNotAllowedError
from app.services.account_setup_service import AccountSetupService
from app.views.first_admin_view import FirstAdminView


class FirstAdminController(QObject):
    """Creates the first Administrator."""

    finished = Signal(str)  # note to show on the sign-in screen
    quit_requested = Signal()

    def __init__(self, setup: AccountSetupService, view: FirstAdminView) -> None:
        super().__init__()
        self._setup = setup
        self.view = view
        view.create_requested.connect(self.create)
        view.close_requested.connect(self.quit_requested)

    def create(self, details: dict) -> None:
        """Summary: Create the account from the form values."""
        self.view.clear_message()
        details = dict(details)
        if details.pop("confirmation") != details["password"]:
            self.view.show_error("The passwords do not match.")
            return
        try:
            with busy_cursor():
                # The owner chose this password, so no forced change is needed.
                self._setup.create_first_administrator(
                    **details, require_password_change=False
                )
        except SetupNotAllowedError as error:
            self.finished.emit(error_text(error))
        except RbiError as error:
            self.view.show_error(error_text(error))
        else:
            self.finished.emit("Administrator created. Sign in with the new account.")
