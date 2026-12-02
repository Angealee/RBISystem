"""Model of the `role_permissions` table."""

from dataclasses import dataclass
from datetime import datetime

from app.models.base import Model


@dataclass(frozen=True)
class RolePermission(Model):
    """One permission granted to one role."""

    role_id: int
    permission_id: int
    granted_at: datetime
