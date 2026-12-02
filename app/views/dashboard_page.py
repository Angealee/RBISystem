"""Dashboard: key figures, four charts and (for the Administrator) a monitoring panel."""

from collections.abc import Sequence

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit, QPushButton, QScrollArea,
    QSizePolicy, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.models.reports import AdminPanel, DashboardKpis
from app.views.records_page import MessageLine

CHART_ASPECT = 3.6 / 6.4
CHART_MINIMUM_WIDTH = 360
TILES_WIDE = 760     # page width from which the figures use 4 columns ...
CHARTS_WIDE = 880    # ... and the charts 2 (two charts need about 840 px)


class KpiTile(QFrame):
    """One big number with its label."""

    def __init__(self, label: str) -> None:
        super().__init__()
        self.setObjectName("tile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(0)
        self.value = QLabel("—")
        self.value.setObjectName("tileValue")
        self.caption = QLabel(label)
        self.caption.setObjectName("tileLabel")
        layout.addWidget(self.value)
        layout.addWidget(self.caption)

    def set_value(self, text: str) -> None:
        self.value.setText(text)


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
    """A titled chart that can be switched to a table of the same numbers."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.setObjectName("tile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        top = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setObjectName("sectionTitle")
        top.addWidget(self.title, 1)
        self.toggle = QPushButton("Show numbers")
        self.toggle.setObjectName("small")
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(self._toggled)
        top.addWidget(self.toggle)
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

    def _toggled(self, showing_numbers: bool) -> None:
        self.stack.setCurrentWidget(self.table if showing_numbers else self.picture)
        self.toggle.setText("Show chart" if showing_numbers else "Show numbers")


class DashboardPage(QWidget):
    """The first screen after sign-in."""

    reload_requested = Signal()

    KPI_LABELS = (
        ("total_residents", "Residents"), ("total_households", "Households"),
        ("average_household_size", "Average household size"),
        ("senior_count", "Seniors (60 and over)"),
        ("minor_count", "Minors (under 18)"), ("voting_age_count", "Aged 18 and over"),
        ("new_this_month", "Added this month"),
        ("pending_registrations", "Registrations waiting"),
    )
    CHARTS = (
        ("pyramid", "Population by age and sex"), ("zones", "Residents per zone"),
        ("civil", "Civil status"), ("months", "Registered per month"),
    )
    ADMIN_LABELS = (
        ("active_users", "Active accounts"), ("failed_logins_24h", "Failed sign-ins (24 h)"),
        ("direct_changes_24h", "Changes outside the app (24 h)"), ("last_backup", "Last backup"),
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
        self.refresh_button.clicked.connect(self.reload_requested)
        top.addWidget(self.refresh_button)
        outer.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("page")
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(0, 0, 8, 0)
        self.body.setSpacing(12)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        self._tile_grid = QGridLayout()
        self._tile_grid.setSpacing(10)
        self.tiles: dict[str, KpiTile] = {}
        for key, label in self.KPI_LABELS:
            self.tiles[key] = KpiTile(label)
        self.body.addLayout(self._tile_grid)

        self._chart_grid = QGridLayout()
        self._chart_grid.setSpacing(10)
        self.charts: dict[str, ChartCard] = {}
        for key, title in self.CHARTS:
            self.charts[key] = ChartCard(title)
        self.body.addLayout(self._chart_grid)
        self._columns: tuple[int, int] | None = None
        self._arrange(4, 2)

        self.admin_box = QWidget()
        admin_layout = QVBoxLayout(self.admin_box)
        admin_layout.setContentsMargins(0, 0, 0, 0)
        admin_layout.setSpacing(8)
        heading = QLabel("Administrator")
        heading.setObjectName("sectionTitle")
        admin_layout.addWidget(heading)
        admin_grid = QGridLayout()
        admin_grid.setSpacing(10)
        self.admin_tiles: dict[str, KpiTile] = {}
        for position, (key, label) in enumerate(self.ADMIN_LABELS):
            tile = KpiTile(label)
            self.admin_tiles[key] = tile
            admin_grid.addWidget(tile, 0, position)
        admin_layout.addLayout(admin_grid)
        recent = QLabel("Latest audit entries")
        recent.setObjectName("tileLabel")
        admin_layout.addWidget(recent)
        self.events = QPlainTextEdit()
        self.events.setReadOnly(True)
        self.events.setMinimumHeight(150)
        self.events.setMaximumHeight(190)
        admin_layout.addWidget(self.events)
        self.admin_box.hide()
        self.body.addWidget(self.admin_box)
        self.body.addStretch(1)

        self.message_line = MessageLine()
        outer.addWidget(self.message_line)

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
            for widget in widgets:
                grid.removeWidget(widget)
            for position, widget in enumerate(widgets):
                grid.addWidget(widget, position // columns, position % columns)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        super().resizeEvent(event)
        width = event.size().width()
        self._arrange(4 if width >= TILES_WIDE else 2, 2 if width >= CHARTS_WIDE else 1)

    # ------------------------------------------------------------
    # Showing data
    # ------------------------------------------------------------
    def set_kpis(self, kpis: DashboardKpis) -> None:
        for key, _label in self.KPI_LABELS:
            value = getattr(kpis, key)
            self.tiles[key].set_value(
                f"{value:.2f}" if isinstance(value, float) else f"{value:,}")

    def set_chart(self, key: str, png: bytes, headers: Sequence[str],
                  rows: Sequence[Sequence[object]]) -> None:
        self.charts[key].set_chart(png, headers, rows)

    def set_admin(self, admin: AdminPanel | None) -> None:
        """Summary: Show the Administrator's panel, or hide it when admin is None."""
        self.admin_box.setVisible(admin is not None)
        if admin is None:
            return
        self.admin_tiles["active_users"].set_value(f"{admin.active_users:,}")
        self.admin_tiles["failed_logins_24h"].set_value(f"{admin.failed_logins_24h:,}")
        self.admin_tiles["direct_changes_24h"].set_value(f"{admin.direct_changes_24h:,}")
        self.admin_tiles["last_backup"].set_value(
            "never" if admin.last_backup is None else f"{admin.last_backup:%Y-%m-%d}")
        self.events.setPlainText("\n".join(
            f"{event.created_at:%Y-%m-%d %H:%M}   {event.username}   {event.action}   "
            f"{event.description}" for event in admin.recent_events))

    def set_updated(self, text: str) -> None:
        self.updated.setText(text)

    def show_error(self, text: str) -> None:
        self.message_line.show_message(text, "error")

    def show_info(self, text: str) -> None:
        self.message_line.show_message(text, "info")

    def clear_message(self) -> None:
        self.message_line.clear_message()
