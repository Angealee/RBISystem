"""Connects the permission matrix to the role service."""

from app.controllers.page_controller import PageController
from app.views.dialogs.record_dialogs import PasswordConfirmDialog


class PermissionsController(PageController):
    """Loads, edits and saves the role/permission matrix."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self._matrix = None
        page.save_requested.connect(self.ask_to_save)
        page.discard_requested.connect(self.load)

    def activate(self) -> None:
        self.load()

    def load(self) -> None:
        """Summary: Show the saved matrix, dropping unsaved ticks."""
        def fetch() -> None:
            self._matrix = self.services.roles.matrix()
            self.page.set_matrix(self._matrix)

        self.attempt(fetch)

    def ask_to_save(self) -> None:
        """Summary: Ask for the password before saving."""
        wanted = self.page.requested()
        granted = len(wanted - self._matrix.granted)
        revoked = len(self._matrix.granted - wanted)
        self.open_dialog(
            PasswordConfirmDialog(
                "Save permission changes",
                f"{granted} permission(s) will be granted and {revoked} removed. "
                "This changes what people can do immediately.",
                self.window(), action="Save changes"),
            self._submit_save)

    def _submit_save(self) -> None:
        dialog = self.dialog
        password = dialog.password.text()
        dialog.password.clear()
        changes = []
        if self.attempt(
            lambda: changes.append(
                self.services.roles.save(self.page.requested(), password)),
            dialog,
        ):
            self.close_dialog()
            self.load()
            self.page.show_info(
                f"Saved: {changes[0].granted} granted, {changes[0].revoked} removed.")
