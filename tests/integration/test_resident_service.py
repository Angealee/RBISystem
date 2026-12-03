"""Adding, editing, transferring, archiving and purging residents."""

import datetime
import time
from dataclasses import replace

import pytest

from app.core.exceptions import (
    AuthenticationError, ConflictError, DuplicateRecordError, PermissionDeniedError,
    RecordNotFoundError, ValidationError,
)
from app.models.forms import ListQuery
from tests.integration.helpers import household_form, resident_form

WRONG = "Wrong-Passphrase-000!"


def _household(services):
    return services.households.create(household_form(services.database)).household_id


def _add(services, household_id, **overrides):
    form = resident_form(**overrides)
    return form, services.inhabitants.add(household_id, form)


def _actions(services, inhabitant_id):
    return [entry.action for entry in
            services.history.record_history("inhabitants", inhabitant_id)]


def test_administrator_adds_directly_with_member_numbers(admin):
    household_id = _household(admin)
    ids = [_add(admin, household_id)[1] for _ in range(3)]
    assert not any(result.queued for result in ids)
    numbers = [admin.inhabitants.get(result.record_id).member_number for result in ids]
    assert numbers == [1, 2, 3]


def test_standard_user_adds_through_the_queue(staff):
    household_id = _household(staff)
    form, result = _add(staff, household_id)
    assert result.queued
    assert staff.households.details(household_id).members == ()
    row = staff.database.query_one(
        "SELECT status, last_name FROM inhabitant_registrations WHERE request_id = %s",
        (result.record_id,))
    assert (row["status"], row["last_name"]) == ("Pending", form.last_name)
    with pytest.raises(DuplicateRecordError, match="waiting for approval"):
        staff.inhabitants.add(household_id, form)


def test_same_person_is_refused_with_a_helpful_message(admin):
    household_id = _household(admin)
    form, result = _add(admin, household_id)
    variant = replace(form, last_name=f"  {form.last_name.upper()} ", first_name="MARIA")
    with pytest.raises(DuplicateRecordError, match="already registered in household"):
        admin.inhabitants.add(_household(admin), variant)
    admin.inhabitants.archive(result.record_id, "moved")
    with pytest.raises(DuplicateRecordError, match="Restore that record"):
        admin.inhabitants.add(_household(admin), form)
    # A different birth date is a different person.
    admin.inhabitants.add(
        household_id, replace(form, date_of_birth=datetime.date(1991, 1, 1)))


def test_add_rules(admin):
    household_id = _household(admin)
    _add(admin, household_id, relationship_to_head="Head")
    with pytest.raises(ValidationError, match="already has a head"):
        _add(admin, household_id, relationship_to_head="Head")
    with pytest.raises(ValidationError, match="Choose a household"):
        admin.inhabitants.add(None, resident_form())
    with pytest.raises(RecordNotFoundError):
        admin.inhabitants.add(999999, resident_form())
    empty = _household(admin)
    admin.households.archive(empty, "unused")
    with pytest.raises(ValidationError, match="archived"):
        admin.inhabitants.add(empty, resident_form())
    with pytest.raises(ValidationError, match="future"):
        _add(admin, household_id,
             date_of_birth=datetime.date.today() + datetime.timedelta(days=2))


def test_update(admin):
    household_id = _household(admin)
    form, result = _add(admin, household_id)
    other, _ = _add(admin, household_id)
    record = admin.inhabitants.get(result.record_id)
    admin.inhabitants.update(
        record.id, replace(form, occupation="Teacher", middle_name="Cruz"),
        record.updated_at)
    saved = admin.inhabitants.get(record.id)
    assert (saved.occupation, saved.middle_name, saved.member_number) == ("Teacher", "Cruz", 1)
    with pytest.raises(DuplicateRecordError):
        admin.inhabitants.update(record.id, other)


def test_stale_edit_is_refused(admin, sign_in):
    form, result = _add(admin, _household(admin))
    loaded = admin.inhabitants.get(result.record_id)
    time.sleep(1.1)  # updated_at is stored to the second
    sign_in("staff").inhabitants.update(
        loaded.id, replace(form, occupation="Nurse"), loaded.updated_at)
    with pytest.raises(ConflictError):
        admin.inhabitants.update(
            loaded.id, replace(form, occupation="Driver"), loaded.updated_at)
    assert admin.inhabitants.get(loaded.id).occupation == "Nurse"


