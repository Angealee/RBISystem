"""Reports: choose a report, then save it as PDF or Excel."""

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QVBoxLayout, QWidget,
)

from app.models.reports import ReportInfo
from app.views.records_page import MessageLine

FILE_FILTERS = {"pdf": "PDF document (*.pdf)", "excel": "Excel workbook (*.xlsx)"}


class ReportsPage(QWidget):
    """The list of reports and the buttons that produce them."""

    selection_changed = Signal()
    export_requested = Signal(str)            # "pdf" or "excel"
    resident_search_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        self._reports: tuple[ReportInfo, ...] = ()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 12)
        layout.setSpacing(16)

        self.list = QListWidget()
        self.list.setMinimumWidth(260)
        self.list.setMaximumWidth(320)
        self.list.currentRowChanged.connect(self.selection_changed)
        layout.addWidget(self.list)

        right = QVBoxLayout()
        right.setSpacing(8)
        self.title = QLabel("")
        self.title.setObjectName("sectionTitle")
        self.description = QLabel("")
        self.description.setObjectName("muted")
        self.description.setWordWrap(True)
        right.addWidget(self.title)
        right.addWidget(self.description)

        self.resident_box = QFrame()
        resident_layout = QVBoxLayout(self.resident_box)
        resident_layout.setContentsMargins(0, 6, 0, 0)
        resident_layout.addWidget(QLabel("Resident"))
        search_row = QHBoxLayout()
        self.resident_search = QLineEdit()
        self.resident_search.setPlaceholderText("Type a name or household number, then press Enter")
        self.resident_search.returnPressed.connect(self._search_residents)
        search_row.addWidget(self.resident_search, 1)
        self.resident_search_button = QPushButton("Search")
        self.resident_search_button.clicked.connect(self._search_residents)
        search_row.addWidget(self.resident_search_button)
        resident_layout.addLayout(search_row)
        self.resident_choice = QComboBox()
        resident_layout.addWidget(self.resident_choice)
        self.resident_box.hide()
        right.addWidget(self.resident_box)

        buttons = QHBoxLayout()
        self.pdf_button = QPushButton("Save as PDF…")
        self.pdf_button.setObjectName("primary")
        self.pdf_button.clicked.connect(self._pdf)
        self.excel_button = QPushButton("Save as Excel…")
        self.excel_button.clicked.connect(self._excel)
        buttons.addWidget(self.pdf_button)
        buttons.addWidget(self.excel_button)
        buttons.addStretch(1)
        right.addLayout(buttons)

        self.note = QLabel(
            "Every report you save is recorded in the audit trail. Reports contain personal "
            "information: keep the files safe and share them only for official purposes.")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        right.addWidget(self.note)
        self.message_line = MessageLine()
        right.addWidget(self.message_line)
        right.addStretch(1)
        layout.addLayout(right, 1)
        self.set_formats((), False)

    # ------------------------------------------------------------
    # Contents
    # ------------------------------------------------------------
    def set_reports(self, reports: Sequence[ReportInfo]) -> None:
        """Summary: Fill the list, keeping the selected report when it is still offered."""
        previous = self.selected_key()
        self._reports = tuple(reports)
        self.list.blockSignals(True)
        self.list.clear()
        for report in self._reports:
            self.list.addItem(QListWidgetItem(report.title))
        self.list.blockSignals(False)
        keys = [report.key for report in self._reports]
        if self._reports:
            self.list.setCurrentRow(keys.index(previous) if previous in keys else 0)
        else:
            self.selection_changed.emit()

    def selected(self) -> ReportInfo | None:
        row = self.list.currentRow()
        return self._reports[row] if 0 <= row < len(self._reports) else None

    def selected_key(self) -> str | None:
        report = self.selected()
        return None if report is None else report.key

    def show_selected(self) -> None:
        """Summary: Show the title and description of the selected report."""
        report = self.selected()
        self.title.setText("" if report is None else report.title)
        self.description.setText("" if report is None else report.description)

    def set_formats(self, formats: Sequence[str], needs_resident: bool) -> None:
        """Summary: Enable the buttons the selected report offers."""
        self.pdf_button.setEnabled("pdf" in formats)
        self.excel_button.setEnabled("excel" in formats)
        self.pdf_button.setVisible("pdf" in formats or not formats)
        self.excel_button.setVisible("excel" in formats or not formats)
        self.resident_box.setVisible(needs_resident)

    def set_residents(self, choices: Sequence[tuple[int, str]]) -> None:
        self.resident_choice.clear()
        for resident_id, label in choices:
            self.resident_choice.addItem(label, resident_id)

    def chosen_resident_id(self) -> int | None:
        return self.resident_choice.currentData()

    # ------------------------------------------------------------
    # Requests
    # ------------------------------------------------------------
    def _search_residents(self) -> None:
        self.resident_search_requested.emit(self.resident_search.text())

    def _pdf(self) -> None:
        self.export_requested.emit("pdf")

    def _excel(self) -> None:
        self.export_requested.emit("excel")

    def ask_save_path(self, default_name: str, fmt: str) -> str:
        """Summary: Let the user choose where to save. Returns "" when cancelled."""
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        chosen, _ = QFileDialog.getSaveFileName(
            self.window(), "Save report", str(Path(folder) / default_name), FILE_FILTERS[fmt])
        return chosen

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()
