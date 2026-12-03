"""Model of the `households` table."""

from dataclasses import dataclass
from datetime import datetime

from app.models.base import Model


@dataclass(frozen=True)
class Household(Model):
    """A registered household and its address."""

    id: int
    barangay_id: int
    household_number: str
    house_no: str
    street_id: int
    zone_id: int | None
    sitio_id: int | None
    archived_at: datetime | None
    archived_by: int | None
    archive_reason: str | None
    created_at: datetime
    updated_at: datetime

    @property
    def is_archived(self) -> bool:
        """Whether the household has been soft deleted."""
        return self.archived_at is not None
