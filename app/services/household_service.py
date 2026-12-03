"""Household registration and maintenance.

Detailed:
    "Delete" archives a household, which is possible only when it has no active
    member and no pending registration. An Administrator may purge an archived,
    empty household after confirming their password.
"""

from dataclasses import dataclass, replace
from datetime import datetime

from app.core.database import Database
from app.core.exceptions import (
    DuplicateRecordError, RecordNotFoundError, ValidationError,
)
from app.core.permissions import Permission
from app.models.forms import HouseholdForm, ListQuery, ResidentForm
from app.models.household import Household
from app.models.inhabitant import Inhabitant, Relationship
from app.models.listings import HouseholdListItem, HouseholdOption, Page
from app.repositories.barangay_repository import BarangayRepository
from app.repositories.household_repository import HouseholdRepository
from app.repositories.inhabitant_repository import InhabitantRepository
from app.repositories.registration_repository import RegistrationRepository
from app.services.access_service import AccessService
from app.services.auth_service import AuthService
from app.services.db_errors import translated_errors
from app.services.record_rules import (
    ensure_confirmed, ensure_current, ensure_new_person, ensure_not_similar, fetch_page,
    locked_active_household, prepared_query,
)
from app.utils.validators import (
    age_order_wrong, relationship_problem, validate_household, validate_reason,
    validate_relationship, validate_resident,
)

DEFAULT_SORT = "number"
SAVE_CONFLICT = "That household number or person was just saved by someone else."


@dataclass(frozen=True)
class HouseholdDetails:
    """A household with its active members."""

    summary: HouseholdListItem
    members: tuple[Inhabitant, ...]


@dataclass(frozen=True)
class NewHousehold:
    """Result of registering a household."""

    household_id: int
    head_queued: bool  # True when the head waits for approval


