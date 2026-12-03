"""Runs the main window: change password, idle lock and sign-out."""

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QDialog

from app.controllers.change_password_controller import ChangePasswordController
from app.controllers.lock_controller import LockController
from app.controllers.page_controller import PageController
from app.core.exceptions import RbiError
from app.core.logger import get_logger
from app.core.session import SessionManager
from app.services.auth_service import AuthService
from app.structures.stack import NavigationHistory
from app.views.change_password_view import ChangePasswordView
from app.views.lock_view import LockView
from app.views.main_window import MainWindow
from app.views.widgets.idle_monitor import IdleMonitor

log = get_logger(__name__)


class MainController(QObject):
    """Owns the signed-in part of the application."""

    signed_out = Signal(object)  # reason to show on the sign-in screen, or None
    quit_requested = Signal()

    def __init__(
        self,
        auth: AuthService,
        sessions: SessionManager,
        window: MainWindow,
        idle_monitor: IdleMonitor,
        pages: dict[str, PageController] | None = None,
        history: NavigationHistory | None = None,
    ) -> None:
        super().__init__()
        self._auth = auth
        self._sessions = sessions
        self.window = window
        self.idle_monitor = idle_monitor
        self.pages = pages or {}
        self.history = history if history is not None else NavigationHistory()
        self._moving = False
        self.place = ""  # the barangay, set by the application controller
        self.lock_controller: LockController | None = None
        self.password_controller: ChangePasswordController | None = None

        window.module_selected.connect(self._module_selected)
        window.back_requested.connect(self.go_back)
        window.forward_requested.connect(self.go_forward)
        for page in self.pages.values():
            page.sign_out_required.connect(self.sign_out)
            page.badge_changed.connect(self._show_badge)
        window.change_password_requested.connect(self.open_change_password)
        window.sign_out_requested.connect(self.sign_out)
        window.close_requested.connect(self.close_application)
        idle_monitor.idle_timeout.connect(self.lock)

    @property
    def is_locked(self) -> bool:
        """Whether the lock screen is showing."""
        return self.lock_controller is not None

    def start(self) -> None:
        """Summary: Load the first page and begin watching for inactivity."""
        for page in self.pages.values():
            page.prepare()
        self._module_selected(self.window.current_module())
        self.idle_monitor.start()

    def _show_badge(self, key: str, count: int) -> None:
        self.window.set_badge(key, count)

    def _module_selected(self, key: str) -> None:
        if not self._moving:
            self.history.visit(key)  # a page opened from the sidebar becomes the newest place
        self.window.set_history_state(
            self.history.can_go_back(), self.history.can_go_forward())
        page = self.pages.get(key)
        if page is not None:
            page.activate()

    def theme_changed(self, theme: str) -> None:
        """Summary: Tell pages that draw their own pictures (charts) about the new theme."""
        for page in self.pages.values():
            if hasattr(page, "theme_changed"):
                page.theme_changed(theme)

    def go_back(self) -> None:
        """Summary: Return to the previous page (the Back stack)."""
        self._move_to(self.history.back())

    def go_forward(self) -> None:
        """Summary: Return to the page left with Back (the Forward stack)."""
        self._move_to(self.history.forward())

    def _move_to(self, key: str | None) -> None:
        if key is None or key not in self.window.nav_buttons:
            return
        self._moving = True
        try:
            self.window.select_module(key)
        finally:
            self._moving = False

    # ------------------------------------------------------------
    # Idle lock
    # ------------------------------------------------------------
    def lock(self) -> None:
        """Summary: Hide all data and ask for the password.

        Detailed:
            Open dialogs are closed first, so nothing stays visible above the
            lock screen. The screen locks even if the event cannot be logged.
        """
        if self.is_locked:
            return
        self.idle_monitor.stop()
        self._close_dialogs()
        self.window.hide()
        try:
            self._auth.lock_session()
        except RbiError as error:
            log.warning("Screen lock could not be recorded: %s", error)

        view = LockView(self._sessions.require().full_name)
        view.set_place(self.place)
        self.lock_controller = LockController(self._auth, view)
        self.lock_controller.unlocked.connect(self._unlock)
        self.lock_controller.sign_out_requested.connect(self.sign_out)
        view.show()

    def _unlock(self) -> None:
        self._discard_lock_screen()
        self.window.show()
        self.idle_monitor.start()

    def _discard_lock_screen(self) -> None:
        controller, self.lock_controller = self.lock_controller, None
        if controller is not None:
            controller.view.hide()
            controller.view.deleteLater()

    def _close_dialogs(self) -> None:
        self._close_change_password()
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, QDialog) and widget.isVisible():
                widget.reject()
                widget.hide()

    # ------------------------------------------------------------
    # Change password
    # ------------------------------------------------------------
    def open_change_password(self) -> None:
        """Summary: Show the change-password dialog."""
        if self.password_controller is not None:
            self.password_controller.view.raise_()
            return
        view = ChangePasswordView(
            self._sessions.require().username, forced=False, parent=self.window
        )
        view.setModal(True)
        controller = ChangePasswordController(self._auth, view)
        controller.completed.connect(self._password_changed)
        controller.cancelled.connect(self._close_change_password)
        controller.sign_out_required.connect(self.sign_out)
        self.password_controller = controller
        view.show()

    def _password_changed(self) -> None:
        self._close_change_password()
        self.window.show_notice("Password changed.")

    def _close_change_password(self) -> None:
        controller, self.password_controller = self.password_controller, None
        if controller is not None:
            controller.view.hide()
            controller.view.deleteLater()

    # ------------------------------------------------------------
    # Leaving
    # ------------------------------------------------------------
    def sign_out(self, reason: str | None = None) -> None:
        """Summary: End the session and return to the sign-in screen."""
        self._end_session()
        self.signed_out.emit(reason)

    def close_application(self) -> None:
        """Summary: Sign out and quit when the window is closed."""
        self._end_session()
        self.quit_requested.emit()

    def _end_session(self) -> None:
        self.idle_monitor.stop()
        self._discard_lock_screen()
        self._close_dialogs()  # no record form may outlive the session
        try:
            self._auth.sign_out()
        except RbiError as error:
            log.warning("Sign-out could not be recorded: %s", error)
        self.window.hide()
