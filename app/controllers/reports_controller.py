"""Connects the Reports page to the report service."""

from datetime import date

from app.controllers.page_controller import PageController
from app.models.forms import ListQuery
from app.models.reports import ReportInfo
from app.views.dialogs.report_dialogs import ResidentPickerDialog

RESIDENT_CHOICES = 20


def default_file_name(title: str) -> str:
    """Summary: A file name such as Masterlist_by_household_2026-12-02 (no extension)."""
    return f"{title.replace(' ', '_')}_{date.today():%Y-%m-%d}"


def size_text(size: int) -> str:
    """Summary: A file size in KB or MB."""
    return f"{size / 1024:,.0f} KB" if size < 1024 * 1024 else f"{size / 1024 / 1024:,.1f} MB"


class ReportsController(PageController):
    """Lists the reports the user may produce and saves the one they choose."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self._chosen: tuple[ReportInfo, str] | None = None  # while the picker is open
        page.export_requested.connect(self.export)

    def activate(self) -> None:
        loaded = []
        if self.attempt(lambda: loaded.extend(self.services.reports.available())):
            self.page.set_reports(loaded)

    def export(self, key: str, fmt: str) -> None:
        """Summary: Save a report, first asking whose record when it is about one resident."""
        card = self.page.cards.get(key)
        if card is None:
            return
        self.page.clear_message()
        if not card.report.needs_resident:
            self._save(card.report, fmt, None, self.page)
            return
        self._chosen = (card.report, fmt)
        dialog = ResidentPickerDialog(self.window())
        dialog.search_requested.connect(self.search_residents)
        self.open_dialog(dialog, self._submit_resident)
        self.search_residents("")

    def search_residents(self, text: str) -> None:
        """Summary: Fill the picker with the residents that match."""
        dialog = self.dialog
        found = []
        if not self.attempt(lambda: found.extend(self.services.inhabitants.search(
                ListQuery(search=text, page_size=RESIDENT_CHOICES)).items), dialog):
            return
        dialog.set_residents(
            [(row.id, f"{row.full_name}  ·  household {row.household_number}") for row in found])

    def _submit_resident(self) -> None:
        resident_id = self.dialog.resident_id()
        if resident_id is not None:
            self._save(*self._chosen, resident_id, self.dialog)

    def _save(self, report: ReportInfo, fmt: str, resident_id: int | None, target) -> None:
        """Summary: Ask where to save, produce the report and say where it went."""
        path = self.page.ask_save_path(default_file_name(report.title), fmt)
        if not path:
            return
        results = []
        if self.attempt(lambda: results.append(
                self.services.reports.export(report.key, fmt, path, resident_id)), target):
            self.close_dialog()
            result = results[0]
            self.page.show_info(
                f"Saved {result.path} ({result.rows:,} rows, {size_text(result.size_bytes)}). "
                "The export was recorded in the audit trail.")
