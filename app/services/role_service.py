"""The role and permission matrix (Administrator).

Detailed:
    Code asks "does the user hold this permission?", so editing the matrix
    changes what each role may do at once. The Administrator role must always
    keep user.manage and role.manage, otherwise nobody could repair the matrix.
    Saving needs the Administrator's password. Each change is audited by the
    database as GRANT_PERMISSION or REVOKE_PERMISSION.
"""

from dataclasses import dataclass

from app.core.database import Database
from app.core.exceptions import ValidationError
from app.core.permissions import Permission
from app.models.listings import PermissionMatrix
from app.repositories.role_repository import RoleRepository
from app.services.access_service import AccessService
from app.services.auth_service import AuthService
from app.services.db_errors import translated_errors

ADMINISTRATOR_ROLE = "Administrator"
ALWAYS_KEPT = (Permission.USER_MANAGE, Permission.ROLE_MANAGE)


@dataclass(frozen=True)
class MatrixChange:
    """How many permissions were granted and revoked."""

    granted: int
    revoked: int


class RoleService:
    """Business rules for the permission matrix."""

    def __init__(self, database: Database, access: AccessService, auth: AuthService) -> None:
        self._database = database
        self._access = access
        self._auth = auth
        self._roles = RoleRepository(database)

    def matrix(self) -> PermissionMatrix:
        """Summary: Every role, every permission and who holds what."""
        self._access.require(Permission.ROLE_MANAGE)
        roles = self._roles.all_roles()
        permissions = self._roles.all_permissions()
        return PermissionMatrix(
            roles=roles,
            permissions=permissions,
            granted=self._granted_readonly(),
            locked=self._locked_cells(roles, permissions),
        )

    def save(self, requested: frozenset[tuple[int, int]], admin_password: str) -> MatrixChange:
        """Summary: Make the matrix equal to the requested one.

        Args:
            requested: Every (role_id, permission_id) that should be granted.
            admin_password: The acting Administrator's password.

        Returns:
            How many grants were added and removed.

        Raises:
            ValidationError: Nothing changed, or a protected permission was removed.
            AuthenticationError: The password is wrong.
        """
        self._access.require(Permission.ROLE_MANAGE)
        roles = self._roles.all_roles()
        permissions = self._roles.all_permissions()
        known_roles = {role.role_id for role in roles}
        known_permissions = {permission.permission_id for permission in permissions}
        if any(r not in known_roles or p not in known_permissions for r, p in requested):
            raise ValidationError("The matrix contains a role or permission that does not exist.")
        locked = self._locked_cells(roles, permissions)
        if not locked <= requested:
            raise ValidationError(
                "The Administrator role must keep the permissions to manage users and roles.")

        current = self._granted_readonly()
        if requested == current:
            raise ValidationError("There are no changes to save.")
        self._auth.verify_current_password(admin_password, "Permission change")

        with translated_errors():
            with self._database.transaction():
                locked_current = self._roles.granted_pairs()
                for role_id, permission_id in sorted(requested - locked_current):
                    self._roles.grant(role_id, permission_id)
                for role_id, permission_id in sorted(locked_current - requested):
                    self._roles.revoke(role_id, permission_id)
        return MatrixChange(
            granted=len(requested - current), revoked=len(current - requested))

    def _granted_readonly(self) -> frozenset[tuple[int, int]]:
        # A plain read: the locking read is only for the transaction that saves.
        return self._roles.current_grants()

    @staticmethod
    def _locked_cells(roles, permissions) -> frozenset[tuple[int, int]]:
        administrator = next((r for r in roles if r.role_name == ADMINISTRATOR_ROLE), None)
        if administrator is None:
            return frozenset()
        return frozenset(
            (administrator.role_id, permission.permission_id)
            for permission in permissions if permission.code in ALWAYS_KEPT)
