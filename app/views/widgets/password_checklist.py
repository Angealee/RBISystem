"""Live password strength bar and rule checklist."""

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from app.core.security import password_rule_results, password_strength
from app.views.theme import refresh_style

STRENGTH_NAMES = ("", "Weak", "Almost there", "Good", "Strong")
MAXIMUM_RULES = 7
COLUMNS = 2


class PasswordChecklist(QWidget):
    """Shows which password rules are met while the user types."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(5)

        meter = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setRange(0, len(STRENGTH_NAMES) - 1)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        meter.addWidget(self.bar, 1)
        self.strength_label = QLabel()
        self.strength_label.setObjectName("muted")
        self.strength_label.setMinimumWidth(80)
        meter.addWidget(self.strength_label)
        layout.addLayout(meter)

        grid = QGridLayout()
        grid.setVerticalSpacing(2)
        self.rule_labels = []
        for index in range(MAXIMUM_RULES):
            label = QLabel()
            label.setWordWrap(True)
            grid.addWidget(label, index // COLUMNS, index % COLUMNS)
            self.rule_labels.append(label)
        layout.addLayout(grid)
        self.update_for("", "")

    def update_for(self, password: str, username: str) -> None:
        """Summary: Re-evaluate the rules for the typed password."""
        level = password_strength(password, username)
        self.bar.setValue(level)
        self.bar.setProperty("level", str(level))
        refresh_style(self.bar)
        self.strength_label.setText(STRENGTH_NAMES[level])

        results = password_rule_results(password, username)
        for index, label in enumerate(self.rule_labels):
            if index >= len(results):
                label.hide()
                continue
            text, passed = results[index]
            passed = passed and bool(password)  # nothing is met before typing
            label.setText(f"{'✓' if passed else '•'}  {text}")
            label.setObjectName("rulePassed" if passed else "rulePending")
            refresh_style(label)
            label.show()
