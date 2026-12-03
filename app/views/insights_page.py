"""Algorithm Insights: the project's own data structures and algorithms at work."""

from collections.abc import Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QTabWidget,
    QVBoxLayout, QWidget,
)

from app.algorithms.benchmark import BenchmarkRow, DuplicateReport
from app.views.records_page import MessageLine
from app.views.widgets.info_button import InfoButton
from app.views.widgets.record_table import Column, RecordTable
from app.views.widgets.segmented import segmented_tabs

HONEST_NOTE = (
    "In production the database's indexes do this work. These algorithms run on a copy of "
    "the records held in memory, to show how they behave. Comparison counts are exact; "
    "times depend on this computer."
)


def format_time(microseconds: float) -> str:
    """Summary: Microseconds below a millisecond, milliseconds above it."""
    if microseconds < 1000:
        return f"{microseconds:,.1f} µs"
    return f"{microseconds / 1000:,.2f} ms"


ROW_COLUMNS = (
    Column("Algorithm", lambda r: r.algorithm, stretch=True),
    Column("Complexity", lambda r: r.complexity),
    Column("Comparisons", lambda r: "—" if r.comparisons is None else f"{r.comparisons:,}",
           numeric=True),
    Column("Time", lambda r: format_time(r.microseconds), numeric=True),
    Column("Result", lambda r: r.result, stretch=True),
)
PAIR_COLUMNS = (
    Column("Resident", lambda p: p.first, stretch=True),
    Column("Possibly the same as", lambda p: p.second, stretch=True),
    Column("Letters apart", lambda p: p.distance, numeric=True),
    Column("Born", lambda p: p.born),
)


class _Pair:
    """A near-duplicate pair, formatted for the table."""

    def __init__(self, first: object, second: object, distance: int) -> None:
        self.first = f"{first.last_name}, {first.first_name}  ({first.household_number})"
        self.second = f"{second.last_name}, {second.first_name}  ({second.household_number})"
        self.distance = distance
        self.born = first.date_of_birth


def _intro(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("muted")
    label.setWordWrap(True)
    return label


def _one_line(line: str, details: str, subject: str) -> tuple[QHBoxLayout, InfoButton]:
    """A short sentence with the full explanation behind an "i" button."""
    row = QHBoxLayout()
    label = _intro(line)
    label.setWordWrap(False)
    row.addWidget(label)
    info = InfoButton(details, subject)
    row.addWidget(info)
    row.addStretch(1)
    return row, info


class _Tab(QWidget):
    """A tab: one line about it, a line of controls and a result area."""

    def __init__(self, line: str, explanation: str) -> None:
        super().__init__()
        self.setObjectName("page")
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 12, 0, 0)
        self.layout_.setSpacing(8)
        intro, self.info = _one_line(line, explanation, line.rstrip(".").lower())
        self.layout_.addLayout(intro)
        self.controls = QHBoxLayout()
        self.layout_.addLayout(self.controls)

    def finish(self) -> None:
        """Summary: Close the controls row with a stretch."""
        self.controls.addStretch()


class _TableTab(_Tab):
    """A tab whose result is a table of algorithm rows."""

    def __init__(self, line: str, explanation: str) -> None:
        super().__init__(line, explanation)
        self.table = RecordTable(ROW_COLUMNS)
        self.layout_.addWidget(self.table, 1)

    def show_rows(self, rows: Sequence[BenchmarkRow]) -> None:
        self.table.set_rows(rows)


