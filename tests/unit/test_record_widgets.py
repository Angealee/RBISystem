"""Record tables, paging and forms, without a database."""

import datetime
from dataclasses import dataclass

import pytest
from PySide6.QtWidgets import QComboBox, QLineEdit

from app.models.listings import AddressChoices, HouseholdOption, LookupItem
from app.views.dialogs.household_dialog import HouseholdDialog, head_area_height
from app.views.dialogs.resident_dialog import (
    ResidentDialog, chosen_household, household_box,
)
from app.views.households_page import HouseholdsPage
from app.views.theme import ThemeManager
from app.views.widgets.date_field import parse_date
from app.views.widgets.form_dialog import select_data
from app.views.widgets.record_table import Column, Pager, RecordTable


@dataclass
class Row:
    id: int
    name: str | None


CHOICES = AddressChoices(
    streets=(LookupItem(1, "Rizal", 0),), zones=(LookupItem(2, "Zone 1", 0),), sitios=())
OPTIONS = (HouseholdOption(7, "HH-0007", "1 Rizal, Zone 1"),
           HouseholdOption(8, "HH-0008", "2 Rizal, Zone 1"))


def test_table_keeps_the_selection_across_reloads(gui):
    table = RecordTable((Column("Name", lambda r: r.name, "name"),), "name")
    table.set_rows([Row(1, "A"), Row(2, None)])
    table.selectRow(1)
    assert table.records.data(table.records.index(1, 0)) == "—"
    table.set_rows([Row(2, "B"), Row(3, "C")])
    assert table.selected().id == 2
    table.set_rows([Row(3, "C")])
    assert table.selected() is None


def test_header_click_toggles_the_order(gui):
    table = RecordTable(
        (Column("Name", lambda r: r.name, "name"), Column("Other", lambda r: r.id)), "name")
    asked = []
    table.sort_requested.connect(lambda key, descending: asked.append((key, descending)))
    table.horizontalHeader().sectionClicked.emit(0)
    table.horizontalHeader().sectionClicked.emit(0)
    table.horizontalHeader().sectionClicked.emit(1)  # not sortable
    assert asked == [("name", True), ("name", False)]


def test_pager_buttons(gui):
    pager, asked = Pager(), []
    pager.page_requested.connect(asked.append)
    pager.set_state(1, 3, 120)
    assert not pager.previous_button.isEnabled() and "120 records" in pager.label.text()
    pager.next_button.click()
    pager.set_state(3, 3, 120)
    assert not pager.next_button.isEnabled()
    pager.previous_button.click()
    assert asked == [2, 2]


def test_page_reports_its_filters(gui):
    page = HouseholdsPage()
    page.set_group_options([(zone.name, zone.id) for zone in CHOICES.zones])
    page.search_input.setText("rizal")
    page.group_filter.setCurrentIndex(1)
    page.status_filter.setCurrentIndex(1)
    query = page.query()
    assert (query.search, query.zone_id, query.archived, query.sort) == (
        "rizal", 2, True, "number")


def test_household_search_box_needs_an_exact_entry(gui):
    box = household_box(OPTIONS)
    assert chosen_household(box) is None
    box.setCurrentIndex(1)
    assert chosen_household(box) == 8
    box.setEditText("HH-00")
    assert chosen_household(box) is None


@pytest.mark.parametrize(("text", "expected"), [
    ("1990-05-17", datetime.date(1990, 5, 17)), (" 19900517 ", datetime.date(1990, 5, 17)),
    ("1990-13-01", None), ("1990-02-30", None), ("", None),
])
def test_birth_date_parsing(text, expected):
    assert parse_date(text) == expected


def test_resident_dialog_collects_the_form(gui):
    dialog = ResidentDialog(OPTIONS)
    dialog.household.setCurrentIndex(0)
    fields = dialog.fields
    fields.last_name.setText("Santos")
    fields.first_name.setText("Ana")
    fields.birth_date.setText("2001-02-03")
    select_data(fields.sex, "Female")
    form = fields.form()
    assert dialog.household_id() == 7
    assert (form.last_name, form.sex, form.citizenship) == ("Santos", "Female", "Filipino")
    assert form.date_of_birth == datetime.date(2001, 2, 3)
    assert form.marital_status == "" and form.relationship_to_head == ""


def test_household_dialog_head_is_optional(gui):
    dialog = HouseholdDialog(CHOICES, suggested_number="HH-0001", head_allowed=True)
    assert dialog.head_form() is None
    dialog.show()
    dialog.add_head.setChecked(True)
    assert dialog.head_form().relationship_to_head == "Head"
    assert dialog.form().street_id is None
    assert HouseholdDialog(CHOICES).add_head is None


@pytest.mark.parametrize(("screen_height", "expected"), [
    (1040, 340),  # full-size screen: every field visible
    (728, 288),   # 768-pixel laptop: scrolls a little
    (576, 150),   # scaled display: scrolls, but stays usable
])
def test_household_form_fits_short_screens(screen_height, expected):
    assert head_area_height(340, screen_height) == expected


@pytest.mark.parametrize("make_dialog", [
    lambda: ResidentDialog(OPTIONS, needs_approval=True),
    lambda: HouseholdDialog(CHOICES, head_allowed=True),
], ids=["resident", "household"])
def test_error_messages_never_squash_the_forms(gui, make_dialog):
    ThemeManager(gui, "light")
    dialog = make_dialog()
    dialog.show()
    if getattr(dialog, "add_head", None) is not None:
        dialog.add_head.setChecked(True)
    dialog.show_error("\n".join(f"Problem number {n} with a field." for n in range(8)))
    for _ in range(3):
        gui.processEvents()
    inputs = dialog.findChildren(QLineEdit) + dialog.findChildren(QComboBox)
    visible = [widget for widget in inputs
               if widget.isVisible() and not isinstance(widget.parent(), QComboBox)]
    assert len(visible) >= 10
    for widget in visible:
        assert widget.height() >= 30, (widget, widget.height())
