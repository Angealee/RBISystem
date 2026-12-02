"""Fixtures that build a fresh rbi_db_test once per test run.

Detailed:
    The database is dropped and rebuilt, so the fixtures refuse any name that
    does not end in "_test". Building needs the DBA login in i.env; without it
    the integration tests are skipped.
"""

from dataclasses import dataclass

import pytest

from app.controllers.app_controller import AppController
from app.core.config import AppSettings
from app.core.credentials import get_database_password
from app.core.database import Database, connect_database
from app.core.security import hash_password
from app.core.session import SessionManager
from app.services.access_service import AccessService
from app.services.account_setup_service import AccountSetupService
from app.services.auth_service import AuthService
from app.services.backup_service import DatabaseConnectors
from app.services.container import build_services
from app.views.login_view import LoginView
from scripts.seed_demo import DemoSummary, generate_demo_data
from scripts.setup_database import DEFAULT_ENV_FILE, build_database, load_dba_settings
from tests.integration.helpers import Account, create_account, run, temporary_password

TEST_DATABASE = "rbi_db_test"
FIRST_RUN_DATABASE = "rbi_db_firstrun_test"
RECORDS_DATABASE = "rbi_db_records_test"
DEMO_DATABASE = "rbi_db_demo_test"
DEMO_HOUSEHOLDS = 60


@dataclass
class Accounts:
    """User ids of the accounts every test can rely on."""

    admin_id: int
    staff_id: int


@dataclass
class Services:
    """The sign-in related services, wired as the application wires them."""

    database: Database
    sessions: SessionManager
    auth: AuthService
    access: AccessService


def _open_database(dba_settings, database_name) -> Database:
    return Database.open(
        "rbi_app", get_database_password("rbi_app"), database_name,
        dba_settings.host, dba_settings.port, workstation="TEST-PC",
    )


@pytest.fixture(scope="session")
def dba_settings():
    if not DEFAULT_ENV_FILE.is_file():
        pytest.skip("i.env with the database administrator login is required")
    return load_dba_settings()


@pytest.fixture(scope="session")
def database_name(dba_settings) -> str:
    assert TEST_DATABASE.endswith("_test")
    build_database(
        dba_settings, TEST_DATABASE, rebuild=True, take_backup=False, report=lambda message: None
    )
    return TEST_DATABASE


def _app_connection(dba_settings, database_name):
    return connect_database(
        "rbi_app", get_database_password("rbi_app"), database_name,
        dba_settings.host, dba_settings.port,
    )


@pytest.fixture(scope="session")
def accounts(dba_settings, database_name) -> Accounts:
    database = _open_database(dba_settings, database_name)
    try:
        admin_id = AccountSetupService(database).create_first_administrator(
            username="test_admin", email="admin@example.test", first_name="Ada",
            last_name="Admin", middle_name=None, password=temporary_password(),
            require_password_change=True,
        )
    finally:
        database.close()
    connection = _app_connection(dba_settings, database_name)
    try:
        role = run(connection, "SELECT role_id FROM roles WHERE role_name = 'Standard User'")[0]
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO users (role_id, username, password_hash, email, last_name, "
                "first_name) VALUES (%s, %s, %s, %s, %s, %s)",
                (role["role_id"], "test_staff", hash_password(temporary_password()),
                 "staff@example.test", "Staff", "Sam"),
            )
            staff_id = cursor.lastrowid
        connection.commit()
    finally:
        connection.close()
    return Accounts(admin_id=admin_id, staff_id=staff_id)


@pytest.fixture
def db(dba_settings, database_name, accounts):
    """The application's Database object on the test database."""
    database = _open_database(dba_settings, database_name)
    yield database
    database.close()


@pytest.fixture
def services(db) -> Services:
    sessions = SessionManager()
    return Services(db, sessions, AuthService(db, sessions), AccessService(db, sessions))


@pytest.fixture
def make_account(db):
    """Create a fresh account (Standard User unless told otherwise)."""
    def factory(**options):
        return create_account(db, **options)
    return factory


@dataclass
class RecordsWorld:
    """A database of its own for record tests, with one account of each role."""

    database_name: str
    admin: Account
    staff: Account


@pytest.fixture(scope="session")
def records_world(dba_settings) -> RecordsWorld:
    assert RECORDS_DATABASE.endswith("_test")
    build_database(
        dba_settings, RECORDS_DATABASE, rebuild=True, take_backup=False,
        report=lambda message: None,
    )
    database = _open_database(dba_settings, RECORDS_DATABASE)
    try:
        password = temporary_password()
        admin_id = AccountSetupService(database).create_first_administrator(
            username="records_admin", email="records@example.test", first_name="Rey",
            last_name="Admin", middle_name=None, password=password,
            require_password_change=False,
        )
        staff = create_account(database)
    finally:
        database.close()
    return RecordsWorld(
        RECORDS_DATABASE, Account(admin_id, "records_admin", password), staff)


