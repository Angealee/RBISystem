"""Small windows shared by the record pages."""

from collections.abc import Sequence

from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

from app.models.audit_trail import AuditTrail
from app.models.inhabitant import Relationship
from app.models.listings import HouseholdOption
from app.utils.validators import LIMITS
from app.views.dialogs.resident_dialog import chosen_household, household_box
from app.views.widgets.form_dialog import FormDialog, choice_box, select_data
from app.views.widgets.password_field import PasswordField
from app.views.widgets.record_table import Column, RecordTable


class ConfirmDialog(FormDialog):
    """Asks the user to confirm an action."""

    def __init__(self, title: str, message: str, action: str,
                 parent: QWidget | None = None, danger: bool = False) -> None:
        super().__init__(title, action, parent, width=440, danger=danger)
        self.add_note(message)


class ReasonDialog(FormDialog):
    """Asks why a record is being archived."""

    def __init__(self, title: str, message: str, parent: QWidget | None = None) -> None:
        super().__init__(title, "Archive", parent, width=460, danger=True)
        self.add_note(message)
        self.reason = QLineEdit()
        self.reason.setMaxLength(LIMITS["reason"])
        self.reason.setPlaceholderText("For example: moved to another barangay")
        self.add_row(("Reason", self.reason))


class PasswordConfirmDialog(FormDialog):
    """Asks for the password before something sensitive or irreversible."""

    def __init__(self, title: str, warning: str, parent: QWidget | None = None,
                 action: str = "Delete permanently", danger: bool = False) -> None:
        super().__init__(title, action, parent, width=480, danger=danger)
        self.add_note(warning)
        self.password = PasswordField()
        self.add_row(("Your password", self.password))


class NameDialog(FormDialog):
    """Asks for the name of a street, zone or sitio."""

    def __init__(self, title: str, maximum_length: int, current: str = "",
                 parent: QWidget | None = None) -> None:
        super().__init__(title, "Save", parent, width=420)
        self.name = QLineEdit(current)
        self.name.setMaxLength(maximum_length)
        self.add_row(("Name", self.name))


class TransferDialog(FormDialog):
    """Chooses the new household of a resident."""

    def __init__(self, resident: str, households: Sequence[HouseholdOption],
                 relationship: str, parent: QWidget | None = None) -> None:
        super().__init__("Transfer resident", "Transfer", parent, width=520)
        self.add_note(f"Move {resident} to another household. "
                      "A new member number is assigned.")
        self.household = household_box(households)
        self.add_row(("New household", self.household))
        self.relationship = choice_box(Relationship)
        select_data(self.relationship, relationship)
        self.add_row(("Relationship to the new household head", self.relationship))

    def household_id(self) -> int | None:
        """Summary: The chosen household."""
        return chosen_household(self.household)

    def chosen_relationship(self) -> str:
        """Summary: The chosen relationship ("" when nothing is chosen)."""
        return self.relationship.currentData() or ""


class FormerHeadDialog(FormDialog):
    """Asks what the previous head becomes when a new head is named."""

    def __init__(self, new_head: str, former_head: str,
                 parent: QWidget | None = None) -> None:
        super().__init__("Change household head", "Change head", parent, width=480)
        self.add_note(f"{new_head} becomes the head of the household. "
                      f"Choose what {former_head} becomes.")
        self.relationship = choice_box(
            value for value in Relationship if value is not Relationship.HEAD)
        self.add_row(("Relationship of the former head", self.relationship))

    def chosen_relationship(self) -> str:
        """Summary: The chosen relationship ("" when nothing is chosen)."""
        return self.relationship.currentData() or ""


HIDDEN_FIELDS = {"id", "request_id", "user_id"}


def changed_fields(entry: AuditTrail) -> list[tuple[str, object, object]]:
    """Summary: (field, value before, value after) of every field the entry changed."""
    old, new = entry.old_values or {}, entry.new_values or {}
    return [
        (key.replace("_", " "), old.get(key), new.get(key))
        for key in sorted((old.keys() | new.keys()) - HIDDEN_FIELDS)
        if old.get(key) != new.get(key)
    ]


def describe_changes(entry: AuditTrail) -> str:
    """Summary: Readable old and new values of one audit entry."""
    old, new = entry.old_values or {}, entry.new_values or {}
    lines = [entry.description, f"Computer: {entry.workstation or 'unknown'}"]
    for label, before, after in changed_fields(entry):
        if not old:
            lines.append(f"{label}: {after}")
        elif not new:
            lines.append(f"{label}: {before}")
        else:
            lines.append(f"{label}: {before}  →  {after}")
    return "\n".join(lines)


HISTORY_COLUMNS = (
    Column("Date and time", lambda entry: entry.created_at),
    Column("User", lambda entry: entry.username),
    Column("Action", lambda entry: entry.action),
    Column("Description", lambda entry: entry.description, stretch=True),
)


class HistoryDialog(FormDialog):
    """The audit history of one record."""

    def __init__(self, subject: str, entries: Sequence[AuditTrail], own_only: bool,
                 parent: QWidget | None = None) -> None:
        super().__init__(f"History of {subject}", None, parent, width=780)
        if own_only:
            self.add_note("Only your own actions are shown.")
        self.table = RecordTable(HISTORY_COLUMNS)
        self.table.setMinimumHeight(220)
        self.body.addWidget(self.table, 1)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMinimumHeight(160)
        self.body.addWidget(self.details, 1)
        self.table.selection_changed.connect(self._show_details)
        self.table.set_rows(entries)
        if entries:
            self.table.selectRow(0)
        else:
            self.details.setPlainText("No history to show.")

    def _show_details(self) -> None:
        entry = self.table.selected()
        if entry is not None:
            self.details.setPlainText(describe_changes(entry))
