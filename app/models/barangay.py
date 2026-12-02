"""Model of the `barangay_name` table."""

from dataclasses import dataclass
from datetime import datetime

from app.models.base import Model


@dataclass(frozen=True)
class Barangay(Model):
    """The official location of the barangay."""

    id: int
    region: str
    province: str
    city: str
    barangay: str
    created_at: datetime
    updated_at: datetime