@pytest.fixture
def sign_in(dba_settings, records_world):
    """Sign in on a new connection: sign_in("admin") or sign_in("staff")."""
    opened = []

    def factory(who="admin"):
        """who: "admin", "staff" or an Account made with create_account()."""
        database = _open_database(dba_settings, records_world.database_name)
        opened.append(database)
        services = build_services(database, SessionManager())
        account = who if isinstance(who, Account) else getattr(records_world, who)
        services.auth.sign_in(account.username, account.password)
        return services

    yield factory
    for database in opened:
        database.close()


@pytest.fixture
def root_db_records(dba_settings, records_world):
    """Change an account's status from outside the application."""
    connection = connect_database(
        dba_settings.user, dba_settings.password, records_world.database_name,
        dba_settings.host, dba_settings.port, autocommit=True,
    )

    def set_status(status: str, user_id: int) -> None:
        run(connection, "UPDATE users SET account_status = %s WHERE user_id = %s",
            (status, user_id))

    yield set_status
    connection.close()


@pytest.fixture
def records_dba(dba_settings, records_world):
    """An administrator connection to the records database (autocommit)."""
    connection = connect_database(
        dba_settings.user, dba_settings.password, records_world.database_name,
        dba_settings.host, dba_settings.port, autocommit=True,
    )
    yield connection
    connection.close()


@pytest.fixture
def new_account(dba_settings, records_world):
    """Create fresh accounts in the records database."""
    opened = []

    def factory(**options):
        database = _open_database(dba_settings, records_world.database_name)
        opened.append(database)
        return create_account(database, **options)

    yield factory
    for database in opened:
        database.close()


@pytest.fixture
def admin(sign_in):
    return sign_in("admin")


@pytest.fixture
def staff(sign_in):
    return sign_in("staff")


@pytest.fixture
def open_app(gui, dba_settings, records_world):
    """Start the application on the records database and sign in as "admin", "staff"
    or an Account made with create_account()."""
    controllers = []

    def factory(who="admin"):
        app = AppController(
            gui,
            AppSettings(db_host=dba_settings.host, db_port=dba_settings.port,
                        db_name=records_world.database_name),
            read_password=lambda account: get_database_password(account),
            store_password=lambda account, password: None,
        )
        controllers.append(app)
        app.start()
        account = who if isinstance(who, Account) else getattr(records_world, who)
        assert isinstance(app.window, LoginView)
        app.window.username_input.setText(account.username)
        app.window.password_input.set_text(account.password)
        app.window.sign_in_button.click()
        return app

    yield factory
    for app in controllers:
        app.shutdown()


@pytest.fixture
def first_run_database(dba_settings) -> str:
    """A freshly built database that has no user account."""
    assert FIRST_RUN_DATABASE.endswith("_test")
    build_database(
        dba_settings, FIRST_RUN_DATABASE, rebuild=True, take_backup=False,
        report=lambda message: None,
    )
    return FIRST_RUN_DATABASE


@pytest.fixture
def empty_db(dba_settings, first_run_database):
    """The application's Database object on the empty first-run database."""
    database = _open_database(dba_settings, first_run_database)
    yield database
    database.close()


@pytest.fixture
def app_db(dba_settings, database_name, accounts):
    """A connection with exactly the application's privileges. Rolled back afterwards."""
    connection = _app_connection(dba_settings, database_name)
    yield connection
    connection.rollback()
    connection.close()


@pytest.fixture
def root_db(dba_settings, database_name, accounts):
    """An administrator connection, for rules that must hold even for root."""
    connection = connect_database(
        dba_settings.user, dba_settings.password, database_name,
        dba_settings.host, dba_settings.port,
    )
    yield connection
    connection.rollback()
    connection.close()


@dataclass
class DemoWorld:
    """A database filled with made-up households (scripts/seed_demo.py)."""

    database_name: str
    admin: Account
    summary: DemoSummary


@pytest.fixture(scope="session")
def demo_world(dba_settings) -> DemoWorld:
    assert DEMO_DATABASE.endswith("_test")
    build_database(
        dba_settings, DEMO_DATABASE, rebuild=True, take_backup=False,
        report=lambda message: None,
    )
    database = _open_database(dba_settings, DEMO_DATABASE)
    try:
        password = temporary_password()
        admin_id = AccountSetupService(database).create_first_administrator(
            username="demo_admin", email="demo@example.test", first_name="Demo",
            last_name="Admin", middle_name=None, password=password,
            require_password_change=False,
        )
        summary = generate_demo_data(
            database, admin_id, households=DEMO_HOUSEHOLDS, seed=7, near_duplicates=4,
            report=lambda message: None)
    finally:
        database.close()
    return DemoWorld(DEMO_DATABASE, Account(admin_id, "demo_admin", password), summary)


@pytest.fixture
def demo(dba_settings, demo_world):
    """Services of the signed-in demo Administrator."""
    database = _open_database(dba_settings, demo_world.database_name)
    services = build_services(database, SessionManager())
    services.auth.sign_in(demo_world.admin.username, demo_world.admin.password)
    yield services
    database.close()


