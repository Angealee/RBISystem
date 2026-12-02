"""What an empty list says: a title, one line, and the action that helps."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class EmptyState(QWidget):
    """Centred message drawn over an empty table."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(6)
        layout.addStretch(1)
        self.title = QLabel("")
        self.title.setObjectName("emptyTitle")
        self.hint = QLabel("")
        self.hint.setObjectName("muted")
        for label in (self.title, self.hint):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addSpacing(6)
        self.button = QPushButton("")
        self.button.clicked.connect(self._run)
        layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        self._action: Callable[[], object] | None = None
        self.hide()

    def describe(self, title: str, hint: str = "", action_text: str = "",
                 action: Callable[[], object] | None = None) -> None:
        self.title.setText(title)
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))
        self._action = action
        self.button.setText(action_text)
        self.button.setVisible(bool(action_text) and action is not None)

    def _run(self) -> None:
        if self._action is not None:
            self._action()
