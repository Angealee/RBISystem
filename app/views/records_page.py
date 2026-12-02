"""Common layout of the resident and household pages."""

from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from app.models.forms import ListQuery
from app.models.inhabitant import Sex
from app.models.listings import Page
from app.utils.validators import SEARCH_LENGTH
from app.views.theme import refresh_style
from app.views.widgets.record_table import Column, Pager, RecordTable

SEARCH_DELAY_MS = 300
# (text, value): a bool means "archived or not"; a string or None is a status filter.
ARCHIVE_STATUSES = (("Active records", False), ("Archived records", True))


class MessageLine(QLabel):
    """The page's latest message, shown as a toast over the main window.

    Detailed:
        The label keeps the text and kind (object name), which is what tests and
        the smoke test read. Inside the main window it stays hidden and the
        message appears as a toast; a page shown on its own shows the label.
    """

    def __init__(self) -> None:
        super().__init__()
        self.setWordWrap(True)
        self.hide()

    def _toasts(self):
        return getattr(self.window(), "toasts", None)

    def show_message(self, text: str, kind: str, action: tuple | None = None) -> None:
        self.setObjectName(kind)
        refresh_style(self)
        self.setText(text)
        toasts = self._toasts()
        if toasts is None:
            self.show()
            return
        self.hide()
        toasts.show(text, "error" if kind == "error" else "success",
                    *(action or (None, None)), source=self)

    def clear_message(self) -> None:
        self.clear()
        self.hide()
        toasts = self._toasts()
        if toasts is not None:
            toasts.dismiss_errors(source=self)


