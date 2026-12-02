"""Connects the Backup and Restore page to the backup service."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from app.controllers.page_controller import PageController
from app.core.permissions import Permission
from app.views.backup_page import checksum_text
from app.views.dialogs.restore_dialog import CONFIRM_WORD, RestoreDialog

DEFAULT_FOLDER_NAME = "RBI System Backups"


def default_folder() -> str:
    """Summary: Documents\\RBI System Backups, where backups go until another folder is chosen."""
    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return str(Path(documents) / DEFAULT_FOLDER_NAME)


class BackupController(PageController):
    """Backs up, checks and restores, and remembers the chosen folder."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self.folder = default_folder()
        self._save_folder: Callable[[str], None] | None = None
        self._backup = None
        self._can_create = session.can(Permission.BACKUP_CREATE)
        self._can_restore = session.can(Permission.BACKUP_RESTORE)
        page.action_requested.connect(self.handle)
        page.table.selection_changed.connect(self.update_buttons)
        page.table.open_requested.connect(self.restore)

    def configure(self, folder: str, save_folder: Callable[[str], None] | None) -> None:
        """Summary: Use the saved folder and report a newly chosen one to the settings."""
        self.folder = folder or default_folder()
        self._save_folder = save_folder

    def activate(self) -> None:
        self.page.set_folder(self.folder)
        self.refresh()

    def refresh(self) -> None:
        """Summary: Read the folder again."""
        self.attempt(lambda: self.page.set_backups(self.services.backup.list_backups(self.folder)))
        self.update_buttons()

    def update_buttons(self) -> None:
        chosen = self.page.selected() is not None
        self.page.set_action("backup", self._can_create)
        self.page.set_action("restore", self._can_restore, chosen)
        self.page.set_action("verify", True, chosen)

    def handle(self, action: str) -> None:
        {"backup": self.back_up, "restore": self.restore, "verify": self.verify,
         "folder": self.choose_folder}[action]()

    # ------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------
    def choose_folder(self) -> None:
        chosen = self.page.ask_folder(self.folder)
        if not chosen:
            return
        self.folder = chosen
        if self._save_folder is not None:
            self._save_folder(chosen)
        self.page.set_folder(chosen)
        self.refresh()

    def _busy(self, busy: bool) -> None:
        self.page.set_busy(busy)
        QApplication.processEvents()

    def _progress(self, text: str, done: int, total: int) -> None:
        self.page.show_progress(text, done, total)
        QApplication.processEvents()

    def back_up(self) -> None:
        """Summary: Write a backup into the folder."""
        made = []
        self._busy(True)
        try:
            self.page.show_progress("Backing up the residents' data", 0, 0)
            ok = self.attempt(lambda: made.append(self.services.backup.create(self.folder)))
        finally:
            self._busy(False)
        self.refresh()
        if ok:
            info = made[0]
            self.page.show_info(
                f"Backed up {info.rows:,} rows to {info.name} ({info.size_bytes / 1024:,.0f} KB). "
                "Keep a copy on another disk or drive.")

    def verify(self) -> None:
        """Summary: Re-check the selected backup against its checksum."""
        backup = self.page.selected()
        if backup is None:
            return
        self.refresh()
        fresh = next((b for b in self.page.table.records.rows if b.path == backup.path), backup)
        if fresh.is_trustworthy:
            self.page.show_info(f"{fresh.name}: the checksum matches. {fresh.rows:,} rows.")
        else:
            self.page.show_error(f"{fresh.name}: {checksum_text(fresh)}")

    def restore(self) -> None:
        """Summary: Ask for the confirmations, then replace the data with the backup."""
        backup = self.page.selected()
        if backup is None or not self._can_restore:
            return
        if not backup.is_trustworthy:
            self.page.show_error(f"{backup.name} cannot be restored: {checksum_text(backup)}")
            return
        self._backup = backup
        self.open_dialog(RestoreDialog(backup, self.window()), self._submit_restore)

    def _submit_restore(self) -> None:
        dialog = self.dialog
        if not dialog.confirmed():
            dialog.show_error(f"Type {CONFIRM_WORD} to confirm.")
            return
        results = []
        self._busy(True)
        try:
            ok = self.attempt(lambda: results.append(self.services.backup.restore(
                self._backup.path, dialog.password.text(), dialog.administrator.text(),
                dialog.administrator_password.text(), progress=self._progress)), dialog)
        finally:
            self._busy(False)
            dialog.password.clear()
            dialog.administrator_password.clear()
        if not ok:
            return
        self.close_dialog()
        self.refresh()
        result = results[0]
        self.page.show_info(
            f"Restored {result.rows:,} rows. Today's earlier data was saved first as "
            f"{result.safety_backup.name}.")
