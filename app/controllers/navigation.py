"""The modules of the sidebar and who may see them."""

from dataclasses import dataclass

from app.core.permissions import Permission
from app.core.session import Session


@dataclass(frozen=True)
class NavigationItem:
    """One sidebar entry."""

    key: str
    title: str
    any_of: tuple[str, ...]  # visible with at least one of these permissions
    phase: int               # build phase that delivers the screen


NAVIGATION = (
    NavigationItem("dashboard", "Dashboard", (Permission.DASHBOARD_VIEW,), 6),
    NavigationItem("inhabitants", "Inhabitants", (Permission.INHABITANT_VIEW,), 3),
    NavigationItem("households", "Households", (Permission.HOUSEHOLD_VIEW,), 3),
    NavigationItem(
        "registrations", "Registrations",
        (Permission.REGISTRATION_SUBMIT, Permission.REGISTRATION_REVIEW), 4,
    ),
    NavigationItem(
        "address", "Address", (Permission.ADDRESS_VIEW, Permission.ADDRESS_MANAGE), 3
    ),
    NavigationItem("reports", "Reports", (Permission.REPORT_PDF, Permission.REPORT_EXCEL), 6),
    NavigationItem(
        "users", "Users & Roles", (Permission.USER_MANAGE, Permission.ROLE_MANAGE), 4
    ),
    NavigationItem(
        "audit", "Audit Log", (Permission.AUDIT_VIEW_ALL, Permission.AUDIT_VIEW_OWN), 7
    ),
    NavigationItem(
        "backup", "Backup & Restore",
        (Permission.BACKUP_CREATE, Permission.BACKUP_RESTORE), 7,
    ),
    NavigationItem("insights", "Algorithm Insights", (Permission.INSIGHTS_VIEW,), 5),
)


def visible_items(session: Session) -> tuple[NavigationItem, ...]:
    """Summary: The sidebar entries this user may see, in display order."""
    return tuple(
        item for item in NAVIGATION if any(session.can(code) for code in item.any_of)
    )
