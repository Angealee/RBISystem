"""The change history of one record."""

from app.core.permissions import Permission
from app.models.audit_trail import AuditTrail
from app.repositories.audit_repository import AuditRepository
from app.services.access_service import AccessService

HOUSEHOLDS_TABLE = "households"
INHABITANTS_TABLE = "inhabitants"
USERS_TABLE = "users"
REGISTRATIONS_TABLE = "inhabitant_registrations"


class HistoryService:
    """Reads audit rows of a record according to the user's audit permission."""

    def __init__(self, audit: AuditRepository, access: AccessService) -> None:
        self._audit = audit
        self._access = access

    def record_history(self, table_name: str, record_id: int) -> tuple[AuditTrail, ...]:
        """Summary: Newest changes first.

        Detailed:
            With audit.view_all every entry is returned; with only
            audit.view_own, the user sees just their own actions.

        Raises:
            PermissionDeniedError: Neither audit permission.
        """
        if self._access.allows(Permission.AUDIT_VIEW_ALL):
            return self._audit.record_history(table_name, record_id)
        session = self._access.require(Permission.AUDIT_VIEW_OWN)
        return self._audit.record_history(table_name, record_id, session.user_id)
