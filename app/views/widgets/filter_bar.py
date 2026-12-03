"""Search, a "Filters" panel, and chips for what is filtered.

Detailed:
    Only the search box and one "Filters" button are visible. The filter inputs
    live in a popover; every filter that is set shows as a chip that removes it
    ("Zone 1 ×"), with "Clear all". A screen with a single filter shows it
    directly instead. The inputs are the page's own widgets, so the page keeps
    reading them exactly as before.
"""

from collections.abc import Sequence

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QWidget,
)


def _is_set(widget: QWidget) -> bool:
    if isinstance(widget, QComboBox):
        return widget.currentIndex() > 0
    if isinstance(widget, QDateEdit):
        return widget.date() != widget.minimumDate()
    return bool(widget.text().strip())


def _describe(label: str, widget: QWidget) -> str:
    if isinstance(widget, QComboBox):
        return widget.currentText()
    if isinstance(widget, QDateEdit):
        return f"{label} {widget.date().toString('yyyy-MM-dd')}"
    return f"{label}: {widget.text().strip()}"


def _reset(widget: QWidget) -> None:
    if isinstance(widget, QComboBox):
        widget.setCurrentIndex(0)
    elif isinstance(widget, QDateEdit):
        widget.setDate(widget.minimumDate())
    else:
        widget.clear()


class FilterBar(QWidget):
    """The row above a list."""

    clear_requested = Signal()  # "Clear all"; the page resets its inputs in one go

    def __init__(
        self, search: QLineEdit, filters: Sequence[tuple[str, QWidget]],
        trailing: QWidget | None = None,
    ) -> None:
        super().__init__()
        self._filters = list(filters)
        self._labels: dict[QWidget, QLabel] = {}
        self._available = {widget: True for _, widget in self._filters}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(search, 1)
        self.inline = len(self._filters) == 1
        self.button: QPushButton | None = None
        self.popover: QFrame | None = None
        if self.inline:
            widget = self._filters[0][1]
            widget.setAccessibleName(self._filters[0][0])
            row.addWidget(widget)
        elif self._filters:
            self.button = QPushButton("Filters")
            self.button.setToolTip("Choose what to show")
            self.button.clicked.connect(self.toggle)
            row.addWidget(self.button)
            self.popover = QFrame(self, Qt.WindowType.Popup)
            self.popover.setObjectName("popover")
            # The click that closes the panel must not reopen it through the button.
            self.popover.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
            grid = QGridLayout(self.popover)
            grid.setContentsMargins(16, 16, 16, 16)
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(8)
            for position, (label, widget) in enumerate(self._filters):
                title = QLabel(label)
                title.setBuddy(widget)
                widget.setMinimumWidth(220)
                grid.addWidget(title, position, 0)
                grid.addWidget(widget, position, 1)
                self._labels[widget] = title
        if trailing is not None:
            row.addSpacing(8)
            row.addWidget(trailing)
        layout.addLayout(row)

        self.chip_area = QWidget()
        self.chip_row = QHBoxLayout(self.chip_area)
        self.chip_row.setContentsMargins(0, 0, 0, 0)
        self.chip_row.setSpacing(6)
        self.chip_row.addStretch(1)
        self.chips: list[QPushButton] = []
        self.clear_button = QPushButton("Clear all")
        self.clear_button.setObjectName("link")
        self.clear_button.clicked.connect(self.clear_requested)
        self.chip_row.insertWidget(0, self.clear_button)
        layout.addWidget(self.chip_area)

        for _, widget in self._filters:
            if isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(self.refresh)
            elif isinstance(widget, QDateEdit):
                widget.dateChanged.connect(self.refresh)
            else:
                widget.textChanged.connect(self.refresh)
        self.refresh()

    def toggle(self) -> None:
        """Summary: Open or close the filter panel below its button."""
        if self.popover.isVisible():
            self.popover.hide()
            return
        self.popover.adjustSize()
        corner = self.button.mapToGlobal(QPoint(self.button.width(), self.button.height() + 4))
        self.popover.move(corner.x() - self.popover.width(), corner.y())
        self.popover.show()

    def set_available(self, widget: QWidget, available: bool) -> None:
        """Summary: Offer or withdraw one filter (for example the user name)."""
        self._available[widget] = available
        widget.setVisible(available)
        if widget in self._labels:
            self._labels[widget].setVisible(available)
        self.refresh()

    def active(self) -> list[tuple[str, QWidget]]:
        """Summary: The filters that are set, as (chip text, widget)."""
        return [(_describe(label, widget), widget) for label, widget in self._filters
                if self._available[widget] and _is_set(widget)]

    def refresh(self, *_) -> None:
        """Summary: Rebuild the chips and the count on the Filters button."""
        for chip in self.chips:
            chip.hide()
            self.chip_row.removeWidget(chip)
            chip.deleteLater()
        self.chips = []
        chosen = [] if self.inline else self.active()
        for position, (text, widget) in enumerate(chosen):
            chip = QPushButton(f"{text}  ×")
            chip.setObjectName("chip")
            chip.setToolTip(f"Remove filter: {text}")
            chip.setAccessibleName(f"Remove filter {text}")
            chip.filter_widget = widget
            chip.clicked.connect(self._remove_chip)
            self.chip_row.insertWidget(position, chip)
            self.chips.append(chip)
        self.clear_button.setVisible(len(chosen) > 1)
        self.chip_row.removeWidget(self.clear_button)
        self.chip_row.insertWidget(len(self.chips), self.clear_button)
        self.chip_area.setVisible(bool(chosen))
        if self.button is not None:
            self.button.setText(f"Filters ({len(chosen)})" if chosen else "Filters")

    def _remove_chip(self) -> None:
        _reset(self.sender().filter_widget)

    def reset_quietly(self) -> None:
        """Summary: Empty every filter without announcing each change.

        A filter shown directly in the row (a screen with only one) is left
        alone: it chooses the view rather than narrowing it.
        """
        if not self.inline:
            for _, widget in self._filters:
                widget.blockSignals(True)
                _reset(widget)
                widget.blockSignals(False)
        self.refresh()
