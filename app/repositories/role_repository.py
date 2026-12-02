"""SQL for roles and the permissions they hold."""

from app.models.permission import Permission
from app.models.role import Role
from app.repositories.base_repository import BaseRepository


class RoleRepository(BaseRepository):
    """Roles and the permission matrix. The roles themselves never change."""

    def all_roles(self) -> tuple[Role, ...]:
        """Summary: Every role, by name."""
        return self._many(Role, "SELECT * FROM roles ORDER BY role_name")

    def all_permissions(self) -> tuple[Permission, ...]:
        """Summary: Every permission, grouped by module."""
        return self._many(
            Permission, "SELECT * FROM permissions ORDER BY module, code")

    def current_grants(self) -> frozenset[tuple[int, int]]:
        """Summary: Every (role_id, permission_id) grant."""
        rows = self._database.query_all(
            "SELECT role_id, permission_id FROM role_permissions")
        return frozenset((row["role_id"], row["permission_id"]) for row in rows)

    def granted_pairs(self) -> frozenset[tuple[int, int]]:
        """Summary: Every grant, locking them for this transaction."""
        rows = self._database.query_all(
            "SELECT role_id, permission_id FROM role_permissions FOR UPDATE")
        return frozenset((row["role_id"], row["permission_id"]) for row in rows)

    def grant(self, role_id: int, permission_id: int) -> None:
        """Summary: Give a role a permission."""
        self._database.execute(
            "INSERT INTO role_permissions (role_id, permission_id) VALUES (%s, %s)",
            (role_id, permission_id),
        )

    def revoke(self, role_id: int, permission_id: int) -> None:
        """Summary: Take a permission away from a role."""
        self._database.execute(
            "DELETE FROM role_permissions WHERE role_id = %s AND permission_id = %s",
            (role_id, permission_id),
        )

    def find_by_id(self, role_id: int) -> Role | None:
        """Summary: The role with this id, or None."""
        return self._one(Role, "SELECT * FROM roles WHERE role_id = %s", (role_id,))

    def find_by_name(self, role_name: str) -> Role | None:
        """Summary: The role with this name, or None."""
        return self._one(Role, "SELECT * FROM roles WHERE role_name = %s", (role_name,))

    def permission_codes_for_user(self, user_id: int) -> frozenset[str]:
        """Summary: Every permission of an active user's role."""
        rows = self._database.query_all(
            "SELECT p.code FROM users u "
            "JOIN role_permissions rp ON rp.role_id = u.role_id "
            "JOIN permissions p ON p.permission_id = rp.permission_id "
            "WHERE u.user_id = %s AND u.account_status = 'Active'",
            (user_id,),
        )
        return frozenset(row["code"] for row in rows)

    def user_has_permission(self, user_id: int, code: str) -> bool:
        """Summary: Whether the user is active now and holds the permission."""
        row = self._database.query_one(
            "SELECT 1 AS granted FROM users u "
            "JOIN role_permissions rp ON rp.role_id = u.role_id "
            "JOIN permissions p ON p.permission_id = rp.permission_id "
            "WHERE u.user_id = %s AND u.account_status = 'Active' AND p.code = %s",
            (user_id, code),
        )
        return row is not None
