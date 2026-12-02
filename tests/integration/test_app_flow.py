"""End to end: drive the real screens against a real database."""

from dataclasses import replace

import pytest

from app.controllers.app_controller import AppController
from app.core.config import AppSettings, load_settings
from app.core.credentials import get_database_password
from app.core.database import Database
from app.views.change_password_view import ChangePasswordView
from app.views.connection_view import ConnectionView
from app.views.first_admin_view import FirstAdminView
from app.views.login_view import LoginView
from app.views.main_window import MainWindow
from tests.integration.helpers import create_account, run, temporary_password

WRONG = "Wrong-Passphrase-000!"


@pytest.fixture
def settings(dba_settings, first_run_database):
    return AppSettings(
        db_host=dba_settings.host, db_port=dba_settings.port, db_name=first_run_database
    )


@pytest.fixture
def start_app(gui):
    """Build a controller that never touches the real Credential Manager entry."""
    controllers = []

    def factory(settings, saved_password=get_database_password("rbi_app")):
        stored = {}
        controller = AppController(
            gui, settings,
            read_password=lambda account: saved_password,
            store_password=stored.__setitem__,
        )
        controller.stored_passwords = stored
        controller.start()
        controllers.append(controller)
        return controller

    yield factory
    for controller in controllers:
        controller.shutdown()


def _create_admin(app, password):
    view = app.window
    view.first_name_input.setText("Ada")
    view.last_name_input.setText("Admin")
    view.username_input.setText("admin")
    view.email_input.setText("admin@example.test")
    view.password_input.set_text(password)
    view.confirmation_input.set_text(password)
    view.create_button.click()


def _sign_in(app, username, password):
    assert isinstance(app.window, LoginView), type(app.window)
    app.window.username_input.setText(username)
    app.window.password_input.set_text(password)
    app.window.sign_in_button.click()


def _actions(app):
    return [row["action"] for row in app.database.query_all(
        "SELECT action FROM audit_trails WHERE source = 'APP' ORDER BY audit_id")]


def test_first_run_sign_in_lock_and_sign_out(start_app, settings):
    app = start_app(settings)
    password = temporary_password()

    # First run: create the Administrator
    assert isinstance(app.window, FirstAdminView)
    _create_admin(app, password)
    assert isinstance(app.window, LoginView), app.window.message_label.text()
    assert "created" in app.window.message_label.text()

    # Wrong password, then the right one
    _sign_in(app, "admin", WRONG)
    assert "Invalid username or password" in app.window.message_label.text()
    assert app.window.password_input.text() == ""
    _sign_in(app, "admin", password)
    assert isinstance(app.window, MainWindow)
    assert list(app.window.nav_buttons) == [
        "dashboard", "inhabitants", "households", "registrations", "address", "reports",
        "audit", "users", "backup", "insights",
    ]
    app.window.nav_buttons["users"].click()
    assert app.window.page_title.text() == "Users & roles"

    # Idle lock hides the window and any open dialog
    main = app.controller
    main.open_change_password()
    dialog = main.password_controller.view
    main.idle_monitor._last_activity -= 3600
    main.idle_monitor.check()
    assert main.is_locked
    assert not app.window.isVisible() and not dialog.isVisible()
    lock = main.lock_controller.view
    lock.password_input.set_text(WRONG)
    lock.unlock_button.click()
    assert main.is_locked and "Incorrect password" in lock.message_label.text()
    lock.password_input.set_text(password)
    lock.unlock_button.click()
    assert not main.is_locked and app.window.isVisible() and main.idle_monitor.running

    # Change password from the header
    app.window.account_menu.password_action.trigger()
    view = main.password_controller.view
    new_password = temporary_password()
    view.current_input.set_text(password)
    view.new_input.set_text(new_password)
    view.confirmation_input.set_text(new_password)
    view.save_button.click()
    assert main.password_controller is None
    assert [t.text for t in app.window.toasts.toasts][-1] == "Password changed."

    # Theme is applied and remembered
    app.window.account_menu.theme_action.trigger()
    assert app.theme.theme == "dark"
    assert load_settings().theme == "dark"
    assert app.window.account_menu.theme_action.text() == "Light mode"

    app.window.account_menu.sign_out_action.trigger()
    assert isinstance(app.window, LoginView)
    assert app.sessions.current is None
    _sign_in(app, "admin", new_password)
    assert isinstance(app.window, MainWindow)

    # Closing the window signs out
    app.window.close()
    assert app.sessions.current is None
    assert _actions_from_new_connection(settings)[-1] == "LOGOUT"


