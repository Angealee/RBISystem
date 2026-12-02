"""Technical log file for troubleshooting.

Detailed:
    This is not the audit trail (that lives in the database). It records
    unexpected errors in <settings folder>\\logs\\rbi.log, keeping a few
    small files. Passwords and SQL parameter values must never be logged.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.config import config_directory

LOGGER_NAME = "rbi"


def configure_logging(directory: Path | None = None) -> Path:
    """Summary: Send the application's log messages to a rotating file.

    Detailed:
        Safe to call more than once. If the folder cannot be written, logging
        is skipped rather than stopping the application.

    Returns:
        The log file path.
    """
    directory = directory or config_directory() / "logs"
    path = directory / "rbi.log"
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return path
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = RotatingFileHandler(
            path, maxBytes=500_000, backupCount=3, encoding="utf-8"
        )
    except OSError:
        handler = logging.NullHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)
    return path


def get_logger(name: str) -> logging.Logger:
    """Summary: A child logger for one module."""
    return logging.getLogger(f"{LOGGER_NAME}.{name}")