class RecordsPage(QWidget):
    """Search and filters, action buttons, a table and paging.

    Detailed:
        The page only reports what the user wants (query_changed,
        action_requested); a controller fetches data and runs actions.
    """

    query_changed = Signal()
    action_requested = Signal(str)

    def __init__(
        self,
        columns: Sequence[Column],
        actions: Sequence[tuple[str, str]],
        search_hint: str,
        default_sort: str,
        sex_filter: bool = False,
        group_label: str | None = "All zones",
        group_field: str = "zone_id",
        statuses: Sequence[tuple[str, bool | str | None]] = ARCHIVE_STATUSES,
        margins: int = 22,
    ) -> None:
        """Summary: Build the page.

        Args:
            columns: Table columns.
            actions: (key, button text) pairs; the first is the primary button.
            search_hint: Placeholder of the search box.
            default_sort: Sort key used at first.
            sex_filter: Whether to offer the sex filter.
            group_label: Text of the "everything" entry of the group filter
                (zones, roles, ...); None hides that filter.
            group_field: The ListQuery field the group filter fills.
            statuses: Entries of the status filter.
            margins: Space around the page.
        """
        super().__init__()
        self.setObjectName("page")
        self._page = 1
        self._group_field = group_field
        self.empty_title, self.empty_hint = "Nothing here yet", ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(margins, 16, margins, 14)
        layout.setSpacing(10)

        filters = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(search_hint)
        self.search_input.setMaxLength(SEARCH_LENGTH)
        self.search_input.setClearButtonEnabled(True)
        filters.addWidget(self.search_input, 1)
        self.group_filter = QComboBox()
        self.group_filter.setMinimumWidth(170)
        self.group_filter.addItem(group_label or "", None)
        self.group_filter.setVisible(group_label is not None)
        filters.addWidget(self.group_filter)
        self.sex_filter: QComboBox | None = None
        if sex_filter:
            self.sex_filter = QComboBox()
            self.sex_filter.addItem("All sexes", None)
            for value in Sex:
                self.sex_filter.addItem(value.value, value.value)
            filters.addWidget(self.sex_filter)
        self.status_filter = QComboBox()
        for text, value in statuses:
            self.status_filter.addItem(text, value)
        filters.addWidget(self.status_filter)
        layout.addLayout(filters)

        buttons = QHBoxLayout()
        self.action_buttons: dict[str, QPushButton] = {}
        group = QButtonGroup(self)
        group.setExclusive(False)
        group.buttonClicked.connect(self._button_clicked)
        for position, (key, text) in enumerate(actions):
            button = QPushButton(text)
            button.setProperty("action", key)
            if position == 0:
                button.setObjectName("primary")
            group.addButton(button)
            buttons.addWidget(button)
            self.action_buttons[key] = button
        buttons.addStretch()
        layout.addLayout(buttons)

        self.table = RecordTable(columns, default_sort)
        layout.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.message_line = MessageLine()
        bottom.addWidget(self.message_line, 1)
        bottom.addStretch()
        self.pager = Pager()
        bottom.addWidget(self.pager)
        layout.addLayout(bottom)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(SEARCH_DELAY_MS)
        self._search_timer.timeout.connect(self._filters_changed)
        self.search_input.textChanged.connect(self._search_typed)
        self.search_input.returnPressed.connect(self._filters_changed)
        for box in (self.group_filter, self.sex_filter, self.status_filter):
            if box is not None:
                box.currentIndexChanged.connect(self._filters_changed)
        self.table.sort_requested.connect(self._sort_changed)
        self.pager.page_requested.connect(self._page_changed)

    # ------------------------------------------------------------
    # What the user asked for
    # ------------------------------------------------------------
    def query(self) -> ListQuery:
        """Summary: The current search, filters, order and page."""
        status = self.status_filter.currentData()
        group = {self._group_field: self.group_filter.currentData()}
        return ListQuery(
            search=self.search_input.text(),
            sex=None if self.sex_filter is None else self.sex_filter.currentData(),
            archived=status is True,
            status=status if isinstance(status, str) else None,
            sort=self.table.sort_key,
            descending=self.table.descending,
            page=self._page,
            **group,
        )

    def selected(self) -> Any | None:
        """Summary: The highlighted record."""
        return self.table.selected()

    def _search_typed(self, _text: str) -> None:
        self._search_timer.start()

    def _filters_changed(self, *_) -> None:
        self._search_timer.stop()
        self._page = 1
        self.query_changed.emit()

    def _sort_changed(self, _key: str, _descending: bool) -> None:
        self._filters_changed()

    def _page_changed(self, page: int) -> None:
        self._page = page
        self.query_changed.emit()

    def _button_clicked(self, button: QPushButton) -> None:
        self.action_requested.emit(button.property("action"))

    # ------------------------------------------------------------
    # What the controller shows
    # ------------------------------------------------------------
    def set_group_options(self, options: Sequence[tuple[str, int]]) -> None:
        """Summary: Refresh the group filter (zones, roles), keeping the choice.

        Args:
            options: (name, id) pairs.
        """
        chosen = self.group_filter.currentData()
        everything = self.group_filter.itemText(0)
        self.group_filter.blockSignals(True)
        self.group_filter.clear()
        self.group_filter.addItem(everything, None)
        for name, option_id in options:
            self.group_filter.addItem(name, option_id)
        self.group_filter.setCurrentIndex(max(self.group_filter.findData(chosen), 0))
        self.group_filter.blockSignals(False)

    def set_result(self, result: Page) -> None:
        """Summary: Show one page of records."""
        self._page = result.page
        self._describe_empty()
        self.table.set_rows(result.items)
        self.pager.set_state(result.page, result.page_count, result.total)

    def _describe_empty(self) -> None:
        """Summary: Say why the list is empty and offer the way forward."""
        searching = bool(self.search_input.text().strip() or self.group_filter.currentData()
                         or (self.sex_filter is not None and self.sex_filter.currentData()))
        if searching:
            self.table.empty.describe(
                "No matches", "Nothing fits your search or filters.", "Clear filters",
                self.clear_filters)
            return
        if self.status_filter.currentData() is True:
            self.table.empty.describe("No archived records",
                                      "Archived records appear here and can be restored.")
            return
        add = self.action_buttons.get("add")
        offered = add is not None and not add.isHidden()
        self.table.empty.describe(
            self.empty_title, self.empty_hint, add.text() if offered else "",
            add.click if offered else None)

    def clear_filters(self) -> None:
        """Summary: Show everything again."""
        boxes = [self.search_input, self.group_filter, self.sex_filter]
        for box in boxes:
            if box is None:
                continue
            box.blockSignals(True)
            if box is self.search_input:
                box.clear()
            else:
                box.setCurrentIndex(0)
            box.blockSignals(False)
        self._filters_changed()

    def set_action(self, key: str, visible: bool, enabled: bool = True) -> None:
        """Summary: Show or hide, enable or disable an action button."""
        button = self.action_buttons[key]
        button.setVisible(visible)
        button.setEnabled(enabled)

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str, action: tuple | None = None) -> None:
        """Summary: Say what happened; `action` is (button text, callback), e.g. Undo."""
        self.message_line.show_message(text, "info", action)

    def clear_message(self) -> None:
        self.message_line.clear_message()
