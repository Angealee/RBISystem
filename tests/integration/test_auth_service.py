"""Sign-in, lockout, password change and unlock rules."""

import pytest

from app.core.exceptions import (
    AccountUnavailableError, AuthenticationError, NotSignedInError, ValidationError,
)
from app.core.permissions import Permission
from app.repositories.user_repository import UserRepository
from app.services.auth_service import SIGN_IN_REFUSED
from tests.integration.helpers import events, run, temporary_password, unique

WRONG = "Wrong-Passphrase-000!"


def _user(services, account):
    return UserRepository(services.database).find_by_id(account.user_id)


def _context_user(services):
    return services.database.query_one("SELECT @app_user_id AS id")["id"]


def _refused(services, username, password):
    with pytest.raises(AuthenticationError) as caught:
        services.auth.sign_in(username, password)
    assert str(caught.value) == SIGN_IN_REFUSED
    assert services.sessions.current is None
    assert _context_user(services) is None


def test_successful_sign_in(services, make_account):
    account = make_account()
    session = services.auth.sign_in(account.username, account.password)

    assert (session.user_id, session.role_name) == (account.user_id, "Standard User")
    assert session.full_name == "Terry Tester"
    assert Permission.INHABITANT_VIEW in session.permissions
    assert Permission.USER_MANAGE not in session.permissions
    assert services.sessions.current == session
    assert _context_user(services) == account.user_id
    assert _user(services, account).last_login_at is not None
    assert events(services.database, account.user_id) == ["LOGIN"]


def test_username_ignores_case_and_surrounding_spaces(services, make_account):
    account = make_account()
    session = services.auth.sign_in(f"  {account.username.upper()} ", account.password)
    assert session.username == account.username


@pytest.mark.parametrize("username", ["nobody_here", "' OR '1'='1", "x" * 200])
def test_unknown_username_is_refused_and_recorded(services, username):
    typed = (unique("n")[:8] + username)[:200]
    _refused(services, typed, WRONG)
    row = services.database.query_one(
        "SELECT user_id, action FROM audit_trails WHERE username = %s", (typed.strip()[:50],)
    )
    assert (row["user_id"], row["action"]) == (None, "LOGIN_FAILED")


def test_injection_text_as_password_is_refused(services, make_account):
    account = make_account()
    _refused(services, account.username, "' OR '1'='1")


@pytest.mark.parametrize(("username", "password"), [("", "x"), ("someone", ""), ("  ", "x")])
def test_empty_input_is_refused_without_counting(services, username, password):
    with pytest.raises(AuthenticationError, match="Enter your username"):
        services.auth.sign_in(username, password)


def test_fifth_wrong_password_locks_the_account(services, make_account):
    account = make_account()
    for attempt in range(1, 5):
        _refused(services, account.username, WRONG)
        assert _user(services, account).failed_login_attempts == attempt
        assert _user(services, account).locked_until is None

    _refused(services, account.username, WRONG)
    assert _user(services, account).locked_until is not None
    assert events(services.database, account.user_id).count("LOCKOUT") == 1

    # Even the right password is refused now, and nothing more is counted.
    _refused(services, account.username, account.password)
    _refused(services, account.username, WRONG)
    assert _user(services, account).failed_login_attempts == 0
    assert events(services.database, account.user_id).count("LOCKOUT") == 1
    assert events(services.database, account.user_id).count("LOGIN_FAILED") == 7


def test_expired_lock_allows_sign_in_again(services, make_account, root_db):
    account = make_account()
    for _ in range(5):
        _refused(services, account.username, WRONG)
    run(root_db, "UPDATE users SET locked_until = NOW() - INTERVAL 1 SECOND WHERE user_id = %s",
        (account.user_id,))
    root_db.commit()
    services.auth.sign_in(account.username, account.password)
    assert _user(services, account).locked_until is None


def test_success_resets_the_failure_count(services, make_account):
    account = make_account()
    _refused(services, account.username, WRONG)
    services.auth.sign_in(account.username, account.password)
    assert _user(services, account).failed_login_attempts == 0


@pytest.mark.parametrize("status", ["Inactive", "Suspended"])
def test_inactive_account_cannot_sign_in(services, make_account, status):
    account = make_account(status=status)
    _refused(services, account.username, account.password)
    assert events(services.database, account.user_id) == ["LOGIN_FAILED"]


