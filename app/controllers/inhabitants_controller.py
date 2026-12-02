"""Connects the resident page to the resident service."""

from app.controllers.record_controller import RecordController
from app.core.exceptions import SimilarRecordError
from app.core.permissions import Permission
from app.services.history_service import INHABITANTS_TABLE
from app.views.dialogs.record_dialogs import TransferDialog
from app.views.dialogs.resident_dialog import ResidentDialog


class InhabitantsController(RecordController):
    """Add, edit, transfer, archive, restore and purge residents."""

    noun = "resident"
    history_table = INHABITANTS_TABLE
    update_permission = Permission.INHABITANT_UPDATE
    archive_permission = Permission.INHABITANT_ARCHIVE
    restore_permission = Permission.INHABITANT_RESTORE
    purge_permission = Permission.INHABITANT_PURGE
    update_actions_keys = ("transfer", "edit")  # double click opens the last one

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self._warned = None

    def service(self):
        return self.services.inhabitants

    def can_add(self) -> bool:
        return self.session.can(Permission.INHABITANT_CREATE) or self.session.can(
            Permission.REGISTRATION_SUBMIT)

    def label_of(self, row) -> str:
        return row.full_name

    # ------------------------------------------------------------
    # Add and edit
    # ------------------------------------------------------------
    def add_record(self, _row) -> None:
        options = []
        if not self.attempt(lambda: options.extend(self.services.households.options())):
            return
        if not options:
            self.page.show_error("Register a household before adding residents.")
            return
        self._warned = None
        self.open_dialog(
            ResidentDialog(
                options,
                needs_approval=not self.session.can(Permission.INHABITANT_CREATE),
                parent=self.window()),
            self._submit_add)

    def _submit_add(self) -> None:
        dialog = self.dialog
        results = []
        entered = (dialog.household_id(), dialog.fields.form())

        def save() -> None:
            # After a "very similar name" warning, the same entries confirm the add.
            try:
                results.append(self.services.inhabitants.add(
                    entered[0], entered[1], confirm_similar=entered == self._warned))
            except SimilarRecordError:
                self._warned = entered
                raise

        if self.attempt(save, dialog):
            self.finish(
                "The registration was sent to the Administrator for approval."
                if results[0].queued else "The resident was added.")

    def edit_record(self, row) -> None:
        records = []
        if self.attempt(lambda: records.append(self.services.inhabitants.get(row.id))):
            self._editing = records[0]
            self.open_dialog(
                ResidentDialog(record=records[0], parent=self.window()), self._submit_edit)

    def _submit_edit(self) -> None:
        dialog = self.dialog
        if self.attempt(
            lambda: self.services.inhabitants.update(
                self._editing.id, dialog.fields.form(), self._editing.updated_at),
            dialog,
        ):
            self.finish("The changes were saved.")

    # ------------------------------------------------------------
    # Transfer
    # ------------------------------------------------------------
    def transfer_record(self, row) -> None:
        options = []
        if not self.attempt(lambda: options.extend(self.services.households.options())):
            return
        others = [option for option in options if option.id != row.household_id]
        if not others:
            self.page.show_error("There is no other household to transfer to.")
            return
        relationship = row.relationship_to_head
        self.open_dialog(
            TransferDialog(row.full_name, others, relationship, self.window()),
            self._submit_transfer)

    def _submit_transfer(self) -> None:
        dialog = self.dialog
        if self.attempt(
            lambda: self.services.inhabitants.transfer(
                self._target_id, dialog.household_id(), dialog.chosen_relationship()),
            dialog,
        ):
            self.finish("The resident was transferred.")
