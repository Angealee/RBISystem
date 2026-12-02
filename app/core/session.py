"""The signed-in user.

Detailed:
    A Session is created at sign-in and discarded at sign-out. Its permission
    set only decides what the screens show; the real authorisation check is
    AccessService.require(), which asks the database again.
"""

from dataclasses import dataclass, replace

from app.core.exceptions import NotSignedInError


@dataclass(frozen=True)
class Session:
    """Immutable facts about the signed-in user."""

    user_id: int
    username: str
    full_name: str
    role_name: str
    permissions: frozenset[str]
    must_change_password: bool

    def can(self, permission: str) -> bool:
        """Summary: Whether the screens should offer an action to this user.

        Detailed:
            Always False while a forced password change is outstanding.

        Args:
            permission: A code from app.core.permissions.Permission.
        """
        return not self.must_change_password and permission in self.permissions


class SessionManager:
    """Holds at most one Session for this running application."""

    def __init__(self) -> None:
        self._current: Session | None = None

    @property
    def current(self) -> Session | None:
        """The signed-in user, or None."""
        return self._current

    def start(self, session: Session) -> None:
        """Summary: Remember the user who just signed in."""
        self._current = session

    def end(self) -> None:
        """Summary: Forget the signed-in user."""
        self._current = None

    def require(self) -> Session:
        """Summary: Return the session or fail.

        Raises:
            NotSignedInError: Nobody is signed in.
        """
        if self._current is None:
            raise NotSignedInError("Please sign in first.")
        return self._current

    def mark_password_changed(self) -> Session:
        """Summary: Lift the forced-password-change restriction.

        Returns:
            The updated session.
        """
        self._current = replace(self.require(), must_change_password=False)
        return self._current
