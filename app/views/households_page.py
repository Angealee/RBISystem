"""Household list page."""

from app.views.records_page import RecordsPage
from app.views.widgets.record_table import Column

COLUMNS = (
    Column("Household", lambda r: r.household_number, "number"),
    Column("House no.", lambda r: r.house_no, default_visible=False),
    Column("Street", lambda r: r.street_name, "street", stretch=True),
    Column("Zone", lambda r: r.zone_name, "zone"),
    Column("Sitio", lambda r: r.sitio_name, default_visible=False),
    Column("Head", lambda r: r.head_name, "head", stretch=True),
    Column("Members", lambda r: r.member_count, "members"),
)
ACTIONS = (
    ("add", "Register household"),
    ("edit", "Edit"),
    ("members", "Members"),
    ("add_head", "Add head"),
    ("archive", "Archive"),
    ("restore", "Restore"),
    ("purge", "Delete permanently"),
    ("history", "History"),
)


class HouseholdsPage(RecordsPage):
    """Households with search, filters and record actions."""

    list_key = "households"

    def __init__(self) -> None:
        super().__init__(
            COLUMNS, ACTIONS, "Search by number, street or family name", "number")
        self.empty_title = "No households yet"
        self.empty_hint = "Register the first household to start the records."
