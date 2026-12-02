"""Connects the Reports page to the report service."""

from datetime import date

from app.controllers.page_controller import PageController
from app.models.forms import ListQuery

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
        page.selection_changed.connect(self.selection_changed)
        page.export_requested.connect(self.export)
        page.resident_search_requested.connect(self.search_residents)

    def activate(self) -> None:
        loaded = []
        if self.attempt(lambda: loaded.extend(self.services.reports.available())):
            self.page.set_reports(loaded)

    def selection_changed(self) -> None:
        report = self.page.selected()
        self.page.clear_message()
        self.page.show_selected()
        if report is None:
            self.page.set_formats((), False)
        else:
            self.page.set_formats(report.formats, report.needs_resident)

    def search_residents(self, text: str) -> None:
        found = []
        if not self.attempt(lambda: found.extend(self.services.inhabitants.search(
                ListQuery(search=text, page_size=RESIDENT_CHOICES)).items)):
            return
        self.page.set_residents(
            [(row.id, f"{row.full_name}  ·  household {row.household_number}") for row in found])
        if not found:
            self.page.show_error("No resident matches that search.")

    def export(self, fmt: str) -> None:
        """Summary: Ask where to save, produce the report and say where it went."""
        report = self.page.selected()
        if report is None:
            return
        resident_id = self.page.chosen_resident_id() if report.needs_resident else None
        if report.needs_resident and resident_id is None:
            self.page.show_error("Search for a resident and choose one first.")
            return
        path = self.page.ask_save_path(default_file_name(report.title), fmt)
        if not path:
            return
        results = []
        if self.attempt(lambda: results.append(
                self.services.reports.export(report.key, fmt, path, resident_id))):
            result = results[0]
            self.page.show_info(
                f"Saved {result.path} ({result.rows:,} rows, {size_text(result.size_bytes)}). "
                "The export was recorded in the audit trail.")
