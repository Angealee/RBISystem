"""Resident form and the household drop-down it uses."""

from collections.abc import Sequence
from datetime import date

from PySide6.QtCore import QRegularExpression, Qt
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import QComboBox, QCompleter, QLineEdit, QVBoxLayout, QWidget

from app.models.forms import ResidentForm
from app.models.inhabitant import Inhabitant, MaritalStatus, Relationship, Sex
from app.models.listings import HouseholdOption
from app.utils.validators import LIMITS
from app.views.widgets.form_dialog import FormDialog, choice_box, field_row, select_data

NAME_EXTENSIONS = ("", "Jr.", "Sr.", "II", "III", "IV")
DEFAULT_CITIZENSHIP = "Filipino"


def household_box(options: Sequence[HouseholdOption]) -> QComboBox:
    """Summary: A searchable drop-down of households."""
    box = QComboBox()
    box.setEditable(True)
    box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    for option in options:
        box.addItem(f"{option.household_number} — {option.address}", option.id)
    box.setCurrentIndex(-1)
    box.lineEdit().setPlaceholderText("Type a household number or address")
    completer = box.completer()
    completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
    completer.setFilterMode(Qt.MatchFlag.MatchContains)
    completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    return box


def chosen_household(box: QComboBox) -> int | None:
    """Summary: The id of the household whose full text is in the box, or None."""
    position = box.findText(box.currentText())
    return None if position < 0 else box.itemData(position)


def _line(key: str, placeholder: str = "") -> QLineEdit:
    line = QLineEdit()
    line.setMaxLength(LIMITS[key])
    line.setPlaceholderText(placeholder)
    return line


def parse_date(text: str) -> date | None:
    """Summary: A YYYY-MM-DD date, or None when the text is not a real date."""
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        return None


class ResidentFields(QWidget):
    """The personal details of a resident."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.last_name = _line("last_name")
        self.first_name = _line("first_name")
        self.middle_name = _line("middle_name", "Optional")
        self.extension = QComboBox()
        self.extension.setEditable(True)
        self.extension.addItems(NAME_EXTENSIONS)
        self.extension.lineEdit().setMaxLength(LIMITS["ext"])
        self.extension.lineEdit().setPlaceholderText("Optional")
        self.birth_date = QLineEdit()
        self.birth_date.setPlaceholderText("YYYY-MM-DD")
        self.birth_date.setValidator(QRegularExpressionValidator(
            QRegularExpression(r"\d{0,4}-?\d{0,2}-?\d{0,2}"), self.birth_date))
        self.birth_place = _line("place_of_birth")
        self.sex = choice_box(Sex)
        self.marital_status = choice_box(MaritalStatus)
        self.citizenship = _line("citizenship")
        self.citizenship.setText(DEFAULT_CITIZENSHIP)
        self.occupation = _line("occupation", "Optional")
        self.relationship = choice_box(Relationship)

        layout.addLayout(field_row(
            ("Last name", self.last_name), ("First name", self.first_name)))
        layout.addLayout(field_row(
            ("Middle name", self.middle_name), ("Name extension", self.extension)))
        layout.addLayout(field_row(
            ("Date of birth", self.birth_date), ("Place of birth", self.birth_place)))
        layout.addLayout(field_row(
            ("Sex", self.sex), ("Civil status", self.marital_status)))
        layout.addLayout(field_row(
            ("Citizenship", self.citizenship), ("Occupation", self.occupation)))
        self.relationship_row = QWidget()
        row = field_row(("Relationship to household head", self.relationship))
        row.setContentsMargins(0, 0, 0, 0)
        self.relationship_row.setLayout(row)
        layout.addWidget(self.relationship_row)

    def fix_as_head(self) -> None:
        """Summary: Used when the person being added is the household head."""
        select_data(self.relationship, Relationship.HEAD.value)
        self.relationship_row.hide()

    def set_values(self, record: Inhabitant) -> None:
        """Summary: Fill the form from an existing record."""
        self.last_name.setText(record.last_name)
        self.first_name.setText(record.first_name)
        self.middle_name.setText(record.middle_name or "")
        self.extension.setEditText(record.ext or "")
        self.birth_date.setText(record.date_of_birth.isoformat())
        self.birth_place.setText(record.place_of_birth)
        select_data(self.sex, record.sex.value)
        select_data(self.marital_status, record.marital_status.value)
        self.citizenship.setText(record.citizenship)
        self.occupation.setText(record.occupation or "")
        select_data(self.relationship, record.relationship_to_head.value)

    def form(self) -> ResidentForm:
        """Summary: What the user typed."""
        return ResidentForm(
            last_name=self.last_name.text(),
            first_name=self.first_name.text(),
            middle_name=self.middle_name.text(),
            ext=self.extension.currentText(),
            date_of_birth=parse_date(self.birth_date.text()),
            place_of_birth=self.birth_place.text(),
            sex=self.sex.currentData() or "",
            marital_status=self.marital_status.currentData() or "",
            citizenship=self.citizenship.text(),
            occupation=self.occupation.text(),
            relationship_to_head=self.relationship.currentData() or "",
        )


class ResidentDialog(FormDialog):
    """Adds a resident (choosing the household) or edits one."""

    def __init__(
        self,
        households: Sequence[HouseholdOption] = (),
        record: Inhabitant | None = None,
        needs_approval: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        adding = record is None
        title = "Add resident" if adding else "Edit resident"
        submit = "Submit for approval" if adding and needs_approval else "Save"
        super().__init__(title, submit, parent, width=620)
        self.household: QComboBox | None = None
        if adding:
            if needs_approval:
                self.add_note("An Administrator must approve this registration before the "
                              "resident appears in the records.")
            self.household = household_box(households)
            self.add_row(("Household", self.household))
        self.fields = ResidentFields()
        if record is not None:
            self.fields.set_values(record)
        self.body.addWidget(self.fields)

    def household_id(self) -> int | None:
        """Summary: The chosen household (add mode only)."""
        return None if self.household is None else chosen_household(self.household)
