"""The confirmation window of a restore."""

from PySide6.QtWidgets import QLineEdit, QWidget

from app.models.backup import BackupInfo
from app.views.widgets.form_dialog import FormDialog
from app.views.widgets.password_field import PasswordField

CONFIRM_WORD = "RESTORE"


class RestoreDialog(FormDialog):
    """Shows what will happen and asks for the three confirmations a restore needs."""

    def __init__(self, backup: BackupInfo, parent: QWidget | None = None) -> None:
        super().__init__("Restore a backup", "Restore", parent, width=560, danger=True)
        made = "" if backup.created_at is None else f" made on {backup.created_at:%Y-%m-%d at %H:%M}"
        self.add_note(
            f"Restore {backup.name}{made}, with {backup.rows:,} rows.\n\n"
            "All current streets, zones, sitios, households, residents and registrations are "
            "replaced by the ones in the backup. Accounts, passwords and the audit trail are not "
            "changed. First, a safety backup of today's data is saved in the same folder, so "
            "this can be undone.")
        self.password = PasswordField("Your password")
        self.add_row(("Your password", self.password))
        self.administrator = QLineEdit("root")
        self.administrator.setMaxLength(80)
        self.add_row(("Database administrator login", self.administrator))
        self.administrator_password = PasswordField("Database administrator password")
        self.add_row(("Database administrator password", self.administrator_password))
        self.confirm = QLineEdit()
        self.confirm.setPlaceholderText(f"Type {CONFIRM_WORD}")
        self.add_row((f"Type {CONFIRM_WORD} to confirm", self.confirm))
        self.add_note("The database administrator login is used only for this restore and is "
                      "not saved.")

    def confirmed(self) -> bool:
        """Summary: Whether the confirmation word was typed."""
        return self.confirm.text().strip() == CONFIRM_WORD
