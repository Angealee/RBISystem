"""Connects the Audit Log page to its service."""

from app.controllers.page_controller import PageController


class AuditController(PageController):
    """Loads the filter choices once and the matching entries whenever a filter changes."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self._first_visit = True
        page.query_changed.connect(self.refresh)

    def activate(self) -> None:
        if self._first_visit:
            self._first_visit = False
            self.page.set_scope(self.services.audit_log.sees_everyone())
        self._load_facets()
        self.refresh()

    def _load_facets(self) -> None:
        self.attempt(lambda: self.page.set_facets(self.services.audit_log.facets()))

    def refresh(self) -> None:
        """Summary: Fetch the page of entries that matches the filters."""
        self.attempt(lambda: self.page.set_result(
            self.services.audit_log.search(self.page.query())))
