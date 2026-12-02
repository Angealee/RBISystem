"""The permission matrix."""

import pytest

from app.core.exceptions import (
    AuthenticationError, PermissionDeniedError, ValidationError,
)
from app.core.permissions import Permission
from tests.integration.helpers import audit_rows

WRONG = "Wrong-Passphrase-000!"


def _ids(matrix, role_name, code):
    role = next(r for r in matrix.roles if r.role_name == role_name)
    permission = next(p for p in matrix.permissions if p.code == code)
    return role.role_id, permission.permission_id


@pytest.fixture
def matrix_guard(admin, records_world):
    """Put the matrix back as it was, so other tests are not affected."""
    original = admin.roles.matrix().granted
    yield
    if admin.roles.matrix().granted != original:
        admin.roles.save(original, records_world.admin.password)


def test_matrix_shows_the_seeded_permissions(admin):
    matrix = admin.roles.matrix()
    names = {r.role_id: r.role_name for r in matrix.roles}
    counts = {name: sum(1 for role_id, _ in matrix.granted if role_id == rid)
              for rid, name in names.items()}
    assert len(matrix.permissions) == len(Permission.all_codes()) == 27
    assert counts == {"Administrator": 27, "Standard User": 15}
    assert matrix.locked == {_ids(matrix, "Administrator", Permission.USER_MANAGE),
                             _ids(matrix, "Administrator", Permission.ROLE_MANAGE)}


def test_standard_user_cannot_see_or_change_it(staff):
    with pytest.raises(PermissionDeniedError):
        staff.roles.matrix()
    with pytest.raises(PermissionDeniedError):
        staff.roles.save(frozenset(), "x")


def test_changes_apply_at_once_and_are_audited(
    admin, sign_in, new_account, records_world, matrix_guard
):
    matrix = admin.roles.matrix()
    helper = sign_in(new_account())
    with pytest.raises(PermissionDeniedError):
        helper.users.roles()

    manage = _ids(matrix, "Standard User", Permission.USER_MANAGE)
    insights = _ids(matrix, "Standard User", Permission.INSIGHTS_VIEW)
    assert insights in matrix.granted
    change = admin.roles.save(
        (matrix.granted | {manage}) - {insights}, records_world.admin.password)

    assert (change.granted, change.revoked) == (1, 1)
    assert helper.users.roles()  # allowed now, without signing in again
    with pytest.raises(PermissionDeniedError):
        helper.access.require(Permission.INSIGHTS_VIEW)
    actions = [row["action"] for row in admin.database.query_all(
        "SELECT action FROM audit_trails WHERE table_name = 'role_permissions' "
        "AND record_id = %s ORDER BY audit_id DESC LIMIT 2", (manage[0],))]
    assert sorted(actions) == ["GRANT_PERMISSION", "REVOKE_PERMISSION"]
    latest = audit_rows(admin.database, "role_permissions", manage[0])[-1]
    assert latest["username"] == "records_admin"


def test_save_rules(admin, records_world):
    matrix = admin.roles.matrix()
    password = records_world.admin.password
    with pytest.raises(ValidationError, match="no changes"):
        admin.roles.save(matrix.granted, password)
    with pytest.raises(ValidationError, match="keep the permissions"):
        admin.roles.save(matrix.granted - matrix.locked, password)
    with pytest.raises(ValidationError, match="does not exist"):
        admin.roles.save(matrix.granted | {(999999, 1)}, password)
    spare = _ids(matrix, "Standard User", Permission.REPORT_EXCEL)
    with pytest.raises(AuthenticationError):
        admin.roles.save(matrix.granted | {spare}, WRONG)
    assert admin.roles.matrix().granted == matrix.granted
