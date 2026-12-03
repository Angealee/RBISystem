"""Actions that the resident and household pages have in common.

Detailed:
    A subclass names its permissions and says which service to use. This class
    loads the list, decides which buttons to offer and runs the archive,
    restore, purge and history actions.
"""

from collections.abc import Callable

from app.controllers.page_controller import PageController
from app.core.exceptions import ConfirmationNeededError
from app.core.permissions import Permission
from app.views.dialogs.record_dialogs import (
    ConfirmDialog, HistoryDialog, PasswordConfirmDialog, ReasonDialog,
)


class RecordController(PageController):
    """Base of the two record list controllers."""

    # Set by subclasses
    noun: str                  # "resident" or "household"
    history_table: str
    update_permission: str
    archive_permission: str
    restore_permission: str
    purge_permission: str
    update_actions_keys: tuple[str, ...]  # buttons that need update permission

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self._target_id: int | None = None
        self._warned = None  # the entries the user was asked to check
        page.query_changed.connect(self.refresh)
        page.action_requested.connect(self.handle)
        page.table.selection_changed.connect(self.update_buttons)
        page.table.open_requested.connect(self.open_selected)

    # Subclass hooks
    def service(self):
        raise NotImplementedError

    def can_add(self) -> bool:
        raise NotImplementedError

    def label_of(self, row) -> str:
        raise NotImplementedError

    # ------------------------------------------------------------
    # List
    # ------------------------------------------------------------
    def activate(self) -> None:
        self.update_buttons()
        if self.attempt(self._load_zones):
            self.refresh()

    def refresh(self) -> None:
        """Summary: Fetch the current page of the list."""
        self.attempt(self._load_rows)
        self.update_buttons()

    def _load_zones(self) -> None:
        zones = self.services.address.choices().zones
        self.page.set_group_options([(zone.name, zone.id) for zone in zones])

    def _load_rows(self) -> None:
        self.page.set_result(self.service().search(self.page.query()))

    def update_buttons(self) -> None:
        """Summary: Offer what the user may do with the current view and selection."""
        archived = self.page.query().archived
        selected = self.page.selected() is not None
        can = self.session.can
        self.page.set_action("add", not archived and self.can_add())
        for key in self.update_actions_keys:
            self.page.set_action(key, not archived and can(self.update_permission), selected)
        self.page.set_action(
            "archive", not archived and can(self.archive_permission), selected)
        self.page.set_action(
            "restore", archived and can(self.restore_permission), selected)
        self.page.set_action("purge", archived and can(self.purge_permission), selected)
        self.page.set_action(
            "history",
            can(Permission.AUDIT_VIEW_ALL) or can(Permission.AUDIT_VIEW_OWN), selected)

    def handle(self, action: str) -> None:
        """Summary: Run the action of a button."""
        row = self.page.selected()
        if action != "add":
            if row is None:
                return
            self._target_id = row.id
        getattr(self, f"{action}_record")(row)

    def open_selected(self) -> None:
        """Summary: Double click edits, or shows history when editing is not offered."""
        for action in (*self.update_actions_keys[-1:], "history"):
            button = self.page.action_buttons[action]
            if not button.isHidden() and button.isEnabled():
                self.handle(action)
                return

    def with_confirmation(self, entered, action: Callable[[bool], object]):
        """Summary: Wrap a save that may first ask the user to check the entries.

        Args:
            entered: What was typed. Saving the same entries again confirms them.
            action: Does the save; its argument says whether the user confirmed.
        """
        def save() -> None:
            try:
                action(entered == self._warned)
            except ConfirmationNeededError:
                self._warned = entered
                raise

        return save

    def finish(self, message: str, action: tuple | None = None) -> None:
        """Summary: Close the dialog, reload and confirm (optionally with an action)."""
        self.close_dialog()
        self.refresh()
        self.page.show_info(message, action)

    # ------------------------------------------------------------
    # Archive, restore, purge, history
    # ------------------------------------------------------------
    def archive_record(self, row) -> None:
        self.open_dialog(
            ReasonDialog(
                f"Archive {self.noun}",
                f"{self.label_of(row)} moves to the archived records. "
                "It can be restored later.", self.window()),
            self._submit_archive)

    def _submit_archive(self) -> None:
        dialog = self.dialog
        if self.attempt(
            lambda: self.service().archive(self._target_id, dialog.reason.text()), dialog
        ):
            undo = None
            if self.session.can(self.restore_permission):
                self._archived_id = self._target_id
                undo = ("Undo", self.undo_archive)
            self.finish(f"The {self.noun} was archived.", undo)

    def undo_archive(self) -> None:
        """Summary: Restore the record that was just archived."""
        if self.attempt(lambda: self.service().restore(self._archived_id)):
            self.refresh()
            self.page.show_info(f"The {self.noun} was restored.")

    def restore_record(self, row) -> None:
        self.open_dialog(
            ConfirmDialog(
                f"Restore {self.noun}",
                f"Return {self.label_of(row)} to the active records?", "Restore",
                self.window()),
            self._submit_restore)

    def _submit_restore(self) -> None:
        if self.attempt(lambda: self.service().restore(self._target_id), self.dialog):
            self.finish(f"The {self.noun} was restored.")

    def purge_record(self, row) -> None:
        self.open_dialog(
            PasswordConfirmDialog(
                f"Delete {self.noun} permanently",
                f"{self.label_of(row)} will be removed permanently. This cannot be undone; "
                "the audit trail keeps a copy.", self.window(), danger=True),
            self._submit_purge)

    def _submit_purge(self) -> None:
        dialog = self.dialog
        password = dialog.password.text()
        dialog.password.clear()
        if self.attempt(lambda: self.service().purge(self._target_id, password), dialog):
            self.finish(f"The {self.noun} was permanently deleted.")

    def history_record(self, row) -> None:
        entries = []

        def load() -> None:
            entries.extend(
                self.services.history.record_history(self.history_table, row.id))

        if self.attempt(load):
            self.open_dialog(HistoryDialog(
                self.label_of(row), entries,
                own_only=not self.session.can(Permission.AUDIT_VIEW_ALL),
                parent=self.window()))