def test_transfer(admin):
    source, target = _household(admin), _household(admin)
    _, mover = _add(admin, source, relationship_to_head="Head")
    _add(admin, target, relationship_to_head="Head")
    _add(admin, target)
    move = admin.inhabitants.transfer

    with pytest.raises(ValidationError, match="already belongs"):
        move(mover.record_id, source, "Daughter")
    with pytest.raises(ValidationError, match="already has a head"):
        move(mover.record_id, target, "Head")
    with pytest.raises(ValidationError, match="Choose the new household"):
        move(mover.record_id, None, "Daughter")
    move(mover.record_id, target, "Sister")

    moved = admin.inhabitants.get(mover.record_id)
    assert (moved.household_id, moved.member_number, moved.relationship_to_head.value) == (
        target, 3, "Sister")
    latest = admin.history.record_history("inhabitants", moved.id)[0]
    assert (latest.old_values["household_id"], latest.new_values["household_id"]) == (
        source, target)
    empty = _household(admin)
    admin.households.archive(empty, "unused")
    with pytest.raises(ValidationError, match="archived"):
        move(moved.id, empty, "Daughter")


def test_archive_and_restore(admin):
    household_id = _household(admin)
    _, head = _add(admin, household_id, relationship_to_head="Head")
    admin.inhabitants.archive(head.record_id, "deceased")
    with pytest.raises(ValidationError, match="archived"):
        admin.inhabitants.archive(head.record_id, "again")
    with pytest.raises(ValidationError, match="archived"):
        admin.inhabitants.update(head.record_id, resident_form())
    with pytest.raises(ValidationError, match="archived"):
        admin.inhabitants.transfer(head.record_id, _household(admin), "Daughter")

    _, successor = _add(admin, household_id, relationship_to_head="Head")
    with pytest.raises(ValidationError, match="new head"):
        admin.inhabitants.restore(head.record_id)
    admin.inhabitants.archive(successor.record_id, "mistake")
    admin.inhabitants.restore(head.record_id)
    assert not admin.inhabitants.get(head.record_id).is_archived
    assert _actions(admin, head.record_id) == ["RESTORE_RECORD", "ARCHIVE", "CREATE"]


def test_restore_needs_an_active_household(admin):
    household_id = _household(admin)
    _, result = _add(admin, household_id)
    admin.inhabitants.archive(result.record_id, "moved")
    admin.households.archive(household_id, "moved")
    with pytest.raises(ValidationError, match="Restore it first"):
        admin.inhabitants.restore(result.record_id)


def test_purge(admin, staff, records_world):
    _, result = _add(admin, _household(admin))
    record_id = result.record_id
    password = records_world.admin.password
    with pytest.raises(ValidationError, match="Only an archived"):
        admin.inhabitants.purge(record_id, password)
    admin.inhabitants.archive(record_id, "encoding error")
    with pytest.raises(PermissionDeniedError):
        staff.inhabitants.purge(record_id, records_world.staff.password)
    with pytest.raises(AuthenticationError):
        admin.inhabitants.purge(record_id, WRONG)
    admin.inhabitants.purge(record_id, password)
    with pytest.raises(RecordNotFoundError):
        admin.inhabitants.get(record_id)
    assert _actions(admin, record_id)[0] == "PURGE"


def test_history_shows_a_standard_user_only_their_own_actions(admin, staff):
    _, result = _add(admin, _household(admin))
    staff.inhabitants.archive(result.record_id, "moved")
    assert _actions(admin, result.record_id) == ["ARCHIVE", "CREATE"]
    assert _actions(staff, result.record_id) == ["ARCHIVE"]


def test_search(admin):
    household_id = _household(admin)
    young, _ = _add(admin, household_id, sex="Male",
                    date_of_birth=datetime.date(2015, 1, 1))
    old, old_result = _add(admin, household_id, date_of_birth=datetime.date(1950, 1, 1),
                           first_name="Lola")
    number = admin.households.get(household_id).household_number

    def search(**options):
        return admin.inhabitants.search(ListQuery(**options))

    both = search(search=number, sort="age")
    assert [item.full_name.split(",")[0] for item in both.items] == [
        young.last_name, old.last_name]
    assert search(search=number, sort="age", descending=True).items[0].id == \
        old_result.record_id
    assert search(search=f"{old.last_name}, lola").total == 1
    assert search(search=f"lola {old.last_name}").total == 1
    assert search(search=number, sex="Male").total == 1
    item = search(search=old.last_name).items[0]
    assert item.age >= 76 and item.household_number == number
    assert "12 " in item.address
    admin.inhabitants.archive(old_result.record_id, "test")
    assert search(search=number).total == 1
    assert search(search=number, archived=True).total == 1
    assert search(search="' OR '1'='1").total == 0
    with pytest.raises(ValidationError):
        search(sort="password_hash")
