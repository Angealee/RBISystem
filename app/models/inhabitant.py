"""Model of the `inhabitants` table."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from app.models.base import Model, converted


class Sex(StrEnum):
    """Values of inhabitants.sex."""

    MALE = "Male"
    FEMALE = "Female"


class MaritalStatus(StrEnum):
    """Values of inhabitants.marital_status."""

    SINGLE = "Single"
    MARRIED = "Married"
    WIDOWED = "Widow/er"
    SEPARATED = "Separated"


class Relationship(StrEnum):
    """Values of inhabitants.relationship_to_head."""

    HEAD = "Head"
    SPOUSE = "Spouse"
    SON = "Son"
    DAUGHTER = "Daughter"
    FATHER = "Father"
    MOTHER = "Mother"
    BROTHER = "Brother"
    SISTER = "Sister"
    GRANDCHILD = "Grandchild"
    GRANDPARENT = "Grandparent"
    OTHER_RELATIVE = "Other Relative"
    NON_RELATIVE = "Non-relative"


@dataclass(frozen=True)
class Inhabitant(Model):
    """A resident of the barangay.

    Detailed:
        identity_key and head_household_id are computed by the database and
        are read-only. Age is not stored; see v_inhabitant_profile.
    """

    id: int
    household_id: int
    member_number: int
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
    archived_at: datetime | None
    archived_by: int | None
    archive_reason: str | None
    identity_key: str
    head_household_id: int | None
    created_at: datetime
    updated_at: datetime

    @property
    def is_archived(self) -> bool:
        """Whether the record has been soft deleted."""
        return self.archived_at is not None
