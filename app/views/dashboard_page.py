"""Dashboard: four headline figures and four charts; the Administrator also gets "System health"."""

from collections.abc import Sequence

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QPushButton, QScrollArea, QSizePolicy,
    QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from app.models.reports import NO_ZONE, AdminPanel, DashboardKpis
from app.views.records_page import MessageLine
from app.views.widgets.record_table import Column, RecordTable
from app.views.widgets.segmented import SegmentedSwitch, segmented_tabs

CHART_ASPECT = 3.6 / 6.4
CHART_MINIMUM_WIDTH = 360
TILES_WIDE = 760     # page width from which the figures use 4 columns ...
CHARTS_WIDE = 880    # ... and the charts 2 (two charts need about 840 px)
HEALTH_TAB = 1

EVENT_COLUMNS = (
    Column("When", lambda e: f"{e.created_at:%Y-%m-%d %H:%M}"),
    Column("User", lambda e: e.username),
    Column("Action", lambda e: e.action),
    Column("Description", lambda e: e.description, stretch=True),
)


def _plural(count: int, word: str) -> str:
    return f"{count:,} {word}" if count == 1 else f"{count:,} {word}s"


class KpiTile(QFrame):
    """One big number, its label, and one line that puts it in context."""

    def __init__(self, label: str) -> None:
        super().__init__()
        self.setObjectName("tile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(2)
        self.caption = QLabel(label)
        self.caption.setObjectName("tileLabel")
        self.value = QLabel("—")
        self.value.setObjectName("tileValue")
        self.detail = QLabel("")
        self.detail.setObjectName("caption")
        for part in (self.caption, self.value, self.detail):
            part.setWordWrap(True)
            layout.addWidget(part)
        layout.addStretch(1)

    def set_value(self, text: str, detail: str = "") -> None:
        self.value.setText(text)
        self.detail.setText(detail)


class _ChartPicture(QLabel):
    """Shows a PNG scaled to the available width, keeping its proportions."""

    def __init__(self) -> None:
        super().__init__()
        self._source = QPixmap()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(QSize(CHART_MINIMUM_WIDTH, int(CHART_MINIMUM_WIDTH * CHART_ASPECT)))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_png(self, data: bytes) -> None:
        self._source = QPixmap()
        self._source.loadFromData(data, "PNG")
        self._rescale()

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt's name)
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return int(width * CHART_ASPECT)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._rescale()

    def _rescale(self) -> None:
        if self._source.isNull() or self.width() < 10:
            return
        self.setPixmap(self._source.scaled(
            self.width(), int(self.width() * CHART_ASPECT),
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))


class ChartCard(QFrame):
    """A titled chart with a Chart | Table switch for the numbers behind it."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.setObjectName("tile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        top = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(0)
        self.title = QLabel(title)
        self.title.setObjectName("sectionTitle")
        self.summary = QLabel("")
        self.summary.setObjectName("caption")
        for part in (self.title, self.summary):
            part.setWordWrap(True)
            heading.addWidget(part)
        top.addLayout(heading, 1)
        self.view = SegmentedSwitch(("Chart", "Table"), f"Show {title.lower()} as")
        self.view.changed.connect(self._switched)
        top.addWidget(self.view, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)
        self.stack = QStackedWidget()
        self.picture = _ChartPicture()
        self.table = QTableWidget()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.stack.addWidget(self.picture)
        self.stack.addWidget(self.table)
        layout.addWidget(self.stack, 1)

    def set_chart(self, png: bytes, headers: Sequence[str], rows: Sequence[Sequence[object]]) -> None:
        """Summary: Show the picture and fill the table with the numbers behind it."""
        self.picture.set_png(png)
        self.table.clear()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(list(headers))
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                item = QTableWidgetItem(f"{value:,}" if isinstance(value, int) else str(value))
                if isinstance(value, int):
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(r, c, item)

    def _switched(self, index: int) -> None:
        self.stack.setCurrentWidget(self.table if index else self.picture)


class DashboardPage(QWidget):
    """The first screen after sign-in."""

    reload_requested = Signal()

    # Four headline figures; the rest appear as the line under a tile or a chart title.
    KPI_LABELS = (
        ("total_residents", "Residents"), ("total_households", "Households"),
        ("senior_count", "Seniors (60 and over)"),
        ("pending_registrations", "Registrations waiting"),
    )
    CHARTS = (
        ("pyramid", "Population by age and sex"), ("zones", "Residents per zone"),
        ("civil", "Civil status"), ("months", "Registered per month"),
    )
    ADMIN_LABELS = (
        ("active_users", "Active accounts"), ("failed_logins_24h", "Failed sign-ins"),
        ("direct_changes_24h", "Changes outside the app"), ("last_backup", "Last backup"),
    )

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 14, 22, 12)
        outer.setSpacing(8)

        top = QHBoxLayout()
        self.updated = QLabel("")
        self.updated.setObjectName("muted")
        top.addWidget(self.updated, 1)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setToolTip("Read the figures again")
        self.refresh_button.clicked.connect(self.reload_requested)
        top.addWidget(self.refresh_button)
        outer.addLayout(top)

        self.tabs = segmented_tabs(QTabWidget())
        outer.addWidget(self.tabs, 1)
        self._build_overview()
        self._build_health()
        self.set_admin(None)

        self.message_line = MessageLine()
        outer.addWidget(self.message_line)

    def _scrolling_tab(self, title: str) -> tuple[QScrollArea, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("page")
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 12, 8, 0)
        body.setSpacing(12)
        scroll.setWidget(content)
        self.tabs.addTab(scroll, title)
        return scroll, body

    def _build_overview(self) -> None:
        _scroll, body = self._scrolling_tab("Overview")
        self._tile_grid = QGridLayout()
        self._tile_grid.setSpacing(12)
        self.tiles: dict[str, KpiTile] = {key: KpiTile(label) for key, label in self.KPI_LABELS}
        body.addLayout(self._tile_grid)

        self._chart_grid = QGridLayout()
        self._chart_grid.setSpacing(12)
        self.charts: dict[str, ChartCard] = {key: ChartCard(title) for key, title in self.CHARTS}
        body.addLayout(self._chart_grid)
        body.addStretch(1)
        self._columns: tuple[int, int] | None = None
        self._arrange(4, 2)

    def _build_health(self) -> None:
        self.admin_box, body = self._scrolling_tab("System health")
        self._health_grid = QGridLayout()
        self._health_grid.setSpacing(12)
        self.admin_tiles: dict[str, KpiTile] = {
            key: KpiTile(label) for key, label in self.ADMIN_LABELS}
        body.addLayout(self._health_grid)
        heading = QLabel("Latest audit entries")
        heading.setObjectName("sectionTitle")
        body.addWidget(heading)
        self.events = RecordTable(EVENT_COLUMNS)
        self.events.empty.describe("No audit entries yet")
        self.events.setMinimumHeight(240)
        body.addWidget(self.events, 1)

    # ------------------------------------------------------------
    # Layout that follows the width
    # ------------------------------------------------------------
    def _arrange(self, tile_columns: int, chart_columns: int) -> None:
        """Summary: Lay the figures and charts out in the given number of columns."""
        if self._columns == (tile_columns, chart_columns):
            return
        self._columns = (tile_columns, chart_columns)
        for grid, widgets, columns in (
            (self._tile_grid, list(self.tiles.values()), tile_columns),
            (self._chart_grid, list(self.charts.values()), chart_columns),
        ):
            self._fill(grid, widgets, columns)

    @staticmethod
    def _fill(grid: QGridLayout, widgets: list, columns: int) -> None:
        for widget in widgets:
            grid.removeWidget(widget)
        for position, widget in enumerate(widgets):
            grid.addWidget(widget, position // columns, position % columns)
        for column in range(max(columns, grid.columnCount())):
            grid.setColumnStretch(column, 1 if column < columns else 0)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        super().resizeEvent(event)
        width = event.size().width()
        tile_columns = 4 if width >= TILES_WIDE else 2
        self._arrange(tile_columns, 2 if width >= CHARTS_WIDE else 1)
        if hasattr(self, "_health_grid"):
            self._fill(self._health_grid, list(self.admin_tiles.values()), tile_columns)

    # ------------------------------------------------------------
    # Showing data
    # ------------------------------------------------------------
    def set_kpis(self, kpis: DashboardKpis) -> None:
        total = kpis.total_residents
        share = 0 if total == 0 else round(100 * kpis.senior_count / total)
        self.tiles["total_residents"].set_value(
            f"{total:,}", f"{kpis.male_count:,} male · {kpis.female_count:,} female")
        self.tiles["total_households"].set_value(
            f"{kpis.total_households:,}",
            f"{kpis.average_household_size:.1f} residents per household")
        self.tiles["senior_count"].set_value(
            f"{kpis.senior_count:,}", f"{share}% of residents")
        self.tiles["pending_registrations"].set_value(
            f"{kpis.pending_registrations:,}",
            "Waiting for review" if kpis.pending_registrations else "Nothing to review")
        self.charts["pyramid"].summary.setText(
            f"{kpis.minor_count:,} under 18 · {kpis.voting_age_count:,} aged 18 and over")
        self.charts["civil"].summary.setText(f"{total:,} residents")
        self.charts["months"].summary.setText(f"{kpis.new_this_month:,} added this month")

    def set_chart(self, key: str, png: bytes, headers: Sequence[str],
                  rows: Sequence[Sequence[object]]) -> None:
        self.charts[key].set_chart(png, headers, rows)
        if key == "zones":
            named = sum(1 for row in rows if row[0] != NO_ZONE)
            self.charts[key].summary.setText(_plural(named, "zone"))

    def set_admin(self, admin: AdminPanel | None) -> None:
        """Summary: Offer the System health tab, or only the overview when admin is None."""
        self.tabs.setTabVisible(HEALTH_TAB, admin is not None)
        self.tabs.tabBar().setVisible(admin is not None)  # one tab needs no switch
        if admin is None:
            self.tabs.setCurrentIndex(0)
            return
        last = admin.last_backup
        self.admin_tiles["active_users"].set_value(f"{admin.active_users:,}", "Can sign in now")
        self.admin_tiles["failed_logins_24h"].set_value(
            f"{admin.failed_logins_24h:,}", "In the last 24 hours")
        self.admin_tiles["direct_changes_24h"].set_value(
            f"{admin.direct_changes_24h:,}", "Made directly in the database, last 24 hours")
        self.admin_tiles["last_backup"].set_value(
            "never" if last is None else f"{last:%Y-%m-%d}",
            "Back up under Backup & restore" if last is None else f"at {last:%H:%M}")
        self.events.set_rows(admin.recent_events)

    def set_updated(self, text: str) -> None:
        self.updated.setText(text)

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()