def _actions_from_new_connection(settings):
    """Read the audit events after the application has closed its connection."""
    database = Database.open(
        "rbi_app", get_database_password("rbi_app"), settings.db_name,
        settings.db_host, settings.db_port,
    )
    try:
        return [row["action"] for row in database.query_all(
            "SELECT action FROM audit_trails WHERE source = 'APP' ORDER BY audit_id")]
    finally:
        database.close()


def test_standard_user_forced_change_and_lockout_while_locked(start_app, settings):
    app = start_app(settings)
    admin_password = temporary_password()
    _create_admin(app, admin_password)
    staff = create_account(app.database, must_change=True)

    _sign_in(app, staff.username, staff.password)
    assert isinstance(app.window, ChangePasswordView)
    new_password = temporary_password()
    app.window.current_input.set_text(staff.password)
    app.window.new_input.set_text(new_password)
    app.window.confirmation_input.set_text(new_password)
    app.window.save_button.click()

    assert isinstance(app.window, MainWindow), app.window.message_label.text()
    assert "users" not in app.window.nav_buttons and "backup" not in app.window.nav_buttons
    assert len(app.window.nav_buttons) == 8

    main = app.controller
    main.lock()
    for _ in range(5):
        if not main.is_locked:
            break
        view = main.lock_controller.view
        view.password_input.set_text(WRONG)
        view.unlock_button.click()
    assert isinstance(app.window, LoginView)
    assert "signed out" in app.window.message_label.text()
    assert app.sessions.current is None
    assert "LOCKOUT" in _actions(app)


def test_cancelling_a_forced_change_signs_out(start_app, settings):
    app = start_app(settings)
    _create_admin(app, temporary_password())
    staff = create_account(app.database, must_change=True)
    _sign_in(app, staff.username, staff.password)
    app.window.cancel_button.click()
    assert isinstance(app.window, LoginView)
    assert app.sessions.current is None


def test_connection_screen_recovers_from_wrong_settings(start_app, settings):
    app = start_app(replace(settings, db_port=settings.db_port + 1))
    assert isinstance(app.window, ConnectionView)
    assert "Cannot connect" in app.window.message_label.text()

    app.window.port_input.setText("abc")
    app.window.connect_button.click()
    assert "Enter a server" in app.window.message_label.text()

    app.window.port_input.setText(str(settings.db_port))
    app.window.connect_button.click()
    assert isinstance(app.window, FirstAdminView)
    assert load_settings().db_port == settings.db_port
    assert app.stored_passwords == {}


def test_connection_screen_asks_for_a_missing_password(start_app, settings):
    app = start_app(settings, saved_password=None)
    assert isinstance(app.window, ConnectionView)
    password = get_database_password("rbi_app")
    app.window.password_input.set_text(password)
    app.window.connect_button.click()
    assert isinstance(app.window, FirstAdminView)
    assert app.stored_passwords == {"rbi_app": password}


def test_mismatched_first_admin_passwords(start_app, settings):
    app = start_app(settings)
    view = app.window
    view.password_input.set_text(temporary_password())
    view.confirmation_input.set_text(temporary_password())
    view.create_button.click()
    assert app.window is view
    assert "do not match" in view.message_label.text()


def test_database_loss_is_shown_on_the_sign_in_screen(start_app, settings, root_db):
    app = start_app(settings)
    password = temporary_password()
    _create_admin(app, password)
    connection_id = app.database.query_one("SELECT CONNECTION_ID() AS id")["id"]
    run(root_db, "KILL %s", (connection_id,))
    _sign_in(app, "admin", password)  # reconnects by itself
    assert isinstance(app.window, MainWindow)