def test_sign_out_is_recorded_and_clears_the_context(services, make_account):
    account = make_account()
    services.auth.sign_in(account.username, account.password)
    services.auth.sign_out()
    services.auth.sign_out()  # harmless when nobody is signed in
    assert services.sessions.current is None
    assert _context_user(services) is None
    assert events(services.database, account.user_id) == ["LOGIN", "LOGOUT"]


def test_changes_after_sign_in_are_attributed_to_the_user(services, make_account):
    account = make_account()
    services.auth.sign_in(account.username, account.password)
    street = services.database.execute(
        "INSERT INTO streets (name) VALUES (%s)", (unique("Street"),)
    ).last_id
    row = services.database.query_one(
        "SELECT user_id, username, workstation FROM audit_trails "
        "WHERE table_name = 'streets' AND record_id = %s", (street,)
    )
    assert (row["user_id"], row["username"]) == (account.user_id, account.username)
    assert row["workstation"] == "TEST-PC"


# ------------------------------------------------------------
# Password change
# ------------------------------------------------------------
def _change(services, current, new):
    return services.auth.change_password(current, new, new)


def test_password_change(services, make_account):
    account = make_account(must_change=True)
    session = services.auth.sign_in(account.username, account.password)
    assert session.must_change_password
    new = temporary_password()

    assert not _change(services, account.password, new).must_change_password

    assert not _user(services, account).must_change_password
    assert "PASSWORD_CHANGE" in events(services.database, account.user_id)
    services.auth.sign_out()
    _refused(services, account.username, account.password)
    services.auth.sign_in(account.username, new)


@pytest.mark.parametrize(("new", "confirmation", "message"), [
    ("short", "short", "at least 12"),
    ("Valid-Passphrase-123", "Different-Passphrase-1", "do not match"),
])
def test_bad_new_password_does_not_count_as_a_failure(
    services, make_account, new, confirmation, message
):
    account = make_account()
    services.auth.sign_in(account.username, account.password)
    with pytest.raises(ValidationError, match=message):
        services.auth.change_password(WRONG, new, confirmation)
    assert _user(services, account).failed_login_attempts == 0


def test_change_needs_the_current_password(services, make_account):
    account = make_account()
    services.auth.sign_in(account.username, account.password)
    with pytest.raises(AuthenticationError, match="Incorrect password"):
        _change(services, WRONG, temporary_password())
    assert _user(services, account).failed_login_attempts == 1


def test_last_three_passwords_cannot_be_reused(services, make_account):
    account = make_account()
    services.auth.sign_in(account.username, account.password)
    first = account.password
    second, third, fourth = (temporary_password() for _ in range(3))
    _change(services, first, second)
    _change(services, second, third)
    for reused in (third, second, first):
        with pytest.raises(ValidationError, match="last 3 passwords"):
            _change(services, third, reused)
    _change(services, third, fourth)
    _change(services, fourth, first)  # now four passwords old, so allowed again


def test_change_password_needs_a_session(services):
    with pytest.raises(NotSignedInError):
        services.auth.change_password("a", temporary_password(), "b")


# ------------------------------------------------------------
# Screen lock
# ------------------------------------------------------------
def test_lock_and_unlock(services, make_account):
    account = make_account()
    services.auth.sign_in(account.username, account.password)
    signed_in_at = _user(services, account).last_login_at
    services.auth.lock_session()
    with pytest.raises(AuthenticationError, match="Incorrect password"):
        services.auth.unlock_session(WRONG)
    services.auth.unlock_session(account.password)
    assert events(services.database, account.user_id) == [
        "LOGIN", "SESSION_LOCK", "LOGIN_FAILED", "SESSION_UNLOCK",
    ]
    user = _user(services, account)
    assert user.failed_login_attempts == 0
    assert user.last_login_at == signed_in_at


def test_repeated_wrong_unlock_ends_in_a_lockout(services, make_account):
    account = make_account()
    services.auth.sign_in(account.username, account.password)
    for _ in range(4):
        with pytest.raises(AuthenticationError, match="Incorrect password"):
            services.auth.unlock_session(WRONG)
    with pytest.raises(AccountUnavailableError):
        services.auth.unlock_session(WRONG)
    with pytest.raises(AccountUnavailableError):
        services.auth.unlock_session(account.password)


def test_deactivated_user_cannot_unlock(services, make_account, root_db):
    account = make_account()
    services.auth.sign_in(account.username, account.password)
    run(root_db, "UPDATE users SET account_status = 'Inactive' WHERE user_id = %s",
        (account.user_id,))
    root_db.commit()
    with pytest.raises(AccountUnavailableError):
        services.auth.unlock_session(account.password)
