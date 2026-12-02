"""Model of the `streets` table."""

from dataclasses import dataclass
from datetime import datetime

from app.models.base import Model


@dataclass(frozen=True)
class Street(Model):
    """A registered street name."""

    id: int
    name: str
    created_at: datetime
    updated_at: datetime
