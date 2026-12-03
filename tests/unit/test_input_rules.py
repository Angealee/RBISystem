"""Stricter input rules, and the checks made when a field is left."""

import datetime

import pytest

from app.core.exceptions import ValidationError
from app.models.forms import HouseholdForm, ResidentForm
from app.utils.validators import (
    account_details_problems, clean_text, field_problem, validate_household,
    validate_lookup_name, validate_reason, validate_resident,
)
from app.views.dialogs.resident_dialog import ResidentDialog


def _resident(**overrides):
    values = {
        "last_name": "Dela Cruz", "first_name": "Juan",
        "date_of_birth": datetime.date(1990, 5, 17), "place_of_birth": "Iba",
        "sex": "Male", "marital_status": "Single", "citizenship": "Filipino",
        "relationship_to_head": "Head",
    }
    values.update(overrides)
    return ResidentForm(**values)


@pytest.mark.parametrize(("overrides", "fragment"), [
    ({"last_name": "Cruz---"}, "Last name:"),
    ({"first_name": "J''"}, "First name:"),
    ({"ext": "99999"}, "Name extension:"),
    ({"place_of_birth": "12345"}, "Place of birth:"),
    ({"citizenship": "!!!"}, "Citizenship:"),
    ({"occupation": "@@@"}, "Occupation:"),
    ({"sex": "Female", "relationship_to_head": "Son"}, "cannot be recorded as Son"),
    ({"sex": "Male", "relationship_to_head": "Mother"}, "cannot be recorded as Mother"),
])
def test_nonsense_and_contradictions_are_refused(overrides, fragment):
    with pytest.raises(ValidationError) as caught:
        validate_resident(_resident(**overrides))
    assert fragment in str(caught.value)


@pytest.mark.parametrize(("typed", "saved"), [
    ("jr", "Jr."), ("SR.", "Sr."), ("Junior", "Jr."), ("iii", "III"), ("", None),
])
def test_one_spelling_per_name_extension(typed, saved):
    assert validate_resident(_resident(ext=typed)).ext == saved


def test_real_values_are_still_accepted():
    form = validate_resident(_resident(
        last_name="O\u2019Neil", first_name="Ma. Theresa", citizenship="Filipino/American",
        occupation="Call center agent (BPO)"))
    assert form.last_name == "O'Neil" and clean_text("Dela\u2013Cruz") == "Dela-Cruz"


def test_punctuation_alone_is_not_an_address_or_a_reason():
    with pytest.raises(ValidationError, match="House number:"):
        validate_household(HouseholdForm("HH-0001", "---", 1))
    with pytest.raises(ValidationError):
        validate_lookup_name("...", "Street", 150)
    with pytest.raises(ValidationError):
        validate_reason(".")
    assert validate_lookup_name("1", "Zone", 100) == "1"


@pytest.mark.parametrize(("email", "accepted"), [
    ("juan.o'neil@example.com.ph", True), ("a@b.c,d", False), ("a..b@x.com", False),
    ("a@b.1", False),
])
def test_email_shape(email, accepted):
    problems = account_details_problems("user", email, "Ana", "Cruz", None)[1]
    assert (not problems) is accepted


def test_an_empty_field_is_not_reported_until_saving():
    assert field_problem("last_name", "   ") is None
    assert "future" in field_problem("date_of_birth", "2999-01-01")


def test_leaving_a_field_tidies_and_marks_it(gui):
    dialog = ResidentDialog(())
    fields = dialog.fields
    fields.last_name.setText("R2D2")
    fields.last_name.editingFinished.emit()
    assert fields.last_name.field_note.text().startswith("Last name:")
    fields.last_name.setText("  Dela   Cruz ")
    fields.last_name.editingFinished.emit()
    assert fields.last_name.text() == "Dela Cruz" and not fields.last_name.field_note.text()
    fields.birth_date.setText("19900517")
    fields.birth_date.editingFinished.emit()
    assert fields.birth_date.text() == "1990-05-17"
    fields.extension.setEditText("jr")
    fields.extension.lineEdit().editingFinished.emit()
    assert fields.extension.currentText() == "Jr."
