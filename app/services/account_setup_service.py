"""First-run setup: creating the first Administrator.

Detailed:
    Shared by the in-app "Create Administrator" screen and by
    scripts/create_admin.py. It works only while no active Administrator
    exists. Whoever uses it on an empty database becomes the Administrator,
    so it should be done right after installation.
"""

import pymysql

from app.core.database import Database
from app.core.exceptions import (
    DatabaseUnavailableError, RbiError, SetupNotAllowedError, ValidationError,
)
from app.core.security import hash_password, password_policy_violations
from app.repositories.barangay_repository import BarangayRepository
from app.repositories.password_history_repository import PasswordHistoryRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.utils.validators import account_details_problems

ADMINISTRATOR_ROLE = "Administrator"
DUPLICATE_ENTRY = 1062


class AccountSetupService:
    """Creates the first account of a new installation."""

    def __init__(self, database: Database) -> None:
        self._database = database
        self._users = UserRepository(database)
        self._roles = RoleRepository(database)
        self._history = PasswordHistoryRepository(database)
        self._barangays = BarangayRepository(database)

    def check_database(self) -> None:
        """Summary: Prove that the tables exist and can be read.

        Raises:
            DatabaseUnavailableError: The database has not been set up.
        """
        try:
            self._users.count()
        except pymysql.err.MySQLError as error:
            raise DatabaseUnavailableError(
                "Connected, but the database is not set up correctly. "
                "Run scripts\\setup_database.py."
            ) from error

    def place(self) -> str:
        """Summary: "Barangay, City" for the sign-in screens ("" when unknown).

        Detailed:
            Not a secret and needed before anyone signs in, so no permission is
            asked. A failure only leaves the line empty.
        """
        try:
            barangay = self._barangays.current()
        except (pymysql.err.MySQLError, RbiError):
            return ""
        if barangay is None:
            return ""
        return ", ".join(part for part in (barangay.barangay, barangay.city) if part)

    def needs_first_administrator(self) -> bool:
        """Summary: Whether the database has no account at all."""
        return self._users.count() == 0

    def create_first_administrator(
        self,
        *,
        username: str,
        email: str,
        first_name: str,
        last_name: str,
        middle_name: str | None,
        password: str,
        require_password_change: bool,
    ) -> int:
        """Summary: Validate the details and insert the first Administrator.

        Args:
            username: 3-50 letters, digits, dots or underscores.
            email: Unique contact address.
            first_name: Given name.
            last_name: Family name.
            middle_name: Optional.
            password: Must satisfy the password policy.
            require_password_change: True when someone else typed a temporary
                password; False when the owner chose it.

        Returns:
            The new user_id.

        Raises:
            ValidationError: One or more fields are not acceptable.
            SetupNotAllowedError: An active Administrator already exists.
        """
        # Step 1: collect every input problem
        (username, email, first_name, last_name, middle_name), problems = (
            account_details_problems(username, email, first_name, last_name, middle_name))
        problems.extend(password_policy_violations(password, username))
        if problems:
            raise ValidationError(problems)

        password_hash = hash_password(password)

        # Step 2: insert only if there is still no Administrator
        try:
            with self._database.transaction():
                role = self._roles.find_by_name(ADMINISTRATOR_ROLE)
                if role is None:
                    raise SetupNotAllowedError("Roles are missing. Run setup_database.py first.")
                if self._users.has_active_user_in_role(role.role_id):
                    raise SetupNotAllowedError("An active Administrator already exists.")
                user_id = self._users.insert(
                    role_id=role.role_id, username=username, password_hash=password_hash,
                    email=email, last_name=last_name, first_name=first_name,
                    middle_name=middle_name, must_change_password=require_password_change,
                )
                self._history.add(user_id, password_hash)
        except pymysql.err.IntegrityError as error:
            if error.args[0] != DUPLICATE_ENTRY:
                raise
            raise ValidationError("That username or e-mail is already in use.") from None
        return user_id
