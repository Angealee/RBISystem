"""SQL for the `password_history` table."""

from app.repositories.base_repository import BaseRepository


class PasswordHistoryRepository(BaseRepository):
    """Remembers earlier password hashes so they cannot be reused."""

    def add(self, user_id: int, password_hash: str) -> None:
        """Summary: Record a password hash the user now has."""
        self._database.execute(
            "INSERT INTO password_history (user_id, password_hash) VALUES (%s, %s)",
            (user_id, password_hash),
        )

    def recent_hashes(self, user_id: int, limit: int) -> tuple[str, ...]:
        """Summary: The newest password hashes of a user, newest first."""
        rows = self._database.query_all(
            "SELECT password_hash FROM password_history WHERE user_id = %s "
            "ORDER BY history_id DESC LIMIT %s",
            (user_id, limit),
        )
        return tuple(row["password_hash"] for row in rows)
