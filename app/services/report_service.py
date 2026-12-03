"""PDF and Excel reports.

Detailed:
    Permissions: report.pdf for PDF, report.excel for Excel, and the audit and
    account sheets need audit.view_all and user.manage as well. The file is first
    written under a temporary name; only after the export is recorded in the
    audit trail (EXPORT_PDF or EXPORT_EXCEL, with the report name, row count and
    file name, never the contents) is it renamed to the name the user chose. If
    anything fails, no half-written or unaudited file is left behind.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.algorithms.duplicates import normalise
from app.algorithms.sorting import merge_sort
from app.core.database import Database
from app.core.exceptions import RecordNotFoundError, ValidationError
from app.core.permissions import Permission
from app.core.session import Session
from app.exports import chart_renderer, excel_exporter, pdf_exporter
from app.exports.common import ReportHeader
from app.exports.excel_exporter import SheetData
from app.models.audit_trail import AuditEvent
from app.models.reports import NO_ZONE, ExportResult, ReportInfo, ResidentRecord
from app.repositories.audit_repository import AuditRepository
from app.repositories.barangay_repository import BarangayRepository
from app.repositories.report_repository import ReportRepository
from app.services.access_service import AccessService
from app.services.dashboard_service import last_twelve_months

PDF, EXCEL = "pdf", "excel"
EXTENSIONS = {PDF: ".pdf", EXCEL: ".xlsx"}
FORMAT_PERMISSIONS = {PDF: Permission.REPORT_PDF, EXCEL: Permission.REPORT_EXCEL}
EVENTS = {PDF: AuditEvent.EXPORT_PDF, EXCEL: AuditEvent.EXPORT_EXCEL}
MODULE = "Reports"
RESIDENT_TABLE = "inhabitants"


@dataclass(frozen=True)
class ReportDefinition:
    """A report and what it needs."""

    info: ReportInfo
    extra_permission: str | None = None


CATALOGUE = (
    ReportDefinition(ReportInfo(
        "masterlist", "Masterlist by household",
        "Every active resident grouped by household, in address order.",
        (PDF, EXCEL))),
    ReportDefinition(ReportInfo(
        "by_zone", "Residents by zone",
        "Residents listed zone by zone, with household and resident totals.",
        (PDF, EXCEL))),
    ReportDefinition(ReportInfo(
        "summary", "Demographic summary",
        "Key figures and charts: age and sex, zones, civil status, new registrations.",
        (PDF, EXCEL))),
    ReportDefinition(ReportInfo(
        "resident", "Individual resident record",
        "One resident's details and the other members of the household.",
        (PDF,), needs_resident=True)),
    ReportDefinition(ReportInfo(
        "audit", "Audit trail", "The newest 50,000 audit entries (without old and new values).",
        (EXCEL,)), Permission.AUDIT_VIEW_ALL),
    ReportDefinition(ReportInfo(
        "users", "User accounts", "Every account with its role and status (no passwords).",
        (EXCEL,)), Permission.USER_MANAGE),
)


def address_order(residents) -> list[ResidentRecord]:
    """Summary: Residents in address order: zone, sitio, street, household, member number.

    Detailed:
        Uses the project's own stable merge sort with a composite key. The same
        order the Address Explorer shows.
    """
    return merge_sort(residents, key=lambda person: (
        normalise(person.zone_name), normalise(person.sitio_name), normalise(person.street_name),
        person.household_number, person.member_number))


class ReportService:
    """Produces report files for the signed-in user."""

    def __init__(self, database: Database, access: AccessService) -> None:
        self._access = access
        self._audit = AuditRepository(database)
        self._barangays = BarangayRepository(database)
        self._reports = ReportRepository(database)

    # ------------------------------------------------------------
    # What can be produced
    # ------------------------------------------------------------
    def available(self) -> tuple[ReportInfo, ...]:
        """Summary: The reports the user may produce, with only the formats allowed to them."""
        offered = []
        for definition in CATALOGUE:
            if definition.extra_permission and not self._access.allows(
                    definition.extra_permission):
                continue
            formats = tuple(fmt for fmt in definition.info.formats
                            if self._access.allows(FORMAT_PERMISSIONS[fmt]))
            if formats:
                offered.append(ReportInfo(
                    definition.info.key, definition.info.title, definition.info.description,
                    formats, definition.info.needs_resident))
        return tuple(offered)

    # ------------------------------------------------------------
    # Export
    # ------------------------------------------------------------
    def export(
        self, key: str, fmt: str, destination: Path | str, resident_id: int | None = None
    ) -> ExportResult:
        """Summary: Build a report, record it in the audit trail and save the file.

        Args:
            key: Report key from the catalogue.
            fmt: "pdf" or "excel".
            destination: Where to save. The right extension is added when missing.
            resident_id: Required for the individual resident record.

        Returns:
            Where the file is, how many rows it holds and its size.

        Raises:
            PermissionDeniedError: The user may not produce this report or format.
            ValidationError: Unknown report, wrong format, missing resident or unusable folder.
            RecordNotFoundError: The resident is archived or missing.
        """
        definition = next((d for d in CATALOGUE if d.info.key == key), None)
        if definition is None or fmt not in definition.info.formats:
            raise ValidationError("That report is not available in that format.")
        session = self._access.require(FORMAT_PERMISSIONS[fmt])
        if definition.extra_permission:
            self._access.require(definition.extra_permission)
        if definition.info.needs_resident and not resident_id:
            raise ValidationError("Choose a resident first.")

        path = Path(destination)
        if path.suffix.lower() != EXTENSIONS[fmt]:
            path = path.with_name(path.name + EXTENSIONS[fmt])
        if not path.parent.is_dir():
            raise ValidationError("The folder you chose does not exist.")
        temporary = path.with_name(path.name + ".part")

        try:
            header = self._header(definition.info.title, session)
            rows, subject = self._build(key, fmt, temporary, header, resident_id)
            self._audit.log_event(
                EVENTS[fmt], MODULE,
                f"Exported “{definition.info.title}” as {path.name} ({rows:,} rows)",
                user_id=session.user_id,
                table_name=RESIDENT_TABLE if subject else None, record_id=subject)
            temporary.replace(path)
        except OSError as error:
            temporary.unlink(missing_ok=True)
            raise ValidationError(
                f"The file could not be saved ({error.strerror or 'access denied'}). "
                "Close it if it is open, or choose another place.") from None
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return ExportResult(path, rows, path.stat().st_size)

    def _header(self, title: str, session: Session) -> ReportHeader:
        barangay = self._barangays.current()
        location = (f"{barangay.barangay}, {barangay.city}, {barangay.province}"
                    if barangay else "Barangay")
        return ReportHeader(
            title, location, f"{session.full_name} ({session.username})", datetime.now())

    def _build(self, key: str, fmt: str, path: Path, header: ReportHeader,
               resident_id: int | None) -> tuple[int, int | None]:
        """Summary: Gather the data and write the file. Returns (rows, resident id or None)."""
        builders: dict[tuple[str, str], Callable[..., int]] = {
            ("masterlist", PDF): self._masterlist_pdf,
            ("masterlist", EXCEL): self._masterlist_excel,
            ("by_zone", PDF): self._by_zone_pdf,
            ("by_zone", EXCEL): self._by_zone_excel,
            ("summary", PDF): self._summary_pdf,
            ("summary", EXCEL): self._summary_excel,
            ("resident", PDF): self._resident_pdf,
            ("audit", EXCEL): self._audit_excel,
            ("users", EXCEL): self._users_excel,
        }
        rows = builders[(key, fmt)](path, header, resident_id)
        return rows, resident_id if key == "resident" else None

    # ------------------------------------------------------------
    # PDF
    # ------------------------------------------------------------
    def _masterlist_pdf(self, path, header, _resident) -> int:
        return pdf_exporter.masterlist(path, header, address_order(self._reports.residents()))

    def _by_zone_pdf(self, path, header, _resident) -> int:
        return pdf_exporter.by_zone(
            path, header, address_order(self._reports.residents()), self._reports.zones())

    def _summary_pdf(self, path, header, _resident) -> int:
        pyramid, zones, civil = (
            self._reports.pyramid(), self._reports.zones(), self._reports.civil_status())
        months = last_twelve_months(self._reports.monthly(), header.generated_at.date())
        charts = {
            "pyramid": chart_renderer.pyramid_chart(pyramid),
            "zones": chart_renderer.zone_chart(zones),
            "civil": chart_renderer.civil_status_chart(civil),
            "months": chart_renderer.monthly_chart(months),
        }
        return pdf_exporter.summary(path, header, self._reports.kpis(), zones, civil, charts)

    def _resident_pdf(self, path, header, resident_id) -> int:
        person = self._reports.resident(resident_id)
        if person is None:
            raise RecordNotFoundError("That resident is archived or no longer exists.")
        members = self._reports.household_members(person.household_number)
        return pdf_exporter.resident_record(path, header, person, members)

    # ------------------------------------------------------------
    # Excel
    # ------------------------------------------------------------
    RESIDENT_HEADERS = (
        "Zone", "Sitio", "Street", "House no.", "Household no.", "Member no.", "Relationship",
        "Full name", "Sex", "Date of birth", "Age", "Age group", "Civil status",
        "Place of birth", "Citizenship", "Occupation")

    @staticmethod
    def _resident_row(person: ResidentRecord) -> tuple:
        return (
            person.zone_name, person.sitio_name, person.street_name, person.house_no,
            person.household_number, person.member_number, person.relationship_to_head,
            person.full_name, person.sex, person.date_of_birth, person.age, person.age_group,
            person.marital_status, person.place_of_birth, person.citizenship, person.occupation)

    def _residents_sheet(self, residents) -> SheetData:
        return SheetData("Residents", self.RESIDENT_HEADERS,
                         [self._resident_row(person) for person in residents])

    def _masterlist_excel(self, path, header, _resident) -> int:
        residents = address_order(self._reports.residents())
        return excel_exporter.write_workbook(
            path, header, [self._residents_sheet(residents)],
            [("Residents", f"{len(residents):,}")])

    def _by_zone_excel(self, path, header, _resident) -> int:
        residents = address_order(self._reports.residents())
        zones = SheetData("Zone totals", ("Zone", "Households", "Residents", "Male", "Female"), [
            (z.label, z.household_count, z.inhabitant_count, z.male_count, z.female_count)
            for z in self._reports.zones()])
        named = sum(1 for row in zones.rows if row[0] != NO_ZONE)
        return excel_exporter.write_workbook(
            path, header, [zones, self._residents_sheet(residents)],
            [("Residents", f"{len(residents):,}"), ("Zones", f"{named:,}")])

    def _summary_excel(self, path, header, _resident) -> int:
        kpis = self._reports.kpis()
        figures = [
            ("Residents", kpis.total_residents), ("Households", kpis.total_households),
            ("Average household size", kpis.average_household_size),
            ("Male", kpis.male_count), ("Female", kpis.female_count),
            ("Minors (under 18)", kpis.minor_count),
            ("Aged 18 and over", kpis.voting_age_count),
            ("Seniors (60 and over)", kpis.senior_count),
            ("Added this month", kpis.new_this_month),
            ("Registrations waiting", kpis.pending_registrations)]
        counts = {(r.age_band, r.sex): r.inhabitant_count for r in self._reports.pyramid()}
        bands = [(band, counts.get((band, "Male"), 0), counts.get((band, "Female"), 0))
                 for band in chart_renderer.BANDS]
        months = last_twelve_months(self._reports.monthly(), header.generated_at.date())
        sheets = [
            SheetData("Key figures", ("Measure", "Value"), figures),
            SheetData("Age and sex", ("Age band", "Male", "Female", "Total"),
                      [(band, m, f, m + f) for band, m, f in bands]),
            SheetData("Zones", ("Zone", "Households", "Residents", "Male", "Female"), [
                (z.label, z.household_count, z.inhabitant_count, z.male_count,
                 z.female_count) for z in self._reports.zones()]),
            SheetData("Civil status", ("Civil status", "Residents"), [
                (c.marital_status, c.inhabitant_count) for c in self._reports.civil_status()]),
            SheetData("Monthly", ("Month", "Residents registered"), [
                (m.month_label, m.registered_count) for m in months]),
        ]
        excel_exporter.write_workbook(path, header, sheets, [])
        return kpis.total_residents

    def _audit_excel(self, path, header, _resident) -> int:
        rows = self._reports.audit_rows()
        sheet = SheetData("Audit trail", (
            "Audit id", "When", "User", "Action", "Module", "Description", "Table", "Record id",
            "Source", "Workstation"), [
            (r.audit_id, r.created_at, r.username, r.action, r.module, r.description,
             r.table_name, r.record_id, r.source, r.workstation) for r in rows])
        return excel_exporter.write_workbook(path, header, [sheet], [("Rows", f"{len(rows):,}")])

    def _users_excel(self, path, header, _resident) -> int:
        rows = self._reports.users()
        sheet = SheetData("Accounts", (
            "Username", "Name", "E-mail", "Role", "Status", "Last sign-in", "Failed attempts",
            "Locked until", "Created"), [
            (u.username, u.full_name, u.email, u.role_name, u.account_status, u.last_login_at,
             u.failed_login_attempts, u.locked_until, u.created_at) for u in rows])
        return excel_exporter.write_workbook(path, header, [sheet], [("Accounts", f"{len(rows):,}")])