@pytest.fixture
def demo_db(dba_settings, demo_world):
    """An administrator connection to the demo database (autocommit)."""
    connection = connect_database(
        dba_settings.user, dba_settings.password, demo_world.database_name,
        dba_settings.host, dba_settings.port, autocommit=True,
    )
    yield connection
    connection.close()


@pytest.fixture
def open_demo_app(gui, dba_settings, demo_world):
    """Start the application on the demo database, signed in as its Administrator."""
    controllers = []

    def factory():
        app = AppController(
            gui,
            AppSettings(db_host=dba_settings.host, db_port=dba_settings.port,
                        db_name=demo_world.database_name),
            read_password=lambda account: get_database_password(account),
            store_password=lambda account, password: None,
        )
        controllers.append(app)
        app.start()
        assert isinstance(app.window, LoginView)
        app.window.username_input.setText(demo_world.admin.username)
        app.window.password_input.set_text(demo_world.admin.password)
        app.window.sign_in_button.click()
        return app

    yield factory
    for app in controllers:
        app.shutdown()


# ------------------------------------------------------------
# Backup and restore: a database of its own, because restores rewrite the data
# ------------------------------------------------------------
BACKUP_DATABASE = "rbi_db_backup_test"


@dataclass
class BackupWorld:
    """A database with residents and registrations in every state."""

    database_name: str
    admin: Account
    staff: Account


@pytest.fixture(scope="session")
def backup_world(dba_settings) -> BackupWorld:
    assert BACKUP_DATABASE.endswith("_test")
    build_database(
        dba_settings, BACKUP_DATABASE, rebuild=True, take_backup=False,
        report=lambda message: None,
    )
    database = _open_database(dba_settings, BACKUP_DATABASE)
    try:
        password = temporary_password()
        admin_id = AccountSetupService(database).create_first_administrator(
            username="backup_admin", email="backup@example.test", first_name="Bea",
            last_name="Admin", middle_name=None, password=password,
            require_password_change=False,
        )
        generate_demo_data(
            database, admin_id, households=30, seed=5, near_duplicates=2,
            report=lambda message: None)
        staff = create_account(database)
    finally:
        database.close()
    _file_registrations(dba_settings, BACKUP_DATABASE, Account(admin_id, "backup_admin", password), staff)
    return BackupWorld(BACKUP_DATABASE, Account(admin_id, "backup_admin", password), staff)


def _file_registrations(dba_settings, database_name, admin, staff) -> None:
    """Leave one approved, one rejected and one pending registration."""
    import datetime

    from tests.integration.helpers import resident_form

    opened = []
    try:
        services = {}
        for name, account in (("admin", admin), ("staff", staff)):
            database = _open_database(dba_settings, database_name)
            opened.append(database)
            services[name] = build_services(database, SessionManager())
            services[name].auth.sign_in(account.username, account.password)
        household = services["admin"].households.options()[0].id
        ids = [
            services["staff"].inhabitants.add(household, resident_form(
                last_name="Filed" + "abc"[number - 1], date_of_birth=datetime.date(1990, 1, number)),
                confirm_similar=True).record_id
            for number in (1, 2, 3)
        ]
        services["admin"].registrations.approve(ids[0])
        services["admin"].registrations.reject(ids[1], "Wrong household")
    finally:
        for database in opened:
            database.close()


@pytest.fixture
def backup_services(dba_settings, backup_world):
    """sign_in("admin"|"staff") -> services that can also back up and restore."""
    opened = []

    def connectors():
        def backup():
            return Database.open(
                "rbi_backup", get_database_password("rbi_backup"), backup_world.database_name,
                dba_settings.host, dba_settings.port)

        def administrator(user, password):
            return Database.open(
                user, password, backup_world.database_name, dba_settings.host, dba_settings.port)

        return DatabaseConnectors(backup, administrator)

    def factory(who="admin"):
        database = _open_database(dba_settings, backup_world.database_name)
        opened.append(database)
        services = build_services(database, SessionManager(), connectors())
        account = getattr(backup_world, who)
        services.auth.sign_in(account.username, account.password)
        return services

    yield factory
    for database in opened:
        database.close()


@pytest.fixture
def backup_root(dba_settings, backup_world):
    """The database administrator's connection to the backup database."""
    database = Database.open(
        dba_settings.user, dba_settings.password, backup_world.database_name,
        dba_settings.host, dba_settings.port)
    yield database
    database.close()


@pytest.fixture
def open_backup_app(gui, dba_settings, backup_world):
    """Start the application on the backup database, signed in as its Administrator."""
    controllers = []

    def factory():
        app = AppController(
            gui,
            AppSettings(db_host=dba_settings.host, db_port=dba_settings.port,
                        db_name=backup_world.database_name),
            read_password=lambda account: get_database_password(account),
            store_password=lambda account, password: None,
        )
        controllers.append(app)
        app.start()
        assert isinstance(app.window, LoginView)
        app.window.username_input.setText(backup_world.admin.username)
        app.window.password_input.set_text(backup_world.admin.password)
        app.window.sign_in_button.click()
        return app

    yield factory
    for app in controllers:
        app.shutdown()
