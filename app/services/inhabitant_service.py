"""Resident records.

Detailed:
    Adding a resident either saves directly (inhabitant.create) or files a
    registration for approval (registration.submit). "Delete" archives. An
    Administrator may purge an archived record after confirming their password.

    Locking order, used everywhere to avoid deadlocks: household(s) first, in
    ascending id order, then the resident row.
"""

from dataclasses import dataclass
from datetime import datetime

from app.core.database import Database
from app.core.exceptions import ConflictError, RecordNotFoundError, ValidationError
from app.core.permissions import Permission
from app.models.forms import ListQuery, ResidentForm
from app.models.inhabitant import Inhabitant, Relationship
from app.models.listings import Page, ResidentListItem
from app.repositories.household_repository import HouseholdRepository
from app.repositories.inhabitant_repository import InhabitantRepository
from app.repositories.registration_repository import RegistrationRepository
from app.services.access_service import AccessService
from app.services.auth_service import AuthService
from app.services.db_errors import translated_errors
from app.services.record_rules import (
    HOUSEHOLD_HAS_HEAD, age_warnings, ensure_confirmed, ensure_current, ensure_new_person,
    ensure_not_similar, fetch_page, locked_active_household, prepared_query,
)
from app.utils.validators import (
    relationship_problem, validate_reason, validate_relationship, validate_resident,
)

DEFAULT_SORT = "name"
SAVE_CONFLICT = "This person or household head was just saved by someone else."


@dataclass(frozen=True)
class AddResult:
    """Outcome of adding a resident."""

    queued: bool    # True: waiting for approval
    record_id: int  # inhabitant id, or registration request id when queued


