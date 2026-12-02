"""Phase 8: the security claims, checked across the whole application at once.

Detailed:
    Earlier phases test each rule beside the feature it protects. These tests
    run the same attacks and permission checks over every service, so a new
    screen that forgets a rule shows up here.
"""

import pytest

from app.core.exceptions import (
    AuthenticationError, PermissionDeniedError, ValidationError,
)
from app.models.forms import AccountForm, AuditQuery, ListQuery
from app.models.listings import LookupKind
from tests.integration.helpers import run

PAYLOADS = (
    "' OR '1'='1", "' OR 1=1 --", "'; DROP TABLE users; --", '" OR ""="',
    "' UNION SELECT password_hash, 2, 3 FROM users --", "admin'/*", "\\", "%", "_", "%' --",
    "1; DELETE FROM inhabitants", "\x00", "Robert'); DROP TABLE inhabitants;--", "A" * 5000,
    "{{7*7}}", "<script>alert(1)</script>", "../../etc/passwd",
)


def some_records(admin):
    """Make sure there is a household with a resident to aim at."""
    from tests.integration.helpers import household_form, resident_form
    household = admin.households.create(household_form(admin.database)).household_id
    resident = admin.inhabitants.add(household, resident_form(relationship_to_head="Head")).record_id
    return household, resident


def users_count(connection) -> int:
    return run(connection, "SELECT COUNT(*) AS n FROM users")[0]["n"]


# ------------------------------------------------------------
# SQL injection: every text a user can type
# ------------------------------------------------------------
def test_search_boxes_treat_every_payload_as_plain_text(admin, records_dba):
    some_records(admin)
    users_before = users_count(records_dba)
    residents_before = run(records_dba, "SELECT COUNT(*) AS n FROM inhabitants")[0]["n"]
    everything = {
        "residents": admin.inhabitants.search(ListQuery()).total,
        "households": admin.households.search(ListQuery()).total,
        "users": admin.users.search(ListQuery()).total,
        "registrations": admin.registrations.queue(ListQuery()).total,
        "audit": admin.audit_log.search(AuditQuery()).total,
    }
    searches = {
        "residents": lambda text: admin.inhabitants.search(ListQuery(search=text)),
        "households": lambda text: admin.households.search(ListQuery(search=text)),
        "users": lambda text: admin.users.search(ListQuery(search=text)),
        "registrations": lambda text: admin.registrations.queue(ListQuery(search=text)),
        "audit": lambda text: admin.audit_log.search(AuditQuery(search=text, username=text)),
    }
    for payload in PAYLOADS:
        for name, search in searches.items():
            page = search(payload)               # never an error, never more than "everything"
            assert page.total <= everything[name], (name, payload)
            for row in page.items:
                assert "password_hash" not in repr(row).lower() and "$2b$" not in repr(row)
    assert users_count(records_dba) == users_before
    assert run(records_dba, "SELECT COUNT(*) AS n FROM inhabitants")[0]["n"] == residents_before


def test_sort_columns_cannot_carry_sql(admin):
    for payload in PAYLOADS[:6]:
        for call in (
            lambda: admin.inhabitants.search(ListQuery(sort=payload)),
            lambda: admin.households.search(ListQuery(sort=payload)),
            lambda: admin.users.search(ListQuery(sort=payload)),
            lambda: admin.registrations.queue(ListQuery(sort=payload)),
            lambda: admin.audit_log.search(AuditQuery(sort=payload)),
        ):
            with pytest.raises(ValidationError, match="sorting"):
                call()


def test_sign_in_ignores_sql_in_the_name_and_password(services):
    for payload in PAYLOADS[:8]:
        with pytest.raises(AuthenticationError, match="Invalid username or password"):
            services.auth.sign_in(payload, payload)
    assert services.sessions.current is None


def test_forms_reject_markup_and_sql_in_names(admin):
    household, _ = some_records(admin)
    from tests.integration.helpers import resident_form
    for payload in ("Robert'); DROP TABLE inhabitants;--", "<script>x</script>", "=1+1"):
        with pytest.raises(ValidationError):
            admin.inhabitants.add(household, resident_form(last_name=payload))


