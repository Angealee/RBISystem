"""User accounts and the role/permission matrix."""

from PySide6.QtCore import QModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton, QStyledItemDelegate,
    QStyleOptionViewItem, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from app.models.listings import PermissionMatrix
from app.views.records_page import MessageLine, RecordsPage
from app.views.theme import current_palette
from app.views.widgets.info_button import InfoButton
from app.views.widgets.record_table import Column

HEADING_ROLE = Qt.ItemDataRole.UserRole + 1
MATRIX_DETAILS = (
    "Changes apply as soon as they are saved.\n\nPeople see new menu items the next time "
    "they sign in.")

ACCOUNT_STATUSES = (
    ("All statuses", None), ("Active", "Active"), ("Inactive", "Inactive"),
    ("Suspended", "Suspended"),
)


def notes(row) -> str:
    """Summary: Short flags about an account's state."""
    flags = []
    if row.is_locked:
        flags.append("Locked")
    if row.must_change_password:
        flags.append("Temporary password")
    return ", ".join(flags)


ACCOUNT_COLUMNS = (
    Column("Username", lambda r: r.username, "username"),
    Column("Name", lambda r: r.full_name, "name", stretch=True),
    Column("Role", lambda r: r.role_name, "role"),
    Column("Status", lambda r: r.account_status.value, "status"),
    Column("Last sign-in", lambda r: r.last_login_at, "last_login"),
    Column("Notes", notes, stretch=True),
)
ACCOUNT_ACTIONS = (
    ("add", "Add user"),
    ("edit", "Edit"),
    ("status", "Change status"),
    ("unlock", "Unlock"),
    ("reset", "Reset password"),
    ("history", "History"),
)


class AccountsPage(RecordsPage):
    """The list of accounts."""

    list_key = "accounts"

    def __init__(self) -> None:
        super().__init__(
            ACCOUNT_COLUMNS, ACCOUNT_ACTIONS, "Search by username, name or e-mail", "username",
            group_label="All roles", group_field="role_id", statuses=ACCOUNT_STATUSES,
            margins=0)
        self.empty_title = "No accounts"
        self.empty_hint = ""


class _ModuleHeadings(QStyledItemDelegate):
    """Tints the rows that name a module, in the colours of the current theme."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        if index.data(HEADING_ROLE):
            painter.fillRect(option.rect, QColor(current_palette().table_header))
        super().paint(painter, option, index)


class PermissionsTab(QWidget):
    """Check boxes: which role may do what."""

    changed = Signal()
    save_requested = Signal()
    discard_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        self._cells: dict[tuple[int, int], QTableWidgetItem] = {}
        self._original: frozenset[tuple[int, int]] = frozenset()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)

        top = QHBoxLayout()
        intro = QLabel("Tick what each role may do.")
        intro.setObjectName("muted")
        top.addWidget(intro)
        self.info = InfoButton(MATRIX_DETAILS, "permissions")
        top.addWidget(self.info)
        top.addStretch(1)
        layout.addLayout(top)

        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setItemDelegate(_ModuleHeadings(self.table))
        self.table.itemChanged.connect(self._item_changed)
        layout.addWidget(self.table, 1)

        self.message_line = MessageLine()
        layout.addWidget(self.message_line)
        buttons = QHBoxLayout()
        self.save_button = QPushButton("Save changes")
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(self.save_requested)
        self.discard_button = QPushButton("Discard changes")
        self.discard_button.setObjectName("ghost")
        self.discard_button.clicked.connect(self.discard_requested)
        buttons.addStretch()
        buttons.addWidget(self.discard_button)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)
        self._update_buttons()

    def set_matrix(self, matrix: PermissionMatrix) -> None:
        """Summary: Show the matrix, forgetting any unsaved edits."""
        roles, permissions = matrix.roles, matrix.permissions
        self.table.blockSignals(True)
        self.table.clear()
        self._cells.clear()
        modules = sorted({p.module for p in permissions})
        self.table.setColumnCount(1 + len(roles))
        self.table.setRowCount(len(permissions) + len(modules))
        self.table.setHorizontalHeaderLabels(["Permission"] + [r.role_name for r in roles])
        self.table.horizontalHeaderItem(0).setTextAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, len(roles) + 1):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)

        row = 0
        for module in modules:
            title = QTableWidgetItem(module[:1].upper() + module[1:])
            font = title.font()
            font.setBold(True)
            title.setFont(font)
            title.setData(HEADING_ROLE, True)
            title.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(row, 0, title)
            self.table.setSpan(row, 0, 1, 1 + len(roles))
            row += 1
            for permission in (p for p in permissions if p.module == module):
                label = QTableWidgetItem(f"{permission.description}")
                label.setToolTip(permission.code)
                label.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.table.setItem(row, 0, label)
                for column, role in enumerate(roles, start=1):
                    pair = (role.role_id, permission.permission_id)
                    cell = QTableWidgetItem()
                    flags = Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled
                    if pair in matrix.locked:
                        flags = Qt.ItemFlag.NoItemFlags
                        cell.setToolTip("This permission cannot be removed from the "
                                        "Administrator role.")
                    cell.setFlags(flags)
                    cell.setCheckState(
                        Qt.CheckState.Checked if pair in matrix.granted
                        else Qt.CheckState.Unchecked)
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.table.setItem(row, column, cell)
                    self._cells[pair] = cell
                row += 1
        self._original = frozenset(matrix.granted)
        self.table.blockSignals(False)
        self._update_buttons()

    def requested(self) -> frozenset[tuple[int, int]]:
        """Summary: Every (role_id, permission_id) that is ticked."""
        return frozenset(
            pair for pair, cell in self._cells.items()
            if cell.checkState() == Qt.CheckState.Checked)

    def has_changes(self) -> bool:
        """Summary: Whether the ticks differ from the saved matrix."""
        return self.requested() != self._original

    def _item_changed(self, _item: QTableWidgetItem) -> None:
        self._update_buttons()
        self.changed.emit()

    def _update_buttons(self) -> None:
        dirty = self.has_changes()
        self.save_button.setEnabled(dirty)
        self.discard_button.setEnabled(dirty)

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()


class UsersPage(QWidget):
    """Accounts and permissions in two tabs."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 0, 22, 14)
        self.tabs = QTabWidget()
        self.accounts = AccountsPage()
        self.permissions = PermissionsTab()
        self.tabs.addTab(self.accounts, "Accounts")
        self.tabs.addTab(self.permissions, "Roles and permissions")
        layout.addWidget(self.tabs, 1)

    def set_tabs_visible(self, accounts: bool, permissions: bool) -> None:
        """Summary: Show only the tabs the user may use."""
        self.tabs.setTabVisible(0, accounts)
        self.tabs.setTabVisible(1, permissions)
        self.tabs.setCurrentIndex(0 if accounts else 1)
