"""Connects the connection-settings screen to the application."""

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QObject, Signal

from app.controllers.common import busy_cursor
from app.core.config import AppSettings
from app.views.connection_view import ConnectionView

# (settings, typed password) -> error message, or None on success
Connector = Callable[[AppSettings, str], str | None]


class ConnectionController(QObject):
    """Retries the database connection with the entered settings."""

    connected = Signal()
    quit_requested = Signal()

    def __init__(
        self, view: ConnectionView, settings: AppSettings, connector: Connector
    ) -> None:
        super().__init__()
        self.view = view
        self._settings = settings
        self._connector = connector
        view.connect_requested.connect(self.connect_to)
        view.close_requested.connect(self.quit_requested)

    def connect_to(self, host: str, port: str, database: str, password: str) -> None:
        """Summary: Validate the entries and try to connect."""
        self.view.clear_message()
        host, database = host.strip(), database.strip()
        if not host or not database or not port.isdigit() or not 1 <= int(port) <= 65535:
            self.view.show_error("Enter a server, a port from 1 to 65535 and a database name.")
            return
        settings = replace(self._settings, db_host=host, db_port=int(port), db_name=database)
        with busy_cursor():
            problem = self._connector(settings, password)
        self.view.password_input.clear()
        if problem:
            self.view.show_error(problem)
        else:
            self.connected.emit()