class HouseholdService:
    """Business rules for households."""

    def __init__(self, database: Database, access: AccessService, auth: AuthService) -> None:
        self._database = database
        self._access = access
        self._auth = auth
        self._households = HouseholdRepository(database)
        self._inhabitants = InhabitantRepository(database)
        self._registrations = RegistrationRepository(database)
        self._barangays = BarangayRepository(database)

    # ------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------
    def search(self, query: ListQuery) -> Page[HouseholdListItem]:
        """Summary: One page of households."""
        self._access.require(Permission.HOUSEHOLD_VIEW)
        return fetch_page(
            self._households.search, self._households.count,
            prepared_query(query, DEFAULT_SORT))

    def get(self, household_id: int) -> Household:
        """Summary: One household.

        Raises:
            RecordNotFoundError: It no longer exists.
        """
        self._access.require(Permission.HOUSEHOLD_VIEW)
        return self._found(self._households.find(household_id))

    def details(self, household_id: int) -> HouseholdDetails:
        """Summary: Address names and active members of a household."""
        self._access.require(Permission.HOUSEHOLD_VIEW)
        summary = self._found(self._households.list_item(household_id))
        return HouseholdDetails(summary, self._inhabitants.members(household_id))

    def options(self) -> tuple[HouseholdOption, ...]:
        """Summary: Active households for drop-downs."""
        self._access.require(Permission.HOUSEHOLD_VIEW)
        return self._households.options()

    def suggest_number(self) -> str:
        """Summary: An unused household number such as HH-0007."""
        self._access.require(Permission.HOUSEHOLD_CREATE)
        barangay = self._barangay()
        sequence = self._households.highest_id() + 1
        while self._households.number_taken(barangay.id, f"HH-{sequence:04d}"):
            sequence += 1
        return f"HH-{sequence:04d}"

    # ------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------
    def create(
        self, form: HouseholdForm, head: ResidentForm | None = None,
        confirm_similar: bool = False,
    ) -> NewHousehold:
        """Summary: Register a household, optionally with its head.

        Detailed:
            One transaction: if the head cannot be saved, the household is not
            saved either. A user without inhabitant.create sends the head to
            the approval queue.

        Raises:
            ValidationError: Invalid fields.
            DuplicateRecordError: Number or person already recorded.
        """
        session = self._access.require(Permission.HOUSEHOLD_CREATE)
        form = validate_household(form)
        direct = False
        if head is not None:
            head = validate_resident(
                replace(head, relationship_to_head=Relationship.HEAD.value))
            direct = self._access.allows(Permission.INHABITANT_CREATE)
            if not direct:
                self._access.require(Permission.REGISTRATION_SUBMIT)

        with translated_errors(duplicate=SAVE_CONFLICT):
            with self._database.transaction():
                barangay = self._barangay()
                self._ensure_free_number(barangay.id, form.household_number)
                household_id = self._households.insert(barangay.id, form)
                if head is not None:
                    ensure_new_person(
                        self._households, self._inhabitants, self._registrations, head)
                    ensure_not_similar(self._inhabitants, head, confirm_similar)
                    if direct:
                        self._inhabitants.insert(household_id, 1, head)
                    else:
                        self._registrations.insert(household_id, session.user_id, head)
        return NewHousehold(household_id, head_queued=head is not None and not direct)

    def update(
        self, household_id: int, form: HouseholdForm,
        expected_updated_at: datetime | None = None,
    ) -> None:
        """Summary: Save edited details of an active household.

        Raises:
            ConflictError: Someone changed it since the form was opened.
        """
        self._access.require(Permission.HOUSEHOLD_UPDATE)
        form = validate_household(form)
        with translated_errors(duplicate=SAVE_CONFLICT):
            with self._database.transaction():
                household = locked_active_household(self._households, household_id)
                ensure_current(household, expected_updated_at)
                self._ensure_free_number(
                    household.barangay_id, form.household_number, household_id)
                self._households.update(household_id, form)

    def archive(self, household_id: int, reason: str) -> None:
        """Summary: Soft delete a household that nobody depends on.

        Raises:
            ValidationError: Active members or pending registrations remain.
        """
        session = self._access.require(Permission.HOUSEHOLD_ARCHIVE)
        reason = validate_reason(reason)
        with translated_errors():
            with self._database.transaction():
                locked_active_household(self._households, household_id)
                members = self._inhabitants.active_count(household_id)
                if members:
                    raise ValidationError(
                        f"Archive or transfer the {members} active member(s) first.")
                if self._registrations.pending_count(household_id):
                    raise ValidationError(
                        "Review the pending registrations of this household first.")
                self._households.archive(household_id, session.user_id, reason)

    def restore(self, household_id: int) -> None:
        """Summary: Bring an archived household back."""
        self._access.require(Permission.HOUSEHOLD_RESTORE)
        with translated_errors():
            with self._database.transaction():
                household = self._found(self._households.lock(household_id))
                if not household.is_archived:
                    raise ValidationError("This household is not archived.")
                self._households.restore(household_id)

    def purge(self, household_id: int, password: str) -> None:
        """Summary: Permanently delete an archived, empty household.

        Detailed:
            Requires the permission and the user's password. The database
            procedure checks both the permission and the record again.
        """
        session = self._access.require(Permission.HOUSEHOLD_PURGE)
        self._auth.verify_current_password(password, "Purge confirmation")
        with translated_errors():
            self._households.purge(household_id, session.user_id)

    def set_head(
        self, household_id: int, inhabitant_id: int,
        previous_head_relationship: str = Relationship.OTHER_RELATIVE.value,
        confirmed: bool = False,
    ) -> None:
        """Summary: Make a member the household head.

        Detailed:
            The former head is changed first, in the same transaction, because
            the database allows only one active head per household.

        Args:
            previous_head_relationship: What the former head becomes.
        """
        self._access.require(Permission.INHABITANT_UPDATE)
        validate_relationship(previous_head_relationship)
        if previous_head_relationship == Relationship.HEAD.value:
            raise ValidationError("The former head needs a different relationship.")
        with translated_errors():
            with self._database.transaction():
                locked_active_household(self._households, household_id)
                member = self._inhabitants.lock(inhabitant_id)
                if (member is None or member.household_id != household_id
                        or member.is_archived):
                    raise ValidationError("Choose an active member of this household.")
                current = self._inhabitants.active_head(household_id)
                if current is not None:
                    if current.id == inhabitant_id:
                        raise ValidationError("This member is already the head.")
                    problem = relationship_problem(
                        previous_head_relationship, current.sex.value)
                    if problem:
                        raise ValidationError(problem)
                    if age_order_wrong(previous_head_relationship, current.date_of_birth,
                                       member.date_of_birth):
                        ensure_confirmed([
                            "Relationship of the former head: the ages do not fit "
                            f"{previous_head_relationship} of the new head."], confirmed)
                    self._inhabitants.set_relationship(current.id, previous_head_relationship)
                self._inhabitants.set_relationship(inhabitant_id, Relationship.HEAD.value)

    # ------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------
    def _barangay(self):
        barangay = self._barangays.current()
        if barangay is None:
            raise ValidationError("No barangay is configured. Run the database setup.")
        return barangay

    def _ensure_free_number(self, barangay_id: int, number: str, exclude_id: int = 0) -> None:
        if self._households.number_taken(barangay_id, number, exclude_id):
            raise DuplicateRecordError(f"Household number {number} is already used.")

    @staticmethod
    def _found(record):
        if record is None:
            raise RecordNotFoundError("The household no longer exists.")
        return record
