"""Audit Log: who did what, and when. Read-only."""

from collections.abc import Sequence

from PySide6.QtCore import QDate, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QHBoxLayout, QLabel, QLineEdit, QSplitter, QVBoxLayout, QWidget,
)

from app.models.audit_trail import AuditTrail
from app.models.backup import FacetOptions
from app.models.forms import AuditQuery
from app.models.listings import Page
from app.utils.validators import SEARCH_LENGTH
from app.views.records_page import MessageLine
from app.views.widgets.action_bar import ActionBar
from app.views.widgets.audit_details import AuditDetails
from app.views.widgets.filter_bar import FilterBar
from app.views.widgets.record_table import Column, Pager, RecordTable

SEARCH_DELAY_MS = 350
SIDE_BY_SIDE = 760  # narrower pages put the details below the list
PANEL_WIDTHS = (320, 400)  # the panel takes two fifths of the width, within these limits
NO_DATE = QDate(2000, 1, 1)         # the "any date" value of the date boxes
COLUMNS = (
    Column("When", lambda e: f"{e.created_at:%Y-%m-%d %H:%M:%S}", "when"),
    Column("User", lambda e: e.username, "user"),
    Column("Action", lambda e: e.action, "action"),
    Column("Module", lambda e: e.module, "module"),
    Column("Table", lambda e: e.table_name, "table", default_visible=False),
    Column("Record", lambda e: e.record_id, default_visible=False),
    Column("Description", lambda e: e.description, stretch=True),
)


def _date_box() -> QDateEdit:
    box = QDateEdit()
    box.setCalendarPopup(True)
    box.setDisplayFormat("yyyy-MM-dd")
    box.setMinimumDate(NO_DATE)
    box.setSpecialValueText("Any date")
    box.setDate(NO_DATE)
    return box


def _entries(box: QComboBox, label: str, values: Sequence[str]) -> None:
    chosen = box.currentData()
    box.blockSignals(True)
    box.clear()
    box.addItem(label, None)
    for value in values:
        box.addItem(value, value)
    position = box.findData(chosen)
    box.setCurrentIndex(max(position, 0))
    box.blockSignals(False)


