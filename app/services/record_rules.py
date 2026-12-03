"""Rules shared by the household and resident services."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date

from app.algorithms.duplicates import similar_names
from app.core.exceptions import (
    ConfirmationNeededError, ConflictError, DuplicateRecordError, RecordNotFoundError,
    SimilarRecordError, ValidationError,
)
from app.models.listings import PossibleMatch
from app.models.forms import ListQuery
from app.models.household import Household
from app.models.inhabitant import Relationship
from app.models.listings import Page
from app.repositories.household_repository import HouseholdRepository
from app.repositories.inhabitant_repository import InhabitantRepository
from app.repositories.registration_repository import RegistrationRepository
from app.utils.validators import (
    CHILD_RELATIONSHIPS, SEARCH_LENGTH, age_order_wrong, clean_text,
)

MAXIMUM_PAGE_SIZE = 200
HOUSEHOLD_HAS_HEAD = "This household already has a head. Choose another relationship."


def ensure_current(record, expected_updated_at) -> None:
    """Summary: Refuse to overwrite a change made since the form was opened.

    Raises:
        ConflictError: The record's updated_at moved on.
    """
    if expected_updated_at is not None and record.updated_at != expected_updated_at:
        raise ConflictError(
            "This record was changed by someone else. Close the form and open it again."
        )


def locked_active_household(households: HouseholdRepository, household_id: int) -> Household:
    """Summary: Lock a household that can receive changes.

    Raises:
        RecordNotFoundError: No such household.
        ValidationError: It is archived.
    """
    household = households.lock(household_id)
    if household is None:
        raise RecordNotFoundError("The household no longer exists.")
    if household.is_archived:
        raise ValidationError(
            f"Household {household.household_number} is archived. Restore it first.")
    return household


def ensure_new_person(
    households: HouseholdRepository,
    inhabitants: InhabitantRepository,
    registrations: RegistrationRepository,
    form,
    exclude_id: int = 0,
) -> None:
    """Summary: Refuse a person who is already recorded or waiting for approval.

    Detailed:
        Gives a helpful message. The unique keys in the database remain the
        guarantee when two users act at once.

    Raises:
        DuplicateRecordError: Same name and birth date already exist.
    """
    existing = inhabitants.find_same_person(form, exclude_id)
    if existing is not None:
        number = households.find(existing.household_id).household_number
        if existing.is_archived:
            raise DuplicateRecordError(
                f"This person has an archived record in household {number}. "
                "Restore that record instead of adding a new one.")
        raise DuplicateRecordError(
            f"This person is already registered in household {number}.")
    if registrations.pending_exists(form):
        raise DuplicateRecordError(
            "A registration for this person is already waiting for approval.")


def similar_people(inhabitants: InhabitantRepository, form, exclude_id: int = 0):
    """Summary: Residents with the same birth date and a name a letter or two away.

    Detailed:
        Catches typing slips that the exact-duplicate check cannot (Garsia for
        Garcia). Candidates are the residents born on the same date, so only a
        handful of Levenshtein comparisons are made.

    Returns:
        PossibleMatch rows, nearest first (empty when nobody is close).
    """
    candidates = inhabitants.same_birth_date(form.date_of_birth, exclude_id)
    close = similar_names(
        f"{form.last_name} {form.first_name}", candidates,
        lambda person: f"{person.last_name} {person.first_name}")
    return tuple(
        PossibleMatch(
            id=item.record.id,
            full_name=f"{item.record.last_name}, {item.record.first_name}"
                      + (f" {item.record.middle_name}" if item.record.middle_name else ""),
            date_of_birth=form.date_of_birth,
            household_number=item.record.household_number,
            archived=item.record.archived,
            reason=f"Similar name ({item.distance} letter{'s' if item.distance > 1 else ''} "
                   "apart), same birth date",
        )
        for item in close
    )


def age_warnings(
    inhabitants: InhabitantRepository, household_id: int, relationship: str, born: date,
    exclude_id: int = 0,
) -> list[str]:
    """Summary: Where birth dates contradict "child of" or "parent of" the head.

    Detailed:
        For a member, the date is compared with the head's. For a head, every
        child and parent already in the household is compared with it.

    Args:
        exclude_id: The resident being changed, so it is not compared with itself.
    """
    if relationship == Relationship.HEAD.value:
        return [
            f"Date of birth: {member.first_name} {member.last_name} is recorded as "
            f"{member.relationship_to_head.value} (born {member.date_of_birth}), which does "
            "not fit a head born on this date."
            for member in inhabitants.members(household_id)
            if member.id != exclude_id
            and age_order_wrong(member.relationship_to_head.value, member.date_of_birth, born)
        ]
    head = inhabitants.active_head(household_id, exclude_id)
    if head is None or not age_order_wrong(relationship, born, head.date_of_birth):
        return []
    order = "younger" if relationship in CHILD_RELATIONSHIPS else "older"
    return [f"Relationship to household head: a {relationship} should be {order} than the "
            f"head, who was born {head.date_of_birth}."]


def ensure_confirmed(warnings: list[str], confirmed: bool) -> None:
    """Summary: Ask the user to check the warnings before saving.

    Raises:
        ConfirmationNeededError: There are warnings and the user has not confirmed.
    """
    if warnings and not confirmed:
        raise ConfirmationNeededError(
            [*warnings, "If this is correct, press the button again to save anyway."])


def ensure_not_similar(
    inhabitants: InhabitantRepository, form, confirmed: bool, warnings: Sequence[str] = (),
) -> None:
    """Summary: Ask for confirmation when a very similar resident exists.

    Detailed:
        Other warnings about the same entry are shown in the same message, so
        one confirmation never hides a warning the user has not seen.

    Raises:
        SimilarRecordError: Similar residents exist and the user has not confirmed.
        ConfirmationNeededError: Only the other warnings apply.
    """
    if confirmed:
        return
    matches = similar_people(inhabitants, form)
    if not matches:
        ensure_confirmed(list(warnings), confirmed)
        return
    names = "; ".join(
        f"{m.full_name} (household {m.household_number}"
        f"{', archived' if m.archived else ''})" for m in matches[:3])
    raise SimilarRecordError([
        *warnings,
        f"A resident with a very similar name and the same birth date exists: {names}. "
        "If this is a different person, press the button again to add anyway."], matches)


def prepared_query(query: ListQuery, default_sort: str) -> ListQuery:
    """Summary: Clean the search text and keep paging values in range."""
    return replace(
        query,
        search=clean_text(query.search)[:SEARCH_LENGTH],
        sort=query.sort or default_sort,
        page=max(1, query.page),
        page_size=min(max(1, query.page_size), MAXIMUM_PAGE_SIZE),
    )


def fetch_page(search, count, query: ListQuery) -> Page:
    """Summary: Count and fetch, moving back if the requested page no longer exists.

    Args:
        search: Function returning the rows of a ListQuery.
        count: Function returning how many rows match a ListQuery.
        query: What to show.
    """
    total = count(query)
    last_page = Page((), total, 1, query.page_size).page_count
    if query.page > last_page:
        query = replace(query, page=last_page)
    return Page(search(query), total, query.page, query.page_size)
