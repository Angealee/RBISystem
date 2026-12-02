"""Audit Log: who did what, and when. Read-only."""

from collections.abc import Sequence

from PySide6.QtCore import QDate, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
    QVBoxLayout, QWidget,
)

from app.models.audit_trail import AuditTrail
from app.models.backup import FacetOptions
from app.models.forms import AuditQuery
from app.models.listings import Page
from app.utils.validators import SEARCH_LENGTH
from app.views.dialogs.record_dialogs import describe_changes
from app.views.records_page import MessageLine
from app.views.widgets.record_table import Column, Pager, RecordTable

SEARCH_DELAY_MS = 350
NO_DATE = QDate(2000, 1, 1)         # the "any date" value of the date boxes
COLUMNS = (
    Column("When", lambda e: f"{e.created_at:%Y-%m-%d %H:%M:%S}", "when"),
    Column("User", lambda e: e.username, "user"),
    Column("Action", lambda e: e.action, "action"),
    Column("Module", lambda e: e.module, "module"),
    Column("Table", lambda e: e.table_name, "table"),
    Column("Record", lambda e: e.record_id),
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
        layout.addWidget(self.scope_note)

        first = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search the description")
        self.search_input.setMaxLength(SEARCH_LENGTH)
        self.search_input.setClearButtonEnabled(True)
        self.user_input = QLineEdit()
        self.user_input.setPlaceholderText("User name")
        self.user_input.setMaxLength(SEARCH_LENGTH)
        self.user_input.setClearButtonEnabled(True)
        self.user_input.setMaximumWidth(190)
        self.action_filter = QComboBox()
        self.module_filter = QComboBox()
        self.table_filter = QComboBox()
        for box, label in ((self.action_filter, "All actions"), (self.module_filter, "All modules"),
                           (self.table_filter, "All tables")):
            box.addItem(label, None)
            box.setMinimumWidth(130)
        first.addWidget(self.search_input, 1)
        for widget in (self.user_input, self.action_filter, self.module_filter,
                       self.table_filter):
            first.addWidget(widget)
        layout.addLayout(first)

        second = QHBoxLayout()
        second.addWidget(QLabel("From"))
        self.date_from = _date_box()
        second.addWidget(self.date_from)
        second.addWidget(QLabel("to"))
        self.date_to = _date_box()
        second.addWidget(self.date_to)
        self.source_filter = QComboBox()
        self.source_filter.addItem("Application and database", None)
        self.source_filter.addItem("Application events", "APP")
        self.source_filter.addItem("Data changes (triggers)", "TRIGGER")
        second.addWidget(self.source_filter)
        self.record_input = QLineEdit()
        self.record_input.setPlaceholderText("Record id")
        self.record_input.setMaximumWidth(110)
        self.record_input.setMaxLength(12)
        second.addWidget(self.record_input)
        self.clear_button = QPushButton("Clear filters")
        second.addWidget(self.clear_button)
        second.addStretch(1)
        layout.addLayout(second)

        self.table = RecordTable(COLUMNS, "when")
        layout.addWidget(self.table, 3)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlaceholderText("Select an entry to see what changed.")
        self.details.setMinimumHeight(110)
        layout.addWidget(self.details, 1)

        bottom = QHBoxLayout()
        self.message_line = MessageLine()
        bottom.addWidget(self.message_line, 1)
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
        self.clear_button.clicked.connect(self.clear_filters)
        self.table.sort_requested.connect(self._sort_changed)
        self.table.selection_changed.connect(self._show_details)
        self.pager.page_requested.connect(self._page_changed)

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
        self.user_input.setVisible(everyone)
        self.scope_note.setVisible(not everyone)
        self.scope_note.setText("" if everyone else "Only your own activity is shown.")

    def set_facets(self, facets: FacetOptions) -> None:
        _entries(self.action_filter, "All actions", facets.actions)
        _entries(self.module_filter, "All modules", facets.modules)
        _entries(self.table_filter, "All tables", facets.tables)

    def set_result(self, result: Page[AuditTrail]) -> None:
        self._page = result.page
        self.table.set_rows(result.items)
        self.pager.set_state(result.page, result.page_count, result.total)
        if not result.items:
            self.details.setPlainText("")

    def _show_details(self) -> None:
        entry = self.table.selected()
        if entry is None:
            return
        text = describe_changes(entry)
        self.details.setPlainText(
            f"{text}\nSource: {'application event' if entry.source == 'APP' else 'database trigger'}"
            f"   Database login: {entry.db_account}")
        self.entry_selected.emit()

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()
