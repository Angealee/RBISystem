"""Connects the household page to the household service."""

from app.controllers.record_controller import RecordController
from app.core.exceptions import SimilarRecordError
from app.core.permissions import Permission
from app.services.history_service import HOUSEHOLDS_TABLE
from app.views.dialogs.household_dialog import HouseholdDialog, HouseholdMembersDialog
from app.views.dialogs.record_dialogs import FormerHeadDialog
from app.views.widgets.form_dialog import FormDialog


class HouseholdsController(RecordController):
    """Register, edit, list members, archive, restore and purge households."""

    noun = "household"
    history_table = HOUSEHOLDS_TABLE
    update_permission = Permission.HOUSEHOLD_UPDATE
    archive_permission = Permission.HOUSEHOLD_ARCHIVE
    restore_permission = Permission.HOUSEHOLD_RESTORE
    purge_permission = Permission.HOUSEHOLD_PURGE
    update_actions_keys = ("edit",)

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self.head_dialog: FormerHeadDialog | None = None
        self._warned = None

    def service(self):
        return self.services.households

    def can_add(self) -> bool:
        return self.session.can(Permission.HOUSEHOLD_CREATE)

    def label_of(self, row) -> str:
        return f"Household {row.household_number}"

    def update_buttons(self) -> None:
        super().update_buttons()
        self.page.set_action(
            "members", not self.page.query().archived, self.page.selected() is not None)

    # ------------------------------------------------------------
    # Register and edit
    # ------------------------------------------------------------
    def add_record(self, _row) -> None:
        loaded = {}

        def load() -> None:
            loaded["choices"] = self.services.address.choices()
            loaded["number"] = self.services.households.suggest_number()

        if not self.attempt(load):
            return
        direct = self.session.can(Permission.INHABITANT_CREATE)
        self._warned = None
        self.open_dialog(
            HouseholdDialog(
                loaded["choices"], suggested_number=loaded["number"],
                head_allowed=direct or self.session.can(Permission.REGISTRATION_SUBMIT),
                head_needs_approval=not direct, parent=self.window()),
            self._submit_add)

    def _submit_add(self) -> None:
        dialog = self.dialog
        results = []
        entered = (dialog.form(), dialog.head_form())

        def save() -> None:
            # After a "very similar name" warning, the same entries confirm the add.
            try:
                results.append(self.services.households.create(
                    entered[0], entered[1], confirm_similar=entered == self._warned))
            except SimilarRecordError:
                self._warned = entered
                raise

        if self.attempt(save, dialog):
            self.finish(
                "The household was registered. Its head is waiting for approval."
                if results[0].head_queued else "The household was registered.")

    def edit_record(self, row) -> None:
        loaded = {}

        def load() -> None:
            loaded["choices"] = self.services.address.choices()
            loaded["record"] = self.services.households.get(row.id)

        if self.attempt(load):
            self._editing = loaded["record"]
            self.open_dialog(
                HouseholdDialog(loaded["choices"], record=loaded["record"],
                                parent=self.window()),
                self._submit_edit)

    def _submit_edit(self) -> None:
        dialog = self.dialog
        if self.attempt(
            lambda: self.services.households.update(
                self._editing.id, dialog.form(), self._editing.updated_at),
            dialog,
        ):
            self.finish("The changes were saved.")

    # ------------------------------------------------------------
    # Members and household head
    # ------------------------------------------------------------
    def members_record(self, row) -> None:
        loaded = []
        if not self.attempt(
            lambda: loaded.append(self.services.households.details(row.id))
        ):
            return
        details = loaded[0]
        dialog = HouseholdMembersDialog(
            details.summary, details.members,
            can_set_head=self.session.can(Permission.INHABITANT_UPDATE),
            parent=self.window())
        dialog.set_head_requested.connect(self._choose_head)
        self.open_dialog(dialog)

    def _choose_head(self) -> None:
        members_dialog = self.dialog
        member = members_dialog.table.selected()
        if member is None:
            return
        self._new_head_id = member.id
        current = next(
            (other for other in members_dialog.table.records.rows
             if other.relationship_to_head == "Head"), None)
        if current is None:
            self._set_head("Other Relative", members_dialog)
            return
        self.head_dialog = FormerHeadDialog(
            f"{member.first_name} {member.last_name}",
            f"{current.first_name} {current.last_name}", members_dialog)
        self.head_dialog.submitted.connect(self._submit_head)
        self.head_dialog.show()

    def _submit_head(self) -> None:
        question = self.head_dialog
        if self._set_head(question.chosen_relationship(), question):
            self.head_dialog = None
            question.hide()
            question.deleteLater()

    def _set_head(self, former_relationship: str, error_target: FormDialog) -> bool:
        """Summary: Save the new head and refresh both lists.

        Returns:
            True when the head was changed.
        """
        members_dialog = self.dialog
        loaded = []

        def save() -> None:
            self.services.households.set_head(
                self._target_id, self._new_head_id, former_relationship)
            loaded.append(self.services.households.details(self._target_id))

        if not self.attempt(save, error_target):
            return False
        members_dialog.set_members(loaded[0].members)
        self.refresh()
        self.page.show_info("The household head was changed.")
        return True
