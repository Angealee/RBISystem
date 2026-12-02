"""Helpers shared by controllers."""

from collections.abc import Iterator
from contextlib import contextmanager

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from app.core.exceptions import RbiError, ValidationError


@contextmanager
def busy_cursor() -> Iterator[None]:
    """Summary: Show the wait cursor during slow work such as password hashing."""
    QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QGuiApplication.restoreOverrideCursor()


def error_text(error: RbiError) -> str:
    """Summary: Message to display; validation problems go on separate lines."""
    if isinstance(error, ValidationError):
        return "\n".join(error.problems)
    return str(error)
