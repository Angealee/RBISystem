"""Resident list page."""

from app.views.records_page import RecordsPage
from app.views.widgets.record_table import Column

COLUMNS = (
    Column("Name", lambda r: r.full_name, "name", stretch=True),
    Column("Household", lambda r: r.household_number, "household"),
    Column("Age", lambda r: r.age, "age"),
    Column("Relationship", lambda r: r.relationship_to_head, "relationship"),
    Column("Sex", lambda r: r.sex, "sex", default_visible=False),
    Column("Civil status", lambda r: r.marital_status, default_visible=False),
    Column("Address", lambda r: r.address, stretch=True, default_visible=False),
)
ACTIONS = (
    ("add", "Add resident"),
    ("edit", "Edit"),
    ("transfer", "Transfer"),
    ("archive", "Archive"),
    ("restore", "Restore"),
    ("purge", "Delete permanently"),
    ("history", "History"),
)


class InhabitantsPage(RecordsPage):
    """Residents with search, filters and record actions."""

    list_key = "residents"

    def __init__(self) -> None:
        super().__init__(
            COLUMNS, ACTIONS, "Search by name or household number", "name", sex_filter=True)
        self.empty_title = "No residents yet"
        self.empty_hint = "Add a resident to a household to start the records."
