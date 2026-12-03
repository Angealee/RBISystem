"""Decides which screen is shown.

Detailed:
    Start-up flow:
        connect -> (connection settings if it fails)
        -> (Create Administrator when no account exists)
        -> sign in -> (forced password change) -> main window -> sign out
    It also owns the theme switch and closes the database on exit.
"""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication, QWidget

from app.controllers.change_password_controller import ChangePasswordController
from app.controllers.connection_controller import ConnectionController
from app.controllers.first_admin_controller import FirstAdminController
from app.controllers.login_controller import LoginController
from app.controllers.main_controller import MainController
from app.controllers.modules import build_page_controllers
from app.controllers.navigation import visible_items
from app.core.config import (
    APP_DATABASE_ACCOUNT, BACKUP_DATABASE_ACCOUNT, AppSettings, save_settings,
)
from app.core.credentials import get_database_password, set_database_password
from app.core.database import Database
from app.core.exceptions import DatabaseUnavailableError, RbiError
from app.core.logger import get_logger
from app.core.session import Session, SessionManager
from app.services.account_setup_service import AccountSetupService
from app.services.auth_service import AuthService
from app.services.backup_service import DatabaseConnectors
from app.services.container import Services, build_services
from app.structures.stack import NavigationHistory
from app.views.change_password_view import ChangePasswordView
from app.views.connection_view import ConnectionView
from app.views.first_admin_view import FirstAdminView
from app.views.login_view import LoginView
from app.views.main_window import MainWindow
from app.views.theme import ThemeManager
from app.views.widgets.card_dialog import CardDialog
from app.views.widgets.idle_monitor import IdleMonitor

log = get_logger(__name__)


