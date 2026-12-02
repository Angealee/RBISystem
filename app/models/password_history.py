"""Model of the `password_history` table."""

from dataclasses import dataclass, field
from datetime import datetime

from app.models.base import Model


@dataclass(frozen=True)
class PasswordHistory(Model):
    """A password hash that a user has had before."""

    history_id: int
    user_id: int
    password_hash: str = field(repr=False)
    created_at: datetime
