"""Read-only table of records with header sorting and paging controls."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPoint, Qt, Signal
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMenu, QPushButton, QTableView, QWidget,
)

from app.views.widgets.empty_state import EmptyState

EMPTY_CELL = "—"
ROW_HEIGHT = 40


@dataclass(frozen=True)
class Column:
    """One column of a record table."""

    header: str
    value: Callable[[Any], object]
    sort_key: str | None = None  # None: the column cannot be sorted
    stretch: bool = False
    default_visible: bool = True  # False: offered in the Columns menu only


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
    """Single-row selection; clicking a sortable header asks for a new order.

    Detailed:
        Double click or Enter opens a row, Delete asks to remove it. The
        columns can be chosen from `column_menu`, which is also the header's
        right-click menu; the first column always stays.
    """

    selection_changed = Signal()
    open_requested = Signal()
    delete_requested = Signal()
    sort_requested = Signal(str, bool)  # sort key, descending
    columns_changed = Signal(object)    # names of the columns the user chose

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
        self.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)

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
        self._build_column_menu()
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._header_menu)
        self._apply_columns(self.default_columns())

    # ------------------------------------------------------------
    # Which columns show
    # ------------------------------------------------------------
    def _build_column_menu(self) -> None:
        self.column_menu = QMenu("Columns", self)
        self.column_actions: list[QAction] = []
        for position, column in enumerate(self.records.columns):
            action = self.column_menu.addAction(column.header)
            action.setCheckable(True)
            action.setData(position)
            action.setEnabled(position > 0)  # a row needs something to be known by
            self.column_actions.append(action)
        self.column_menu.addSeparator()
        self.reset_columns_action = self.column_menu.addAction("Reset columns")
        self.column_menu.triggered.connect(self._column_chosen)

    def default_columns(self) -> list[str]:
        return [column.header for column in self.records.columns if column.default_visible]

    def visible_columns(self) -> list[str]:
        return [column.header for position, column in enumerate(self.records.columns)
                if not self.isColumnHidden(position)]

    def set_visible_columns(self, names: Sequence[str]) -> None:
        """Summary: Show these columns. Unknown names are ignored; none known: defaults."""
        known = [column.header for column in self.records.columns if column.header in names]
        self._apply_columns(known or self.default_columns())

    def _apply_columns(self, names: Sequence[str]) -> None:
        stretched = False
        for position, column in enumerate(self.records.columns):
            shown = position == 0 or column.header in names
            self.setColumnHidden(position, not shown)
            self.column_actions[position].setChecked(shown)
            stretched = stretched or (shown and column.stretch)
        # Fill the width even when no stretching column is left.
        self.horizontalHeader().setStretchLastSection(not stretched)

    def _column_chosen(self, action: QAction) -> None:
        if action is self.reset_columns_action:
            self._apply_columns(self.default_columns())
        else:
            self._apply_columns(
                [a.text() for a in self.column_actions if a.isChecked()])
        self.columns_changed.emit(self.visible_columns())

    def _header_menu(self, position: QPoint) -> None:
        self.column_menu.popup(self.horizontalHeader().mapToGlobal(position))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self.selected() is not None:
            if event.key() == Qt.Key.Key_Delete:
                self.delete_requested.emit()
                return
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.open_requested.emit()
        # Qt leaves Enter unhandled, so a window's default button still gets it.
        super().keyPressEvent(event)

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
