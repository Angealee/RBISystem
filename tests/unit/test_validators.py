"""Input rules for address and record forms."""

import datetime

import pytest

from app.core.exceptions import ValidationError
from app.models.forms import HouseholdForm, ResidentForm
from app.repositories.base_repository import contains_pattern
from app.utils.validators import (
    clean_text, validate_household, validate_lookup_name, validate_reason,
    validate_relationship, validate_resident,
)


def _resident(**overrides):
    values = {
        "last_name": "Dela Cruz", "first_name": "Juan", "date_of_birth":
        datetime.date(1990, 5, 17), "place_of_birth": "Sample City", "sex": "Male",
        "marital_status": "Single", "citizenship": "Filipino",
        "relationship_to_head": "Head",
    }
    values.update(overrides)
    return ResidentForm(**values)


def test_text_is_normalised():
    assert clean_text("  Maria \t  Clara\n") == "Maria Clara"
    assert clean_text("Peña") == "Peña"  # composed form
    form = validate_resident(_resident(last_name="  dela   Cruz ", middle_name="   ",
                                       ext="", occupation=" "))
    assert (form.last_name, form.middle_name, form.ext, form.occupation) == (
        "dela Cruz", None, None, None)


@pytest.mark.parametrize("name", [
    "Peña", "O'Neil", "Dela-Cruz", "Ma. Theresa", "Niño Josef",
])
def test_filipino_and_compound_names_are_accepted(name):
    assert validate_resident(_resident(last_name=name)).last_name == name


@pytest.mark.parametrize(("overrides", "fragment"), [
    ({"last_name": ""}, "Last name is required"),
    ({"first_name": "R2D2"}, "First name:"),
    ({"first_name": "<script>"}, "First name:"),
    ({"last_name": "' OR 1=1"}, "Last name:"),
    ({"middle_name": "x" * 101}, "at most 100"),
    ({"ext": "<b>"}, "Name extension:"),
    ({"date_of_birth": None}, "YYYY-MM-DD"),
    ({"date_of_birth": datetime.date.today() + datetime.timedelta(days=1)}, "future"),
    ({"date_of_birth": datetime.date(1879, 12, 31)}, "before 1880"),
    ({"place_of_birth": " "}, "Place of birth is required"),
    ({"place_of_birth": "A\x00B"}, "not allowed"),
    ({"sex": ""}, "sex"),
    ({"marital_status": "Divorced"}, "civil status"),
    ({"citizenship": ""}, "Citizenship is required"),
    ({"relationship_to_head": ""}, "relationship"),
])
def test_invalid_resident_fields(overrides, fragment):
    with pytest.raises(ValidationError) as caught:
        validate_resident(_resident(**overrides))
    assert fragment in str(caught.value)


def test_every_problem_is_listed():
    with pytest.raises(ValidationError) as caught:
        validate_resident(_resident(last_name="", first_name="", sex=""))
    assert len(caught.value.problems) == 3


def test_household_rules():
    good = HouseholdForm(" HH-0001 ", " 12  B ", 1, 1)
    cleaned = validate_household(good)
    assert (cleaned.household_number, cleaned.house_no) == ("HH-0001", "12 B")
    with pytest.raises(ValidationError) as caught:
        validate_household(HouseholdForm("HH 1;--", "", None, None))
    text = str(caught.value)
    for fragment in ("Household number:", "House number is required", "street"):
        assert fragment in text
    assert "zone" not in text
    assert validate_household(HouseholdForm("HH-0002", "1", 1, None)).zone_id is None


def test_lookup_reason_and_relationship():
    assert validate_lookup_name("  Rizal   Street ", "Street", 150) == "Rizal Street"
    with pytest.raises(ValidationError):
        validate_lookup_name("x" * 101, "Zone", 100)
    with pytest.raises(ValidationError, match="Reason is required"):
        validate_reason("  ")
    with pytest.raises(ValidationError):
        validate_relationship("Boss")


def test_like_wildcards_are_escaped():
    assert contains_pattern("50%_a\\b") == "%50\\%\\_a\\\\b%"
