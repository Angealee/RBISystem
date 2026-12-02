"""SQL for the audit trail.

Detailed:
    The application cannot write the audit_trails table directly. Data
    changes are recorded by database triggers; events that change no row are
    recorded through the sp_log_event procedure, called here.
"""

from datetime import timedelta

from app.models.audit_trail import AuditEvent, AuditTrail
from app.models.backup import FacetOptions
from app.models.forms import AuditQuery
from app.repositories.base_repository import BaseRepository, contains_pattern

USERNAME_LENGTH = 50

FILTERS = (
    "WHERE (%s IS NULL OR user_id = %s) "
    "AND (%s = '' OR username LIKE %s) "
    "AND (%s IS NULL OR action = %s) "
    "AND (%s IS NULL OR module = %s) "
    "AND (%s IS NULL OR table_name = %s) "
    "AND (%s IS NULL OR source = %s) "
    "AND (%s IS NULL OR record_id = %s) "
    "AND (%s IS NULL OR created_at >= %s) "
    "AND (%s IS NULL OR created_at < %s) "
    "AND (%s = '' OR description LIKE %s)"
)
SEARCH_SQL = "SELECT * FROM audit_trails " + FILTERS
COUNT_SQL = "SELECT COUNT(*) AS total FROM audit_trails " + FILTERS
SORT_COLUMNS = {
    "when": ("created_at", "audit_id"),
    "user": ("username", "audit_id"),
    "action": ("action", "audit_id"),
    "module": ("module", "audit_id"),
    "table": ("table_name", "audit_id"),
}


def _filter_values(query: AuditQuery) -> tuple:
    """The parameters of FILTERS, in order. The end date is inclusive."""
    name = contains_pattern(query.username)
    text = contains_pattern(query.search)
    end = None if query.date_to is None else query.date_to + timedelta(days=1)
    return (
        query.only_user_id, query.only_user_id, query.username, name,
        query.action, query.action, query.module, query.module,
        query.table_name, query.table_name, query.source, query.source,
        query.record_id, query.record_id, query.date_from, query.date_from,
        end, end, query.search, text,
    )


class AuditRepository(BaseRepository):
    """Records application events and reads the history of a record."""

    def record_history(
        self, table_name: str, record_id: int, only_user_id: int | None = None
    ) -> tuple[AuditTrail, ...]:
        """Summary: Newest audit rows of one record (at most 200).

        Args:
            table_name: Table the record belongs to.
            record_id: Its id.
            only_user_id: When given, only that user's actions.
        """
        return self._many(
            AuditTrail,
            "SELECT * FROM audit_trails WHERE table_name = %s AND record_id = %s "
            "AND (%s IS NULL OR user_id = %s) ORDER BY audit_id DESC LIMIT 200",
            (table_name, record_id, only_user_id, only_user_id),
        )

    # ------------------------------------------------------------
    # The audit log screen
    # ------------------------------------------------------------
    def search(self, query: AuditQuery) -> tuple[AuditTrail, ...]:
        """Summary: One page of audit rows that match the filters."""
        offset = (query.page - 1) * query.page_size
        return self._many(
            AuditTrail,
            self._ordered_query(SEARCH_SQL, SORT_COLUMNS, query.sort, query.descending),
            (*_filter_values(query), query.page_size, offset),
        )

    def count(self, query: AuditQuery) -> int:
        """Summary: How many audit rows match the filters."""
        return int(self._database.query_one(COUNT_SQL, _filter_values(query))["total"])

    def facets(self) -> FacetOptions:
        """Summary: The actions, modules and tables found in the audit trail."""
        actions = self._database.query_all("SELECT DISTINCT action FROM audit_trails ORDER BY action")
        modules = self._database.query_all("SELECT DISTINCT module FROM audit_trails ORDER BY module")
        tables = self._database.query_all(
            "SELECT DISTINCT table_name FROM audit_trails "
            "WHERE table_name IS NOT NULL ORDER BY table_name")
        return FacetOptions(
            actions=tuple(row["action"] for row in actions),
            modules=tuple(row["module"] for row in modules),
            tables=tuple(row["table_name"] for row in tables),
        )

    def log_event(
        self,
        event: AuditEvent,
        module: str,
        description: str,
        *,
        user_id: int | None = None,
        username: str | None = None,
        table_name: str | None = None,
        record_id: int | None = None,
    ) -> None:
        """Summary: Record one event.

        Args:
            event: What happened.
            module: Part of the system it happened in.
            description: Readable explanation. Never include a password.
            user_id: The acting account, when known.
            username: Used only when user_id is None (unknown username).
            table_name: Affected table, if any.
            record_id: Affected record, if any.
        """
        self._database.execute(
            "CALL sp_log_event(%s, %s, %s, %s, %s, %s, %s)",
            (
                user_id,
                None if username is None else username[:USERNAME_LENGTH],
                event.value,
                module,
                description,
                table_name,
                record_id,
            ),
        )
