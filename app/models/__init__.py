"""One model per database table.

Detailed:
    MODELS_BY_TABLE maps every table to its dataclass; a test compares each
    model's fields with the table's columns, so the two cannot drift apart.
"""

from app.models.audit_trail import AuditEvent, AuditSource, AuditTrail
from app.models.barangay import Barangay
from app.models.base import Model
from app.models.household import Household
from app.models.inhabitant import Inhabitant, MaritalStatus, Relationship, Sex
from app.models.inhabitant_registration import InhabitantRegistration, RegistrationStatus
from app.models.password_history import PasswordHistory
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.sitio import Sitio
from app.models.street import Street
from app.models.user import AccountStatus, User
from app.models.zone import Zone

MODELS_BY_TABLE: dict[str, type[Model]] = {
    "roles": Role,
    "permissions": Permission,
    "role_permissions": RolePermission,
    "users": User,
    "password_history": PasswordHistory,
    "barangay_name": Barangay,
    "streets": Street,
    "zone": Zone,
    "sitio": Sitio,
    "households": Household,
    "inhabitants": Inhabitant,
    "inhabitant_registrations": InhabitantRegistration,
    "audit_trails": AuditTrail,
}

__all__ = [
    "MODELS_BY_TABLE", "AccountStatus", "AuditEvent", "AuditSource", "AuditTrail", "Barangay",
    "Household", "Inhabitant", "InhabitantRegistration", "MaritalStatus", "Model",
    "PasswordHistory", "Permission", "RegistrationStatus", "Relationship", "Role",
    "RolePermission", "Sex", "Sitio", "Street", "User", "Zone",
]
