"""Common behaviour of all models.

Detailed:
    A model is a frozen dataclass whose field names equal the table's column
    names. from_row() builds it from a query result. Fields declared with
    converted() are turned into richer types (enum, bool) on the way in.
"""

from collections.abc import Callable, Mapping
from dataclasses import field, fields
from typing import Any, Self


def converted(function: Callable[[Any], Any], **options: Any) -> Any:
    """Summary: Declare a field whose database value passes through a function."""
    return field(metadata={"convert": function}, **options)


class Model:
    """Base class for table models."""

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> Self:
        """Summary: Build a model from one result row.

        Detailed:
            Extra columns in the row are ignored. NULL stays None.

        Raises:
            KeyError: The row lacks a column the model needs.
        """
        values = {}
        for definition in fields(cls):
            value = row[definition.name]
            convert = definition.metadata.get("convert")
            if convert is not None and value is not None:
                value = convert(value)
            values[definition.name] = value
        return cls(**values)
