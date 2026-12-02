"""Model of the `permissions` table."""

from dataclasses import dataclass
from datetime import datetime

from app.models.base import Model


@dataclass(frozen=True)
class Permission(Model):
    """An action that can be granted to a role."""

    permission_id: int
    code: str
    module: str
    description: str
    created_at: datetime
