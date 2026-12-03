"""SQL for the dashboard and the reports.

Detailed:
    Most figures come from the database views (age is computed there, never
    stored). Statements are fixed text; the only parameters are numbers.
"""

from app.models.reports import (
    AuditExportRow, CivilCount, DashboardKpis, MonthCount, PyramidRow, RecentEvent,
    ResidentRecord, UserExportRow, ZoneCount,
)
from app.repositories.base_repository import BaseRepository

PROFILE_COLUMNS = (
    "inhabitant_id, household_number, member_number, relationship_to_head, last_name, "
    "first_name, full_name, date_of_birth, age, age_group, place_of_birth, sex, "
    "marital_status, citizenship, occupation, house_no, street_name, zone_name, "
    "sitio_name, full_address, created_at"
)
RESIDENT_SQL = "SELECT " + PROFILE_COLUMNS + " FROM v_inhabitant_profile"
AUDIT_EXPORT_LIMIT = 50_000


class ReportRepository(BaseRepository):
    """Read-only queries for charts, KPIs and report data."""

    # ------------------------------------------------------------
    # Dashboard
    # ------------------------------------------------------------
    def kpis(self) -> DashboardKpis:
        """Summary: The single row of v_dashboard_kpis."""
        return self._one(DashboardKpis, "SELECT * FROM v_dashboard_kpis")

    def pyramid(self) -> tuple[PyramidRow, ...]:
        """Summary: Residents by five-year age band and sex, youngest band first."""
        return self._many(
            PyramidRow,
            "SELECT band_start, age_band, sex, inhabitant_count FROM v_age_sex_pyramid "
            "ORDER BY band_start, sex",
        )

    def zones(self) -> tuple[ZoneCount, ...]:
        """Summary: Households and residents of every zone, by name."""
        return self._many(ZoneCount, "SELECT * FROM v_population_by_zone ORDER BY zone_name IS NULL, zone_name")

    def civil_status(self) -> tuple[CivilCount, ...]:
        """Summary: Residents by civil status, the largest group first."""
        return self._many(
            CivilCount,
            "SELECT marital_status, inhabitant_count FROM v_civil_status "
            "ORDER BY inhabitant_count DESC, marital_status",
        )

    def monthly(self) -> tuple[MonthCount, ...]:
        """Summary: The newest 12 months that have registrations (newest first)."""
        return self._many(
            MonthCount,
            "SELECT month_label, registered_count FROM v_monthly_registrations "
            "ORDER BY month_label DESC LIMIT 12",
        )

    # ------------------------------------------------------------
    # Administrator panel
    # ------------------------------------------------------------
    def active_user_count(self) -> int:
        """Summary: Accounts that can sign in."""
        row = self._database.query_one(
            "SELECT COUNT(*) AS total FROM users WHERE account_status = 'Active'")
        return int(row["total"])

    def failed_logins_last_day(self) -> int:
        """Summary: LOGIN_FAILED events in the last 24 hours."""
        row = self._database.query_one(
            "SELECT COUNT(*) AS total FROM audit_trails WHERE action = 'LOGIN_FAILED' "
            "AND created_at >= NOW() - INTERVAL 1 DAY")
        return int(row["total"])

    def direct_changes_last_day(self) -> int:
        """Summary: Data changes made outside the application (labelled DIRECT_SQL)."""
        row = self._database.query_one(
            "SELECT COUNT(*) AS total FROM audit_trails WHERE username = 'DIRECT_SQL' "
            "AND created_at >= NOW() - INTERVAL 1 DAY")
        return int(row["total"])

    def last_backup(self):
        """Summary: When the newest BACKUP event was recorded, or None."""
        row = self._database.query_one(
            "SELECT MAX(created_at) AS latest FROM audit_trails WHERE action = 'BACKUP'")
        return row["latest"]

    def recent_events(self, limit: int = 8) -> tuple[RecentEvent, ...]:
        """Summary: The newest audit rows, for the Administrator's activity list."""
        return self._many(
            RecentEvent,
            "SELECT created_at, IFNULL(username, '(unknown)') AS username, action, module, "
            "description FROM audit_trails ORDER BY audit_id DESC LIMIT %s",
            (limit,),
        )

    # ------------------------------------------------------------
    # Report data
    # ------------------------------------------------------------
    def residents(self) -> tuple[ResidentRecord, ...]:
        """Summary: Every active resident with the address (unordered)."""
        return self._many(ResidentRecord, RESIDENT_SQL)

    def resident(self, inhabitant_id: int) -> ResidentRecord | None:
        """Summary: One active resident, or None when archived or missing."""
        return self._one(
            ResidentRecord, RESIDENT_SQL + " WHERE inhabitant_id = %s", (inhabitant_id,))

    def household_members(self, household_number: str) -> tuple[ResidentRecord, ...]:
        """Summary: The active residents of a household, by member number."""
        return self._many(
            ResidentRecord,
            RESIDENT_SQL + " WHERE household_number = %s ORDER BY member_number",
            (household_number,),
        )

    def audit_rows(self) -> tuple[AuditExportRow, ...]:
        """Summary: The newest audit rows (at most AUDIT_EXPORT_LIMIT), newest first."""
        return self._many(
            AuditExportRow,
            "SELECT audit_id, created_at, username, action, module, description, table_name, "
            "record_id, source, workstation FROM audit_trails ORDER BY audit_id DESC LIMIT %s",
            (AUDIT_EXPORT_LIMIT,),
        )

    def users(self) -> tuple[UserExportRow, ...]:
        """Summary: Every account with its role (never the password hash)."""
        return self._many(
            UserExportRow,
            "SELECT u.username, CONCAT(u.last_name, ', ', u.first_name) AS full_name, u.email, "
            "r.role_name, u.account_status, u.last_login_at, u.failed_login_attempts, "
            "u.locked_until, u.created_at FROM users u JOIN roles r ON r.role_id = u.role_id "
            "ORDER BY u.username",
        )
