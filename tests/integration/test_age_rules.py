"""Ages: no married minors, and a warning when a child or parent does not fit."""

import datetime

import pytest

from app.core.exceptions import ConfirmationNeededError, ValidationError
from app.utils.validators import validate_resident
from tests.integration.helpers import household_form, letters, resident_form, unique
from tests.integration.ui_helpers import (
    choose_household, fill_person, go, press, register_household, submit,
)

HEAD_BORN = datetime.date(1980, 6, 15)


def _years_ago(years: int) -> datetime.date:
    return datetime.date.today() - datetime.timedelta(days=int(years * 365.25) + 2)


def _household(services) -> int:
    return services.households.create(
        household_form(services.database),
        resident_form(sex="Female", date_of_birth=HEAD_BORN)).household_id


@pytest.mark.parametrize("status", ["Married", "Widow/er", "Separated"])
def test_a_minor_can_only_be_single(status):
    with pytest.raises(ValidationError, match="can only be recorded as Single"):
        validate_resident(resident_form(date_of_birth=_years_ago(17), marital_status=status))
    assert validate_resident(
        resident_form(date_of_birth=_years_ago(18), marital_status=status))
    assert validate_resident(resident_form(date_of_birth=_years_ago(5)))


@pytest.mark.parametrize(("relationship", "born"), [
    ("Daughter", datetime.date(1970, 1, 1)), ("Mother", datetime.date(1999, 1, 1)),
])
def test_an_impossible_age_is_asked_about_then_accepted(admin, relationship, born):
    household_id = _household(admin)
    form = resident_form(relationship_to_head=relationship, date_of_birth=born)
    with pytest.raises(ConfirmationNeededError, match="than the head"):
        admin.inhabitants.add(household_id, form)
    assert len(admin.households.details(household_id).members) == 1
    admin.inhabitants.add(household_id, form, confirm_similar=True)
    assert len(admin.households.details(household_id).members) == 2


def test_editing_asks_only_when_the_age_or_relationship_changes(admin):
    household_id = _household(admin)
    form = resident_form(relationship_to_head="Daughter",
                         date_of_birth=datetime.date(2005, 1, 1))
    child = admin.inhabitants.add(household_id, form).record_id
    older = resident_form(last_name=form.last_name, relationship_to_head="Daughter",
                          date_of_birth=datetime.date(1960, 1, 1))
    with pytest.raises(ConfirmationNeededError):
        admin.inhabitants.update(child, older)
    admin.inhabitants.update(child, older, confirmed=True)
    admin.inhabitants.update(child, older)  # nothing about the age changed


def test_a_new_head_is_compared_with_the_children_already_there(admin):
    household_id = admin.households.create(household_form(admin.database)).household_id
    admin.inhabitants.add(household_id, resident_form(
        relationship_to_head="Daughter", date_of_birth=datetime.date(1990, 1, 1)))
    head = resident_form(relationship_to_head="Head", date_of_birth=datetime.date(2000, 1, 1))
    with pytest.raises(ConfirmationNeededError, match="does not fit a head"):
        admin.inhabitants.add(household_id, head)


def test_pressing_save_twice_confirms_on_screen(open_app):
    app = open_app("admin")
    number, last_name = unique("HH"), "Reyes" + letters(6)
    households = go(app, "households")
    register_household(households, number, "Head" + letters(6))  # born 1992
    residents = go(app, "inhabitants")
    dialog = press(residents, "add")
    choose_household(dialog, number)
    fill_person(dialog.fields, last_name, "Mother")  # born the same day as the head
    dialog.submit_button.click()
    assert residents.dialog is dialog and "should be older" in dialog.message_label.text()
    submit(residents, "resident was added")
