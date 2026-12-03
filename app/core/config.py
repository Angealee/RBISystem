"""Non-secret application settings.

Detailed:
    Stored in %APPDATA%\\RBI System\\config.ini, which the signed-in Windows
    user can write even when the program is installed in a protected folder.
    Passwords are never stored here (see app.core.credentials). Setting the
    environment variable RBI_CONFIG_DIR moves the folder, which the tests use.
    A missing or damaged value falls back to its default.
"""

import configparser
import os
from dataclasses import dataclass, field
from pathlib import Path

APPLICATION_NAME = "Barangay Inhabitant Record Management System"
APPLICATION_SHORT_NAME = "RBI System"
APP_VERSION = "1.0.0"
APP_DATABASE_ACCOUNT = "rbi_app"
BACKUP_DATABASE_ACCOUNT = "rbi_backup"
THEMES = ("light", "dark")
MINIMUM_IDLE_MINUTES = 1
MAXIMUM_IDLE_MINUTES = 120
COLUMN_SEPARATOR = "|"


@dataclass(frozen=True)
class AppSettings:
    """Everything the user may configure."""

    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "rbi_db"
    theme: str = "light"
    idle_lock_minutes: int = 15
    sidebar_collapsed: bool = False
    backup_folder: str = ""   # empty: Documents\\RBI System Backups
    # list name -> the column headings the user chose to show (absent: the defaults)
    columns: dict[str, tuple[str, ...]] = field(default_factory=dict)


def config_directory() -> Path:
    """Summary: Folder that holds the settings and log files."""
    override = os.environ.get("RBI_CONFIG_DIR")
    if override:
        return Path(override)
    return Path(os.environ.get("APPDATA", Path.home())) / APPLICATION_SHORT_NAME


def settings_path() -> Path:
    """Summary: Full path of config.ini."""
    return config_directory() / "config.ini"


def _number(text: str, default: int, minimum: int, maximum: int) -> int:
    """Summary: Parse a whole number inside a range, else return the default."""
    try:
        value = int(text)
    except (TypeError, ValueError):
        return default
    return value if minimum <= value <= maximum else default


def load_settings(path: Path | None = None) -> AppSettings:
    """Summary: Read settings, using defaults for anything missing or invalid.

    Args:
        path: File to read; the standard config.ini when omitted.
    """
    path = path or settings_path()
    defaults = AppSettings()
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return defaults

    def text(section: str, key: str, default: str) -> str:
        return parser.get(section, key, fallback=default).strip() or default

    theme = text("appearance", "theme", defaults.theme)
    return AppSettings(
        db_host=text("database", "host", defaults.db_host),
        db_port=_number(text("database", "port", ""), defaults.db_port, 1, 65535),
        db_name=text("database", "name", defaults.db_name),
        theme=theme if theme in THEMES else defaults.theme,
        idle_lock_minutes=_number(
            text("security", "idle_lock_minutes", ""), defaults.idle_lock_minutes,
            MINIMUM_IDLE_MINUTES, MAXIMUM_IDLE_MINUTES,
        ),
        backup_folder=text("backup", "folder", defaults.backup_folder),
        sidebar_collapsed=text("appearance", "sidebar", "expanded") == "collapsed",
        columns={name: tuple(part for part in value.split(COLUMN_SEPARATOR) if part)
                 for name, value in (parser.items("columns")
                                     if parser.has_section("columns") else ())},
    )


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    """Summary: Write the settings file, creating its folder if needed."""
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    parser = configparser.ConfigParser(interpolation=None)
    parser["database"] = {
        "host": settings.db_host,
        "port": str(settings.db_port),
        "name": settings.db_name,
    }
    parser["appearance"] = {
        "theme": settings.theme,
        "sidebar": "collapsed" if settings.sidebar_collapsed else "expanded",
    }
    parser["security"] = {"idle_lock_minutes": str(settings.idle_lock_minutes)}
    parser["backup"] = {"folder": settings.backup_folder}
    parser["columns"] = {name: COLUMN_SEPARATOR.join(shown)
                         for name, shown in settings.columns.items()}
    with path.open("w", encoding="utf-8") as file:
        parser.write(file)
