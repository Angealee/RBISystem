"""Behaviour shared by the controllers of the module pages."""

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from app.controllers.common import busy_cursor, error_text
from app.core.exceptions import AccountUnavailableError, RbiError
from app.core.session import Session
from app.services.container import Services
from app.views.widgets.form_dialog import FormDialog


class PageController(QObject):
    """Runs a page's actions and shows their errors."""

    sign_out_required = Signal(str)
    badge_changed = Signal(str, int)  # module key, count to show beside its name

    def __init__(self, page: QWidget, services: Services, session: Session) -> None:
        super().__init__()
        self.page = page
        self.services = services
        self.session = session
        self.dialog: FormDialog | None = None
        self.history = None  # the NavigationHistory, set by build_page_controllers

    def activate(self) -> None:
        """Summary: Load fresh data when the page is shown."""
        raise NotImplementedError

    def prepare(self) -> None:
        """Summary: Work to do at sign-in even if the page is not opened (badges)."""

    def attempt(self, action: Callable[[], object], target=None) -> bool:
        """Summary: Run an action; show any refusal on the page or dialog.

        Args:
            action: Work to do, usually a service call.
            target: Where to show an error (the page when omitted).

        Returns:
            True when the action succeeded.
        """
        target = self.page if target is None else target
        target.clear_message()
        try:
            with busy_cursor():
                action()
        except AccountUnavailableError as error:
            self.sign_out_required.emit(error_text(error))
            return False
        except RbiError as error:
            target.show_error(error_text(error))
            return False
        return True

    def open_dialog(
        self, dialog: FormDialog, on_submit: Callable[[], None] | None = None
    ) -> None:
        """Summary: Show a dialog, replacing any earlier one."""
        self.close_dialog()
        self.dialog = dialog
        if on_submit is not None:
            dialog.submitted.connect(on_submit)
        dialog.show()

    def close_dialog(self) -> None:
        """Summary: Close the open dialog, if any."""
        dialog, self.dialog = self.dialog, None
        if dialog is not None:
            dialog.hide()
            dialog.deleteLater()

    def window(self) -> QWidget:
        """Summary: The window dialogs belong to."""
        return self.page.window()
