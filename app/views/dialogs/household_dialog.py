"""Household form, and the window listing a household's members."""

from collections.abc import Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QWidget,
)

from app.models.forms import HouseholdForm, ResidentForm
from app.models.household import Household
from app.models.inhabitant import Inhabitant
from app.models.listings import AddressChoices, HouseholdListItem, LookupItem
from app.utils.validators import LIMITS
from app.views.dialogs.resident_dialog import ResidentFields
from app.views.widgets.field_marks import check_on_leave
from app.views.widgets.form_dialog import FormDialog, select_data
from app.views.widgets.record_table import Column, RecordTable


SPACE_AROUND_HEAD_FIELDS = 440  # the rest of the dialog and its window frame
SMALLEST_HEAD_AREA = 150


def head_area_height(needed: int, screen_height: int) -> int:
    """Summary: Height given to the head fields so the dialog fits the screen."""
    return min(needed, max(SMALLEST_HEAD_AREA, screen_height - SPACE_AROUND_HEAD_FIELDS))


def _lookup_box(items: Sequence[LookupItem], placeholder: str) -> QComboBox:
    box = QComboBox()
    box.addItem(placeholder, None)
    for item in items:
        box.addItem(item.name, item.id)
    return box


class HouseholdDialog(FormDialog):
    """Registers a household (optionally with its head) or edits one."""

    def __init__(
        self,
        choices: AddressChoices,
        record: Household | None = None,
        suggested_number: str = "",
        head_allowed: bool = False,
        head_needs_approval: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        adding = record is None
        super().__init__(
            "Register household" if adding else "Edit household", "Save", parent, width=620)

        self.number = QLineEdit(suggested_number)
        self.number.setMaxLength(LIMITS["household_number"])
        self.house_no = QLineEdit()
        self.house_no.setMaxLength(LIMITS["house_no"])
        self.street = _lookup_box(choices.streets, "Select a street…")
        self.zone = _lookup_box(choices.zones, "None")
        self.sitio = _lookup_box(choices.sitios, "None")
        self.add_row(("Household number", self.number), ("House number", self.house_no))
        self.add_row(("Street", self.street), ("Zone (optional)", self.zone))
        self.add_row(("Sitio (optional)", self.sitio))
        check_on_leave(self.number, "household_number")
        check_on_leave(self.house_no, "house_no")
        if record is not None:
            self.number.setText(record.household_number)
            self.house_no.setText(record.house_no)
            select_data(self.street, record.street_id)
            select_data(self.zone, record.zone_id)
            select_data(self.sitio, record.sitio_id)

        self.add_head: QCheckBox | None = None
        self.head_fields: ResidentFields | None = None
        if adding and head_allowed:
            text = "Add the household head now"
            if head_needs_approval:
                text += " (the head waits for Administrator approval)"
            self.add_head = QCheckBox(text)
            self.body.addWidget(self.add_head)
            self.head_fields = ResidentFields()
            self.head_fields.fix_as_head()
            # Scrolls only when the screen is too short to show every field.
            self.head_area = QScrollArea()
            self.head_area.setWidgetResizable(True)
            self.head_area.setFrameShape(QFrame.Shape.NoFrame)
            self.head_area.setWidget(self.head_fields)
            self.head_area.hide()
            self.body.addWidget(self.head_area, 1)
            self.add_head.toggled.connect(self._show_head)
        self.body.addStretch()

    def _show_head(self, visible: bool) -> None:
        if visible:
            self.head_area.setMinimumHeight(head_area_height(
                self.head_fields.sizeHint().height(), self.screen().availableGeometry().height()))
        self.head_area.setVisible(visible)
        self.fit_height()

    def form(self) -> HouseholdForm:
        """Summary: The household details typed."""
        return HouseholdForm(
            household_number=self.number.text(),
            house_no=self.house_no.text(),
            street_id=self.street.currentData(),
            zone_id=self.zone.currentData(),
            sitio_id=self.sitio.currentData(),
        )

    def head_form(self) -> ResidentForm | None:
        """Summary: The head's details when the box is ticked, else None."""
        if self.add_head is None or not self.add_head.isChecked():
            return None
        return self.head_fields.form()


MEMBER_COLUMNS = (
    Column("No.", lambda member: member.member_number),
    Column("Name", lambda member: ", ".join(
        part for part in (member.last_name, " ".join(
            n for n in (member.first_name, member.middle_name, member.ext) if n)) if part),
        stretch=True),
    Column("Relationship", lambda member: member.relationship_to_head),
    Column("Sex", lambda member: member.sex),
    Column("Date of birth", lambda member: member.date_of_birth),
)


class HouseholdMembersDialog(FormDialog):
    """Lists the active members and lets an authorised user name the head."""

    set_head_requested = Signal()
    add_head_requested = Signal()

    def __init__(
        self,
        summary: HouseholdListItem,
        members: Sequence[Inhabitant],
        can_set_head: bool,
        parent: QWidget | None = None,
        can_add_head: bool = False,
    ) -> None:
        super().__init__(
            f"Household {summary.household_number}", None, parent, width=720)
        address = ", ".join(part for part in (
            f"{summary.house_no} {summary.street_name}", summary.sitio_name,
            summary.zone_name) if part)
        self.add_note(address)
        self.no_head_note = self.add_note("This household has no head yet.")
        self.table = RecordTable(MEMBER_COLUMNS)
        self.table.setMinimumHeight(240)
        self.body.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.add_head_button: QPushButton | None = None
        if can_add_head:
            self.add_head_button = QPushButton("Add head")
            self.add_head_button.setAutoDefault(False)
            self.add_head_button.clicked.connect(self._request_new_head)
            row.addWidget(self.add_head_button)
        self.head_button: QPushButton | None = None
        if can_set_head:
            self.head_button = QPushButton("Set as head")
            self.head_button.setAutoDefault(False)
            self.head_button.clicked.connect(self._request_head)
            row.addWidget(self.head_button)
            self.table.selection_changed.connect(self._update_button)
        row.addStretch()
        self.body.addLayout(row)
        self.set_members(members)

    def set_members(self, members: Sequence[Inhabitant]) -> None:
        """Summary: Replace the member list."""
        self.table.set_rows(members)
        headless = all(member.relationship_to_head != "Head" for member in members)
        self.no_head_note.setVisible(headless)
        if self.add_head_button is not None:
            self.add_head_button.setVisible(headless)

    def _update_button(self) -> None:
        member = self.table.selected()
        self.head_button.setEnabled(
            member is not None and member.relationship_to_head != "Head")

    def _request_head(self) -> None:
        self.set_head_requested.emit()

    def _request_new_head(self) -> None:
        self.add_head_requested.emit()
