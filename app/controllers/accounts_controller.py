"""Connects the account list to the user service."""

from app.controllers.page_controller import PageController
from app.core.permissions import Permission
from app.services.history_service import USERS_TABLE
from app.views.dialogs.account_dialogs import StatusDialog, TemporaryPasswordDialog, UserDialog
from app.views.dialogs.record_dialogs import ConfirmDialog, HistoryDialog, PasswordConfirmDialog


class AccountsController(PageController):
    """Add, edit, change the status of, unlock and reset user accounts."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self._roles = ()
        self._target = None
        self._editing = None
        page.query_changed.connect(self.refresh)
        page.action_requested.connect(self.handle)
        page.table.selection_changed.connect(self.update_buttons)
        page.table.open_requested.connect(self.edit_user)

    # ------------------------------------------------------------
    # List
    # ------------------------------------------------------------
    def activate(self) -> None:
        self.update_buttons()
        if self.attempt(self._load_roles):
            self.refresh()

    def _load_roles(self) -> None:
        self._roles = self.services.users.roles()
        self.page.set_group_options([(role.role_name, role.role_id) for role in self._roles])

    def refresh(self) -> None:
        """Summary: Fetch the current page of accounts."""
        self.attempt(lambda: self.page.set_result(
            self.services.users.search(self.page.query())))
        self.update_buttons()

    def update_buttons(self) -> None:
        """Summary: Enable what suits the selected account."""
        row = self.page.selected()
        picked = row is not None
        someone_else = picked and row.user_id != self.session.user_id
        self.page.set_action("add", True)
        self.page.set_action("edit", True, picked)
        self.page.set_action("status", True, someone_else)
        self.page.set_action("unlock", True, picked and row.is_locked)
        self.page.set_action("reset", True, someone_else)
        self.page.set_action("history", self.session.can(Permission.AUDIT_VIEW_ALL), picked)

    def handle(self, action: str) -> None:
        """Summary: Run the action of a button."""
        if action == "add":
            self.add_user()
            return
        if self.page.selected() is None:
            return
        self._target = self.page.selected()
        {"edit": self.edit_user, "status": self.change_status, "unlock": self.unlock_user,
         "reset": self.reset_password, "history": self.show_history}[action]()

    def _finish(self, message: str) -> None:
        self.close_dialog()
        self.refresh()
        self.page.show_info(message)

    # ------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------
    def add_user(self) -> None:
        self.open_dialog(UserDialog(self._roles, parent=self.window()), self._submit_add)

    def _submit_add(self) -> None:
        dialog = self.dialog
        created = []
        if self.attempt(
            lambda: created.append(self.services.users.create(dialog.form())), dialog
        ):
            self._finish(f"The account {created[0].username} was created.")
            self.open_dialog(TemporaryPasswordDialog(
                "Account created", created[0].username, created[0].temporary_password,
                self.window()))

    def edit_user(self) -> None:
        row = self.page.selected()
        if row is None:
            return
        loaded = []
        if self.attempt(lambda: loaded.append(self.services.users.get(row.user_id))):
            self._editing = loaded[0]
            self.open_dialog(
                UserDialog(self._roles, loaded[0], self.window()), self._submit_edit)

    def _submit_edit(self) -> None:
        dialog = self.dialog
        if self.attempt(
            lambda: self.services.users.update(
                self._editing.user_id, dialog.form(), self._editing.updated_at,
                dialog.admin_password()),
            dialog,
        ):
            self._finish("The account was saved.")

    def change_status(self) -> None:
        row = self._target
        self.open_dialog(
            StatusDialog(row.full_name, row.account_status, self.window()),
            self._submit_status)

    def _submit_status(self) -> None:
        dialog = self.dialog
        if self.attempt(
            lambda: self.services.users.set_status(
                self._target.user_id, dialog.chosen_status()), dialog
        ):
            self._finish("The status was changed.")

    def unlock_user(self) -> None:
        self.open_dialog(
            ConfirmDialog("Unlock account", f"Let {self._target.full_name} sign in again?",
                          "Unlock", self.window()),
            self._submit_unlock)

    def _submit_unlock(self) -> None:
        if self.attempt(lambda: self.services.users.unlock(self._target.user_id), self.dialog):
            self._finish("The account was unlocked.")

    def reset_password(self) -> None:
        self.open_dialog(
            PasswordConfirmDialog(
                "Reset password",
                f"Create a new temporary password for {self._target.full_name}? Their current "
                "password stops working.", self.window(), action="Reset password"),
            self._submit_reset)

    def _submit_reset(self) -> None:
        dialog = self.dialog
        password = dialog.password.text()
        dialog.password.clear()
        created = []
        if self.attempt(
            lambda: created.append(
                self.services.users.reset_password(self._target.user_id, password)),
            dialog,
        ):
            self._finish("The password was reset.")
            self.open_dialog(TemporaryPasswordDialog(
                "Password reset", self._target.username, created[0], self.window()))

    def show_history(self) -> None:
        entries = []
        row = self._target
        if self.attempt(lambda: entries.extend(
                self.services.history.record_history(USERS_TABLE, row.user_id))):
            self.open_dialog(HistoryDialog(
                row.username, entries, own_only=False, parent=self.window()))
