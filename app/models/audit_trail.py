"""Model of the `audit_trails` table."""

import json
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.models.base import Model, converted


class AuditSource(StrEnum):
    """Values of audit_trails.source."""

    APP = "APP"
    TRIGGER = "TRIGGER"


class AuditEvent(StrEnum):
    """Application events accepted by the sp_log_event procedure."""

    LOGIN = "LOGIN"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    LOCKOUT = "LOCKOUT"
    SESSION_LOCK = "SESSION_LOCK"
    SESSION_UNLOCK = "SESSION_UNLOCK"
    PASSWORD_CHANGE = "PASSWORD_CHANGE"
    PASSWORD_RESET = "PASSWORD_RESET"
    ACCESS_DENIED = "ACCESS_DENIED"
    EXPORT_PDF = "EXPORT_PDF"
    EXPORT_EXCEL = "EXPORT_EXCEL"
    BACKUP = "BACKUP"
    DB_RESTORE = "DB_RESTORE"
    DB_INITIALIZE = "DB_INITIALIZE"


@dataclass(frozen=True)
class AuditTrail(Model):
    """One audit record. Read-only: the application can never change it."""

    audit_id: int
    user_id: int | None
    username: str | None
    action: str
    module: str
    description: str
    table_name: str | None
    record_id: int | None
    old_values: dict | None = converted(json.loads)
    new_values: dict | None = converted(json.loads)
    source: AuditSource = converted(AuditSource)
    db_account: str
    workstation: str | None
    created_at: datetime
