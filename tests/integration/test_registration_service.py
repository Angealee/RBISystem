"""The approval queue."""

import datetime

import pytest

from app.core.exceptions import (
    DuplicateRecordError, PermissionDeniedError, RecordNotFoundError, ValidationError,
)
from app.models.forms import ListQuery
from app.repositories.registration_repository import RegistrationRepository
from tests.integration.helpers import (
    audit_rows, household_form, letters, resident_form, run,
)


def _household(services):
    return services.households.create(household_form(services.database)).household_id


def _submit(staff, household_id, confirm_similar=False, **overrides):
    form = resident_form(**overrides)
    result = staff.inhabitants.add(household_id, form, confirm_similar=confirm_similar)
    assert result.queued
    return form, result.record_id


def _queue(services, **options):
    return services.registrations.queue(ListQuery(**options))


def test_submitters_see_only_their_own_requests(staff, admin, sign_in, new_account):
    household_id = _household(admin)
    _, mine = _submit(staff, household_id)
    colleague = sign_in(new_account())
    _, theirs = _submit(colleague, household_id)

    own = {item.request_id for item in _queue(staff, page_size=200).items}
    assert mine in own and theirs not in own
    everything = {item.request_id for item in _queue(admin, page_size=200).items}
    assert {mine, theirs} <= everything
    with pytest.raises(PermissionDeniedError, match="your own"):
        staff.registrations.details(theirs)
    with pytest.raises(PermissionDeniedError):
        staff.registrations.pending_count()


def test_the_queue_is_oldest_first_and_filters(admin, staff):
    household_id = _household(admin)
    marker = "Q" + letters(7)
    ids = [_submit(staff, household_id, last_name=marker + suffix)[1] for suffix in "abc"]

    waiting = _queue(admin, search=marker)
    assert [i.request_id for i in waiting.items] == ids
    assert _queue(admin, search=marker, descending=True, sort="submitted"
                  ).items[0].request_id == ids[-1]
    assert _queue(admin, search=marker, status="Approved").total == 0
    admin.registrations.reject(ids[0], "Wrong household")
    assert _queue(admin, search=marker, status="Pending").total == 2
    rejected = _queue(admin, search=marker, status="Rejected").items[0]
    assert (rejected.reviewed_by_name, rejected.review_remarks) == (
        "Admin, Rey", "Wrong household")
    assert admin.registrations.pending_count() >= 2
    with pytest.raises(ValidationError, match="sorting"):
        _queue(admin, sort="password")


def test_reviewer_sees_possible_duplicates(admin, staff):
    household_id = _household(admin)
    surname = "D" + letters(7)
    admin.inhabitants.add(household_id, resident_form(
        last_name=surname, first_name="Pedro", date_of_birth=datetime.date(1980, 2, 2)))
    # Pedra/Pedro is also a "very similar name": the submitter confirmed it is someone else.
    _, request_id = _submit(staff, household_id, confirm_similar=True, last_name=surname,
                            first_name="Pedra", date_of_birth=datetime.date(1980, 2, 2))
    _, other_id = _submit(staff, household_id)

    details = admin.registrations.details(request_id)
    assert [(m.full_name.split(",")[0], m.reason, m.archived) for m in details.matches] == [
        (surname, "Same surname and birth date", False)]
    assert details.household_number
    assert admin.registrations.details(other_id).matches == ()
    assert staff.registrations.details(request_id).matches == ()  # reviewers only


def test_approve_creates_the_resident(admin, staff):
    household_id = _household(admin)
    admin.inhabitants.add(household_id, resident_form(relationship_to_head="Head"))
    form, request_id = _submit(staff, household_id)
    before = admin.registrations.pending_count()

    inhabitant_id = admin.registrations.approve(request_id)

    resident = admin.inhabitants.get(inhabitant_id)
    assert (resident.last_name, resident.member_number, resident.household_id) == (
        form.last_name, 2, household_id)
    row = admin.registrations.details(request_id).request
    assert (row.status.value, row.approved_inhabitant_id) == ("Approved", inhabitant_id)
    assert row.reviewed_by == admin.sessions.require().user_id
    assert admin.registrations.pending_count() == before - 1
    actions = [a["action"] for a in audit_rows(
        admin.database, "inhabitant_registrations", request_id)]
    assert actions == ["CREATE", "APPROVE"]
    assert staff.registrations.queue(ListQuery(search=form.last_name)).items[0].status == \
        "Approved"
    with pytest.raises(ValidationError, match="already approved"):
        admin.registrations.approve(request_id)
    with pytest.raises(ValidationError, match="already approved"):
        admin.registrations.reject(request_id, "Too late")


def test_reject_needs_remarks_and_is_final(admin, staff):
    _, request_id = _submit(staff, _household(admin))
    with pytest.raises(ValidationError, match="Remarks is required"):
        admin.registrations.reject(request_id, "  ")
    admin.registrations.reject(request_id, "Missing documents")
    seen = staff.registrations.queue(ListQuery(status="Rejected")).items
    assert next(i for i in seen if i.request_id == request_id).review_remarks == \
        "Missing documents"
    with pytest.raises(ValidationError, match="already rejected"):
        admin.registrations.approve(request_id)
    with pytest.raises(RecordNotFoundError):
        admin.registrations.reject(999999, "x")


def test_standard_user_cannot_decide(admin, staff):
    _, request_id = _submit(staff, _household(admin))
    with pytest.raises(PermissionDeniedError):
        staff.registrations.approve(request_id)
    with pytest.raises(PermissionDeniedError):
        staff.registrations.reject(request_id, "no")
    assert admin.registrations.details(request_id).request.status.value == "Pending"


def test_a_reviewer_cannot_decide_their_own_request(admin, records_world):
    household_id = _household(admin)
    own = RegistrationRepository(admin.database).insert(
        household_id, admin.sessions.require().user_id, resident_form())
    with pytest.raises(ValidationError, match="submitted yourself"):
        admin.registrations.approve(own)
    with pytest.raises(ValidationError, match="submitted yourself"):
        admin.registrations.reject(own, "no")


def test_approval_rechecks_duplicates_and_the_head_rule(admin, staff, records_dba):
    household_id = _household(admin)
    # Someone else records the same person after the request was filed.
    form, request_id = _submit(staff, household_id)
    run(records_dba,
        "INSERT INTO inhabitants (household_id, member_number, relationship_to_head, "
        "last_name, first_name, date_of_birth, place_of_birth, sex, marital_status, "
        "citizenship) VALUES (%s, 1, 'Son', %s, %s, %s, 'Elsewhere', 'Female', 'Single', "
        "'Filipino')", (household_id, form.last_name, form.first_name, form.date_of_birth))
    with pytest.raises(DuplicateRecordError, match="already recorded"):
        admin.registrations.approve(request_id)
    admin.registrations.reject(request_id, "Already recorded")

    # A head is requested, then a head is added directly.
    second = _household(admin)
    _, head_request = _submit(staff, second, relationship_to_head="Head")
    admin.inhabitants.add(second, resident_form(relationship_to_head="Head"))
    with pytest.raises(ValidationError, match="already has a head"):
        admin.registrations.approve(head_request)
    admin.registrations.reject(head_request, "The household has a head")
    assert len(admin.households.details(second).members) == 1
