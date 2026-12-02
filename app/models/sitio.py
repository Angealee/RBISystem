"""Model of the `sitio` table."""

from dataclasses import dataclass
from datetime import datetime

from app.models.base import Model


@dataclass(frozen=True)
class Sitio(Model):
    """A sitio classification."""

    id: int
    name: str
    created_at: datetime
    updated_at: datetime
