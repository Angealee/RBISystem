"""Authorisation: the real gate in front of every protected action."""

from app.core.database import Database
from app.core.exceptions import PasswordChangeRequiredError, PermissionDeniedError
from app.core.session import Session, SessionManager
from app.models.audit_trail import AuditEvent
from app.repositories.audit_repository import AuditRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository


class AccessService:
    """Checks permissions against the live database."""

    def __init__(self, database: Database, sessions: SessionManager) -> None:
        self._database = database
        self._sessions = sessions
        self._roles = RoleRepository(database)
        self._users = UserRepository(database)
        self._audit = AuditRepository(database)

    def _must_change_password(self, session: Session) -> bool:
        """An administrator reset takes effect even in a session that is already open."""
        return session.must_change_password or self._users.must_change_password(
            session.user_id)

    def allows(self, permission: str) -> bool:
        """Summary: Ask whether the user may do something, without refusing.

        Detailed:
            For choosing between two allowed paths (add directly or send to the
            approval queue). Checks the live database and records nothing.
        """
        session = self._sessions.require()
        return not self._must_change_password(session) and self._roles.user_has_permission(
            session.user_id, permission
        )

    def require(self, permission: str) -> Session:
        """Summary: Allow the action or raise.

        Detailed:
            Services call this before they start a transaction. The database is
            asked every time, so a deactivated account, a password reset or a
            changed permission matrix takes effect immediately. A refusal is
            recorded as ACCESS_DENIED (inside an open transaction it cannot be
            kept, so it is skipped there).

        Args:
            permission: A code from app.core.permissions.Permission.

        Returns:
            The current session.

        Raises:
            NotSignedInError: Nobody is signed in.
            PasswordChangeRequiredError: A password change is outstanding.
            PermissionDeniedError: The user may not do this.
        """
        session = self._sessions.require()
        if self._must_change_password(session):
            raise PasswordChangeRequiredError("Change your password before continuing.")
        if not self._roles.user_has_permission(session.user_id, permission):
            if not self._database.in_transaction:
                self._audit.log_event(
                    AuditEvent.ACCESS_DENIED, "Security",
                    f"Denied: {permission}", user_id=session.user_id,
                )
            raise PermissionDeniedError("Your account is not allowed to do this.")
        return session
