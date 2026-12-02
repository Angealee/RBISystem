"""Authorisation and first-run setup."""

import pytest

from app.core.exceptions import (
    DatabaseUnavailableError, NotSignedInError, PasswordChangeRequiredError,
    PermissionDeniedError, SetupNotAllowedError, ValidationError,
)
from app.core.permissions import Permission
from app.core.session import SessionManager
from app.services.account_setup_service import AccountSetupService
from app.services.auth_service import AuthService
from tests.integration.helpers import events, run, temporary_password


def _signed_in(services, make_account, **options):
    account = make_account(**options)
    services.auth.sign_in(account.username, account.password)
    return account


def test_allowed_permission_returns_the_session(services, make_account):
    account = _signed_in(services, make_account)
    session = services.access.require(Permission.INHABITANT_VIEW)
    assert session.user_id == account.user_id


def test_denied_permission_is_refused_and_recorded(services, make_account):
    account = _signed_in(services, make_account)
    with pytest.raises(PermissionDeniedError):
        services.access.require(Permission.USER_MANAGE)
    assert events(services.database, account.user_id)[-1] == "ACCESS_DENIED"


def test_nothing_is_allowed_without_a_session(services):
    with pytest.raises(NotSignedInError):
        services.access.require(Permission.INHABITANT_VIEW)


def test_nothing_is_allowed_before_a_forced_password_change(services, make_account):
    account = _signed_in(services, make_account, must_change=True)
    with pytest.raises(PasswordChangeRequiredError):
        services.access.require(Permission.INHABITANT_VIEW)
    new = temporary_password()
    services.auth.change_password(account.password, new, new)
    services.access.require(Permission.INHABITANT_VIEW)


def test_deactivation_takes_effect_immediately(services, make_account, root_db):
    account = _signed_in(services, make_account)
    run(root_db, "UPDATE users SET account_status = 'Inactive' WHERE user_id = %s",
        (account.user_id,))
    root_db.commit()
    assert services.sessions.current.can(Permission.INHABITANT_VIEW)  # screens are stale
    with pytest.raises(PermissionDeniedError):
        services.access.require(Permission.INHABITANT_VIEW)           # the gate is not


def test_existing_installation_needs_no_first_administrator(db):
    setup = AccountSetupService(db)
    setup.check_database()
    assert not setup.needs_first_administrator()
    with pytest.raises(SetupNotAllowedError, match="already exists"):
        setup.create_first_administrator(
            username="second_admin", email="second@example.test", first_name="Second",
            last_name="Admin", middle_name=None, password=temporary_password(),
            require_password_change=False,
        )


def test_every_invalid_field_is_reported(empty_db):
    with pytest.raises(ValidationError) as caught:
        AccountSetupService(empty_db).create_first_administrator(
            username="a b", email="not-an-email", first_name=" ", last_name="x" * 101,
            middle_name=None, password="short", require_password_change=False,
        )
    text = " ".join(caught.value.problems)
    for fragment in ("Username", "e-mail", "First name", "at most 100", "at least 12"):
        assert fragment in text
    assert AccountSetupService(empty_db).needs_first_administrator()


@pytest.mark.parametrize("forced", [False, True])
def test_first_administrator_can_sign_in(empty_db, forced):
    setup = AccountSetupService(empty_db)
    assert setup.needs_first_administrator()
    password = temporary_password()
    setup.create_first_administrator(
        username=" boss ", email="boss@example.test", first_name=" Bea ", last_name="Boss",
        middle_name="  ", password=password, require_password_change=forced,
    )
    assert not setup.needs_first_administrator()

    sessions = SessionManager()
    session = AuthService(empty_db, sessions).sign_in("boss", password)
    assert (session.role_name, session.full_name) == ("Administrator", "Bea Boss")
    assert session.permissions == Permission.all_codes()
    assert session.must_change_password is forced
    first = empty_db.query_one(
        "SELECT username FROM audit_trails WHERE table_name = 'users' "
        "ORDER BY audit_id LIMIT 1"
    )
    assert first["username"] == "SYSTEM_SETUP"


def test_missing_tables_are_reported_clearly(db):
    db.execute("USE information_schema")
    with pytest.raises(DatabaseUnavailableError, match="not set up"):
        AccountSetupService(db).check_database()