class InhabitantService:
    """Business rules for residents."""

    def __init__(self, database: Database, access: AccessService, auth: AuthService) -> None:
        self._database = database
        self._access = access
        self._auth = auth
        self._households = HouseholdRepository(database)
        self._inhabitants = InhabitantRepository(database)
        self._registrations = RegistrationRepository(database)

    # ------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------
    def search(self, query: ListQuery) -> Page[ResidentListItem]:
        """Summary: One page of residents."""
        self._access.require(Permission.INHABITANT_VIEW)
        return fetch_page(
            self._inhabitants.search, self._inhabitants.count,
            prepared_query(query, DEFAULT_SORT))

    def get(self, inhabitant_id: int) -> Inhabitant:
        """Summary: One resident record.

        Raises:
            RecordNotFoundError: It no longer exists.
        """
        self._access.require(Permission.INHABITANT_VIEW)
        return self._found(self._inhabitants.find(inhabitant_id))

    # ------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------
    def add(
        self, household_id: int | None, form: ResidentForm, confirm_similar: bool = False
    ) -> AddResult:
        """Summary: Record a new resident, or queue the registration.

        Detailed:
            One transaction that locks the household, checks duplicates and the
            head rule, and (when saving directly) allocates the member number.
            An exact duplicate is refused. A very similar name born on the same
            date (one or two letters apart), or a child or parent whose age does
            not fit the head, is refused once so that a slip is noticed; the
            user confirms with confirm_similar=True.

        Raises:
            ValidationError: Invalid fields or household.
            DuplicateRecordError: The person is already recorded or queued.
            SimilarRecordError: A very similar resident exists and was not confirmed.
            ConfirmationNeededError: The ages do not fit and were not confirmed.
        """
        direct = self._access.allows(Permission.INHABITANT_CREATE)
        session = self._access.require(
            Permission.INHABITANT_CREATE if direct else Permission.REGISTRATION_SUBMIT)
        if household_id is None:
            raise ValidationError("Choose a household.")
        form = validate_resident(form)

        with translated_errors(duplicate=SAVE_CONFLICT):
            with self._database.transaction():
                locked_active_household(self._households, household_id)
                ensure_new_person(
                    self._households, self._inhabitants, self._registrations, form)
                self._ensure_head_free(household_id, form.relationship_to_head)
                ensure_not_similar(
                    self._inhabitants, form, confirm_similar,
                    age_warnings(self._inhabitants, household_id,
                                 form.relationship_to_head, form.date_of_birth))
                if direct:
                    number = self._inhabitants.next_member_number(household_id)
                    record_id = self._inhabitants.insert(household_id, number, form)
                else:
                    record_id = self._registrations.insert(
                        household_id, session.user_id, form)
        return AddResult(queued=not direct, record_id=record_id)

    def update(
        self, inhabitant_id: int, form: ResidentForm,
        expected_updated_at: datetime | None = None, confirmed: bool = False,
    ) -> None:
        """Summary: Save edited details of an active resident.

        Raises:
            ConflictError: Someone changed it since the form was opened.
            ConfirmationNeededError: The new ages do not fit and were not confirmed.
        """
        self._access.require(Permission.INHABITANT_UPDATE)
        form = validate_resident(form)
        household_id = self._found(self._inhabitants.find(inhabitant_id)).household_id
        with translated_errors(duplicate=SAVE_CONFLICT):
            with self._database.transaction():
                record = self._lock_in_household(inhabitant_id, household_id)
                self._ensure_active(record)
                ensure_current(record, expected_updated_at)
                ensure_new_person(
                    self._households, self._inhabitants, self._registrations, form,
                    exclude_id=inhabitant_id)
                self._ensure_head_free(
                    household_id, form.relationship_to_head, inhabitant_id)
                # Only when it matters, so other corrections are not interrupted.
                if (form.relationship_to_head != record.relationship_to_head.value
                        or form.date_of_birth != record.date_of_birth):
                    ensure_confirmed(age_warnings(
                        self._inhabitants, household_id, form.relationship_to_head,
                        form.date_of_birth, inhabitant_id), confirmed)
                self._inhabitants.update(inhabitant_id, form)

    def transfer(self, inhabitant_id: int, target_household_id: int | None,
                 relationship: str, confirmed: bool = False) -> None:
        """Summary: Move a resident to another household.

        Detailed:
            One transaction locking both households (lowest id first). The
            resident receives the next member number of the new household.
        """
        self._access.require(Permission.INHABITANT_UPDATE)
        validate_relationship(relationship)
        if target_household_id is None:
            raise ValidationError("Choose the new household.")
        source_id = self._found(self._inhabitants.find(inhabitant_id)).household_id
        if source_id == target_household_id:
            raise ValidationError("The resident already belongs to that household.")

        with translated_errors(duplicate=SAVE_CONFLICT):
            with self._database.transaction():
                for household_id in sorted((source_id, target_household_id)):
                    locked_active_household(self._households, household_id)
                record = self._inhabitants.lock(inhabitant_id)
                self._ensure_unmoved(record, source_id)
                self._ensure_active(record)
                self._ensure_head_free(target_household_id, relationship)
                problem = relationship_problem(relationship, record.sex.value)
                if problem:
                    raise ValidationError(problem)
                ensure_confirmed(age_warnings(
                    self._inhabitants, target_household_id, relationship,
                    record.date_of_birth, inhabitant_id), confirmed)
                number = self._inhabitants.next_member_number(target_household_id)
                self._inhabitants.move(
                    inhabitant_id, target_household_id, number, relationship)

    def archive(self, inhabitant_id: int, reason: str) -> None:
        """Summary: Soft delete a resident record."""
        session = self._access.require(Permission.INHABITANT_ARCHIVE)
        reason = validate_reason(reason)
        household_id = self._found(self._inhabitants.find(inhabitant_id)).household_id
        with translated_errors():
            with self._database.transaction():
                record = self._lock_in_household(inhabitant_id, household_id)
                self._ensure_active(record)
                self._inhabitants.archive(inhabitant_id, session.user_id, reason)

    def restore(self, inhabitant_id: int) -> None:
        """Summary: Bring an archived record back.

        Raises:
            ValidationError: The household is archived, or it has another head
                now and this record is also a head.
        """
        self._access.require(Permission.INHABITANT_RESTORE)
        household_id = self._found(self._inhabitants.find(inhabitant_id)).household_id
        with translated_errors(duplicate=SAVE_CONFLICT):
            with self._database.transaction():
                locked_active_household(self._households, household_id)
                record = self._inhabitants.lock(inhabitant_id)
                self._ensure_unmoved(record, household_id)
                if not record.is_archived:
                    raise ValidationError("This record is not archived.")
                if (record.relationship_to_head is Relationship.HEAD
                        and self._inhabitants.active_head(household_id) is not None):
                    raise ValidationError(
                        "The household has a new head. Change the current head's "
                        "relationship before restoring this record.")
                self._inhabitants.restore(inhabitant_id)

    def purge(self, inhabitant_id: int, password: str) -> None:
        """Summary: Permanently delete an archived record.

        Detailed:
            Requires the permission and the user's password. The database
            procedure checks both the permission and the record again.
        """
        session = self._access.require(Permission.INHABITANT_PURGE)
        self._auth.verify_current_password(password, "Purge confirmation")
        with translated_errors():
            self._inhabitants.purge(inhabitant_id, session.user_id)

    # ------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------
    def _lock_in_household(self, inhabitant_id: int, household_id: int) -> Inhabitant:
        if self._households.lock(household_id) is None:
            raise RecordNotFoundError("The household no longer exists.")
        record = self._inhabitants.lock(inhabitant_id)
        self._ensure_unmoved(record, household_id)
        return record

    def _ensure_head_free(self, household_id: int, relationship: str,
                          exclude_id: int = 0) -> None:
        if (relationship == Relationship.HEAD.value
                and self._inhabitants.active_head(household_id, exclude_id) is not None):
            raise ValidationError(HOUSEHOLD_HAS_HEAD)

    def _ensure_unmoved(self, record: Inhabitant | None, household_id: int) -> None:
        self._found(record)
        if record.household_id != household_id:
            raise ConflictError("This resident was just transferred. Refresh the list.")

    @staticmethod
    def _ensure_active(record: Inhabitant) -> None:
        if record.is_archived:
            raise ValidationError("This record is archived. Restore it first.")

    @staticmethod
    def _found(record):
        if record is None:
            raise RecordNotFoundError("The resident record no longer exists.")
        return record