# ------------------------------------------------------------
# Role-based access control: what a Standard User must never be able to do
# ------------------------------------------------------------
def test_standard_user_is_refused_everything_administrative(staff, admin, tmp_path):
    some_user = admin.users.search(ListQuery()).items[0].user_id
    some_household, some_resident = some_records(admin)
    form = AccountForm("someone_new", "new@example.test", "Some", "One", 1)
    forbidden = {
        "list accounts": lambda: staff.users.search(ListQuery()),
        "create account": lambda: staff.users.create(form),
        "deactivate account": lambda: staff.users.set_status(some_user, "Inactive"),
        "unlock account": lambda: staff.users.unlock(some_user),
        "reset password": lambda: staff.users.reset_password(some_user, "x"),
        "view permission matrix": lambda: staff.roles.matrix(),
        "approve registration": lambda: staff.registrations.approve(1),
        "reject registration": lambda: staff.registrations.reject(1, "no"),
        "count pending": lambda: staff.registrations.pending_count(),
        "add street": lambda: staff.address.create(LookupKind.STREET, "Hacked Street"),
        "delete zone": lambda: staff.address.delete(LookupKind.ZONE, 1),
        "purge resident": lambda: staff.inhabitants.purge(some_resident, "x"),
        "purge household": lambda: staff.households.purge(some_household, "x"),
        "excel export": lambda: staff.reports.export("masterlist", "excel", tmp_path / "x"),
        "audit export": lambda: staff.reports.export("audit", "excel", tmp_path / "x"),
        "admin dashboard": None,                    # checked below: allowed, but no admin panel
        "make backup": lambda: staff.backup.create(tmp_path),
        "list backups": lambda: staff.backup.list_backups(tmp_path),
        "restore backup": lambda: staff.backup.restore(tmp_path / "x.rbibackup", "x", "root", "x"),
    }
    for name, action in forbidden.items():
        if action is None:
            continue
        with pytest.raises(PermissionDeniedError):
            action()
        assert name
    assert staff.dashboard.snapshot().admin is None
    assert list(tmp_path.iterdir()) == []


def test_every_refusal_is_written_to_the_audit_trail(staff, records_dba):
    before = run(records_dba, "SELECT COUNT(*) AS n FROM audit_trails "
                              "WHERE action = 'ACCESS_DENIED' AND user_id = %s",
                 (staff.sessions.require().user_id,))[0]["n"]
    for action in (lambda: staff.users.search(ListQuery()), lambda: staff.roles.matrix(),
                   lambda: staff.registrations.pending_count()):
        with pytest.raises(PermissionDeniedError):
            action()
    after = run(records_dba, "SELECT COUNT(*) AS n FROM audit_trails "
                             "WHERE action = 'ACCESS_DENIED' AND user_id = %s",
                (staff.sessions.require().user_id,))[0]["n"]
    assert after == before + 3


def test_nobody_signed_in_can_do_nothing(sign_in):
    from app.core.exceptions import NotSignedInError
    services = sign_in("admin")
    services.auth.sign_out()
    for action in (
        lambda: services.dashboard.snapshot(), lambda: services.inhabitants.search(ListQuery()),
        lambda: services.audit_log.search(AuditQuery()), lambda: services.reports.available(),
        lambda: services.users.search(ListQuery()),
    ):
        with pytest.raises((NotSignedInError, PermissionDeniedError)):
            action()


def test_a_deactivated_account_is_stopped_at_its_next_action(sign_in, new_account,
                                                             root_db_records):
    account = new_account()
    services = sign_in(account)
    assert services.dashboard.snapshot().kpis.total_residents >= 0
    root_db_records("Inactive", account.user_id)
    with pytest.raises(Exception) as stopped:
        services.dashboard.snapshot()
    assert "no longer active" in str(stopped.value) or "locked" in str(stopped.value) \
        or isinstance(stopped.value, PermissionDeniedError)
