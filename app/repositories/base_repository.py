"""Shared behaviour of repositories."""

from collections.abc import Mapping, Sequence
from typing import Any, TypeVar

from app.core.database import Database
from app.core.exceptions import ValidationError
from app.models.base import Model

ModelType = TypeVar("ModelType", bound=Model)


def contains_pattern(text: str) -> str:
    """Summary: A LIKE pattern that finds the text literally.

    Detailed:
        %, _ and \\ typed by the user are escaped, so they match themselves
        instead of acting as wildcards. The value is still passed as a
        parameter.
    """
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class BaseRepository:
    """Gives repositories a database and row-to-model mapping."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def _one(
        self, model: type[ModelType], sql: str, params: Sequence[Any] | None = None
    ) -> ModelType | None:
        """Summary: Run a query and return its first row as a model, or None."""
        row = self._database.query_one(sql, params)
        return None if row is None else model.from_row(row)

    def _many(
        self, model: type[ModelType], sql: str, params: Sequence[Any] | None = None
    ) -> tuple[ModelType, ...]:
        """Summary: Run a query and return every row as a model."""
        return tuple(model.from_row(row) for row in self._database.query_all(sql, params))

    @staticmethod
    def _ordered_query(
        query: str, sort_columns: Mapping[str, tuple[str, ...]], sort: str, descending: bool
    ) -> str:
        """Summary: Add ORDER BY and paging to a fixed query.

        Detailed:
            Column names cannot be sent as parameters, so the requested sort is
            only a key into a whitelist; its text never reaches the SQL. The
            direction comes from a boolean.

        Args:
            query: A constant SELECT without ORDER BY.
            sort_columns: Allowed sort keys and the columns each one means.
            sort: Requested key.
            descending: Reverse the order.

        Returns:
            The query ending in "ORDER BY ... LIMIT %s OFFSET %s".

        Raises:
            ValidationError: The sort key is not on the whitelist.
        """
        columns = sort_columns.get(sort)
        if columns is None:
            raise ValidationError("That column cannot be used for sorting.")
        direction = "DESC" if descending else "ASC"
        order = ", ".join(f"{column} {direction}" for column in columns)
        return f"{query} ORDER BY {order} LIMIT %s OFFSET %s"
