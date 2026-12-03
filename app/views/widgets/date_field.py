"""A date input that can be typed into or picked from a calendar.

Detailed:
    The field is a line edit holding YYYY-MM-DD, with a calendar button inside
    it. The calendar has its own month and year lists, because a birth date is
    often decades back and stepping month by month would take too long.
"""

from datetime import date

from PySide6.QtCore import QDate, QLocale, QPoint, QRegularExpression, Qt
from PySide6.QtGui import (
    QGuiApplication, QKeyEvent, QPalette, QRegularExpressionValidator,
    QTextCharFormat,
)
from PySide6.QtWidgets import (
    QCalendarWidget, QComboBox, QFrame, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget,
)

from app.views.theme import current_palette, icon

DEFAULT_SIZE = (300, 300)


def parse_date(text: str) -> date | None:
    """Summary: A YYYY-MM-DD date, or None when the text is not a real date."""
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        return None


def _qdate(value: date) -> QDate:
    return QDate(value.year, value.month, value.day)


class CalendarPopup(QFrame):
    """Month and year lists above a calendar; closes when a day is chosen."""

    def __init__(self, parent: QWidget, earliest: date, latest: date) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("popover")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.month = QComboBox()
        self.month.setAccessibleName("Month")
        english = QLocale(QLocale.Language.English)
        for number in range(1, 13):
            self.month.addItem(english.standaloneMonthName(number), number)
        self.year = QComboBox()
        self.year.setAccessibleName("Year")
        for number in range(latest.year, earliest.year - 1, -1):
            self.year.addItem(str(number), number)
        row.addWidget(self.month, 3)
        row.addWidget(self.year, 2)
        layout.addLayout(row)

        self.calendar = QCalendarWidget()
        self.calendar.setLocale(english)
        self.calendar.setNavigationBarVisible(False)  # replaced by the two lists
        self.calendar.setVerticalHeaderFormat(
            QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setDateRange(_qdate(earliest), _qdate(latest))
        self._paint_calendar()
        layout.addWidget(self.calendar)
        self.setMinimumSize(*DEFAULT_SIZE)

        self.month.activated.connect(self._show_month)
        self.year.activated.connect(self._show_month)
        self.calendar.currentPageChanged.connect(self._page_changed)

    def _paint_calendar(self) -> None:
        """Weekends in the ordinary colour (the theme greys the days outside the month)."""
        ordinary = QTextCharFormat()
        ordinary.setForeground(self.palette().brush(QPalette.ColorRole.Text))
        for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.calendar.setWeekdayTextFormat(day, ordinary)

    def show_date(self, value: date) -> None:
        """Summary: Select a day and bring its month into view."""
        self.calendar.setSelectedDate(_qdate(value))
        selected = self.calendar.selectedDate()  # kept within the allowed range
        self.calendar.setCurrentPage(selected.year(), selected.month())
        self._page_changed(selected.year(), selected.month())

    def _show_month(self, _index: int) -> None:
        self.calendar.setCurrentPage(self.year.currentData(), self.month.currentData())

    def _page_changed(self, year: int, month: int) -> None:
        self.month.setCurrentIndex(month - 1)
        self.year.setCurrentIndex(self.year.findData(year))


class DateField(QLineEdit):
    """Type a date as YYYY-MM-DD, or open the calendar (button, F4 or Alt+Down)."""

    def __init__(self, earliest: date, latest: date, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._earliest, self._latest = earliest, latest
        self.popup: CalendarPopup | None = None
        self.setPlaceholderText("YYYY-MM-DD")
        self.setToolTip("Type the date, or choose it from the calendar (F4)")
        self.setValidator(QRegularExpressionValidator(
            QRegularExpression(r"\d{0,4}-?\d{0,2}-?\d{0,2}"), self))
        self.calendar_action = self.addAction(
            icon("calendar", current_palette().muted, 18),
            QLineEdit.ActionPosition.TrailingPosition)
        self.calendar_action.setText("Open calendar")
        self.calendar_action.setToolTip("Open calendar")
        self.calendar_action.triggered.connect(self.open_calendar)

    def value(self) -> date | None:
        """Summary: The date in the field, or None when it is not a real date."""
        return parse_date(self.text())

    def open_calendar(self) -> None:
        """Summary: Show the calendar under the field, at the typed date or today."""
        if self.popup is None:
            self.popup = CalendarPopup(self, self._earliest, self._latest)
            self.popup.calendar.clicked.connect(self._choose)
            self.popup.calendar.activated.connect(self._choose)
        self.popup.show_date(self.value() or self._latest)
        self.popup.adjustSize()
        self.popup.move(self._popup_position())
        self.popup.show()
        self.popup.calendar.setFocus()

    def _popup_position(self) -> QPoint:
        """Under the field, or above it when there is no room; always on the screen."""
        size = self.popup.size()
        below = self.mapToGlobal(QPoint(0, self.height() + 2))
        screen = self.screen() or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = max(area.left(), min(below.x(), area.right() - size.width()))
        y = below.y()
        if y + size.height() > area.bottom():
            y = max(area.top(), self.mapToGlobal(QPoint(0, 0)).y() - size.height() - 2)
        return QPoint(x, y)

    def _choose(self, chosen: QDate) -> None:
        self.setText(chosen.toString("yyyy-MM-dd"))
        self.popup.hide()
        self.setFocus()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        alt_down = (event.key() == Qt.Key.Key_Down
                    and event.modifiers() & Qt.KeyboardModifier.AltModifier)
        if event.key() == Qt.Key.Key_F4 or alt_down:
            self.open_calendar()
            return
        super().keyPressEvent(event)
