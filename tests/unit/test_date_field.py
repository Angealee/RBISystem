"""The date field: typed or picked from the calendar."""

import datetime

from PySide6.QtCore import QDate

from app.views.widgets.date_field import DateField

EARLIEST = datetime.date(1880, 1, 1)
LATEST = datetime.date(2026, 12, 3)


def test_picking_a_day_fills_the_field(gui):
    field = DateField(EARLIEST, LATEST)
    field.calendar_action.trigger()
    popup = field.popup
    assert popup.isVisible() and popup.calendar.selectedDate() == QDate(2026, 12, 3)
    popup.year.setCurrentIndex(popup.year.findData(1962))
    popup.month.setCurrentIndex(2)
    popup.month.activated.emit(2)
    assert (popup.calendar.yearShown(), popup.calendar.monthShown()) == (1962, 3)
    popup.calendar.clicked.emit(QDate(1962, 3, 9))
    assert field.text() == "1962-03-09" and field.value() == datetime.date(1962, 3, 9)
    assert not popup.isVisible()


def test_the_calendar_opens_at_the_typed_date_and_stays_in_range(gui):
    field = DateField(EARLIEST, LATEST)
    field.setText("1990-05-17")
    field.open_calendar()
    assert field.popup.calendar.selectedDate() == QDate(1990, 5, 17)
    assert (field.popup.month.currentData(), field.popup.year.currentData()) == (5, 1990)
    assert field.popup.calendar.minimumDate() == QDate(1880, 1, 1)
    assert field.popup.calendar.maximumDate() == QDate(2026, 12, 3)


def test_an_empty_or_partial_entry_has_no_value(gui):
    field = DateField(EARLIEST, LATEST)
    assert field.value() is None
    field.setText("1990-05")
    assert field.value() is None
