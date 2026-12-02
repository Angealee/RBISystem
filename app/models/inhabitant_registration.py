"""Model of the `inhabitant_registrations` table (the approval queue)."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from app.models.base import Model, converted
from app.models.inhabitant import MaritalStatus, Relationship, Sex


class RegistrationStatus(StrEnum):
    """Values of inhabitant_registrations.status."""

    PENDING = "Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"


@dataclass(frozen=True)
class InhabitantRegistration(Model):
    """A resident registration waiting for, or after, review."""

    request_id: int
    household_id: int
    relationship_to_head: Relationship = converted(Relationship)
    last_name: str
    first_name: str
    middle_name: str | None
    ext: str | None
    date_of_birth: date
    place_of_birth: str
    sex: Sex = converted(Sex)
    marital_status: MaritalStatus = converted(MaritalStatus)
    citizenship: str
    occupation: str | None
    status: RegistrationStatus = converted(RegistrationStatus)
    submitted_by: int
    submitted_at: datetime
    reviewed_by: int | None
    reviewed_at: datetime | None
    review_remarks: str | None
    approved_inhabitant_id: int | None
    pending_identity_key: str | None
    updated_at: datetime
