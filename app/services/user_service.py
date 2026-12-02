"""User account management (Administrator).

Detailed:
    Accounts are never deleted: they are deactivated, so the audit trail can
    always name who did what. New accounts and resets get a random temporary
    password that is shown once and must be changed at the next sign-in.
    Giving someone another role and resetting a password need the acting
    Administrator's own password again.

    Protections: nobody can change their own role or status, or reset their
    own password here (they use Change password); the database refuses to
    deactivate or demote the last active Administrator.
"""

from dataclasses import dataclass
from datetime import datetime

from app.core.database import Database
from app.core.exceptions import RecordNotFoundError, ValidationError
from app.core.permissions import Permission
from app.core.security import generate_temporary_password, hash_password
from app.models.audit_trail import AuditEvent
from app.models.forms import AccountForm, ListQuery
from app.models.listings import Page, UserListItem
from app.models.role import Role
from app.models.user import AccountStatus, User
from app.repositories.audit_repository import AuditRepository
from app.repositories.password_history_repository import PasswordHistoryRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.services.access_service import AccessService
from app.services.auth_service import AuthService
from app.services.db_errors import translated_errors
from app.services.record_rules import ensure_current, fetch_page, prepared_query
from app.utils.validators import validate_account_details

DEFAULT_SORT = "username"
IN_USE = "That username or e-mail is already in use."
MODULE = "Users"


@dataclass(frozen=True)
class NewAccount:
    """A created account and the temporary password to hand over."""

    user_id: int
    username: str
    temporary_password: str


class UserService:
    """Business rules for user accounts."""

    def __init__(self, database: Database, access: AccessService, auth: AuthService) -> None:
        self._database = database
        self._access = access
        self._auth = auth
        self._users = UserRepository(database)
        self._roles = RoleRepository(database)
        self._history = PasswordHistoryRepository(database)
        self._audit = AuditRepository(database)

    # ------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------
    def roles(self) -> tuple[Role, ...]:
        """Summary: The roles an account can have."""
        self._access.require(Permission.USER_MANAGE)
        return self._roles.all_roles()

    def search(self, query: ListQuery) -> Page[UserListItem]:
        """Summary: One page of accounts."""
        self._access.require(Permission.USER_MANAGE)
        return fetch_page(
            self._users.search, self._users.count_matching,
            prepared_query(query, DEFAULT_SORT))

    def get(self, user_id: int) -> User:
        """Summary: One account.

        Raises:
            RecordNotFoundError: It does not exist.
        """
        self._access.require(Permission.USER_MANAGE)
        return self._found(self._users.find_by_id(user_id))

    # ------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------
    def create(self, form: AccountForm) -> NewAccount:
        """Summary: Create an account with a temporary password.

        Returns:
            The new id and the temporary password (shown once, never stored).

        Raises:
            ValidationError: Invalid details.
            DuplicateRecordError: The username or e-mail is taken.
        """
        self._access.require(Permission.USER_MANAGE)
        username, email, first, last, middle = validate_account_details(
            form.username, form.email, form.first_name, form.last_name, form.middle_name)
        self._existing_role(form.role_id)
        temporary = generate_temporary_password(username)
        password_hash = hash_password(temporary)
        with translated_errors(duplicate=IN_USE):
            with self._database.transaction():
                user_id = self._users.insert(
                    role_id=form.role_id, username=username, password_hash=password_hash,
                    email=email, last_name=last, first_name=first, middle_name=middle,
                    must_change_password=True,
                )
                self._history.add(user_id, password_hash)
        return NewAccount(user_id, username, temporary)

    def update(
        self,
        user_id: int,
        form: AccountForm,
        expected_updated_at: datetime | None = None,
        admin_password: str = "",
    ) -> None:
        """Summary: Save edited details of an account.

        Detailed:
            The username cannot change. Changing the role needs the acting
            Administrator's password and is refused for one's own account.

        Raises:
            ConflictError: Someone changed the account since the form opened.
            ValidationError: Invalid details, or a protected change.
            AuthenticationError: The password is wrong.
        """
        session = self._access.require(Permission.USER_MANAGE)
        target = self._found(self._users.find_by_id(user_id))
        # The username is fixed, so whatever the form carries is ignored.
        _, email, first, last, middle = validate_account_details(
            target.username, form.email, form.first_name, form.last_name, form.middle_name)
        self._existing_role(form.role_id)
        if form.role_id != target.role_id:
            if user_id == session.user_id:
                raise ValidationError("You cannot change your own role.")
            self._auth.verify_current_password(admin_password, "Role change")

        with translated_errors(duplicate=IN_USE):
            with self._database.transaction():
                locked = self._found(self._users.lock(user_id))
                ensure_current(locked, expected_updated_at)
                self._users.update_profile(user_id, form.role_id, email, first, last, middle)

    def set_status(self, user_id: int, status: str) -> None:
        """Summary: Activate, deactivate or suspend an account.

        Detailed:
            Takes effect at once: the person's next action is refused.

        Raises:
            ValidationError: Own account, unknown status, or the last Administrator.
        """
        session = self._access.require(Permission.USER_MANAGE)
        if user_id == session.user_id:
            raise ValidationError("You cannot change the status of your own account.")
        if status not in {member.value for member in AccountStatus}:
            raise ValidationError("Choose a status.")
        with translated_errors():
            with self._database.transaction():
                self._found(self._users.lock(user_id))
                self._users.set_status(user_id, status)

    def unlock(self, user_id: int) -> None:
        """Summary: End a lockout early and clear the failed-attempt count."""
        self._access.require(Permission.USER_MANAGE)
        with translated_errors():
            with self._database.transaction():
                self._found(self._users.lock(user_id))
                self._users.clear_failed_sign_ins(user_id)

    def reset_password(self, user_id: int, admin_password: str) -> str:
        """Summary: Give an account a new temporary password.

        Detailed:
            Needs the Administrator's password. The account must change it at
            the next sign-in, and any lockout is lifted.

        Returns:
            The temporary password (shown once, never stored).
        """
        session = self._access.require(Permission.USER_MANAGE)
        if user_id == session.user_id:
            raise ValidationError("Use Change password for your own account.")
        self._auth.verify_current_password(admin_password, "Password reset")
        target = self._found(self._users.find_by_id(user_id))
        temporary = generate_temporary_password(target.username)
        password_hash = hash_password(temporary)
        with translated_errors():
            with self._database.transaction():
                self._found(self._users.lock(user_id))
                self._users.update_password(user_id, password_hash, must_change=True)
                self._users.clear_failed_sign_ins(user_id)
                self._history.add(user_id, password_hash)
                self._audit.log_event(
                    AuditEvent.PASSWORD_RESET, MODULE,
                    f"Password of {target.username} was reset by an Administrator",
                    user_id=session.user_id, table_name="users", record_id=user_id,
                )
        return temporary

    # ------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------
    def _existing_role(self, role_id: int | None) -> Role:
        role = None if role_id is None else self._roles.find_by_id(role_id)
        if role is None:
            raise ValidationError("Choose a role.")
        return role

    @staticmethod
    def _found(record):
        if record is None:
            raise RecordNotFoundError("That account no longer exists.")
        return record
