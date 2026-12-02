"""Turn database refusals into messages a user can act on."""

from collections.abc import Iterator
from contextlib import contextmanager

import pymysql

from app.core.exceptions import (
    ConflictError, DuplicateRecordError, RecordInUseError, ValidationError,
)

DUPLICATE_ENTRY = 1062
ROW_IS_REFERENCED = 1451
NO_REFERENCED_ROW = 1452
RULE_SIGNAL = 1644      # SIGNAL raised by our triggers and procedures
CHECK_FAILED = 4025
LOCK_PROBLEMS = (1205, 1213)  # lock wait timeout, deadlock


@contextmanager
def translated_errors(
    duplicate: str = "That value already exists.",
    in_use: str = "This record is used by other records and cannot be removed.",
) -> Iterator[None]:
    """Summary: Convert expected database errors into application errors.

    Detailed:
        Wrap it around the whole transaction, so the rollback has already
        happened when the message is raised. Unexpected errors pass through.

    Args:
        duplicate: Message for a unique-key violation.
        in_use: Message for deleting a row that others reference.

    Raises:
        DuplicateRecordError, RecordInUseError, ValidationError, ConflictError.
    """
    try:
        yield
    except pymysql.err.MySQLError as error:
        code = error.args[0] if error.args else None
        if code == DUPLICATE_ENTRY:
            raise DuplicateRecordError(duplicate) from error
        if code == ROW_IS_REFERENCED:
            raise RecordInUseError(in_use) from error
        if code == NO_REFERENCED_ROW:
            raise ValidationError(
                "A selected item no longer exists. Refresh and try again.") from error
        if code == RULE_SIGNAL:
            # These messages are written in our own SQL files and are safe to show.
            raise ValidationError(str(error.args[1])) from error
        if code == CHECK_FAILED:
            raise ValidationError("The database rejected one of the values.") from error
        if code in LOCK_PROBLEMS:
            raise ConflictError(
                "Another user is changing this record. Please try again.") from error
        raise
