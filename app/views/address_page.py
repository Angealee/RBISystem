"""Streets, zones and sitios, one tab each."""

from collections.abc import Sequence

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget,
)

from app.models.listings import LookupItem, LookupKind
from app.views.records_page import MessageLine
from app.views.widgets.action_bar import ActionBar
from app.views.widgets.empty_state import EmptyState
from app.views.widgets.info_button import InfoButton
from app.views.widgets.record_table import Column, RecordTable
from app.views.widgets.segmented import segmented_tabs

COLUMNS = (
    Column("Name", lambda item: item.name, stretch=True),
    Column("Households using it", lambda item: item.household_count, numeric=True),
)
EXPLORER_DETAILS = (
    "Built in one pass from a single database join, drawn in depth-first order, and counted "
    "level by level with a breadth-first walk.\n\nNames are ordered with merge sort and "
    "household numbers with quick sort.")
TAB_TITLES = {LookupKind.STREET: "Streets", LookupKind.ZONE: "Zones",
              LookupKind.SITIO: "Sitios"}


class LookupTab(QWidget):
    """Table and buttons for one kind of address record."""

    action_requested = Signal(str, object)  # action, LookupKind

    def __init__(self, kind: LookupKind) -> None:
        super().__init__()
        self.kind = kind
        self._manageable = True
        self.setObjectName("page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)

        row = QHBoxLayout()
        self.read_only_note = QLabel("Only an Administrator can change this list.")
        self.read_only_note.setObjectName("muted")
        row.addWidget(self.read_only_note)
        row.addStretch()
        self.action_bar = ActionBar(
            (("add", f"Add {kind.lower()}"), ("rename", "Rename"), ("delete", "Delete")),
            danger=("delete",))
        self.action_bar.triggered.connect(self._chosen)
        self.buttons = self.action_bar.handles
        row.addWidget(self.action_bar)
        layout.addLayout(row)

        self.table = RecordTable(COLUMNS)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._row_menu)
        self.table.open_requested.connect(self._open_pressed)
        self.table.delete_requested.connect(self._delete_pressed)
        layout.addWidget(self.table, 1)
        QShortcut(QKeySequence("Ctrl+N"), self).activated.connect(self._add_pressed)

    def set_manageable(self, manageable: bool) -> None:
        """Summary: Offer the change actions, or explain why they are missing."""
        self._manageable = manageable
        self.read_only_note.setVisible(not manageable)
        self.update_buttons()

    def update_buttons(self) -> None:
        """Summary: Rename and Delete need a selected row."""
        selected = self.table.selected() is not None
        self.action_bar.set_action("add", self._manageable)
        self.action_bar.set_action("rename", self._manageable, selected)
        self.action_bar.set_action("delete", self._manageable, selected)

    def _chosen(self, action: str) -> None:
        self.action_requested.emit(action, self.kind)

    # Keys and the row's right-click menu
    def _add_pressed(self) -> None:
        if not self.buttons["add"].isHidden():
            self.buttons["add"].click()

    def _open_pressed(self) -> None:
        self.buttons["rename"].click()

    def _delete_pressed(self) -> None:
        self.buttons["delete"].click()  # the delete window asks first

    def _row_menu(self, position: QPoint) -> None:
        index = self.table.indexAt(position)
        if index.isValid():
            self.table.selectRow(index.row())
        if self.table.selected() is not None:
            self.action_bar.popup_at(self.table.viewport().mapToGlobal(position))


PLURALS = {"Barangay": "Barangay", "Zone": "Zones", "Sitio": "Sitios", "Street": "Streets",
           "Household": "Households", "Resident": "Residents"}


class ExplorerTab(QWidget):
    """The barangay as a tree: zone, sitio, street, household, resident."""

    reload_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        top = QHBoxLayout()
        self.summary = QLabel("Open this tab to load the address tree.")
        self.summary.setObjectName("muted")
        top.addWidget(self.summary)
        # One pill per level of the tree, for example "Zones 4".
        self._pill_row = QHBoxLayout()
        self._pill_row.setSpacing(6)
        top.addLayout(self._pill_row)
        self.pills: list[QLabel] = []
        self.info = InfoButton(EXPLORER_DETAILS, "the address tree")
        top.addWidget(self.info)
        top.addStretch(1)
        for text, action in (("Expand all", self._expand), ("Collapse all", self._collapse),
                             ("Reload", self.reload_requested.emit)):
            button = QPushButton(text)
            button.setObjectName("ghost")
            button.clicked.connect(action)
            top.addWidget(button)
        layout.addLayout(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Address"])
        self.tree.setUniformRowHeights(True)
        layout.addWidget(self.tree, 1)
        self.empty = EmptyState(self.tree.viewport())
        self.empty.describe(
            "No households yet",
            "The tree is built from households: a zone, sitio or street appears here once a "
            "household uses it. Register one under Households.")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_empty()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._place_empty()

    def _place_empty(self) -> None:
        self.empty.setGeometry(self.tree.viewport().rect())

    def set_result(self, result) -> None:
        """Summary: Draw the tree (parents before children) and the level counts."""
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()
        items: dict[int, QTreeWidgetItem] = {}
        for node in result.tree.depth_first():
            item = QTreeWidgetItem([node.label])
            parent = items.get(id(node.parent))
            if parent is None:
                self.tree.addTopLevelItem(item)
            else:
                parent.addChild(item)
            items[id(node)] = item
        self.tree.expandToDepth(1)
        self.tree.setUpdatesEnabled(True)
        self.empty.setVisible(not result.tree.root.children)
        self._place_empty()
        self._show_counts(
            [f"{PLURALS[name]} {count:,}" for name, count in
             zip(result.level_names, result.level_counts)])

    def _show_counts(self, texts: Sequence[str]) -> None:
        for pill in self.pills:
            self._pill_row.removeWidget(pill)
            pill.hide()
            pill.deleteLater()
        self.pills = []
        for text in texts:
            pill = QLabel(text)
            pill.setObjectName("badge")
            self._pill_row.addWidget(pill)
            self.pills.append(pill)
        self.summary.setVisible(not texts)

    def _expand(self) -> None:
        self.tree.expandAll()

    def _collapse(self) -> None:
        self.tree.collapseAll()
        self.tree.expandToDepth(0)


class AddressPage(QWidget):
    """The three address lists and the explorer."""

    action_requested = Signal(str, object)
    explorer_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 22, 14)
        self.tabs = segmented_tabs(QTabWidget())
        self.lists: dict[LookupKind, LookupTab] = {}
        for kind, title in TAB_TITLES.items():
            tab = LookupTab(kind)
            tab.action_requested.connect(self.action_requested)
            tab.table.selection_changed.connect(tab.update_buttons)
            self.tabs.addTab(tab, title)
            self.lists[kind] = tab
        self.explorer = ExplorerTab()
        self.explorer.reload_requested.connect(self.explorer_requested)
        self.tabs.addTab(self.explorer, "Explorer")
        self.tabs.currentChanged.connect(self._tab_changed)
        layout.addWidget(self.tabs, 1)
        self.message_line = MessageLine()
        layout.addWidget(self.message_line)

    def _tab_changed(self, index: int) -> None:
        if self.tabs.widget(index) is self.explorer:
            self.explorer_requested.emit()

    def set_items(self, kind: LookupKind, items: Sequence[LookupItem]) -> None:
        self.lists[kind].table.set_rows(items)

    def selected(self, kind: LookupKind) -> LookupItem | None:
        return self.lists[kind].table.selected()

    def set_manageable(self, manageable: bool) -> None:
        for tab in self.lists.values():
            tab.set_manageable(manageable)

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()
