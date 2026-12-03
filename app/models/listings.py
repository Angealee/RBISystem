"""Read-only rows that join several tables, for lists and drop-downs.

Detailed:
    These are not table models (see MODELS_BY_TABLE); each one is the shape of
    one query result.
"""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from math import ceil
from typing import Generic, TypeVar

from app.models.base import Model, converted
from app.models.inhabitant_registration import InhabitantRegistration
from app.models.permission import Permission as PermissionRow
from app.models.role import Role
from app.models.user import AccountStatus
from app.structures.tree import Tree

RowType = TypeVar("RowType")


class LookupKind(StrEnum):
    """The three kinds of address classification."""

    STREET = "Street"
    ZONE = "Zone"
    SITIO = "Sitio"


@dataclass(frozen=True)
class LookupItem(Model):
    """A street, zone or sitio with the number of households using it."""

    id: int
    name: str
    household_count: int


@dataclass(frozen=True)
class AddressChoices:
    """Everything the address drop-downs need."""

    streets: tuple[LookupItem, ...]
    zones: tuple[LookupItem, ...]
    sitios: tuple[LookupItem, ...]


@dataclass(frozen=True)
class HouseholdListItem(Model):
    """One row of the household list."""

    id: int
    household_number: str
    house_no: str
    street_name: str
    zone_name: str | None
    sitio_name: str | None
    head_name: str | None
    member_count: int = converted(int)
    archived_at: datetime | None
    updated_at: datetime


@dataclass(frozen=True)
class HouseholdOption(Model):
    """An active household offered in a drop-down."""

    id: int
    household_number: str
    address: str


@dataclass(frozen=True)
class ResidentListItem(Model):
    """One row of the resident list."""

    id: int
    household_id: int
    household_number: str
    member_number: int
    full_name: str
    relationship_to_head: str
    sex: str
    age: int
    marital_status: str
    address: str
    archived_at: datetime | None


@dataclass(frozen=True)
class UserListItem(Model):
    """One row of the account list."""

    user_id: int
    username: str
    full_name: str
    email: str
    role_name: str
    account_status: AccountStatus = converted(AccountStatus)
    last_login_at: datetime | None
    is_locked: bool = converted(bool)
    must_change_password: bool = converted(bool)
    updated_at: datetime


@dataclass(frozen=True)
class RegistrationListItem(Model):
    """One row of the registration queue."""

    request_id: int
    household_id: int
    household_number: str
    full_name: str
    date_of_birth: date
    sex: str
    relationship_to_head: str
    submitted_by_name: str
    submitted_at: datetime
    status: str
    reviewed_by_name: str | None
    reviewed_at: datetime | None
    review_remarks: str | None


@dataclass(frozen=True)
class PossibleMatch(Model):
    """A resident who might be the person in a registration."""

    id: int
    full_name: str
    date_of_birth: date
    household_number: str
    archived: bool = converted(bool)
    reason: str


@dataclass(frozen=True)
class RegistrationDetails:
    """A registration with its household and the residents it may duplicate."""

    request: InhabitantRegistration
    household_number: str
    address: str
    submitted_by_name: str
    matches: tuple[PossibleMatch, ...]


@dataclass(frozen=True)
class NameCandidate(Model):
    """A resident's name, for comparing with a new person born on the same date."""

    id: int
    last_name: str
    first_name: str
    middle_name: str | None
    household_number: str
    archived: bool = converted(bool)


@dataclass(frozen=True)
class InsightResident(Model):
    """The fields of a resident that the Algorithm Insights screen works with."""

    id: int
    last_name: str
    first_name: str
    middle_name: str | None
    ext: str | None
    date_of_birth: date
    household_number: str


@dataclass(frozen=True)
class InsightHousehold(Model):
    """A household as the Algorithm Insights screen sees it."""

    id: int
    household_number: str
    member_count: int = converted(int)
    zone_id: int | None


@dataclass(frozen=True)
class ZoneStreetLink(Model):
    """A zone and a street that share at least one household."""

    zone_id: int
    zone_name: str
    street_id: int
    street_name: str


@dataclass(frozen=True)
class ExplorerRow(Model):
    """One line of the join that feeds the Address Explorer."""

    zone_id: int | None
    zone_name: str | None
    sitio_id: int | None
    sitio_name: str | None
    street_id: int
    street_name: str
    household_id: int
    household_number: str
    house_no: str
    inhabitant_id: int | None
    last_name: str | None
    first_name: str | None
    middle_name: str | None
    relationship_to_head: str | None


@dataclass(frozen=True)
class ExplorerResult:
    """The address tree and how many nodes each level holds."""

    tree: Tree
    level_names: tuple[str, ...]
    level_counts: tuple[int, ...]


@dataclass(frozen=True)
class PermissionMatrix:
    """Which role holds which permission."""

    roles: tuple[Role, ...]
    permissions: tuple[PermissionRow, ...]
    granted: frozenset[tuple[int, int]]   # (role_id, permission_id)
    locked: frozenset[tuple[int, int]]    # cells that cannot be switched off


@dataclass(frozen=True)
class Page(Generic[RowType]):
    """One page of a longer list."""

    items: tuple[RowType, ...]
    total: int
    page: int
    page_size: int

    @property
    def page_count(self) -> int:
        """Number of pages, at least 1."""
        return max(1, ceil(self.total / self.page_size))
