"""Model of the `users` table."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from app.models.base import Model, converted


class AccountStatus(StrEnum):
    """Values of users.account_status."""

    ACTIVE = "Active"
    INACTIVE = "Inactive"
    SUSPENDED = "Suspended"


@dataclass(frozen=True)
class User(Model):
    """A system account."""

    user_id: int
    role_id: int
    username: str
    password_hash: str = field(repr=False)  # keep the hash out of logs
    email: str
    last_name: str
    first_name: str
    middle_name: str | None
    account_status: AccountStatus = converted(AccountStatus)
    failed_login_attempts: int
    locked_until: datetime | None
    last_login_at: datetime | None
    password_changed_at: datetime | None
    must_change_password: bool = converted(bool)
    created_at: datetime
    updated_at: datetime

    @property
    def full_name(self) -> str:
        """First, middle and last name in reading order."""
        return " ".join(
            part for part in (self.first_name, self.middle_name, self.last_name) if part
        )
