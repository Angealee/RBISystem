"""Common layout of the resident and household pages."""

from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from app.models.forms import ListQuery
from app.models.inhabitant import Sex
from app.models.listings import Page
from app.utils.validators import SEARCH_LENGTH
from app.views.theme import refresh_style
from app.views.widgets.action_bar import ActionBar
from app.views.widgets.filter_bar import FilterBar
from app.views.widgets.record_table import Column, Pager, RecordTable

# Actions that remove or overwrite something: last in the menu, red.
DANGER_ACTIONS = ("archive", "purge")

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
    """Search and filters, the main action and a "More" menu, a table and paging.

    Detailed:
        The page only reports what the user wants (query_changed,
        action_requested); a controller fetches data and runs actions.
        Keys: Enter opens the row, Delete archives it (after asking), Ctrl+N
        adds, Ctrl+F searches, F5 reloads.
    """

    query_changed = Signal()
    action_requested = Signal(str)
    columns_changed = Signal(str, object)  # list_key, visible column names
    list_key = ""                          # set by pages whose columns are remembered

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
            actions: (key, text) pairs; the first is the primary button, the
                others go into the "More" menu.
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

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(search_hint)
        self.search_input.setAccessibleName("Search")
        self.search_input.setToolTip(f"{search_hint} (Ctrl+F)")
        self.search_input.setMaxLength(SEARCH_LENGTH)
        self.search_input.setClearButtonEnabled(True)
        filters: list[tuple[str, QComboBox]] = []
        self.group_filter = QComboBox()
        self.group_filter.addItem(group_label or "", None)
        if group_label is None:
            self.group_filter.setVisible(False)
        else:
            # "All zones" -> "Zone"
            name = group_label.removeprefix("All ").removesuffix("s").capitalize()
            filters.append((name, self.group_filter))
        self.sex_filter: QComboBox | None = None
        if sex_filter:
            self.sex_filter = QComboBox()
            self.sex_filter.addItem("All sexes", None)
            for value in Sex:
                self.sex_filter.addItem(value.value, value.value)
            filters.append(("Sex", self.sex_filter))
        self.status_filter = QComboBox()
        for text, value in statuses:
            self.status_filter.addItem(text, value)
        filters.append(("Show", self.status_filter))

        self.action_bar = ActionBar(actions, DANGER_ACTIONS)
        self.action_bar.triggered.connect(self.action_requested)
        self.action_buttons = self.action_bar.handles
        self.filter_bar = FilterBar(self.search_input, filters, self.action_bar)
        self.filter_bar.clear_requested.connect(self.clear_filters)
        layout.addWidget(self.filter_bar)

        self.table = RecordTable(columns, default_sort)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._row_menu)
        self.table.delete_requested.connect(self._delete_pressed)
        self.table.columns_changed.connect(self._columns_chosen)
        self.action_bar.add_submenu(self.table.column_menu)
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
        for keys, slot in (("Ctrl+N", self._add_pressed), ("Ctrl+F", self._find_pressed),
                           ("F5", self._reload_pressed)):
            QShortcut(QKeySequence(keys), self).activated.connect(slot)

    # ------------------------------------------------------------
    # Keyboard, mouse menu and columns
    # ------------------------------------------------------------
    def _add_pressed(self) -> None:
        add = self.action_buttons.get("add")
        if add is not None and not add.isHidden() and add.isEnabled():
            add.click()

    def _find_pressed(self) -> None:
        self.search_input.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search_input.selectAll()

    def _reload_pressed(self) -> None:
        self.query_changed.emit()

    def _delete_pressed(self) -> None:
        """Delete archives the selected row; the archive window asks first."""
        archive = self.action_buttons.get("archive")
        if archive is not None:
            archive.click()

    def _row_menu(self, position: QPoint) -> None:
        """Right click (or the Menu key): select that row and offer its actions."""
        index = self.table.indexAt(position)
        if index.isValid():
            self.table.selectRow(index.row())
        if self.selected() is not None:
            self.action_bar.popup_at(self.table.viewport().mapToGlobal(position))

    def _columns_chosen(self, names: object) -> None:
        if self.list_key:
            self.columns_changed.emit(self.list_key, names)

    def restore_columns(self, saved: dict) -> None:
        """Summary: Show the columns the user chose earlier, if any."""
        if self.list_key in saved:
            self.table.set_visible_columns(saved[self.list_key])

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
        self.filter_bar.refresh()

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
            self.empty_title, self.empty_hint,
            self.action_bar.labels["add"] if offered else "",
            add.click if offered else None)

    def clear_filters(self) -> None:
        """Summary: Show everything again."""
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self.filter_bar.reset_quietly()
        self._filters_changed()

    def set_action(self, key: str, visible: bool, enabled: bool = True) -> None:
        """Summary: Show or hide, enable or disable an action."""
        self.action_bar.set_action(key, visible, enabled)

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str, action: tuple | None = None) -> None:
        """Summary: Say what happened; `action` is (button text, callback), e.g. Undo."""
        self.message_line.show_message(text, "info", action)

    def clear_message(self) -> None:
        self.message_line.clear_message()
