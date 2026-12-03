"""Rows and results of the dashboard and the reports.

Detailed:
    These are read-only shapes of the database views (v_dashboard_kpis,
    v_age_sex_pyramid, v_population_by_zone, v_civil_status,
    v_monthly_registrations, v_inhabitant_profile) plus a few audit and account
    queries for the Administrator's panel and exports. MariaDB returns counts
    and sums as decimals, so they are converted to int on the way in.
"""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from app.models.base import Model, converted

NO_ZONE = "(no zone)"


@dataclass(frozen=True)
class DashboardKpis(Model):
    """The numbers at the top of the dashboard."""

    total_residents: int = converted(int)
    total_households: int = converted(int)
    average_household_size: float = converted(float)
    male_count: int = converted(int)
    female_count: int = converted(int)
    minor_count: int = converted(int)
    voting_age_count: int = converted(int)
    senior_count: int = converted(int)
    new_this_month: int = converted(int)
    pending_registrations: int = converted(int)


@dataclass(frozen=True)
class PyramidRow(Model):
    """Residents of one sex in one five-year age band."""

    band_start: int = converted(int)
    age_band: str
    sex: str
    inhabitant_count: int = converted(int)


@dataclass(frozen=True)
class ZoneCount(Model):
    """Households and residents of one zone.

    The households that have no zone are counted together, with no id or name.
    """

    zone_id: int | None
    zone_name: str | None
    household_count: int = converted(int)
    inhabitant_count: int = converted(int)
    male_count: int = converted(int)
    female_count: int = converted(int)

    @property
    def label(self) -> str:
        """The zone name, or the wording for households without one."""
        return self.zone_name or NO_ZONE


@dataclass(frozen=True)
class CivilCount(Model):
    """Residents with one civil status."""

    marital_status: str
    inhabitant_count: int = converted(int)


@dataclass(frozen=True)
class MonthCount(Model):
    """Residents added in one month (label is YYYY-MM)."""

    month_label: str
    registered_count: int = converted(int)


@dataclass(frozen=True)
class RecentEvent(Model):
    """One line of the Administrator's activity list."""

    created_at: datetime
    username: str
    action: str
    module: str
    description: str


@dataclass(frozen=True)
class AdminPanel:
    """Figures only the Administrator sees on the dashboard."""

    active_users: int
    failed_logins_24h: int
    direct_changes_24h: int
    last_backup: datetime | None
    recent_events: tuple[RecentEvent, ...]


@dataclass(frozen=True)
class DashboardSnapshot:
    """Everything the dashboard shows, read in one go."""

    kpis: DashboardKpis
    pyramid: tuple[PyramidRow, ...]
    zones: tuple[ZoneCount, ...]
    civil: tuple[CivilCount, ...]
    months: tuple[MonthCount, ...]      # the last 12 months, gaps filled with zero
    admin: AdminPanel | None            # None unless dashboard.view_admin


# ------------------------------------------------------------
# Reports
# ------------------------------------------------------------
@dataclass(frozen=True)
class ResidentRecord(Model):
    """One active resident with the address, as printed in the reports."""

    inhabitant_id: int
    household_number: str
    member_number: int
    relationship_to_head: str
    last_name: str
    first_name: str
    full_name: str
    date_of_birth: date
    age: int = converted(int)
    age_group: str
    place_of_birth: str
    sex: str
    marital_status: str
    citizenship: str
    occupation: str | None
    house_no: str
    street_name: str
    zone_name: str | None
    sitio_name: str | None
    full_address: str
    created_at: datetime


@dataclass(frozen=True)
class AuditExportRow(Model):
    """One audit row as exported (old and new values are left out on purpose)."""

    audit_id: int
    created_at: datetime
    username: str | None
    action: str
    module: str
    description: str
    table_name: str | None
    record_id: int | None
    source: str
    workstation: str | None


@dataclass(frozen=True)
class UserExportRow(Model):
    """One account as exported. Password hashes are never read."""

    username: str
    full_name: str
    email: str
    role_name: str
    account_status: str
    last_login_at: datetime | None
    failed_login_attempts: int
    locked_until: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class ReportInfo:
    """A report the signed-in user may produce."""

    key: str
    title: str
    description: str
    formats: tuple[str, ...]        # "pdf", "excel"
    needs_resident: bool = False


@dataclass(frozen=True)
class ExportResult:
    """What an export produced."""

    path: Path
    rows: int
    size_bytes: int
