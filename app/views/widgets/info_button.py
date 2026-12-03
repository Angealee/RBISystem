"""A small round "i" button that opens the longer explanation in a popover."""

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

POPOVER_WIDTH = 340


class InfoButton(QPushButton):
    """Keeps screens short: one line is shown, the rest is one click away."""

    def __init__(self, details: str, subject: str = "", parent: QWidget | None = None) -> None:
        super().__init__("i", parent)
        self.setObjectName("infoButton")
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("More information")
        self.setAccessibleName(f"More information about {subject}" if subject
                               else "More information")
        self.setAccessibleDescription(details)

        self.popover = QFrame(self, Qt.WindowType.Popup)
        self.popover.setObjectName("popover")
        self.popover.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        layout = QVBoxLayout(self.popover)
        layout.setContentsMargins(14, 12, 14, 12)
        self.text_label = QLabel(details)
        self.text_label.setWordWrap(True)
        self.text_label.setTextFormat(Qt.TextFormat.PlainText)
        self.text_label.setFixedWidth(POPOVER_WIDTH)
        layout.addWidget(self.text_label)
        self.clicked.connect(self.toggle_popover)

    def toggle_popover(self) -> None:
        """Summary: Show or hide the explanation just below the button."""
        if self.popover.isVisible():
            self.popover.hide()
            return
        self.popover.adjustSize()
        self.popover.move(self.mapToGlobal(QPoint(0, self.height() + 4)))
        self.popover.show()
