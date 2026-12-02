"""The account button of the top bar: initials, and a menu with the account actions."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QMenu, QToolButton, QVBoxLayout, QWidget, QWidgetAction

from app.views.theme import theme_button_text


def initials(full_name: str) -> str:
    """Summary: Up to two capital letters for an avatar ("Juana Dela Cruz" -> "JD")."""
    words = [word for word in full_name.replace(",", " ").split() if word[:1].isalpha()]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:1].upper()
    return (words[0][0] + words[1][0]).upper()


class AccountMenu(QToolButton):
    """A round button that opens: name and role, Dark mode, Change password, Sign out."""

    theme_toggle_requested = Signal()
    change_password_requested = Signal()
    sign_out_requested = Signal()

    def __init__(self, full_name: str, role_name: str) -> None:
        super().__init__()
        self.setObjectName("avatar")
        self.setText(initials(full_name))
        self.setToolTip("Account")
        self.setAccessibleName(f"Account menu for {full_name}")
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.menu = QMenu(self)
        header = QWidget()
        column = QVBoxLayout(header)
        column.setContentsMargins(14, 10, 14, 8)
        column.setSpacing(2)
        self.name_label = QLabel(full_name)
        self.name_label.setTextFormat(Qt.TextFormat.PlainText)
        self.name_label.setObjectName("sectionTitle")
        self.role_label = QLabel(role_name)
        self.role_label.setObjectName("muted")
        column.addWidget(self.name_label)
        column.addWidget(self.role_label)
        holder = QWidgetAction(self.menu)
        holder.setDefaultWidget(header)
        self.menu.addAction(holder)
        self.menu.addSeparator()
        self.theme_action = self.menu.addAction(theme_button_text("light"))
        self.password_action = self.menu.addAction("Change password")
        self.menu.addSeparator()
        self.sign_out_action = self.menu.addAction("Sign out")
        self.setMenu(self.menu)

        self.theme_action.triggered.connect(self.theme_toggle_requested)
        self.password_action.triggered.connect(self.change_password_requested)
        self.sign_out_action.triggered.connect(self.sign_out_requested)

    def set_theme(self, theme: str) -> None:
        """Summary: Label the theme action with what it switches to."""
        self.theme_action.setText(theme_button_text(theme))
