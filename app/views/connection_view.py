"""Database connection settings, shown only when the database cannot be used."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import QLineEdit

from app.views.widgets.card_dialog import CardDialog
from app.views.widgets.password_field import PasswordField


class ConnectionView(CardDialog):
    """Lets the user correct the connection settings and try again."""

    connect_requested = Signal(str, str, str, str)  # host, port, database, password

    def __init__(self, host: str, port: int, database: str) -> None:
        super().__init__(
            "Database connection",
            "Start MySQL in the XAMPP Control Panel, then connect.",
            card_width=460,
            theme_button=True,
        )
        self.set_size(1000, 680)

        self.host_input = QLineEdit(host)
        self.add_field("Server", self.host_input)
        self.port_input = QLineEdit(str(port))
        self.port_input.setValidator(QIntValidator(1, 65535, self.port_input))
        self.add_field("Port", self.port_input)
        self.database_input = QLineEdit(database)
        self.database_input.setMaxLength(64)
        self.add_field("Database", self.database_input)
        self.password_input = PasswordField()
        self.add_field("Password of the rbi_app account (optional)", self.password_input,
                       help_text="Leave blank to use the saved password.")

        self.quit_button = self.add_button("Quit")
        self.quit_button.clicked.connect(self.close_requested)
        self.connect_button = self.add_button("Connect", primary=True)
        self.connect_button.clicked.connect(self._submit)

    def _submit(self) -> None:
        self.connect_requested.emit(
            self.host_input.text(), self.port_input.text(),
            self.database_input.text(), self.password_input.text(),
        )
