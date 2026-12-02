"""Shared SQL behaviour of streets, zones and sitios.

Detailed:
    The three tables have the same shape. Each subclass supplies its own
    constant statements; this class runs them. These are the records the
    application may really DELETE: the foreign key refuses while a household
    still uses the row.
"""

from app.models.listings import LookupItem
from app.repositories.base_repository import BaseRepository


class LookupRepository(BaseRepository):
    """CRUD for one address lookup table."""

    LIST_SQL: str
    INSERT_SQL: str
    RENAME_SQL: str
    EXISTS_SQL: str
    DELETE_SQL: str

    def list_with_usage(self) -> tuple[LookupItem, ...]:
        """Summary: Every row, by name, with the number of households using it."""
        return self._many(LookupItem, self.LIST_SQL)

    def exists(self, record_id: int) -> bool:
        """Summary: Whether the row is there, locking it for this transaction."""
        return self._database.query_one(self.EXISTS_SQL, (record_id,)) is not None

    def insert(self, name: str) -> int:
        """Summary: Create a row and return its id."""
        return self._database.execute(self.INSERT_SQL, (name,)).last_id

    def rename(self, record_id: int, name: str) -> None:
        """Summary: Change a row's name."""
        self._database.execute(self.RENAME_SQL, (name, record_id))

    def delete(self, record_id: int) -> int:
        """Summary: Permanently delete a row that nothing uses.

        Returns:
            Number of rows removed.
        """
        return self._database.execute(self.DELETE_SQL, (record_id,)).row_count
