"""A household registered without a head can be given one afterwards."""

import pytest

from app.core.exceptions import ValidationError
from app.models.inhabitant import Relationship
from tests.integration.helpers import household_form, letters, resident_form, unique
from tests.integration.ui_helpers import (
    fill_person, find, go, press, register_household, submit,
)


def test_a_head_is_added_from_the_household_list(open_app):
    app = open_app("admin")
    households = go(app, "households")
    number, last_name = unique("HH"), "Cruz" + letters(6)
    register_household(households, number)
    row = find(households, number)
    assert row.head_name is None
    households.update_buttons()

    dialog = press(households, "add_head")
    assert dialog.household_id() == row.id and not dialog.household.isEnabled()
    assert dialog.fields.relationship.currentData() == Relationship.HEAD.value
    fill_person(dialog.fields, last_name)
    submit(households, "head was added")

    row = find(households, number)
    assert row.head_name.startswith(last_name) and row.member_count == 1
    households.update_buttons()
    assert households.page.action_buttons["add_head"].isHidden()


def test_transfer_and_change_of_head_respect_the_members_sex(admin):
    first = admin.households.create(
        household_form(admin.database), resident_form(sex="Female")).household_id
    second = admin.households.create(household_form(admin.database)).household_id
    spouse = admin.inhabitants.add(first, resident_form(sex="Male")).record_id
    head = next(m for m in admin.households.details(first).members
                if m.relationship_to_head.value == "Head")

    with pytest.raises(ValidationError, match="cannot be recorded as Son"):
        admin.households.set_head(first, spouse, "Son")
    with pytest.raises(ValidationError, match="cannot be recorded as Brother"):
        admin.inhabitants.transfer(head.id, second, "Brother")
    admin.households.set_head(first, spouse, "Spouse")
