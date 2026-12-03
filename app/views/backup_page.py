"""Backup and Restore: make backups, check them, restore one."""

from collections.abc import Sequence

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout,
    QWidget,
)

from app.models.backup import BackupInfo
from app.views.records_page import MessageLine
from app.views.widgets.action_bar import ActionBar
from app.views.widgets.info_button import InfoButton
from app.views.widgets.record_table import Column, RecordTable

BACKUP_DETAILS = (
    "A backup holds the residents' data: streets, zones, sitios, households, residents and "
    "registrations.\n\nIt does not hold accounts, passwords or the audit trail, and a restore "
    "never changes them.\n\nBackups contain personal information: keep them safe.")
# database table -> what the screens call its records
CONTENTS = {
    "streets": "streets", "zone": "zones", "sitio": "sitios", "households": "households",
    "inhabitants": "residents", "inhabitant_registrations": "registrations",
}
# checksum value -> (short status, pill colour)
STATUS = {
    "ok": ("Verified", "success"),
    "changed": ("Changed", "danger"),
    "missing": ("No checksum", "warning"),
    "unreadable": ("Unreadable", "danger"),
}
CHECKSUM_TEXT = {
    "ok": "Verified",
    "changed": "Changed after it was made: do not use",
    "missing": "No checksum file (.sha256)",
    "unreadable": "Cannot be read",
}


def checksum_text(info: BackupInfo) -> str:
    """Summary: What to say about a backup's checksum and structure."""
    return info.problem or CHECKSUM_TEXT.get(info.checksum, info.checksum)


def status(info: BackupInfo) -> tuple[str, str]:
    """Summary: The short status of a backup and the colour of its pill."""
    if info.problem and info.checksum == "ok":
        return "Damaged", "danger"
    return STATUS.get(info.checksum, (info.checksum, "warning"))


def status_text(info: BackupInfo) -> str:
    return status(info)[0]


def status_kind(info: BackupInfo) -> str:
    return status(info)[1]


def size_text(size: int) -> str:
    return f"{size / 1024:,.0f} KB" if size < 1024 * 1024 else f"{size / 1024 / 1024:,.1f} MB"


COLUMNS = (
    Column("Created", lambda b: "" if b.created_at is None else f"{b.created_at:%Y-%m-%d %H:%M}"),
    Column("File", lambda b: b.name, stretch=True),
    Column("By", lambda b: b.created_by),
    Column("Rows", lambda b: f"{b.rows:,}", numeric=True),
    Column("Size", lambda b: size_text(b.size_bytes), numeric=True),
    Column("Status", status_text, pill=status_kind, tooltip=checksum_text),
)
ACTIONS = (
    ("backup", "Back up now"),
    ("verify", "Check backup"),
    ("restore", "Restore backup…"),  # replaces today's data: last, red
)


class BackupPage(QWidget):
    """The backup folder, its backups, and the buttons that act on them."""

    action_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 12)
        layout.setSpacing(8)

        self.action_bar = ActionBar(ACTIONS, danger=("restore",))
        self.action_bar.triggered.connect(self.action_requested)
        self.action_buttons = self.action_bar.handles
        top = QHBoxLayout()
        note = QLabel("A copy of the residents' records. Keep one on another drive.")
        note.setObjectName("muted")
        top.addWidget(note)
        self.info = InfoButton(BACKUP_DETAILS, "backups")
        top.addWidget(self.info)
        top.addStretch(1)
        top.addWidget(self.action_bar)
        layout.addLayout(top)

        # Where the backups go: a quiet line, not a form field.
        folder_row = QHBoxLayout()
        caption = QLabel("Folder:")
        caption.setObjectName("caption")
        folder_row.addWidget(caption)
        self.folder = QLabel("")
        self.folder.setObjectName("caption")
        self.folder.setTextFormat(Qt.TextFormat.PlainText)
        self.folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.folder.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.folder.setMinimumWidth(80)  # a long path is clipped, with the rest in the tooltip
        folder_row.addWidget(self.folder)
        self.change_folder = QPushButton("Change folder")
        self.change_folder.setObjectName("link")
        self.change_folder.clicked.connect(self._folder_clicked)
        folder_row.addWidget(self.change_folder)
        folder_row.addStretch(1)
        layout.addLayout(folder_row)

        self.table = RecordTable(COLUMNS)
        self.table.empty.describe("No backups yet", "Back up now to make the first one.")
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._row_menu)
        layout.addWidget(self.table, 1)
        self.detail = QLabel("")
        self.detail.setObjectName("muted")
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)

        self.progress_label = QLabel("")
        self.progress_label.setObjectName("muted")
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_label.hide()
        self.progress_bar.hide()
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress_bar)

        self.message_line = MessageLine()
        layout.addWidget(self.message_line)
        self.table.selection_changed.connect(self._selection_moved)

    # ------------------------------------------------------------
    # Requests
    # ------------------------------------------------------------
    def _row_menu(self, position: QPoint) -> None:
        index = self.table.indexAt(position)
        if index.isValid():
            self.table.selectRow(index.row())
        if self.selected() is not None:
            self.action_bar.popup_at(self.table.viewport().mapToGlobal(position))

    def _folder_clicked(self) -> None:
        self.action_requested.emit("folder")

    def ask_folder(self, current: str) -> str:
        """Summary: Let the user choose a backup folder. Returns "" when cancelled."""
        return QFileDialog.getExistingDirectory(self.window(), "Backup folder", current)

    # ------------------------------------------------------------
    # What the controller shows
    # ------------------------------------------------------------
    def set_folder(self, folder: str) -> None:
        self.folder.setText(folder)
        self.folder.setToolTip(folder)

    def set_backups(self, backups: Sequence[BackupInfo]) -> None:
        self.table.set_rows(backups)
        if not backups:
            self.detail.setText("")  # the empty list already says so

    def selected(self) -> BackupInfo | None:
        return self.table.selected()

    def set_action(self, key: str, visible: bool, enabled: bool = True) -> None:
        self.action_bar.set_action(key, visible, enabled)

    def _selection_moved(self) -> None:
        backup = self.selected()
        if backup is None:
            return
        counts = " · ".join(f"{count:,} {CONTENTS.get(name, name)}" for name, count in
                            backup.tables.items())
        self.detail.setText(
            counts if counts and backup.is_trustworthy else checksum_text(backup))

    def set_busy(self, busy: bool) -> None:
        """Summary: Disable the buttons while a backup or restore is running."""
        for widget in (self.action_bar, self.change_folder):
            widget.setDisabled(busy)
        self.progress_label.setVisible(busy)
        self.progress_bar.setVisible(busy)
        if not busy:
            self.progress_label.setText("")

    def show_progress(self, text: str, done: int, total: int) -> None:
        self.progress_label.setText(text)
        self.progress_bar.setRange(0, max(total, 1))
        self.progress_bar.setValue(min(done, max(total, 1)))

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()
