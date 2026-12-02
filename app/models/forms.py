"""Values typed by the user, on their way from a screen to a service."""

from dataclasses import dataclass
from datetime import date

DEFAULT_PAGE_SIZE = 50


@dataclass(frozen=True)
class HouseholdForm:
    """Fields of the household form."""

    household_number: str
    house_no: str
    street_id: int | None
    zone_id: int | None
    sitio_id: int | None = None


@dataclass(frozen=True)
class ResidentForm:
    """Fields of the resident form."""

    last_name: str
    first_name: str
    date_of_birth: date | None
    place_of_birth: str
    sex: str
    marital_status: str
    citizenship: str
    relationship_to_head: str
    middle_name: str | None = None
    ext: str | None = None
    occupation: str | None = None


@dataclass(frozen=True)
class AccountForm:
    """Fields of the user account form."""

    username: str
    email: str
    first_name: str
    last_name: str
    role_id: int | None
    middle_name: str | None = None


@dataclass(frozen=True)
class ListQuery:
    """What a record list should show: filters, order and page.

    Detailed:
        Each list uses the filters that apply to it: residents and households
        use zone_id, sex and archived; accounts use role_id and status;
        registrations use status.
    """

    search: str = ""
    zone_id: int | None = None
    role_id: int | None = None
    sex: str | None = None
    status: str | None = None
    archived: bool = False
    sort: str = ""
    descending: bool = False
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE
