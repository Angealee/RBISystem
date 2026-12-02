"""Read-only table of records with header sorting and paging controls."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableView, QWidget,
)

from app.views.widgets.empty_state import EmptyState

EMPTY_CELL = "—"


@dataclass(frozen=True)
class Column:
    """One column of a record table."""

    header: str
    value: Callable[[Any], object]
    sort_key: str | None = None  # None: the column cannot be sorted
    stretch: bool = False


def _record_identity(record: Any) -> object:
    """The id that keeps a row selected after the list reloads."""
    for name in ("id", "user_id", "request_id", "audit_id", "path"):
        value = getattr(record, name, None)
        if value:
            return value
    return None


class RecordModel(QAbstractTableModel):
    """Presents a tuple of records to a table view."""

    def __init__(self, columns: Sequence[Column]) -> None:
        super().__init__()
        self.columns = tuple(columns)
        self.rows: tuple = ()

    def set_rows(self, rows: Sequence) -> None:
        self.beginResetModel()
        self.rows = tuple(rows)
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.columns)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role not in (
            Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole
        ):
            return None
        value = self.columns[index.column()].value(self.rows[index.row()])
        return EMPTY_CELL if value is None or value == "" else str(value)

    def headerData(self, section: int, orientation: Qt.Orientation,
                   role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.columns[section].header
        return None


class RecordTable(QTableView):
    """Single-row selection; clicking a sortable header asks for a new order."""

    selection_changed = Signal()
    open_requested = Signal()
    sort_requested = Signal(str, bool)  # sort key, descending

    def __init__(
        self, columns: Sequence[Column], default_sort: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.records = RecordModel(columns)
        self.setModel(self.records)
        self.sort_key = default_sort
        self.descending = False

        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(32)

        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionsClickable(True)
        for position, column in enumerate(columns):
            mode = (QHeaderView.ResizeMode.Stretch if column.stretch
                    else QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(position, mode)
        header.sectionClicked.connect(self._header_clicked)
        self.selectionModel().selectionChanged.connect(self._selection_moved)
        self.doubleClicked.connect(self._double_clicked)
        self._show_sort()
        self.empty = EmptyState(self.viewport())
        self.empty.describe("Nothing to show")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.empty.setGeometry(self.viewport().rect())

    def selected(self) -> Any | None:
        """Summary: The highlighted record, or None."""
        rows = self.selectionModel().selectedRows()
        return self.records.rows[rows[0].row()] if rows else None

    def set_rows(self, rows: Sequence) -> None:
        """Summary: Show new records, keeping the selected one highlighted."""
        previous = self.selected()
        wanted = _record_identity(previous) if previous is not None else None
        self.records.set_rows(rows)
        self.empty.setGeometry(self.viewport().rect())
        self.empty.setVisible(not self.records.rows)
        if wanted is not None:
            for position, record in enumerate(self.records.rows):
                if _record_identity(record) == wanted:
                    self.selectRow(position)
                    break
        self.selection_changed.emit()

    def _selection_moved(self, *_) -> None:
        self.selection_changed.emit()

    def _double_clicked(self, _index: QModelIndex) -> None:
        self.open_requested.emit()

    def _header_clicked(self, section: int) -> None:
        key = self.records.columns[section].sort_key
        if key is not None:
            self.descending = not self.descending if key == self.sort_key else False
            self.sort_key = key
        self._show_sort()
        if key is not None:
            self.sort_requested.emit(self.sort_key, self.descending)

    def _show_sort(self) -> None:
        header = self.horizontalHeader()
        for position, column in enumerate(self.records.columns):
            if column.sort_key and column.sort_key == self.sort_key:
                header.setSortIndicatorShown(True)
                header.setSortIndicator(
                    position,
                    Qt.SortOrder.DescendingOrder if self.descending
                    else Qt.SortOrder.AscendingOrder,
                )
                return
        header.setSortIndicatorShown(False)


class Pager(QWidget):
    """Previous and next buttons with a record count."""

    page_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._page = 1
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel()
        self.label.setObjectName("muted")
        self.previous_button = QPushButton("Previous")
        self.next_button = QPushButton("Next")
        self.previous_button.clicked.connect(self._previous)
        self.next_button.clicked.connect(self._next)
        for widget in (self.label, self.previous_button, self.next_button):
            layout.addWidget(widget)
        self.set_state(1, 1, 0)

    def set_state(self, page: int, page_count: int, total: int) -> None:
        """Summary: Show where the list is."""
        self._page = page
        noun = "record" if total == 1 else "records"
        self.label.setText(f"Page {page} of {page_count}  ({total:,} {noun})")
        self.previous_button.setEnabled(page > 1)
        self.next_button.setEnabled(page < page_count)

    def _previous(self) -> None:
        self.page_requested.emit(self._page - 1)

    def _next(self) -> None:
        self.page_requested.emit(self._page + 1)
