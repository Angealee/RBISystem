"""The left navigation: grouped pages with icons, count pills and an icon-only rail.

Detailed:
    Pages are shown in sections with a small heading (Overview, Records, ...).
    Each item has a line icon, its title and, when something waits, a count
    pill. The sidebar can collapse to a 64 px rail that shows only the icons
    (titles move into tooltips). The window decides when to collapse: on the
    user's request, and automatically in narrow windows.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
)

from app.core.config import APPLICATION_SHORT_NAME
from app.views.theme import PALETTES, icon, refresh_style

EXPANDED_WIDTH = 236
COLLAPSED_WIDTH = 64
ICON_SIZE = 20


@dataclass(frozen=True)
class SidebarItem:
    """One page in the sidebar."""

    key: str
    title: str
    group: str = ""
    icon: str = ""


class NavItem(QPushButton):
    """A checkable sidebar entry with an icon, a title and an optional count pill."""

    def __init__(self, item: SidebarItem) -> None:
        super().__init__(item.title.replace("&", "&&"))   # a single & would mark a shortcut
        self.item = item
        self.setObjectName("navButton")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)      # no focus ring after a mouse click
        self.setProperty("module", item.key)
        self.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.setAccessibleName(item.title)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 10, 0)
        self._layout.addStretch(1)
        self.pill = QLabel("")
        self.pill.setObjectName("badge")
        self.pill.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.pill.hide()
        self._layout.addWidget(self.pill)
        self.count = 0

    def set_count(self, count: int) -> None:
        """Summary: Show how many things wait on this page (0 hides the pill)."""
        self.count = max(count, 0)
        self.pill.setText(f"{self.count:,}")
        self.pill.setVisible(self.count > 0)
        self.setAccessibleName(
            self.item.title + (f", {self.count} waiting" if self.count else ""))
        self.setToolTip(self._tooltip())

    def set_collapsed(self, collapsed: bool) -> None:
        self.setText("" if collapsed else self.item.title.replace("&", "&&"))
        self.setProperty("rail", collapsed)
        # On the rail the count sits as a small pill on the top right of the icon.
        self.pill.setProperty("rail", collapsed)
        self._layout.setContentsMargins(0, 2 if collapsed else 0, 4 if collapsed else 10, 0)
        self._layout.setAlignment(
            self.pill, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight if collapsed
            else Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        refresh_style(self.pill)
        self.setToolTip(self._tooltip() if collapsed else "")
        refresh_style(self)

    def _tooltip(self) -> str:
        return self.item.title + (f" ({self.count})" if self.count else "")


class Sidebar(QFrame):
    """Grouped navigation that can collapse to an icon rail."""

    module_selected = Signal(str)
    collapse_requested = Signal(bool)    # the user pressed the collapse / expand button

    def __init__(self, items: Sequence[SidebarItem]) -> None:
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(EXPANDED_WIDTH)
        self._theme = "light"
        self.collapsed = False
        self.buttons: dict[str, NavItem] = {}
        self._headings: list[QLabel] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 12, 12)
        layout.setSpacing(2)

        brand_row = QHBoxLayout()
        self.brand = QLabel(APPLICATION_SHORT_NAME)
        self.brand.setObjectName("brand")
        brand_row.addWidget(self.brand, 1)
        layout.addLayout(brand_row)
        self.brand_detail = QLabel("Barangay Inhabitant Records")
        self.brand_detail.setObjectName("brandDetail")
        layout.addWidget(self.brand_detail)
        layout.addSpacing(8)

        group = QButtonGroup(self)
        group.setExclusive(True)
        group.buttonClicked.connect(self._clicked)
        current_group = None
        for item in items:
            if item.group and item.group != current_group:
                current_group = item.group
                heading = QLabel(item.group)
                heading.setObjectName("navHeading")
                self._headings.append(heading)
                layout.addWidget(heading)
            button = NavItem(item)
            group.addButton(button)
            layout.addWidget(button)
            self.buttons[item.key] = button
        layout.addStretch(1)

        self.collapse_button = QPushButton("Collapse")
        self.collapse_button.setObjectName("navButton")
        self.collapse_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.collapse_button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.collapse_button.setToolTip("Collapse the sidebar")
        self.collapse_button.setAccessibleName("Collapse the sidebar")
        self.collapse_button.clicked.connect(self._toggle_requested)
        layout.addWidget(self.collapse_button)
        self._paint_icons()

    # ------------------------------------------------------------
    # Behaviour
    # ------------------------------------------------------------
    def _clicked(self, button: QAbstractButton) -> None:
        self.module_selected.emit(button.property("module"))
        self._paint_icons()

    def _toggle_requested(self) -> None:
        self.collapse_requested.emit(not self.collapsed)

    def select(self, key: str) -> None:
        """Summary: Mark a page as the current one (without emitting a signal)."""
        button = self.buttons.get(key)
        if button is not None:
            button.setChecked(True)
            self._paint_icons()

    def set_count(self, key: str, count: int) -> None:
        button = self.buttons.get(key)
        if button is not None:
            button.set_count(count)

    def set_collapsed(self, collapsed: bool) -> None:
        """Summary: Show titles and section headings, or only the icons."""
        if collapsed == self.collapsed:
            return
        self.collapsed = collapsed
        self.setFixedWidth(COLLAPSED_WIDTH if collapsed else EXPANDED_WIDTH)
        self.layout().setContentsMargins(8 if collapsed else 12, 16, 8 if collapsed else 12, 12)
        self.brand.setText("RBI" if collapsed else APPLICATION_SHORT_NAME)
        self.brand_detail.setVisible(not collapsed)
        for heading in self._headings:
            heading.setVisible(not collapsed)
        for button in self.buttons.values():
            button.set_collapsed(collapsed)
        text = "Expand the sidebar" if collapsed else "Collapse the sidebar"
        self.collapse_button.setText("" if collapsed else "Collapse")
        self.collapse_button.setProperty("rail", collapsed)
        self.collapse_button.setToolTip(text)
        self.collapse_button.setAccessibleName(text)
        refresh_style(self.collapse_button)
        self._paint_icons()

    def set_theme(self, theme: str) -> None:
        """Summary: Redraw the icons in the colours of a theme."""
        self._theme = theme if theme in PALETTES else "light"
        self._paint_icons()

    def _paint_icons(self) -> None:
        palette = PALETTES[self._theme]
        for button in self.buttons.values():
            color = palette.sidebar_active_text if button.isChecked() else palette.sidebar_text
            button.setIcon(icon(button.item.icon, color, ICON_SIZE) if button.item.icon else
                           icon("dashboard", color, ICON_SIZE))
        self.collapse_button.setIcon(icon(
            "sidebar_expand" if self.collapsed else "sidebar_collapse", palette.sidebar_heading,
            ICON_SIZE))
