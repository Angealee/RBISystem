"""Figures for the dashboard.

Detailed:
    Everyone with dashboard.view sees the resident figures and charts. Only
    holders of dashboard.view_admin also receive the Administrator's panel
    (accounts, failed sign-ins, changes made outside the application, last
    backup and the newest audit events).
"""

from datetime import date

from app.core.database import Database
from app.core.permissions import Permission
from app.models.reports import DashboardSnapshot, MonthCount
from app.repositories.report_repository import ReportRepository
from app.services.access_service import AccessService
from app.models.reports import AdminPanel

MONTHS_SHOWN = 12


def last_twelve_months(counts: tuple[MonthCount, ...], today: date) -> tuple[MonthCount, ...]:
    """Summary: The 12 months ending with this one, months without registrations as zero.

    Args:
        counts: Months that have registrations (any order).
        today: The current date.

    Returns:
        Twelve MonthCount rows, oldest first.
    """
    known = {row.month_label: row.registered_count for row in counts}
    labels = []
    year, month = today.year, today.month
    for _ in range(MONTHS_SHOWN):
        labels.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return tuple(MonthCount(label, known.get(label, 0)) for label in reversed(labels))


class DashboardService:
    """Reads the dashboard figures."""

    def __init__(self, database: Database, access: AccessService) -> None:
        self._access = access
        self._reports = ReportRepository(database)

    def snapshot(self) -> DashboardSnapshot:
        """Summary: Read every figure of the dashboard.

        Raises:
            PermissionDeniedError: The user may not view the dashboard.
        """
        self._access.require(Permission.DASHBOARD_VIEW)
        admin = None
        if self._access.allows(Permission.DASHBOARD_VIEW_ADMIN):
            admin = AdminPanel(
                active_users=self._reports.active_user_count(),
                failed_logins_24h=self._reports.failed_logins_last_day(),
                direct_changes_24h=self._reports.direct_changes_last_day(),
                last_backup=self._reports.last_backup(),
                recent_events=self._reports.recent_events(),
            )
        return DashboardSnapshot(
            kpis=self._reports.kpis(),
            pyramid=self._reports.pyramid(),
            zones=self._reports.zones(),
            civil=self._reports.civil_status(),
            months=last_twelve_months(self._reports.monthly(), date.today()),
            admin=admin,
        )