class AuditPage(QWidget):
    """Filters, the matching entries, and the details of the selected one."""

    query_changed = Signal()
    entry_selected = Signal()
    columns_changed = Signal(str, object)  # list_key, visible column names
    list_key = "audit"

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        self._page = 1
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 12)
        layout.setSpacing(8)

        self.scope_note = QLabel("")
        self.scope_note.setObjectName("muted")
        self.scope_note.setWordWrap(True)
        self.scope_note.hide()
        layout.addWidget(self.scope_note)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search the description")
        self.search_input.setAccessibleName("Search")
        self.search_input.setToolTip("Search the description (Ctrl+F)")
        self.search_input.setMaxLength(SEARCH_LENGTH)
        self.search_input.setClearButtonEnabled(True)
        self.user_input = QLineEdit()
        self.user_input.setPlaceholderText("User name")
        self.user_input.setMaxLength(SEARCH_LENGTH)
        self.user_input.setClearButtonEnabled(True)
        self.action_filter = QComboBox()
        self.module_filter = QComboBox()
        self.table_filter = QComboBox()
        for box, label in ((self.action_filter, "All actions"), (self.module_filter, "All modules"),
                           (self.table_filter, "All tables")):
            box.addItem(label, None)
        self.date_from = _date_box()
        self.date_to = _date_box()
        self.source_filter = QComboBox()
        self.source_filter.addItem("Application and database", None)
        self.source_filter.addItem("Application events", "APP")
        self.source_filter.addItem("Data changes (triggers)", "TRIGGER")
        self.record_input = QLineEdit()
        self.record_input.setPlaceholderText("Record id")
        self.record_input.setMaxLength(12)

        self.table = RecordTable(COLUMNS, "when")
        self.action_bar = ActionBar(())
        self.action_bar.add_submenu(self.table.column_menu)
        self.filter_bar = FilterBar(self.search_input, (
            ("User", self.user_input), ("Action", self.action_filter),
            ("Module", self.module_filter), ("Table", self.table_filter),
            ("From", self.date_from), ("To", self.date_to),
            ("Source", self.source_filter), ("Record id", self.record_input),
        ), self.action_bar)
        self.filter_bar.clear_requested.connect(self.clear_filters)
        layout.addWidget(self.filter_bar)
        self.details = AuditDetails()
        self.details.hide()
        self.details.close_requested.connect(self._close_details)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(10)
        self.splitter.addWidget(self.table)
        self.splitter.addWidget(self.details)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        layout.addWidget(self.splitter, 1)

        bottom = QHBoxLayout()
        self.message_line = MessageLine()
        bottom.addWidget(self.message_line, 1)
        bottom.addStretch()  # the message hides inside the main window
        self.pager = Pager()
        bottom.addWidget(self.pager)
        layout.addLayout(bottom)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SEARCH_DELAY_MS)
        self._timer.timeout.connect(self._filters_changed)
        for box in (self.search_input, self.user_input, self.record_input):
            box.textChanged.connect(self._typed)
            box.returnPressed.connect(self._filters_changed)
        for box in (self.action_filter, self.module_filter, self.table_filter, self.source_filter):
            box.currentIndexChanged.connect(self._filters_changed)
        for box in (self.date_from, self.date_to):
            box.dateChanged.connect(self._filters_changed)
        self.table.sort_requested.connect(self._sort_changed)
        self.table.selection_changed.connect(self._show_details)
        self.table.columns_changed.connect(self._columns_chosen)
        self.pager.page_requested.connect(self._page_changed)
        for keys, slot in (("Ctrl+F", self._find_pressed), ("F5", self._reload_pressed)):
            QShortcut(QKeySequence(keys), self).activated.connect(slot)

    def _find_pressed(self) -> None:
        self.search_input.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search_input.selectAll()

    def _reload_pressed(self) -> None:
        self.query_changed.emit()

    def _columns_chosen(self, names: object) -> None:
        self.columns_changed.emit(self.list_key, names)

    def restore_columns(self, saved: dict) -> None:
        """Summary: Show the columns the user chose earlier, if any."""
        if self.list_key in saved:
            self.table.set_visible_columns(saved[self.list_key])

    # ------------------------------------------------------------
    # What the user asked for
    # ------------------------------------------------------------
    def query(self) -> AuditQuery:
        """Summary: The filters, order and page now chosen."""
        record = self.record_input.text().strip()
        start, end = self.date_from.date(), self.date_to.date()
        return AuditQuery(
            search=self.search_input.text(),
            username=self.user_input.text(),
            action=self.action_filter.currentData(),
            module=self.module_filter.currentData(),
            table_name=self.table_filter.currentData(),
            source=self.source_filter.currentData(),
            record_id=int(record) if record.isdigit() else None,
            date_from=None if start == NO_DATE else start.toPython(),
            date_to=None if end == NO_DATE else end.toPython(),
            sort=self.table.sort_key,
            descending=self.table.descending,
            page=self._page,
        )

    def clear_filters(self) -> None:
        """Summary: Remove every filter and show the newest entries."""
        for box in (self.search_input, self.user_input, self.record_input):
            box.blockSignals(True)
            box.clear()
            box.blockSignals(False)
        for box in (self.action_filter, self.module_filter, self.table_filter,
                    self.source_filter):
            box.blockSignals(True)
            box.setCurrentIndex(0)
            box.blockSignals(False)
        for box in (self.date_from, self.date_to):
            box.blockSignals(True)
            box.setDate(NO_DATE)
            box.blockSignals(False)
        self.filter_bar.refresh()
        self._filters_changed()

    def _typed(self) -> None:
        self._timer.start()

    def _filters_changed(self) -> None:
        self._timer.stop()
        self._page = 1
        self.query_changed.emit()

    def _sort_changed(self, _key: str, _descending: bool) -> None:
        self._filters_changed()

    def _page_changed(self, page: int) -> None:
        self._page = page
        self.query_changed.emit()

    # ------------------------------------------------------------
    # What the controller shows
    # ------------------------------------------------------------
    def set_scope(self, everyone: bool) -> None:
        """Summary: Hide the user filter and say so when only the user's own entries show."""
        self.filter_bar.set_available(self.user_input, everyone)
        self.scope_note.setVisible(not everyone)
        self.scope_note.setText("" if everyone else "Only your own activity is shown.")

    def set_facets(self, facets: FacetOptions) -> None:
        _entries(self.action_filter, "All actions", facets.actions)
        _entries(self.module_filter, "All modules", facets.modules)
        _entries(self.table_filter, "All tables", facets.tables)
        self.filter_bar.refresh()

    def set_result(self, result: Page[AuditTrail]) -> None:
        self._page = result.page
        self.table.set_rows(result.items)
        self.pager.set_state(result.page, result.page_count, result.total)

    def _show_details(self) -> None:
        """Open the panel for the chosen entry; close it when nothing is chosen."""
        entry = self.table.selected()
        if entry is None:
            self.details.hide()
            return
        self.details.show_entry(entry)
        if self.details.isHidden():
            self.details.show()
            self._divide()
        self.entry_selected.emit()

    def _close_details(self) -> None:
        self.table.clearSelection()
        self.table.setFocus(Qt.FocusReason.OtherFocusReason)

    def _divide(self) -> None:
        """Share the space between the list and the panel."""
        side_by_side = self.splitter.orientation() == Qt.Orientation.Horizontal
        total = self.splitter.width() if side_by_side else self.splitter.height()
        narrowest, widest = PANEL_WIDTHS
        panel = min(widest, max(narrowest, total * 2 // 5)) if side_by_side else total // 2
        self.splitter.setSizes([max(total - panel, 1), panel])

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        super().resizeEvent(event)
        wanted = (Qt.Orientation.Horizontal if event.size().width() >= SIDE_BY_SIDE
                  else Qt.Orientation.Vertical)
        if wanted != self.splitter.orientation():
            self.splitter.setOrientation(wanted)
        if not self.details.isHidden():
            # Once the splitter has its new size: the panel must not keep a wide window's width.
            QTimer.singleShot(0, self._divide)

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()
