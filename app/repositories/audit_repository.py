"""SQL for the audit trail.

Detailed:
    The application cannot write the audit_trails table directly. Data
    changes are recorded by database triggers; events that change no row are
    recorded through the sp_log_event procedure, called here.
"""

from app.models.audit_trail import AuditEvent, AuditTrail
from app.repositories.base_repository import BaseRepository

USERNAME_LENGTH = 50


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
