"""Window in which a reviewer decides a registration."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QLabel, QLineEdit, QWidget

from app.models.listings import RegistrationDetails
from app.utils.validators import LIMITS
from app.views.widgets.form_dialog import FormDialog
from app.views.widgets.record_table import Column, RecordTable

MATCH_COLUMNS = (
    Column("Possible match", lambda m: m.full_name, stretch=True),
    Column("Date of birth", lambda m: m.date_of_birth),
    Column("Household", lambda m: m.household_number),
    Column("Record", lambda m: "Archived" if m.archived else "Active"),
    Column("Why", lambda m: m.reason, stretch=True),
)


def _facts(details: RegistrationDetails) -> list[tuple[str, str]]:
    request = details.request
    name = ", ".join(part for part in (
        request.last_name,
        " ".join(n for n in (request.first_name, request.middle_name, request.ext) if n)) if part)
    return [
        ("Name", name),
        ("Date of birth", str(request.date_of_birth)),
        ("Place of birth", request.place_of_birth),
        ("Sex", request.sex.value),
        ("Civil status", request.marital_status.value),
        ("Citizenship", request.citizenship),
        ("Occupation", request.occupation or "—"),
        ("Relationship to head", request.relationship_to_head.value),
        ("Household", f"{details.household_number} — {details.address}"),
        ("Submitted by", f"{details.submitted_by_name} on {request.submitted_at:%Y-%m-%d %H:%M}"),
    ]


class ReviewDialog(FormDialog):
    """Shows a registration beside possible duplicates; approves or rejects it."""

    reject_requested = Signal()

    def __init__(self, details: RegistrationDetails, can_decide: bool,
                 parent: QWidget | None = None) -> None:
        request = details.request
        super().__init__(
            f"Registration #{request.request_id}", "Approve" if can_decide else None,
            parent, width=760)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(4)
        facts = _facts(details)
        for position, (label, value) in enumerate(facts[:8]):  # two tidy columns
            row, column = position % 4, (position // 4) * 2
            grid.addWidget(self._caption(label), row, column)
            grid.addWidget(self._value(value), row, column + 1)
        for row, (label, value) in enumerate(facts[8:], start=4):  # long text, full width
            grid.addWidget(self._caption(label), row, 0)
            grid.addWidget(self._value(value), row, 1, 1, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self.body.addLayout(grid)

        self.matches: RecordTable | None = None
        if can_decide:
            self.add_note(
                "Check these residents before approving." if details.matches
                else "No similar resident was found.")
            if details.matches:
                self.matches = RecordTable(MATCH_COLUMNS)
                self.matches.setMinimumHeight(110)
                self.matches.setMaximumHeight(170)
                self.matches.set_rows(details.matches)
                self.body.addWidget(self.matches)
        else:
            outcome = request.status.value
            if request.review_remarks:
                outcome += f": {request.review_remarks}"
            self.add_note(f"Status: {outcome}")

        self.remarks: QLineEdit | None = None
        self.reject_button = None
        if can_decide:
            self.remarks = QLineEdit()
            self.remarks.setMaxLength(LIMITS["reason"])
            self.remarks.setPlaceholderText("For example: wrong household")
            self.add_row(("Remarks", self.remarks, "Required to reject."))
            self.reject_button = self.add_action_button("Reject")
            self.reject_button.clicked.connect(self._reject)

    @staticmethod
    def _caption(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("muted")
        return label

    @staticmethod
    def _value(text: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        return label

    def remarks_text(self) -> str:
        """Summary: The reviewer's remarks."""
        return "" if self.remarks is None else self.remarks.text()

    def _reject(self) -> None:
        self.reject_requested.emit()
