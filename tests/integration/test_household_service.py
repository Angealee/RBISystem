"""Household registration, archive, purge, head changes and searching."""

import time
from dataclasses import replace

import pytest

from app.core.exceptions import (
    AuthenticationError, ConflictError, DuplicateRecordError, PermissionDeniedError,
    RecordNotFoundError, ValidationError,
)
from app.models.forms import ListQuery
from app.models.listings import LookupKind
from tests.integration.helpers import (
    audit_rows, household_form, letters, resident_form,
)

WRONG = "Wrong-Passphrase-000!"


def _register(services, head=None, **overrides):
    form = household_form(services.database, **overrides)
    return form, services.households.create(form, head)


def _password(records_world):
    return records_world.admin.password


def _pending(services, household_id):
    return services.database.query_all(
        "SELECT * FROM inhabitant_registrations WHERE household_id = %s", (household_id,))


def test_administrator_registers_a_household_with_its_head(admin):
    head = resident_form(relationship_to_head="Spouse")  # forced to Head
    form, created = _register(admin, head)
    details = admin.households.details(created.household_id)
    assert not created.head_queued
    assert details.summary.household_number == form.household_number
    assert details.summary.member_count == 1
    [member] = details.members
    assert (member.member_number, member.relationship_to_head.value) == (1, "Head")
    assert details.summary.head_name.startswith(head.last_name)


def test_standard_user_head_waits_for_approval(staff):
    _, created = _register(staff, resident_form())
    assert created.head_queued
    assert staff.households.details(created.household_id).members == ()
    [request] = _pending(staff, created.household_id)
    assert (request["status"], request["relationship_to_head"]) == ("Pending", "Head")
    assert request["submitted_by"] == staff.sessions.require().user_id


def test_household_and_head_are_saved_together_or_not_at_all(admin):
    head = resident_form()
    _register(admin, head)
    form = household_form(admin.database)
    with pytest.raises(DuplicateRecordError, match="already registered"):
        admin.households.create(form, head)
    assert admin.database.query_one(
        "SELECT id FROM households WHERE household_number = %s",
        (form.household_number,)) is None


def test_duplicate_number_and_invalid_fields(admin):
    form, _ = _register(admin)
    with pytest.raises(DuplicateRecordError, match="already used"):
        admin.households.create(form)
    with pytest.raises(ValidationError, match="Choose a street"):
        admin.households.create(replace(form, household_number="HH-X", street_id=None))
    with pytest.raises(ValidationError, match="no longer exists"):
        admin.households.create(
            household_form(admin.database, street_id=999999))


def test_suggested_number_is_free(admin):
    first = admin.households.suggest_number()
    _register(admin, household_number=first)
    assert admin.households.suggest_number() != first


def test_update_and_conflicting_update(admin, sign_in):
    form, created = _register(admin)
    loaded = admin.households.get(created.household_id)
    time.sleep(1.1)  # updated_at is stored to the second
    other = sign_in("staff")
    other.households.update(
        created.household_id, replace(form, house_no="99"), loaded.updated_at)
    with pytest.raises(ConflictError, match="changed by someone else"):
        admin.households.update(
            created.household_id, replace(form, house_no="55"), loaded.updated_at)
    assert admin.households.get(created.household_id).house_no == "99"
    with pytest.raises(RecordNotFoundError):
        admin.households.update(999999, form)


def test_archive_rules_and_restore(admin):
    _, created = _register(admin, resident_form())
    household_id = created.household_id
    [head] = admin.households.details(household_id).members
    with pytest.raises(ValidationError, match="1 active member"):
        admin.households.archive(household_id, "moved")
    admin.inhabitants.archive(head.id, "moved")
    with pytest.raises(ValidationError, match="Reason is required"):
        admin.households.archive(household_id, "  ")
    admin.households.archive(household_id, "moved away")

    archived = admin.households.get(household_id)
    assert archived.is_archived and archived.archive_reason == "moved away"
    assert archived.archived_by == admin.sessions.require().user_id
    with pytest.raises(ValidationError, match="archived"):
        admin.households.update(household_id, household_form(admin.database))
    with pytest.raises(ValidationError, match="archived"):
        admin.households.archive(household_id, "again")
    admin.households.restore(household_id)
    assert not admin.households.get(household_id).is_archived
    with pytest.raises(ValidationError, match="not archived"):
        admin.households.restore(household_id)


