"""Segmented controls: two to four choices shown as one joined strip.

Detailed:
    SegmentedSwitch is a small strip of buttons (for example Chart | Table).
    segmented_tabs gives a QTabWidget the same look, so pages that switch whole
    views keep the ordinary tab behaviour and keyboard handling.
"""

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QTabWidget, QWidget


def _position(index: int, count: int) -> str:
    return "first" if index == 0 else "last" if index == count - 1 else "middle"


class SegmentedSwitch(QWidget):
    """One of a few choices; exactly one is always chosen."""

    changed = Signal(int)

    def __init__(self, labels: Sequence[str], accessible_name: str = "",
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setAccessibleName(accessible_name)
        self.buttons: list[QPushButton] = []
        self._group = QButtonGroup(self)
        for index, label in enumerate(labels):
            button = QPushButton(label)
            button.setObjectName("segment")
            button.setProperty("position", _position(index, len(labels)))
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            if accessible_name:
                button.setAccessibleName(f"{accessible_name}: {label}")
            self._group.addButton(button, index)
            self.buttons.append(button)
            layout.addWidget(button)
        self.buttons[0].setChecked(True)
        self._group.idToggled.connect(self._toggled)

    def current(self) -> int:
        return self._group.checkedId()

    def set_current(self, index: int) -> None:
        self.buttons[index].setChecked(True)

    def _toggled(self, index: int, checked: bool) -> None:
        if checked:
            self.changed.emit(index)


def segmented_tabs(tabs: QTabWidget) -> QTabWidget:
    """Summary: Draw a tab widget's tab bar as a segmented control."""
    tabs.setObjectName("segmented")
    tabs.tabBar().setDrawBase(False)
    tabs.tabBar().setExpanding(False)
    tabs.tabBar().setCursor(Qt.CursorShape.PointingHandCursor)
    return tabs
