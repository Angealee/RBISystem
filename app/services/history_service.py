"""The change history of one record, and the audit log screen."""

from dataclasses import replace

from app.core.exceptions import ValidationError
from app.core.permissions import Permission
from app.models.audit_trail import AuditTrail
from app.models.backup import FacetOptions
from app.models.forms import AuditQuery
from app.models.listings import Page
from app.repositories.audit_repository import AuditRepository
from app.services.access_service import AccessService
from app.services.record_rules import MAXIMUM_PAGE_SIZE, fetch_page
from app.utils.validators import SEARCH_LENGTH, clean_text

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


class AuditLogService:
    """The audit log screen: filtered, paged and limited by the user's permission."""

    def __init__(self, audit: AuditRepository, access: AccessService) -> None:
        self._audit = audit
        self._access = access

    def sees_everyone(self) -> bool:
        """Summary: Whether the user may see other people's entries."""
        return self._access.allows(Permission.AUDIT_VIEW_ALL)

    def _scoped(self, query: AuditQuery) -> AuditQuery:
        """The query, limited to the user's own entries unless they may see all."""
        if self._access.allows(Permission.AUDIT_VIEW_ALL):
            return replace(query, only_user_id=None)
        session = self._access.require(Permission.AUDIT_VIEW_OWN)
        return replace(query, only_user_id=session.user_id, username="")

    def search(self, query: AuditQuery) -> Page[AuditTrail]:
        """Summary: One page of the audit log, newest first by default.

        Raises:
            PermissionDeniedError: Neither audit permission.
            ValidationError: An unknown sort column.
        """
        query = self._scoped(replace(
            query,
            search=clean_text(query.search)[:SEARCH_LENGTH],
            username=clean_text(query.username)[:SEARCH_LENGTH],
            page=max(1, query.page),
            page_size=min(max(1, query.page_size), MAXIMUM_PAGE_SIZE)))
        if query.date_from and query.date_to and query.date_from > query.date_to:
            raise ValidationError("The first date must not be after the last date.")
        return fetch_page(self._audit.search, self._audit.count, query)

    def facets(self) -> FacetOptions:
        """Summary: The values the filters offer."""
        self._scoped(AuditQuery())          # the permission check
        return self._audit.facets()
