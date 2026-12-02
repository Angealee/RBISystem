"""Connects the address page to the address service."""

from app.controllers.page_controller import PageController
from app.core.permissions import Permission
from app.models.listings import LookupKind
from app.utils.validators import LIMITS
from app.views.dialogs.record_dialogs import ConfirmDialog, NameDialog


class AddressController(PageController):
    """Maintains streets, zones and sitios."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self._kind = LookupKind.STREET
        self._target_id: int | None = None
        page.action_requested.connect(self.handle)
        page.explorer_requested.connect(self.load_explorer)

    def activate(self) -> None:
        self.page.set_manageable(self.session.can(Permission.ADDRESS_MANAGE))
        self.attempt(self._load)

    def load_explorer(self) -> None:
        """Summary: Build the address tree from the database and draw it."""
        self.attempt(lambda: self.page.explorer.set_result(self.services.explorer.tree()))

    def _load(self) -> None:
        choices = self.services.address.choices()
        self.page.set_items(LookupKind.STREET, choices.streets)
        self.page.set_items(LookupKind.ZONE, choices.zones)
        self.page.set_items(LookupKind.SITIO, choices.sitios)

    def handle(self, action: str, kind: LookupKind) -> None:
        """Summary: Open the dialog of an Add, Rename or Delete button."""
        self._kind = kind
        item = self.page.selected(kind)
        noun = kind.value.lower()
        if action == "add":
            self.open_dialog(
                NameDialog(f"Add {noun}", LIMITS[noun], parent=self.window()),
                self._submit_add)
            return
        if item is None:
            return
        self._target_id = item.id
        if action == "rename":
            self.open_dialog(
                NameDialog(f"Rename {noun}", LIMITS[noun], item.name, self.window()),
                self._submit_rename)
        else:
            self.open_dialog(
                ConfirmDialog(
                    f"Delete {noun}",
                    f"Permanently delete “{item.name}”? A {noun} that households use "
                    "cannot be deleted.", "Delete", self.window(), danger=True),
                self._submit_delete)

    def _submit_add(self) -> None:
        dialog = self.dialog
        if self.attempt(
            lambda: self.services.address.create(self._kind, dialog.name.text()), dialog
        ):
            self._finish("added")

    def _submit_rename(self) -> None:
        dialog = self.dialog
        if self.attempt(
            lambda: self.services.address.rename(
                self._kind, self._target_id, dialog.name.text()),
            dialog,
        ):
            self._finish("renamed")

    def _submit_delete(self) -> None:
        if self.attempt(
            lambda: self.services.address.delete(self._kind, self._target_id), self.dialog
        ):
            self._finish("deleted")

    def _finish(self, done: str) -> None:
        self.close_dialog()
        self.attempt(self._load)
        self.page.show_info(f"The {self._kind.value.lower()} was {done}.")
