"""Password input with a show/hide button."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget

from app.core.security import MAXIMUM_PASSWORD_BYTES


class PasswordField(QWidget):
    """A masked line edit; the text is hidden again whenever it is cleared."""

    text_changed = Signal(str)

    def __init__(self, placeholder: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.input = QLineEdit()
        self.input.setEchoMode(QLineEdit.EchoMode.Password)
        self.input.setMaxLength(MAXIMUM_PASSWORD_BYTES)
        self.input.setPlaceholderText(placeholder)
        self.input.textChanged.connect(self.text_changed)
        layout.addWidget(self.input, 1)

        self.toggle = QPushButton("Show")
        self.toggle.setCheckable(True)
        self.toggle.setAutoDefault(False)
        self.toggle.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.toggle.setFixedWidth(76)   # room for "Show" and "Hide" in the 14 px font
        self.toggle.toggled.connect(self._set_visible_text)
        layout.addWidget(self.toggle)
        self.setFocusProxy(self.input)

    def text(self) -> str:
        """Summary: The typed password."""
        return self.input.text()

    def set_text(self, value: str) -> None:
        """Summary: Replace the typed password."""
        self.input.setText(value)

    def clear(self) -> None:
        """Summary: Erase the password and mask the field again."""
        self.input.clear()
        self.toggle.setChecked(False)

    def _set_visible_text(self, visible: bool) -> None:
        self.input.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.toggle.setText("Hide" if visible else "Show")
