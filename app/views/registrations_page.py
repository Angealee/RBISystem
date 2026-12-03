"""Registration queue page."""

from PySide6.QtWidgets import QLabel

from app.views.records_page import RecordsPage
from app.views.widgets.record_table import Column


def decision_text(row) -> str:
    """Summary: Who decided a registration and what they said."""
    if row.reviewed_by_name is None:
        return ""
    text = f"{row.status} by {row.reviewed_by_name}"
    return f"{text}: {row.review_remarks}" if row.review_remarks else text


COLUMNS = (
    Column("Submitted", lambda r: f"{r.submitted_at:%Y-%m-%d %H:%M}", "submitted"),
    Column("Name", lambda r: r.full_name, "name", stretch=True),
    Column("Household", lambda r: r.household_number, "household"),
    Column("Relationship", lambda r: r.relationship_to_head),
    Column("Submitted by", lambda r: r.submitted_by_name, default_visible=False),
    Column("Status", lambda r: r.status, "status"),
    Column("Decision", decision_text, stretch=True),
)
ACTIONS = (
    ("oldest", "Review next"),  # the primary button: the one that has waited longest
    ("review", "Review"),
    ("details", "Details"),
)
STATUSES = (
    ("Pending", "Pending"),
    ("Approved", "Approved"),
    ("Rejected", "Rejected"),
    ("All requests", None),
)
PENDING_POSITION, ALL_POSITION = 0, 3


class RegistrationsPage(RecordsPage):
    """Resident registrations waiting for, or past, a decision."""

    list_key = "registrations"

    def __init__(self) -> None:
        super().__init__(
            COLUMNS, ACTIONS, "Search by name or household number", "submitted",
            group_label=None, statuses=STATUSES)
        self.empty_title = "Nothing is waiting"
        self.empty_hint = "New registrations from staff appear here."
        self.queue_label = QLabel()
        self.queue_label.setObjectName("muted")
        self.queue_label.hide()
        self.layout().insertWidget(1, self.queue_label)  # between the search row and the table

    def show_queue_summary(self, text: str) -> None:
        """Summary: Say how many requests wait and which is next (first in, first out)."""
        self.queue_label.setText(text)
        self.queue_label.setVisible(bool(text))

    def show_status(self, position: int) -> None:
        """Summary: Choose a status filter without reloading the list."""
        self.status_filter.blockSignals(True)
        self.status_filter.setCurrentIndex(position)
        self.status_filter.blockSignals(False)
        self.filter_bar.refresh()
