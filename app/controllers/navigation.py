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
    group: str = ""          # sidebar section heading
    icon: str = ""           # file name in app/views/assets/icons


NAVIGATION = (
    NavigationItem("dashboard", "Dashboard", (Permission.DASHBOARD_VIEW,), 6,
                   "Overview", "dashboard"),
    NavigationItem("inhabitants", "Residents", (Permission.INHABITANT_VIEW,), 3,
                   "Records", "residents"),
    NavigationItem("households", "Households", (Permission.HOUSEHOLD_VIEW,), 3,
                   "Records", "households"),
    NavigationItem("registrations", "Registrations",
                   (Permission.REGISTRATION_SUBMIT, Permission.REGISTRATION_REVIEW), 4,
                   "Records", "registrations"),
    NavigationItem("address", "Address", (Permission.ADDRESS_VIEW, Permission.ADDRESS_MANAGE),
                   3, "Records", "address"),
    NavigationItem("reports", "Reports", (Permission.REPORT_PDF, Permission.REPORT_EXCEL), 6,
                   "Reports", "reports"),
    NavigationItem("audit", "Audit log", (Permission.AUDIT_VIEW_ALL, Permission.AUDIT_VIEW_OWN),
                   7, "Reports", "audit"),
    NavigationItem("users", "Users & roles", (Permission.USER_MANAGE, Permission.ROLE_MANAGE),
                   4, "Administration", "users"),
    NavigationItem("backup", "Backup & restore",
                   (Permission.BACKUP_CREATE, Permission.BACKUP_RESTORE), 7,
                   "Administration", "backup"),
    NavigationItem("insights", "Algorithm insights", (Permission.INSIGHTS_VIEW,), 5,
                   "Learning", "insights"),
)


def visible_items(session: Session) -> tuple[NavigationItem, ...]:
    """Summary: The sidebar entries this user may see, in display order."""
    return tuple(
        item for item in NAVIGATION if any(session.can(code) for code in item.any_of)
    )
