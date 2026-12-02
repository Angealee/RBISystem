"""Model of the `zone` table."""

from dataclasses import dataclass
from datetime import datetime

from app.models.base import Model


@dataclass(frozen=True)
class Zone(Model):
    """A barangay zone or purok."""

    id: int
    name: str
    created_at: datetime
    updated_at: datetime
