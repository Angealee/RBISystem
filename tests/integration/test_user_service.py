"""User account management."""

import time
from dataclasses import replace

import pytest

from app.core.exceptions import (
    AuthenticationError, ConflictError, DuplicateRecordError, PasswordChangeRequiredError,
    PermissionDeniedError, RecordNotFoundError, ValidationError,
)
from app.core.permissions import Permission
from app.core.security import password_policy_violations
from app.models.forms import AccountForm, ListQuery
from tests.integration.helpers import Account, audit_rows, letters

WRONG = "Wrong-Passphrase-000!"


def _role_id(services, name):
    return next(r.role_id for r in services.users.roles() if r.role_name == name)


def _form(services, **overrides):
    values = {
        "username": "u" + letters(8), "email": f"{letters(8)}@example.test",
        "first_name": "Lena", "last_name": "Torres", "middle_name": None,
        "role_id": _role_id(services, "Standard User"),
    }
    values.update(overrides)
    return AccountForm(**values)


def _count(services, table, user_id):
    return services.database.query_one(
        f"SELECT COUNT(*) AS n FROM {table} WHERE user_id = %s", (user_id,))["n"]


def test_create_account_with_a_temporary_password(admin, sign_in):
    form = _form(admin)
    created = admin.users.create(form)

    assert password_policy_violations(created.temporary_password, form.username) == []
    saved = admin.users.get(created.user_id)
    assert (saved.username, saved.must_change_password) == (form.username, True)
    assert _count(admin, "password_history", created.user_id) == 1

    newcomer = sign_in(Account(created.user_id, form.username, created.temporary_password))
    assert newcomer.sessions.require().must_change_password
    with pytest.raises(PasswordChangeRequiredError):
        newcomer.access.require(Permission.INHABITANT_VIEW)

    [row] = audit_rows(admin.database, "users", created.user_id)
    assert (row["action"], row["username"]) == ("CREATE", "records_admin")
    leaks = admin.database.query_one(
        "SELECT COUNT(*) AS n FROM audit_trails WHERE new_values LIKE %s",
        (f"%{created.temporary_password}%",))["n"]
    assert leaks == 0


def test_create_account_rules(admin):
    taken = admin.users.create(_form(admin))
    with pytest.raises(DuplicateRecordError, match="already in use"):
        admin.users.create(_form(admin, username=taken.username.upper()))
    with pytest.raises(DuplicateRecordError):
        admin.users.create(
            _form(admin, email=admin.users.get(taken.user_id).email.upper()))
    for role_id in (None, 999999):
        with pytest.raises(ValidationError, match="Choose a role"):
            admin.users.create(_form(admin, role_id=role_id))
    with pytest.raises(ValidationError) as caught:
        admin.users.create(_form(admin, username="a b", email="nope", first_name="",
                                 last_name="R2"))
    assert len(caught.value.problems) == 4


def test_only_administrators_manage_accounts(staff):
    form = AccountForm("someone", "someone@example.test", "Some", "One", 1)
    for action in (
        lambda: staff.users.search(ListQuery()),
        lambda: staff.users.roles(),
        lambda: staff.users.create(form),
        lambda: staff.users.get(1),
        lambda: staff.users.set_status(1, "Inactive"),
        lambda: staff.users.unlock(1),
        lambda: staff.users.reset_password(1, "x"),
    ):
        with pytest.raises(PermissionDeniedError):
            action()


def test_search_filters_and_sorting(admin, new_account):
    marker = letters(8).capitalize()
    accounts = [new_account() for _ in range(3)]
    for account in accounts:
        admin.database.execute(
            "UPDATE users SET last_name = %s WHERE user_id = %s", (marker, account.user_id))
    admin.users.set_status(accounts[1].user_id, "Inactive")

    def search(**options):
        return admin.users.search(ListQuery(search=marker, **options))

    assert search().total == 3
    assert search(status="Inactive").total == 1
    assert search(role_id=_role_id(admin, "Administrator")).total == 0
    first = search(page_size=2)
    assert (first.total, first.page_count, len(first.items)) == (3, 2, 2)
    names = [item.username for item in search(sort="username", descending=True).items]
    assert names == sorted(names, reverse=True)
    item = admin.users.search(ListQuery(search=accounts[0].username)).items[0]
    assert (item.role_name, item.is_locked, item.must_change_password) == (
        "Standard User", False, False)
    with pytest.raises(ValidationError, match="sorting"):
        search(sort="password_hash")
    assert admin.users.search(ListQuery(search="' OR '1'='1")).total == 0