class InsightsPage(QWidget):
    """Search, sorting, quick find, coverage, duplicates, and the queue/stack in use."""

    reload_requested = Signal()
    search_requested = Signal(str)
    sort_requested = Signal(str, int)
    find_requested = Signal(str)
    coverage_requested = Signal(int)
    duplicates_requested = Signal()
    queue_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 12)
        layout.setSpacing(6)

        top = QHBoxLayout()
        self.summary = _intro("Loading…")
        self.summary.setWordWrap(False)
        top.addWidget(self.summary)
        self.info = InfoButton(HONEST_NOTE, "these measurements")
        top.addWidget(self.info)
        top.addStretch(1)
        self.reload_button = QPushButton("Reload data")
        self.reload_button.clicked.connect(self.reload_requested)
        top.addWidget(self.reload_button)
        layout.addLayout(top)

        self.tabs = segmented_tabs(QTabWidget())
        layout.addWidget(self.tabs, 1)
        self._build_search()
        self._build_sorting()
        self._build_find()
        self._build_coverage()
        self._build_duplicates()
        self._build_queue()
        self.message_line = MessageLine()
        layout.addWidget(self.message_line)

    # ------------------------------------------------------------
    # Tabs
    # ------------------------------------------------------------
    def _build_search(self) -> None:
        self.search_tab = _TableTab(
            "Find a surname three ways.",
            "Find a surname three ways. Linear search looks at every resident. Binary search "
            "needs the list sorted first, then halves the range. A hash table jumps straight "
            "to the exact surname. Setup rows show the one-time cost of preparing each.")
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Surname or the start of one, for example san")
        self.search_input.returnPressed.connect(self._run_search)
        run = QPushButton("Run search")
        run.setObjectName("primary")
        run.clicked.connect(self._run_search)
        self.search_tab.controls.addWidget(self.search_input, 1)
        self.search_tab.controls.addWidget(run)
        self.tabs.addTab(self.search_tab, "Search")

    def _build_sorting(self) -> None:
        self.sort_tab = _TableTab(
            "Sort one list three ways.",
            "Sort the same list with merge sort (stable), quick sort (three-way, not stable) "
            "and Python's built-in sorted(). Each result says whether it matches sorted().")
        self.sort_what = QComboBox()
        self.sort_size = QComboBox()
        self.sort_button = QPushButton("Run sort")
        self.sort_button.setObjectName("primary")
        self.sort_button.clicked.connect(self._run_sort)
        for widget in (self.sort_what, self.sort_size, self.sort_button):
            self.sort_tab.controls.addWidget(widget)
        self.sort_tab.finish()
        self.tabs.addTab(self.sort_tab, "Sorting")

    def _build_find(self) -> None:
        self.find_tab = _TableTab(
            "Find one record by id or household number.",
            "Quick find: type a resident id (for example 42) or a household number "
            "(for example HH-0001). A hash table finds it in a few steps; a plain scan "
            "walks the list from the start.")
        self.find_input = QLineEdit()
        self.find_input.setPlaceholderText("Resident id or household number")
        self.find_input.returnPressed.connect(self._run_find)
        run = QPushButton("Find")
        run.setObjectName("primary")
        run.clicked.connect(self._run_find)
        self.find_tab.controls.addWidget(self.find_input, 1)
        self.find_tab.controls.addWidget(run)
        self.find_result = QLabel()
        self.find_result.setWordWrap(True)
        self.find_tab.layout_.insertWidget(2, self.find_result)
        self.hash_stats = QPlainTextEdit()
        self.hash_stats.setReadOnly(True)
        self.hash_stats.setMaximumHeight(120)
        self.find_tab.layout_.addWidget(self.hash_stats)
        self.tabs.addTab(self.find_tab, "Quick find")

    def _build_coverage(self) -> None:
        self.coverage_tab = _Tab(
            "See which zones connect through shared streets.",
            "A graph joins each zone to the streets its households live on, so two zones are "
            "connected through a street they share. Breadth-first search lists what can be "
            "reached after 0, 1, 2 ... steps from the chosen zone.")
        self.coverage_zone = QComboBox()
        self.coverage_zone.setMinimumWidth(240)
        self.coverage_button = QPushButton("Show coverage")
        self.coverage_button.setObjectName("primary")
        self.coverage_button.clicked.connect(self._run_coverage)
        self.coverage_tab.controls.addWidget(self.coverage_zone)
        self.coverage_tab.controls.addWidget(self.coverage_button)
        self.coverage_tab.finish()
        self.coverage_output = QPlainTextEdit()
        self.coverage_output.setReadOnly(True)
        self.coverage_tab.layout_.addWidget(self.coverage_output, 1)
        self.tabs.addTab(self.coverage_tab, "Coverage")

    def _build_duplicates(self) -> None:
        self.duplicates_tab = _Tab(
            "Look for the same person entered twice.",
            "Exact duplicates are found with a Set of identity keys (one pass). Similar names "
            "are found by grouping people born on the same date, then comparing names with "
            "Levenshtein distance (one or two letters apart).")
        self.duplicates_button = QPushButton("Scan for duplicates")
        self.duplicates_button.setObjectName("primary")
        self.duplicates_button.clicked.connect(self.duplicates_requested)
        self.duplicates_tab.controls.addWidget(self.duplicates_button)
        self.duplicates_tab.finish()
        self.duplicate_summary = QLabel()
        self.duplicate_summary.setWordWrap(True)
        self.duplicates_tab.layout_.addWidget(self.duplicate_summary)
        self.pairs = RecordTable(PAIR_COLUMNS)
        self.duplicates_tab.layout_.addWidget(self.pairs, 1)
        self.tabs.addTab(self.duplicates_tab, "Duplicates")

    def _build_queue(self) -> None:
        self.queue_tab = _Tab(
            "A queue and two stacks in use.",
            "Two simple structures in use. The registration queue is first in, first out: "
            "the oldest request is at the front. Back and Forward in the header use two "
            "stacks: last in, first out.")
        self.queue_button = QPushButton("Refresh")
        self.queue_button.clicked.connect(self.queue_requested)
        self.queue_tab.controls.addWidget(self.queue_button)
        self.queue_tab.finish()
        boxes = QHBoxLayout()
        for title, attribute in (("Registration queue (front first)", "queue_output"),
                                 ("Navigation history (stacks)", "history_output")):
            column = QVBoxLayout()
            column.addWidget(QLabel(title))
            box = QPlainTextEdit()
            box.setReadOnly(True)
            setattr(self, attribute, box)
            column.addWidget(box, 1)
            boxes.addLayout(column, 1)
        self.queue_tab.layout_.addLayout(boxes, 1)
        self.tabs.addTab(self.queue_tab, "Queue and history")

    # ------------------------------------------------------------
    # Requests
    # ------------------------------------------------------------
    def _run_search(self) -> None:
        self.search_requested.emit(self.search_input.text())

    def _run_sort(self) -> None:
        self.sort_requested.emit(self.sort_what.currentData(), self.sort_size.currentData())

    def _run_find(self) -> None:
        self.find_requested.emit(self.find_input.text())

    def _run_coverage(self) -> None:
        zone = self.coverage_zone.currentData()
        if zone is not None:
            self.coverage_requested.emit(zone)

    # ------------------------------------------------------------
    # Showing results
    # ------------------------------------------------------------
    def set_summary(self, text: str) -> None:
        self.summary.setText(text)

    def set_sort_choices(self, kinds: dict[str, str], sizes: Sequence[int]) -> None:
        self.sort_what.clear()
        for key, label in kinds.items():
            self.sort_what.addItem(label, key)
        self.sort_size.clear()
        for size in sizes:
            self.sort_size.addItem("Everything loaded" if size == 0 else f"First {size:,}", size)

    def set_zones(self, zones: Sequence[tuple[int, str]]) -> None:
        self.coverage_zone.clear()
        for zone_id, name in zones:
            self.coverage_zone.addItem(name, zone_id)

    def show_search(self, rows: Sequence[BenchmarkRow]) -> None:
        self.search_tab.show_rows(rows)

    def show_sort(self, rows: Sequence[BenchmarkRow]) -> None:
        self.sort_tab.show_rows(rows)

    def show_find(self, description: str, rows: Sequence[BenchmarkRow], stats: str) -> None:
        self.find_result.setText(description)
        self.find_tab.show_rows(rows)
        self.hash_stats.setPlainText(stats)

    def show_coverage(self, levels: Sequence[Sequence[str]]) -> None:
        lines = []
        for step, names in enumerate(levels):
            lines.append(f"Step {step}" + ("  (the starting zone)" if step == 0 else ""))
            lines.extend(f"    {name}" for name in names)
        self.coverage_output.setPlainText("\n".join(lines) or "That zone has no households yet.")

    def show_duplicates(self, report: DuplicateReport) -> None:
        self.duplicate_summary.setText(
            f"Checked {report.checked:,} residents.  Exact duplicates (Set): "
            f"{report.exact_groups:,} groups in {format_time(report.exact_microseconds)}.  "
            f"Similar names (Levenshtein): {report.near_total:,} pairs after "
            f"{report.near_comparisons:,} comparisons in {format_time(report.near_microseconds)}.")
        self.pairs.set_rows([_Pair(*pair) for pair in report.near_pairs])

    def show_queue(self, queue_lines: Sequence[str], history_lines: Sequence[str]) -> None:
        self.queue_output.setPlainText("\n".join(queue_lines) or "Nothing is waiting.")
        self.history_output.setPlainText("\n".join(history_lines))

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()
