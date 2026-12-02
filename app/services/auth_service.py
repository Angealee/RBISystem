"""Sign-in, sign-out, password change and session locking.

Detailed:
    Rules (see the security section of the project plan):
      * Every refused sign-in gives the same message, so it does not reveal
        whether the account exists, is locked or is inactive.
      * The fifth consecutive wrong password locks the account for 15 minutes.
        Attempts made while locked are refused and not counted.
      * A refusal is committed before the error is raised; raising inside the
        transaction would roll back the failure counter.
      * The new password must differ from the last three.
"""

from dataclasses import dataclass
from enum import Enum

from app.core.database import Database
from app.core.exceptions import AccountUnavailableError, AuthenticationError, ValidationError
from app.core.security import (
    LOCKOUT_MINUTES, MAX_FAILED_SIGN_INS, PASSWORD_HISTORY_DEPTH, dummy_password_hash,
    hash_password, password_policy_violations, verify_password,
)
from app.core.session import Session, SessionManager
from app.models.audit_trail import AuditEvent
from app.models.user import AccountStatus, User
from app.repositories.audit_repository import AuditRepository
from app.repositories.password_history_repository import PasswordHistoryRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository

MODULE = "Authentication"
SIGN_IN_REFUSED = (
    "Invalid username or password. Repeated failures lock an account for a while."
)
PASSWORD_REUSED = (
    f"Choose a password that is not one of your last {PASSWORD_HISTORY_DEPTH} passwords."
)


class _Refusal(Enum):
    """Why credentials were not accepted (recorded in the audit trail only)."""

    LOCKED = "the account is locked"
    WRONG_PASSWORD = "wrong password"
    INACTIVE = "the account is not active"


@dataclass(frozen=True)
class _Check:
    """Result of checking one password."""

    user: User
    refusal: _Refusal | None
    account_unusable: bool


