"""The registration approval queue.

Detailed:
    A user without inhabitant.create files a registration (InhabitantService
    does that). A reviewer (registration.review) approves it, which creates
    the resident in the same transaction, or rejects it with remarks. The queue
    is read oldest first. A reviewer cannot decide their own registration.
    Submitters see only their own requests and the decision made on them.
"""

from app.core.database import Database
from app.core.exceptions import (
    DuplicateRecordError, PermissionDeniedError, RecordNotFoundError, ValidationError,
)
from app.core.permissions import Permission
from app.models.forms import ListQuery, ResidentForm
from app.models.inhabitant import Relationship
from app.models.inhabitant_registration import InhabitantRegistration, RegistrationStatus
from app.models.listings import Page, RegistrationDetails, RegistrationListItem
from app.repositories.household_repository import HouseholdRepository
from app.repositories.inhabitant_repository import InhabitantRepository
from app.repositories.registration_repository import RegistrationRepository
from app.services.access_service import AccessService
from app.services.db_errors import translated_errors
from app.services.record_rules import (
    HOUSEHOLD_HAS_HEAD, fetch_page, locked_active_household, prepared_query, similar_people,
)
from app.utils.validators import validate_remarks

DEFAULT_SORT = "submitted"
OWN_REQUEST = "You cannot decide a registration that you submitted yourself."


def form_of(request: InhabitantRegistration) -> ResidentForm:
    """Summary: The resident details stored in a registration."""
    return ResidentForm(
        last_name=request.last_name, first_name=request.first_name,
        middle_name=request.middle_name, ext=request.ext,
        date_of_birth=request.date_of_birth, place_of_birth=request.place_of_birth,
        sex=request.sex.value, marital_status=request.marital_status.value,
        citizenship=request.citizenship, occupation=request.occupation,
        relationship_to_head=request.relationship_to_head.value,
    )


class RegistrationService:
    """Business rules for resident registrations."""

    def __init__(self, database: Database, access: AccessService) -> None:
        self._database = database
        self._access = access
        self._registrations = RegistrationRepository(database)
        self._households = HouseholdRepository(database)
        self._inhabitants = InhabitantRepository(database)

    # ------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------
    def can_review(self) -> bool:
        """Summary: Whether the user decides registrations."""
        return self._access.allows(Permission.REGISTRATION_REVIEW)

    def queue(self, query: ListQuery) -> Page[RegistrationListItem]:
        """Summary: One page of registrations.

        Detailed:
            Reviewers see everyone's; other users see only their own.
        """
        submitted_by = None
        if not self.can_review():
            submitted_by = self._access.require(Permission.REGISTRATION_SUBMIT).user_id
        return fetch_page(
            lambda q: self._registrations.search(q, submitted_by),
            lambda q: self._registrations.count(q, submitted_by),
            prepared_query(query, DEFAULT_SORT),
        )

    def pending_count(self) -> int:
        """Summary: Registrations waiting for a decision (reviewers only)."""
        self._access.require(Permission.REGISTRATION_REVIEW)
        return self._registrations.pending_total()

    def details(self, request_id: int) -> RegistrationDetails:
        """Summary: One request, its household and possible duplicate residents.

        Raises:
            PermissionDeniedError: Not a reviewer, and not the submitter.
        """
        reviewer = self.can_review()
        session = self._access.require(
            Permission.REGISTRATION_REVIEW if reviewer else Permission.REGISTRATION_SUBMIT)
        request = self._found(self._registrations.find(request_id))
        if not reviewer and request.submitted_by != session.user_id:
            raise PermissionDeniedError("You can only open your own registrations.")
        household = self._households.list_item(request.household_id)
        return RegistrationDetails(
            request=request,
            household_number=household.household_number,
            address=", ".join(part for part in (
                f"{household.house_no} {household.street_name}", household.sitio_name,
                household.zone_name) if part),
            submitted_by_name=self._submitter_name(request.submitted_by),
            matches=self._matches_for(request) if reviewer else (),
        )

    def _matches_for(self, request: InhabitantRegistration):
        """Possible duplicates: SQL matches first, then similar names (Levenshtein)."""
        form = form_of(request)
        found = list(self._inhabitants.possible_matches(form))
        known = {match.id for match in found}
        found += [m for m in similar_people(self._inhabitants, form) if m.id not in known]
        return tuple(found)

    # ------------------------------------------------------------
    # Deciding
    # ------------------------------------------------------------
    def approve(self, request_id: int) -> int:
        """Summary: Approve a pending registration and create the resident.

        Detailed:
            One transaction: lock the household, lock the request, re-check the
            duplicate and head rules, allocate the member number, insert the
            resident and mark the request approved.

        Returns:
            The id of the new resident.

        Raises:
            ValidationError: Already decided, own request, archived household,
                or the household already has a head.
            DuplicateRecordError: The person has since been recorded.
        """
        session = self._access.require(Permission.REGISTRATION_REVIEW)
        household_id = self._found(self._registrations.find(request_id)).household_id
        with translated_errors(duplicate="This person was just recorded by someone else."):
            with self._database.transaction():
                locked_active_household(self._households, household_id)
                request = self._lock_pending(request_id, household_id, session.user_id)
                form = form_of(request)
                existing = self._inhabitants.find_same_person(form)
                if existing is not None:
                    number = self._households.find(existing.household_id).household_number
                    raise DuplicateRecordError(
                        f"This person is already recorded in household {number}. "
                        "Reject the registration and say so in the remarks.")
                if (request.relationship_to_head is Relationship.HEAD
                        and self._inhabitants.active_head(household_id) is not None):
                    raise ValidationError(
                        f"{HOUSEHOLD_HAS_HEAD} Reject this registration, or change the "
                        "current head first.")
                number = self._inhabitants.next_member_number(household_id)
                inhabitant_id = self._inhabitants.insert(household_id, number, form)
                self._registrations.mark_approved(request_id, session.user_id, inhabitant_id)
        return inhabitant_id

    def reject(self, request_id: int, remarks: str) -> None:
        """Summary: Reject a pending registration, saying why.

        Raises:
            ValidationError: Remarks missing, already decided, or own request.
        """
        session = self._access.require(Permission.REGISTRATION_REVIEW)
        remarks = validate_remarks(remarks)
        household_id = self._found(self._registrations.find(request_id)).household_id
        with translated_errors():
            with self._database.transaction():
                # Same lock order as approve: household first. A household that has
                # been archived since can still have its requests rejected.
                self._households.lock(household_id)
                self._lock_pending(request_id, household_id, session.user_id)
                self._registrations.mark_rejected(request_id, session.user_id, remarks)

    # ------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------
    def _lock_pending(
        self, request_id: int, household_id: int, reviewer_id: int
    ) -> InhabitantRegistration:
        request = self._found(self._registrations.lock(request_id))
        if request.status is not RegistrationStatus.PENDING:
            raise ValidationError(
                f"This registration was already {request.status.value.lower()}.")
        if request.household_id != household_id:
            raise ValidationError("The registration changed. Close it and open it again.")
        if request.submitted_by == reviewer_id:
            raise ValidationError(OWN_REQUEST)
        return request

    def _submitter_name(self, user_id: int) -> str:
        return self._registrations.submitter_name(user_id)

    @staticmethod
    def _found(record):
        if record is None:
            raise RecordNotFoundError("That registration no longer exists.")
        return record