def test_pending_registration_blocks_archive(staff):
    _, created = _register(staff, resident_form())
    with pytest.raises(ValidationError, match="pending registrations"):
        staff.households.archive(created.household_id, "test")


def test_purge_needs_permission_password_and_an_archived_record(
    admin, staff, records_world
):
    _, created = _register(admin)
    household_id = created.household_id
    with pytest.raises(ValidationError, match="Only an archived"):
        admin.households.purge(household_id, _password(records_world))
    admin.households.archive(household_id, "duplicate entry")
    with pytest.raises(PermissionDeniedError):
        staff.households.purge(household_id, records_world.staff.password)
    with pytest.raises(AuthenticationError, match="Incorrect password"):
        admin.households.purge(household_id, WRONG)
    assert admin.households.get(household_id).is_archived

    admin.households.purge(household_id, _password(records_world))
    with pytest.raises(RecordNotFoundError):
        admin.households.get(household_id)
    assert audit_rows_of(admin, household_id)[-1] == "PURGE"


def audit_rows_of(services, household_id):
    return [row["action"] for row in services.database.query_all(
        "SELECT action FROM audit_trails WHERE table_name = 'households' "
        "AND record_id = %s ORDER BY audit_id", (household_id,))]


def test_change_household_head(admin):
    _, created = _register(admin, resident_form())
    household_id = created.household_id
    spouse = admin.inhabitants.add(household_id, resident_form()).record_id
    [old_head] = [m for m in admin.households.details(household_id).members
                  if m.id != spouse]

    with pytest.raises(ValidationError, match="different relationship"):
        admin.households.set_head(household_id, spouse, "Head")
    admin.households.set_head(household_id, spouse, "Spouse")

    roles = {m.id: m.relationship_to_head.value
             for m in admin.households.details(household_id).members}
    assert roles == {spouse: "Head", old_head.id: "Spouse"}
    with pytest.raises(ValidationError, match="already the head"):
        admin.households.set_head(household_id, spouse)
    _, other = _register(admin)
    with pytest.raises(ValidationError, match="active member"):
        admin.households.set_head(other.household_id, spouse)


def test_search_filters_sorting_and_paging(admin):
    zone = admin.address.create(LookupKind.ZONE, f"Search {letters()}")
    numbers = [f"SRCH-{letters(6)}-{n}" for n in range(5)]
    ids = [_register(admin, household_number=number, zone_id=zone)[1].household_id
           for number in numbers]
    family = resident_form(relationship_to_head="Head")
    admin.inhabitants.add(ids[2], family)

    def search(**options):
        return admin.households.search(ListQuery(**{"zone_id": zone, **options}))

    first = search(page_size=2)
    assert (first.total, first.page_count, len(first.items)) == (5, 3, 2)
    assert [i.household_number for i in first.items] == sorted(numbers)[:2]
    last = search(page_size=2, page=99)
    assert last.page == 3 and len(last.items) == 1
    assert search(sort="number", descending=True).items[0].household_number == max(numbers)
    assert [i.id for i in search(search=family.last_name).items] == [ids[2]]
    assert search(sort="members", descending=True).items[0].id == ids[2]
    assert search(search=numbers[0].lower()).total == 1

    admin.households.archive(ids[0], "test")
    assert search().total == 4
    assert [i.id for i in search(archived=True).items] == [ids[0]]


@pytest.mark.parametrize("text", ["' OR '1'='1", "%", "_____", "\\", "'; DROP TABLE x; --"])
def test_search_text_is_only_text(admin, text):
    _register(admin)
    assert admin.households.search(ListQuery(search=text)).total == 0


def test_unknown_sort_column_is_refused(admin):
    with pytest.raises(ValidationError, match="sorting"):
        admin.households.search(ListQuery(sort="number; DROP TABLE households"))
