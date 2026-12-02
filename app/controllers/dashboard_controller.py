"""Connects the dashboard to its service and draws the charts for the current theme."""

from datetime import datetime

from app.controllers.page_controller import PageController
from app.exports import chart_renderer
from app.models.reports import DashboardSnapshot


class DashboardController(PageController):
    """Loads the figures when the page opens and redraws charts when the theme changes."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self.theme = "light"            # set by build_page_controllers, then by theme_changed
        self._snapshot: DashboardSnapshot | None = None
        page.reload_requested.connect(self.load)

    def activate(self) -> None:
        self.load()

    def load(self) -> None:
        """Summary: Read the figures again and redraw everything."""
        def work() -> None:
            self._snapshot = self.services.dashboard.snapshot()
            self.page.set_kpis(self._snapshot.kpis)
            self.page.set_admin(self._snapshot.admin)
            self._draw_charts()
            self.page.set_updated(f"Updated {datetime.now():%H:%M:%S}")

        self.attempt(work)

    def theme_changed(self, theme: str) -> None:
        """Summary: Redraw the charts in the colours of the new theme."""
        self.theme = theme
        if self._snapshot is not None:
            self._draw_charts()

    def _draw_charts(self) -> None:
        data, theme = self._snapshot, self.theme
        counts = {(row.age_band, row.sex): row.inhabitant_count for row in data.pyramid}
        self.page.set_chart(
            "pyramid", chart_renderer.pyramid_chart(data.pyramid, theme),
            ("Age band", "Male", "Female"),
            [(band, counts.get((band, "Male"), 0), counts.get((band, "Female"), 0))
             for band in chart_renderer.BANDS])
        self.page.set_chart(
            "zones", chart_renderer.zone_chart(data.zones, theme),
            ("Zone", "Households", "Residents"),
            [(z.zone_name, z.household_count, z.inhabitant_count) for z in data.zones])
        self.page.set_chart(
            "civil", chart_renderer.civil_status_chart(data.civil, theme),
            ("Civil status", "Residents"),
            [(c.marital_status, c.inhabitant_count) for c in data.civil])
        self.page.set_chart(
            "months", chart_renderer.monthly_chart(data.months, theme),
            ("Month", "Registered"),
            [(chart_renderer.month_label(m.month_label), m.registered_count)
             for m in data.months])