class AuthService:
    """Authenticates users and manages their session."""

    def __init__(self, database: Database, sessions: SessionManager) -> None:
        self._database = database
        self._sessions = sessions
        self._users = UserRepository(database)
        self._history = PasswordHistoryRepository(database)
        self._roles = RoleRepository(database)
        self._audit = AuditRepository(database)
        dummy_password_hash()  # prepare now, so the first unknown name is not slower

    # ------------------------------------------------------------
    # Sign in and out
    # ------------------------------------------------------------
    def sign_in(self, username: str, password: str) -> Session:
        """Summary: Check the credentials and start a session.

        Args:
            username: As typed; surrounding spaces and letter case are ignored.
            password: As typed.

        Returns:
            The new session.

        Raises:
            AuthenticationError: Refused, for any reason.
            DatabaseUnavailableError: The database cannot be reached.
        """
        username = username.strip()
        if not username or not password:
            raise AuthenticationError("Enter your username and password.")

        account = self._users.find_by_username(username)
        if account is None:
            # Spend the same time as for a real account, then record it.
            verify_password(password, dummy_password_hash())
            self._audit.log_event(
                AuditEvent.LOGIN_FAILED, MODULE, "Sign-in refused: unknown username",
                username=username,
            )
            raise AuthenticationError(SIGN_IN_REFUSED)

        # Changes made while checking are attributed to the account itself.
        self._database.set_audit_user(account.user_id)
        succeeded = False
        try:
            check = self._check_password(account.user_id, password, "Sign-in", sign_in=True)
            if check.refusal is not None:
                raise AuthenticationError(SIGN_IN_REFUSED)
            session = self._build_session(check.user)
            succeeded = True
        finally:
            if not succeeded:
                self._database.set_audit_user(None)
        self._sessions.start(session)
        return session

    def sign_out(self) -> None:
        """Summary: Record the sign-out and forget the user.

        Detailed:
            The session ends even if the event cannot be recorded because the
            database is unreachable.
        """
        session = self._sessions.current
        if session is None:
            return
        try:
            self._audit.log_event(
                AuditEvent.LOGOUT, MODULE, "Signed out", user_id=session.user_id
            )
        finally:
            self._sessions.end()
            self._database.set_audit_user(None)

    def _build_session(self, user: User) -> Session:
        role = self._roles.find_by_id(user.role_id)
        return Session(
            user_id=user.user_id,
            username=user.username,
            full_name=user.full_name,
            role_name=role.role_name,
            permissions=self._roles.permission_codes_for_user(user.user_id),
            must_change_password=user.must_change_password,
        )

    # ------------------------------------------------------------
    # Password checking
    # ------------------------------------------------------------
    def _check_password(
        self, user_id: int, password: str, purpose: str, sign_in: bool = False
    ) -> _Check:
        """Summary: Verify a password and apply the lockout rules, atomically.

        Detailed:
            Returns the outcome instead of raising, so the transaction (failure
            count, lock and audit event) is committed.

        Args:
            user_id: Account to check.
            password: Password to verify.
            purpose: Words used in the audit description.
            sign_in: True for a sign-in, which also records last_login_at.
        """
        with self._database.transaction():
            locked_row = self._users.lock_for_authentication(user_id)
            if locked_row is None:
                raise AccountUnavailableError("This account no longer exists.")
            user, is_locked = locked_row
            matches = verify_password(password, user.password_hash)
            unusable = is_locked or user.account_status is not AccountStatus.ACTIVE

            if is_locked:
                refusal = _Refusal.LOCKED
            elif not matches:
                refusal = _Refusal.WRONG_PASSWORD
            elif user.account_status is not AccountStatus.ACTIVE:
                refusal = _Refusal.INACTIVE
            else:
                refusal = None

            if refusal is _Refusal.WRONG_PASSWORD:
                attempts = user.failed_login_attempts + 1
                if attempts >= MAX_FAILED_SIGN_INS:
                    unusable = True
                    self._users.lock_account(user_id, LOCKOUT_MINUTES)
                    self._audit.log_event(
                        AuditEvent.LOCKOUT, MODULE,
                        f"Account locked for {LOCKOUT_MINUTES} minutes after "
                        f"{attempts} wrong passwords", user_id=user_id,
                    )
                else:
                    self._users.record_failed_sign_in(user_id, attempts)

            if refusal is not None:
                self._audit.log_event(
                    AuditEvent.LOGIN_FAILED, MODULE,
                    f"{purpose} refused: {refusal.value}", user_id=user_id,
                )
            elif sign_in:
                self._users.record_sign_in(user_id)
                self._audit.log_event(AuditEvent.LOGIN, MODULE, "Signed in", user_id=user_id)
            else:
                self._users.clear_failed_sign_ins(user_id)

        return _Check(user, refusal, unusable)

    def verify_current_password(self, password: str, purpose: str = "Password check") -> None:
        """Summary: Confirm that the signed-in user knows their password.

        Detailed:
            Used to unlock the screen and before sensitive actions. Failures
            count toward the lockout.

        Raises:
            AccountUnavailableError: The account is now locked or inactive.
            AuthenticationError: Wrong password.
            NotSignedInError: Nobody is signed in.
        """
        session = self._sessions.require()
        check = self._check_password(session.user_id, password, purpose)
        if check.account_unusable:
            raise AccountUnavailableError(
                "This account is locked or no longer active. You have been signed out."
            )
        if check.refusal is not None:
            raise AuthenticationError("Incorrect password.")

    # ------------------------------------------------------------
    # Password change
    # ------------------------------------------------------------
    def change_password(
        self, current_password: str, new_password: str, confirmation: str
    ) -> Session:
        """Summary: Replace the signed-in user's password.

        Detailed:
            Input rules are checked first, so a typing mistake in the new
            password does not count as a failed attempt. The update, the
            history entry and the audit event are one transaction.

        Returns:
            The session, no longer requiring a password change.

        Raises:
            ValidationError: The new password breaks a rule or was used recently.
            AuthenticationError: The current password is wrong.
            AccountUnavailableError: The account is locked or inactive.
        """
        session = self._sessions.require()

        # Step 1: rules that need no database
        problems = password_policy_violations(new_password, session.username)
        if new_password != confirmation:
            problems.append("The new passwords do not match.")
        if problems:
            raise ValidationError(problems)

        # Step 2: prove knowledge of the current password
        self.verify_current_password(current_password, "Password change")

        # Step 3: check the history and save
        with self._database.transaction():
            user, _ = self._users.lock_for_authentication(session.user_id)
            used_before = {
                user.password_hash,
                *self._history.recent_hashes(user.user_id, PASSWORD_HISTORY_DEPTH),
            }
            if any(verify_password(new_password, old) for old in used_before):
                raise ValidationError(PASSWORD_REUSED)
            new_hash = hash_password(new_password)
            self._users.update_password(user.user_id, new_hash, must_change=False)
            self._history.add(user.user_id, new_hash)
            self._audit.log_event(
                AuditEvent.PASSWORD_CHANGE, MODULE, "Password changed", user_id=user.user_id
            )
        return self._sessions.mark_password_changed()

    # ------------------------------------------------------------
    # Idle lock
    # ------------------------------------------------------------
    def lock_session(self) -> None:
        """Summary: Record that the screen was locked."""
        session = self._sessions.require()
        self._audit.log_event(
            AuditEvent.SESSION_LOCK, MODULE, "Screen locked after inactivity",
            user_id=session.user_id,
        )

    def unlock_session(self, password: str) -> None:
        """Summary: Unlock the screen with the user's password.

        Raises:
            AccountUnavailableError: The account is now locked or inactive.
            AuthenticationError: Wrong password.
        """
        self.verify_current_password(password, "Screen unlock")
        self._audit.log_event(
            AuditEvent.SESSION_UNLOCK, MODULE, "Screen unlocked",
            user_id=self._sessions.require().user_id,
        )
