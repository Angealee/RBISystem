"""The window that chooses whose individual record to save."""

from collections.abc import Sequence

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QLabel, QLineEdit, QListWidget, QListWidgetItem, QWidget

from app.utils.validators import SEARCH_LENGTH
from app.views.widgets.form_dialog import FormDialog

SEARCH_DELAY_MS = 300


class ResidentPickerDialog(FormDialog):
    """Search as you type, pick a resident, save the record as PDF.

    Detailed:
        The first match is picked for you. Enter saves it; the button stays off
        while nothing matches.
    """

    search_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Individual resident record", "Save as PDF…", parent, width=520)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Name or household number")
        self.search.setMaxLength(SEARCH_LENGTH)
        self.search.setClearButtonEnabled(True)
        self.add_row(("Find resident", self.search))
        self.results = QListWidget()
        self.results.setAccessibleName("Matching residents")
        self.results.setMinimumHeight(220)
        self.body.addWidget(self.results, 1)
        self.status = QLabel("")
        self.status.setObjectName("caption")
        self.body.addWidget(self.status)
        self.submit_button.setEnabled(False)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SEARCH_DELAY_MS)
        self._timer.timeout.connect(self._search_now)
        self.search.textChanged.connect(self._typed)
        self.search.returnPressed.connect(self._finish_typing)  # before Enter saves
        self.results.itemDoubleClicked.connect(self._picked)

    def set_residents(self, choices: Sequence[tuple[int, str]]) -> None:
        """Summary: Show the matches, the first one picked."""
        self.results.clear()
        for resident_id, label in choices:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, resident_id)
            self.results.addItem(item)
        if choices:
            self.results.setCurrentRow(0)
        self.status.setText("" if choices else "No resident matches that search.")
        self.submit_button.setEnabled(bool(choices))

    def resident_id(self) -> int | None:
        item = self.results.currentItem()
        return None if item is None else item.data(Qt.ItemDataRole.UserRole)

    def _typed(self) -> None:
        self._timer.start()

    def _search_now(self) -> None:
        self._timer.stop()
        self.search_requested.emit(self.search.text())

    def _finish_typing(self) -> None:
        if self._timer.isActive():
            self._search_now()

    def _picked(self, _item: QListWidgetItem) -> None:
        self.submit_button.click()
