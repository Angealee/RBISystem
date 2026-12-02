"""Connects the registration queue to the registration service."""

from app.controllers.page_controller import PageController
from app.core.exceptions import RbiError
from app.core.logger import get_logger
from app.core.permissions import Permission
from app.models.forms import ListQuery
from app.structures.linked_queue import LinkedQueue
from app.views.dialogs.review_dialog import ReviewDialog
from app.views.registrations_page import ALL_POSITION, PENDING_POSITION

log = get_logger(__name__)
MODULE_KEY = "registrations"
QUEUE_LIMIT = 200


class RegistrationsController(PageController):
    """Lists registrations and lets reviewers approve or reject them."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self._reviewer = session.can(Permission.REGISTRATION_REVIEW)
        self._first_visit = True
        self._target_id: int | None = None
        page.query_changed.connect(self.refresh)
        page.action_requested.connect(self.handle)
        page.table.selection_changed.connect(self.update_buttons)
        page.table.open_requested.connect(self.open_selected)

    def prepare(self) -> None:
        """Summary: Show how many registrations are waiting, as soon as the user signs in."""
        if self._reviewer:
            self._update_badge(quiet=True)

    def activate(self) -> None:
        if self._first_visit:
            self._first_visit = False
            # Reviewers start with the work to do; others see everything they filed.
            self.page.show_status(PENDING_POSITION if self._reviewer else ALL_POSITION)
        self.refresh()

    def refresh(self) -> None:
        """Summary: Fetch the current page of registrations."""
        self.attempt(lambda: self.page.set_result(
            self.services.registrations.queue(self.page.query())))
        self.page.show_queue_summary(self._queue_summary())
        self.update_buttons()
        if self._reviewer:
            self._update_badge(quiet=True)

    def _queue_summary(self) -> str:
        """The waiting requests as a first-in, first-out queue: how many, and who is next."""
        waiting = LinkedQueue(
            row for row in self.page.table.records.rows if row.status == "Pending")
        if not waiting:
            return ""
        front = waiting.peek()
        return (f"Queue (first in, first out): {len(waiting)} waiting on this page. Next to "
                f"review: {front.full_name}, submitted {front.submitted_at:%Y-%m-%d %H:%M}.")

    def update_buttons(self) -> None:
        """Summary: Offer review to reviewers and details to everyone."""
        row = self.page.selected()
        pending = row is not None and row.status == "Pending"
        self.page.set_action("review", self._reviewer, pending)
        self.page.set_action("oldest", self._reviewer)
        self.page.set_action("details", True, row is not None)

    def _update_badge(self, quiet: bool) -> None:
        try:
            self.badge_changed.emit(MODULE_KEY, self.services.registrations.pending_count())
        except RbiError as error:
            if not quiet:
                raise
            log.info("Pending count not updated: %s", error)

    def handle(self, action: str) -> None:
        """Summary: Run the action of a button."""
        if action == "oldest":
            self.review_oldest()
            return
        row = self.page.selected()
        if row is not None:
            self.open_request(row.request_id, decide=action == "review")

    def open_selected(self) -> None:
        """Summary: Double click reviews a pending request, otherwise shows details."""
        row = self.page.selected()
        if row is not None:
            self.open_request(row.request_id, decide=self._reviewer and row.status == "Pending")

    def review_oldest(self) -> None:
        """Summary: Open the registration that has waited longest."""
        waiting: LinkedQueue = LinkedQueue()

        def find() -> None:
            self.page.show_status(PENDING_POSITION)
            # Every pending request counts, whatever the search box says. The service
            # returns them oldest first; a queue keeps that order.
            query = ListQuery(status="Pending", sort="submitted", page_size=QUEUE_LIMIT)
            for row in self.services.registrations.queue(query).items:
                waiting.enqueue(row)

        if not self.attempt(find):
            return
        if not waiting:
            self.refresh()
            self.page.show_info("No registration is waiting.")
            return
        self.open_request(waiting.dequeue().request_id, decide=True)

    # ------------------------------------------------------------
    # The review window
    # ------------------------------------------------------------
    def open_request(self, request_id: int, decide: bool) -> None:
        """Summary: Show a registration, with approve and reject for reviewers."""
        loaded = []
        if not self.attempt(
            lambda: loaded.append(self.services.registrations.details(request_id))
        ):
            return
        self._target_id = request_id
        details = loaded[0]
        can_decide = decide and self._reviewer and details.request.status.value == "Pending"
        dialog = ReviewDialog(details, can_decide, self.window())
        if can_decide:
            dialog.reject_requested.connect(self._submit_reject)
        self.open_dialog(dialog, self._submit_approve if can_decide else None)

    def _submit_approve(self) -> None:
        dialog = self.dialog
        if self.attempt(lambda: self.services.registrations.approve(self._target_id), dialog):
            self._finish("The registration was approved and the resident was added.")

    def _submit_reject(self) -> None:
        dialog = self.dialog
        if self.attempt(
            lambda: self.services.registrations.reject(self._target_id, dialog.remarks_text()),
            dialog,
        ):
            self._finish("The registration was rejected.")

    def _finish(self, message: str) -> None:
        self.close_dialog()
        self.refresh()
        self.page.show_info(message)
