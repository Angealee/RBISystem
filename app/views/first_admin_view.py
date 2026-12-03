"""First-run screen that creates the Administrator account."""

from PySide6.QtCore import QRegularExpression, Signal
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from app.views.widgets.card_dialog import CardDialog
from app.views.widgets.password_checklist import PasswordChecklist
from app.views.widgets.password_field import PasswordField


class FirstAdminView(CardDialog):
    """Collects the details of the first account."""

    create_requested = Signal(dict)

    def __init__(self) -> None:
        super().__init__(
            "Create the Administrator",
            "This first account manages the whole system. Create it right after installing.",
            card_width=600,
            theme_button=True,
        )
        self.set_size(1060, 720)

        self.first_name_input = self._line(100)
        self.middle_name_input = self._line(100)
        self.last_name_input = self._line(100)
        self._add_row(
            ("First name", self.first_name_input),
            ("Middle name (optional)", self.middle_name_input),
            ("Last name", self.last_name_input),
        )

        self.username_input = self._line(50)
        self.username_input.setValidator(QRegularExpressionValidator(
            QRegularExpression("[A-Za-z0-9_.]*"), self.username_input
        ))
        self.email_input = self._line(255, "name@example.com")
        self._add_row(("Username", self.username_input, "Letters, numbers, . and _"),
                      ("E-mail", self.email_input))

        self.password_input = PasswordField()
        self.confirmation_input = PasswordField()
        self._add_row(
            ("Password", self.password_input), ("Repeat password", self.confirmation_input)
        )

        self.checklist = PasswordChecklist()
        self.body.addWidget(self.checklist)
        self.password_input.text_changed.connect(self._update_checklist)
        self.username_input.textChanged.connect(self._update_checklist)

        self.create_button = self.add_button("Create account", primary=True)
        self.create_button.clicked.connect(self._submit)
        self.first_name_input.setFocus()

    @staticmethod
    def _line(maximum_length: int, placeholder: str = "") -> QLineEdit:
        line = QLineEdit()
        line.setMaxLength(maximum_length)
        line.setPlaceholderText(placeholder)
        return line

    def _add_row(self, *fields: tuple) -> None:
        """Fields side by side, each (label, widget) or (label, widget, helper text)."""
        row = QHBoxLayout()
        row.setSpacing(12)
        for text, widget, *help_text in fields:
            column = QVBoxLayout()
            column.setSpacing(4)
            self.add_field(text, widget, column, *help_text)
            column.addStretch()  # a column without helper text stays aligned at the top
            row.addLayout(column, 1)
        self.body.addLayout(row)

    def _update_checklist(self) -> None:
        self.checklist.update_for(self.password_input.text(), self.username_input.text())

    def _submit(self) -> None:
        self.create_requested.emit({
            "first_name": self.first_name_input.text(),
            "middle_name": self.middle_name_input.text(),
            "last_name": self.last_name_input.text(),
            "username": self.username_input.text(),
            "email": self.email_input.text(),
            "password": self.password_input.text(),
            "confirmation": self.confirmation_input.text(),
        })