class AppController(QObject):
    """Creates the services and moves between screens."""

    def __init__(
        self,
        application: QApplication,
        settings: AppSettings,
        *,
        read_password: Callable[[str], str | None] = get_database_password,
        store_password: Callable[[str, str], None] = set_database_password,
    ) -> None:
        """Summary: Prepare the controller.

        Args:
            application: The Qt application.
            settings: Loaded settings.
            read_password: Source of the saved database password.
            store_password: Saves a password typed on the connection screen.
        """
        super().__init__()
        self._application = application
        self.settings = settings
        self._read_password = read_password
        self._store_password = store_password
        self.theme = ThemeManager(application, settings.theme)
        self.sessions = SessionManager()
        self.database: Database | None = None
        self.services: Services | None = None
        self.auth: AuthService | None = None
        self.setup: AccountSetupService | None = None
        self.window: QWidget | None = None
        self.controller: QObject | None = None
        application.aboutToQuit.connect(self.shutdown)

    # ------------------------------------------------------------
    # Start-up
    # ------------------------------------------------------------
    def start(self) -> None:
        """Summary: Connect and show the first screen."""
        problem = self._open_database(self.settings, "")
        if problem:
            self.show_connection(problem)
        else:
            self.show_start_screen()

    def _connectors(self, settings: AppSettings) -> DatabaseConnectors:
        """Summary: How the backup service opens its own connections."""
        def backup() -> Database:
            password = self._read_password(BACKUP_DATABASE_ACCOUNT)
            if not password:
                raise DatabaseUnavailableError("No backup password is saved.")
            return Database.open(
                BACKUP_DATABASE_ACCOUNT, password, settings.db_name,
                settings.db_host, settings.db_port)

        def administrator(user: str, password: str) -> Database:
            return Database.open(
                user, password, settings.db_name, settings.db_host, settings.db_port)

        return DatabaseConnectors(backup, administrator)

    def _open_database(self, settings: AppSettings, typed_password: str) -> str | None:
        """Summary: Connect with the settings and create the services.

        Detailed:
            Settings and a typed password are saved only after they work.

        Returns:
            A message describing the problem, or None on success.
        """
        password = typed_password or self._read_password(APP_DATABASE_ACCOUNT)
        if not password:
            return ("No database password is saved on this computer. Run "
                    "scripts\\setup_database.py, or type the rbi_app password.")
        try:
            database = Database.open(
                APP_DATABASE_ACCOUNT, password, settings.db_name,
                settings.db_host, settings.db_port,
            )
        except DatabaseUnavailableError as error:
            log.warning("Connection failed: %s", error.__cause__)
            return str(error)
        setup = AccountSetupService(database)
        try:
            setup.check_database()
        except RbiError as error:
            log.warning("Database check failed: %s", error.__cause__ or error)
            database.close()
            return str(error)

        if self.database is not None:
            self.database.close()
        self.database = database
        self.services = build_services(
            database, self.sessions, self._connectors(settings))
        self.setup = self.services.setup
        self.auth = self.services.auth
        self.settings = settings
        if typed_password:
            self._store_password(APP_DATABASE_ACCOUNT, typed_password)
        self._save_settings()
        return None

    def show_start_screen(self) -> None:
        """Summary: First-run setup when no account exists, otherwise sign-in."""
        try:
            first_run = self.setup.needs_first_administrator()
        except RbiError as error:
            self.show_connection(str(error))
            return
        if first_run:
            self.show_first_admin()
        else:
            self.show_login()

    # ------------------------------------------------------------
    # Screens
    # ------------------------------------------------------------
    def show_connection(self, problem: str) -> None:
        view = ConnectionView(
            self.settings.db_host, self.settings.db_port, self.settings.db_name
        )
        controller = ConnectionController(view, self.settings, self._open_database)
        controller.connected.connect(self.show_start_screen)
        controller.quit_requested.connect(self.quit)
        view.show_error(problem)
        self._show(view, controller)

    def show_first_admin(self) -> None:
        view = FirstAdminView()
        controller = FirstAdminController(self.setup, view)
        controller.finished.connect(self.show_login)
        controller.quit_requested.connect(self.quit)
        self._show(view, controller)

    def show_login(self, note: str | None = None, is_error: bool = False) -> None:
        view = LoginView()
        controller = LoginController(self.auth, view)
        controller.signed_in.connect(self._signed_in)
        controller.quit_requested.connect(self.quit)
        if note:
            (view.show_error if is_error else view.show_info)(note)
        self._show(view, controller)

    def _signed_in(self, session: Session) -> None:
        if session.must_change_password:
            self.show_forced_password_change()
        else:
            self.show_main()

    def show_forced_password_change(self) -> None:
        view = ChangePasswordView(self.sessions.require().username, forced=True)
        controller = ChangePasswordController(self.auth, view)
        controller.completed.connect(self.show_main)
        controller.cancelled.connect(self._cancel_forced_change)
        controller.sign_out_required.connect(self._abandon_session)
        self._show(view, controller)

    def show_main(self) -> None:
        session = self.sessions.require()
        window = MainWindow(
            session.full_name, session.role_name,
            [(item.key, item.title, item.phase, item.group, item.icon)
             for item in visible_items(session)],
        )
        window.set_sidebar_collapsed(self.settings.sidebar_collapsed)
        window.sidebar_collapse_changed.connect(self._remember_sidebar)
        monitor = IdleMonitor(self.settings.idle_lock_minutes * 60_000, window)
        history = NavigationHistory()
        pages = build_page_controllers(
            self.services, window, session, history, self.theme.theme,
            self.settings.backup_folder, self._remember_backup_folder,
            self.settings.columns, self._remember_columns)
        controller = MainController(self.auth, self.sessions, window, monitor, pages, history)
        controller.place = self.setup.place()  # named on the lock screen
        controller.signed_out.connect(self._returned_from_main)
        controller.quit_requested.connect(self.quit)
        self._show(window, controller)
        controller.start()

    def _remember_sidebar(self, collapsed: bool) -> None:
        """Summary: Save whether the administrator wants the sidebar collapsed."""
        self.settings = replace(self.settings, sidebar_collapsed=collapsed)
        self._save_settings()

    def _remember_backup_folder(self, folder: str) -> None:
        """Summary: Save the backup folder the administrator chose."""
        self.settings = replace(self.settings, backup_folder=folder)
        self._save_settings()

    def _remember_columns(self, list_name: str, shown: list) -> None:
        """Summary: Save which columns a list should show."""
        self.settings = replace(
            self.settings, columns={**self.settings.columns, list_name: tuple(shown)})
        self._save_settings()

    def _cancel_forced_change(self) -> None:
        self._abandon_session(None)

    def _abandon_session(self, reason: str | None) -> None:
        try:
            self.auth.sign_out()
        except RbiError as error:
            log.warning("Sign-out could not be recorded: %s", error)
        self._returned_from_main(reason)

    def _returned_from_main(self, reason: str | None) -> None:
        self.show_login(reason, is_error=bool(reason))

    def _show(self, window: QWidget, controller: QObject) -> None:
        """Summary: Replace the current screen with another one."""
        previous = self.window
        self.window, self.controller = window, controller
        if isinstance(window, CardDialog) and self.setup is not None:
            window.set_place(self.setup.place())
        window.theme_toggle_requested.connect(self.toggle_theme)
        window.set_theme_name(self.theme.theme)
        window.show()
        if previous is not None:
            previous.hide()
            previous.deleteLater()

    # ------------------------------------------------------------
    # Theme and exit
    # ------------------------------------------------------------
    def toggle_theme(self) -> None:
        """Summary: Switch light/dark and remember the choice."""
        theme = self.theme.toggle()
        self.settings = replace(self.settings, theme=theme)
        self.window.set_theme_name(theme)
        notify = getattr(self.controller, "theme_changed", None)
        if notify is not None:
            notify(theme)
        self._save_settings()

    def _save_settings(self) -> None:
        try:
            save_settings(self.settings)
        except OSError as error:
            log.warning("Settings could not be saved: %s", error)

    def shutdown(self) -> None:
        """Summary: Sign out and close the database. Safe to call twice."""
        if self.auth is not None and self.sessions.current is not None:
            try:
                self.auth.sign_out()
            except RbiError as error:
                log.warning("Sign-out could not be recorded: %s", error)
        if self.database is not None:
            self.database.close()

    def quit(self) -> None:
        """Summary: Leave the application."""
        self.shutdown()
        self._application.quit()
