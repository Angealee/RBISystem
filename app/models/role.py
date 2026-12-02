"""Model of the `roles` table."""

from dataclasses import dataclass
from datetime import datetime

from app.models.base import Model


@dataclass(frozen=True)
class Role(Model):
    """A system access role, for example Administrator."""

    role_id: int
    role_name: str
    created_at: datetime
    updated_at: datetime
