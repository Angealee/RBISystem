"""The side panel that shows one audit entry: facts, then Field / Before / After."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.models.audit_trail import AuditTrail
from app.views.dialogs.record_dialogs import changed_fields

SOURCES = {"APP": "application event"}


def _value(value: object) -> str:
    return "—" if value is None or value == "" else str(value)


def _label(name: str) -> QLabel:
    label = QLabel()
    label.setObjectName(name)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class AuditDetails(QFrame):
    """Read-only. Esc or "Close" asks the page to close it."""

    close_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidePanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        self.title = _label("sectionTitle")
        top.addWidget(self.title, 1)
        self.close_button = QPushButton("Close")
        self.close_button.setObjectName("ghost")
        self.close_button.setToolTip("Close the details (Esc)")
        self.close_button.clicked.connect(self.close_requested)
        top.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)
        self.description = _label("fieldLabel")
        layout.addWidget(self.description)
        self.facts = _label("caption")
        layout.addWidget(self.facts)

        self.changes = QTableWidget(0, 3)
        self.changes.setAccessibleName("Changed fields")
        self.changes.setHorizontalHeaderLabels(["Field", "Before", "After"])
        self.changes.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.changes.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.changes.setShowGrid(False)
        self.changes.verticalHeader().hide()
        header = self.changes.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.changes, 1)
        self.no_changes = _label("muted")
        self.no_changes.setText("No field values were changed.")
        layout.addWidget(self.no_changes)
        layout.addStretch(0)

    def show_entry(self, entry: AuditTrail) -> None:
        """Summary: Fill the panel with one entry."""
        subject = "" if not entry.table_name else f" · {entry.table_name}"
        if entry.record_id is not None:
            subject += f" #{entry.record_id}"
        self.title.setText(f"{entry.action}{subject}")
        self.description.setText(entry.description)
        source = SOURCES.get(entry.source, "database trigger")
        self.facts.setText(
            f"When: {entry.created_at:%Y-%m-%d %H:%M:%S}\n"
            f"User: {_value(entry.username)}\n"
            f"Computer: {entry.workstation or 'unknown'}\n"
            f"Source: {source}\n"
            f"Database login: {_value(entry.db_account)}")
        rows = changed_fields(entry)
        self.changes.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                text = _value(value)
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.changes.setItem(r, c, item)
        header = self.changes.horizontalHeader()
        for column in (1, 2):
            # A side with nothing in it (a new or a deleted record) leaves the room to the other.
            empty = all(row[column] in (None, "") for row in rows)
            header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents if empty
                else QHeaderView.ResizeMode.Stretch)
        self.changes.setVisible(bool(rows))
        self.no_changes.setVisible(not rows)

    def rows(self) -> list[tuple[str, str, str]]:
        """Summary: What the change table shows."""
        return [tuple(self.changes.item(r, c).text() for c in range(3))
                for r in range(self.changes.rowCount())]

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close_requested.emit()
            return
        super().keyPressEvent(event)
