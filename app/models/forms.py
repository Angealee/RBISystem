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
    zone_id: int | None = None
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


@dataclass(frozen=True)
class AuditQuery:
    """Filters, order and page of the audit log.

    Detailed:
        `only_user_id` is set by the service for users who may see only their
        own activity; the screen never sets it.
    """

    search: str = ""            # part of the description
    username: str = ""          # part of the user name
    action: str | None = None
    module: str | None = None
    table_name: str | None = None
    source: str | None = None   # "APP" or "TRIGGER"
    record_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None  # inclusive
    only_user_id: int | None = None
    sort: str = "when"
    descending: bool = True
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE
