"""The confirmation window of a restore."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget

from app.models.backup import BackupInfo
from app.views.widgets.form_dialog import FormDialog
from app.views.widgets.info_button import InfoButton
from app.views.widgets.password_field import PasswordField

CONFIRM_WORD = "RESTORE"
RESTORE_DETAILS = (
    "Replaced by the ones in the backup: streets, zones, sitios, households, residents and "
    "registrations.\n\nNot changed: accounts, passwords and the audit trail.\n\nBefore anything "
    "is replaced, today's data is saved as a safety backup in the same folder.")


class RestoreDialog(FormDialog):
    """Shows what will happen and asks for the three confirmations a restore needs."""

    def __init__(self, backup: BackupInfo, parent: QWidget | None = None) -> None:
        super().__init__("Restore a backup", "Restore", parent, width=560, danger=True)
        made = "" if backup.created_at is None else f", {backup.created_at:%Y-%m-%d %H:%M}"
        summary = QHBoxLayout()
        self.summary = QLabel(
            f"Replaces today's records with {backup.name} ({backup.rows:,} rows{made}).\n"
            "A safety backup is saved first, so this can be undone.")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        summary.addWidget(self.summary, 1)
        self.info = InfoButton(RESTORE_DETAILS, "restoring")
        summary.addWidget(self.info, 0, Qt.AlignmentFlag.AlignTop)
        self.body.addLayout(summary)

        self.password = PasswordField()
        self.add_row(("Your password", self.password))
        self.administrator = QLineEdit("root")
        self.administrator.setMaxLength(80)
        self.add_row(("Database administrator login", self.administrator,
                      "Used only for this restore; not saved."))
        self.administrator_password = PasswordField()
        self.add_row(("Database administrator password", self.administrator_password))
        self.confirm = QLineEdit()
        self.add_row((f"Type {CONFIRM_WORD} to confirm", self.confirm))

    def confirmed(self) -> bool:
        """Summary: Whether the confirmation word was typed."""
        return self.confirm.text().strip() == CONFIRM_WORD