def test_edit_profile_and_role_change(admin, new_account, records_world):
    target = new_account()
    record = admin.users.get(target.user_id)
    form = AccountForm(
        username="ignored", email=f"{letters(8)}@example.test", first_name="Nora",
        last_name="Santos", middle_name="Ruiz", role_id=record.role_id)
    admin.users.update(target.user_id, form, record.updated_at)
    saved = admin.users.get(target.user_id)
    assert (saved.first_name, saved.middle_name, saved.username) == (
        "Nora", "Ruiz", target.username)  # the username never changes

    promoted = replace(form, role_id=_role_id(admin, "Administrator"))
    with pytest.raises(AuthenticationError):
        admin.users.update(target.user_id, promoted, None, WRONG)
    assert admin.users.get(target.user_id).role_id == record.role_id
    admin.users.update(target.user_id, promoted, None, records_world.admin.password)
    assert admin.users.get(target.user_id).role_id == promoted.role_id
    actions = [r["action"] for r in audit_rows(admin.database, "users", target.user_id)]
    assert actions[-2:] == ["UPDATE", "UPDATE"]


def test_own_role_and_status_are_protected(admin, records_world):
    me = records_world.admin.user_id
    record = admin.users.get(me)
    form = AccountForm("x", record.email, record.first_name, record.last_name,
                       _role_id(admin, "Standard User"))
    with pytest.raises(ValidationError, match="own role"):
        admin.users.update(me, form, None, records_world.admin.password)
    with pytest.raises(ValidationError, match="own account"):
        admin.users.set_status(me, "Inactive")
    with pytest.raises(ValidationError, match="own account"):
        admin.users.reset_password(me, records_world.admin.password)


def test_stale_edit_is_refused(admin, sign_in, new_account):
    target = new_account()
    record = admin.users.get(target.user_id)
    form = AccountForm("x", record.email, "Mia", record.last_name, record.role_id)
    time.sleep(1.1)  # updated_at is stored to the second
    sign_in("admin").users.update(
        target.user_id, replace(form, first_name="Eva"), record.updated_at)
    with pytest.raises(ConflictError):
        admin.users.update(target.user_id, form, record.updated_at)
    with pytest.raises(RecordNotFoundError):
        admin.users.get(999999)


def test_deactivation_stops_a_signed_in_user_at_once(admin, sign_in, new_account):
    target = new_account()
    worker = sign_in(target)
    worker.access.require(Permission.INHABITANT_VIEW)
    admin.users.set_status(target.user_id, "Suspended")
    with pytest.raises(PermissionDeniedError):
        worker.access.require(Permission.INHABITANT_VIEW)
    admin.users.set_status(target.user_id, "Active")
    worker.access.require(Permission.INHABITANT_VIEW)
    with pytest.raises(ValidationError, match="Choose a status"):
        admin.users.set_status(target.user_id, "Retired")


def test_unlock(admin, sign_in, new_account):
    target = new_account()
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            sign_in(Account(target.user_id, target.username, WRONG))
    assert admin.users.search(ListQuery(search=target.username)).items[0].is_locked
    admin.users.unlock(target.user_id)
    assert not admin.users.search(ListQuery(search=target.username)).items[0].is_locked
    sign_in(target)


def test_reset_password(admin, sign_in, new_account, records_world):
    target = new_account()
    open_session = sign_in(target)
    history_before = _count(admin, "password_history", target.user_id)
    with pytest.raises(AuthenticationError):
        admin.users.reset_password(target.user_id, WRONG)

    temporary = admin.users.reset_password(target.user_id, records_world.admin.password)

    assert password_policy_violations(temporary, target.username) == []
    saved = admin.users.get(target.user_id)
    assert saved.must_change_password and saved.failed_login_attempts == 0
    assert _count(admin, "password_history", target.user_id) == history_before + 1
    # The person's open session is stopped, and the old password no longer works.
    with pytest.raises(PasswordChangeRequiredError):
        open_session.access.require(Permission.INHABITANT_VIEW)
    with pytest.raises(AuthenticationError):
        sign_in(target)
    fresh = sign_in(Account(target.user_id, target.username, temporary))
    assert fresh.sessions.require().must_change_password

    event = admin.database.query_one(
        "SELECT user_id, source FROM audit_trails WHERE action = 'PASSWORD_RESET' "
        "AND record_id = %s", (target.user_id,))
    assert (event["user_id"], event["source"]) == (admin.sessions.require().user_id, "APP")
