"""SQL for the `users` table."""

from app.models.forms import ListQuery
from app.models.listings import UserListItem
from app.models.user import User
from app.repositories.base_repository import BaseRepository, contains_pattern

SELECT_ITEMS = (
    "SELECT u.user_id, u.username, "
    "CONCAT(u.last_name, ', ', u.first_name, IFNULL(CONCAT(' ', u.middle_name), '')) "
    "AS full_name, u.email, r.role_name, u.account_status, u.last_login_at, "
    "(u.locked_until IS NOT NULL AND u.locked_until > NOW()) AS is_locked, "
    "u.must_change_password, u.updated_at "
    "FROM users u JOIN roles r ON r.role_id = u.role_id "
)
FILTERS = (
    "WHERE (%s IS NULL OR u.role_id = %s) "
    "AND (%s IS NULL OR u.account_status = %s) "
    "AND (%s = '' OR u.username LIKE %s OR u.last_name LIKE %s OR u.first_name LIKE %s "
    " OR u.email LIKE %s)"
)
SEARCH_SQL = SELECT_ITEMS + FILTERS
COUNT_SQL = "SELECT COUNT(*) AS total FROM users u " + FILTERS

SORT_COLUMNS = {
    "username": ("u.username",),
    "name": ("u.last_name", "u.first_name", "u.user_id"),
    "role": ("r.role_name", "u.username"),
    "status": ("u.account_status", "u.username"),
    "last_login": ("u.last_login_at", "u.username"),
}


class UserRepository(BaseRepository):
    """Reads and writes user accounts. Accounts are never deleted."""

    def search(self, query: ListQuery) -> tuple[UserListItem, ...]:
        """Summary: One page of accounts matching the filters."""
        offset = (query.page - 1) * query.page_size
        return self._many(
            UserListItem,
            self._ordered_query(SEARCH_SQL, SORT_COLUMNS, query.sort, query.descending),
            (*self._filter_values(query), query.page_size, offset),
        )

    def count_matching(self, query: ListQuery) -> int:
        """Summary: Number of accounts matching the filters."""
        return self._database.query_one(COUNT_SQL, self._filter_values(query))["total"]

    @staticmethod
    def _filter_values(query: ListQuery) -> tuple:
        pattern = contains_pattern(query.search)
        return (query.role_id, query.role_id, query.status, query.status,
                query.search, pattern, pattern, pattern, pattern)

    def lock(self, user_id: int) -> User | None:
        """Summary: Read and lock an account until the transaction ends."""
        return self._one(User, "SELECT * FROM users WHERE user_id = %s FOR UPDATE", (user_id,))

    def update_profile(
        self, user_id: int, role_id: int, email: str, first_name: str, last_name: str,
        middle_name: str | None,
    ) -> None:
        """Summary: Save edited account details (the username never changes)."""
        self._database.execute(
            "UPDATE users SET role_id = %s, email = %s, first_name = %s, last_name = %s, "
            "middle_name = %s WHERE user_id = %s",
            (role_id, email, first_name, last_name, middle_name, user_id),
        )

    def set_status(self, user_id: int, status: str) -> None:
        """Summary: Activate, deactivate or suspend an account."""
        self._database.execute(
            "UPDATE users SET account_status = %s WHERE user_id = %s", (status, user_id)
        )

    def must_change_password(self, user_id: int) -> bool:
        """Summary: Whether the account still has a temporary password."""
        row = self._database.query_one(
            "SELECT must_change_password FROM users WHERE user_id = %s", (user_id,)
        )
        return bool(row and row["must_change_password"])

    def count(self) -> int:
        """Summary: Number of accounts of any status."""
        return self._database.query_one("SELECT COUNT(*) AS total FROM users")["total"]

    def has_active_user_in_role(self, role_id: int) -> bool:
        """Summary: Whether an active account has the role, locking the matches.

        Detailed:
            FOR UPDATE keeps two first-run setups from both finding "none".
        """
        rows = self._database.query_all(
            "SELECT user_id FROM users WHERE role_id = %s AND account_status = 'Active' "
            "FOR UPDATE",
            (role_id,),
        )
        return bool(rows)

    def find_by_id(self, user_id: int) -> User | None:
        """Summary: The account with this id, or None."""
        return self._one(User, "SELECT * FROM users WHERE user_id = %s", (user_id,))

    def find_by_username(self, username: str) -> User | None:
        """Summary: The account with this username (letter case is ignored)."""
        return self._one(User, "SELECT * FROM users WHERE username = %s", (username,))

    def lock_for_authentication(self, user_id: int) -> tuple[User, bool] | None:
        """Summary: Lock the account row and say whether a lockout is in force.

        Detailed:
            Must run inside a transaction. The lock stops parallel guesses from
            overwriting each other's failure count. The database clock decides
            whether locked_until has passed.

        Returns:
            (account, is_locked), or None when the account does not exist.
        """
        row = self._database.query_one(
            "SELECT users.*, (locked_until IS NOT NULL AND locked_until > NOW()) AS is_locked "
            "FROM users WHERE user_id = %s FOR UPDATE",
            (user_id,),
        )
        return None if row is None else (User.from_row(row), bool(row["is_locked"]))

    def record_failed_sign_in(self, user_id: int, attempts: int) -> None:
        """Summary: Store the number of consecutive failures."""
        self._database.execute(
            "UPDATE users SET failed_login_attempts = %s WHERE user_id = %s",
            (attempts, user_id),
        )

    def lock_account(self, user_id: int, minutes: int) -> None:
        """Summary: Lock the account for a while and restart the failure count."""
        self._database.execute(
            "UPDATE users SET failed_login_attempts = 0, "
            "locked_until = NOW() + INTERVAL %s MINUTE WHERE user_id = %s",
            (minutes, user_id),
        )

    def clear_failed_sign_ins(self, user_id: int) -> None:
        """Summary: Reset the failure count and any expired lock."""
        self._database.execute(
            "UPDATE users SET failed_login_attempts = 0, locked_until = NULL "
            "WHERE user_id = %s",
            (user_id,),
        )

    def record_sign_in(self, user_id: int) -> None:
        """Summary: Reset the failure count and remember the sign-in time."""
        self._database.execute(
            "UPDATE users SET failed_login_attempts = 0, locked_until = NULL, "
            "last_login_at = NOW() WHERE user_id = %s",
            (user_id,),
        )

    def update_password(self, user_id: int, password_hash: str, must_change: bool) -> None:
        """Summary: Replace the stored password hash."""
        self._database.execute(
            "UPDATE users SET password_hash = %s, password_changed_at = NOW(), "
            "must_change_password = %s WHERE user_id = %s",
            (password_hash, must_change, user_id),
        )

    def insert(
        self,
        *,
        role_id: int,
        username: str,
        password_hash: str,
        email: str,
        last_name: str,
        first_name: str,
        middle_name: str | None,
        must_change_password: bool,
    ) -> int:
        """Summary: Create an account.

        Returns:
            The new user_id.

        Raises:
            pymysql.err.IntegrityError: The username or e-mail is already used.
        """
        return self._database.execute(
            "INSERT INTO users (role_id, username, password_hash, email, last_name, "
            "first_name, middle_name, password_changed_at, must_change_password) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, NOW(), %s)",
            (role_id, username, password_hash, email, last_name, first_name, middle_name,
             must_change_password),
        ).last_id
