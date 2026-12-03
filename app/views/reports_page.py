"""Reports: one card per report, each with the formats it can be saved as."""

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from app.models.reports import ReportInfo
from app.views.records_page import MessageLine
from app.views.widgets.info_button import InfoButton

FILE_FILTERS = {"pdf": "PDF document (*.pdf)", "excel": "Excel workbook (*.xlsx)"}
BUTTON_TEXT = {"pdf": "Save as PDF…", "excel": "Save as Excel…"}
CARDS_WIDE = 760  # page width from which the cards sit in two columns
PRIVACY_NOTE = (
    "Every report you save is recorded in the audit trail.\n\nReports contain personal "
    "information: keep the files safe and share them only for official purposes.")


class ReportCard(QFrame):
    """A report's name, one line about it, and its format buttons."""

    export_requested = Signal(str, str)  # report key, "pdf" or "excel"

    def __init__(self, report: ReportInfo) -> None:
        super().__init__()
        self.setObjectName("tile")
        self.report = report
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(4)
        self.title = QLabel(report.title)
        self.title.setObjectName("sectionTitle")
        self.description = QLabel(report.description)
        self.description.setObjectName("muted")
        for label in (self.title, self.description):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(label)
        layout.addStretch(1)
        layout.addSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.buttons: dict[str, QPushButton] = {}
        for fmt in report.formats:
            button = QPushButton(BUTTON_TEXT[fmt])
            button.setAccessibleName(f"{BUTTON_TEXT[fmt].rstrip('…')}: {report.title}")
            button.setProperty("format", fmt)
            button.clicked.connect(self._clicked)
            self.buttons[fmt] = button
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)

    def _clicked(self) -> None:
        self.export_requested.emit(self.report.key, self.sender().property("format"))


class ReportsPage(QWidget):
    """The reports the user may produce, as cards."""

    export_requested = Signal(str, str)  # report key, "pdf" or "excel"

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        self.cards: dict[str, ReportCard] = {}
        self._columns = 2
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 12)
        layout.setSpacing(12)

        top = QHBoxLayout()
        note = QLabel("Saved reports contain personal information.")
        note.setObjectName("muted")
        top.addWidget(note)
        self.info = InfoButton(PRIVACY_NOTE, "reports")
        top.addWidget(self.info)
        top.addStretch(1)
        layout.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("page")
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 8, 0)
        self._grid = QGridLayout()
        self._grid.setSpacing(12)
        body.addLayout(self._grid)
        body.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        self.message_line = MessageLine()
        layout.addWidget(self.message_line)

    # ------------------------------------------------------------
    # Contents
    # ------------------------------------------------------------
    def set_reports(self, reports: Sequence[ReportInfo]) -> None:
        """Summary: Show a card for each report (rebuilt only when the list changed)."""
        if [card.report for card in self.cards.values()] == list(reports):
            return
        for card in self.cards.values():
            self._grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards = {report.key: ReportCard(report) for report in reports}
        for card in self.cards.values():
            card.export_requested.connect(self.export_requested)
        self._place_cards()

    def _place_cards(self) -> None:
        for position, card in enumerate(self.cards.values()):
            self._grid.removeWidget(card)
            self._grid.addWidget(card, position // self._columns, position % self._columns)
        for column in range(2):
            self._grid.setColumnStretch(column, 1 if column < self._columns else 0)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        super().resizeEvent(event)
        columns = 2 if event.size().width() >= CARDS_WIDE else 1
        if columns != self._columns:
            self._columns = columns
            self._place_cards()

    def ask_save_path(self, default_name: str, fmt: str) -> str:
        """Summary: Let the user choose where to save. Returns "" when cancelled."""
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        owner = QApplication.activeModalWidget() or self.window()  # above an open picker
        chosen, _ = QFileDialog.getSaveFileName(
            owner, "Save report", str(Path(folder) / default_name), FILE_FILTERS[fmt])
        return chosen

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()
