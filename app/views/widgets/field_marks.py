"""Outline the field a validation message is about, and say why under it.

Detailed:
    Forms create each input with its label (labelled / add_field). That records
    the label text on the input and adds a hidden note below it. When a form
    shows a problem such as "Last name is required." or "Choose a value for Sex."
    the matching input gets a red outline and the note. Editing it clears both.
"""

import re

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QWidget

from app.utils.validators import clean_text, field_problem, normalise_extension
from app.views.theme import refresh_style
from app.views.widgets.password_field import PasswordField


def attach_note(label_text: str, widget: QWidget) -> QLabel:
    """Summary: Remember the field's label and return its hidden note (add it under the field)."""
    note = QLabel("")
    note.setObjectName("fieldError")
    note.setWordWrap(True)
    note.hide()
    widget.field_label = re.sub(r"\s*\(.*?\)\s*", "", label_text).strip()
    widget.field_note = note
    if isinstance(widget, PasswordField):  # its input is not the label's direct buddy
        widget.input.setAccessibleName(widget.field_label)
    return note


def _target(widget: QWidget) -> QWidget:
    return widget.input if isinstance(widget, PasswordField) else widget


def _about(problem: str, label: str) -> bool:
    text, name = problem.casefold(), label.casefold()
    return bool(name) and (
        re.match(re.escape(name) + r"(?![\w])", text) is not None
        or re.search(r"(?:for|choose) (?:a |the |your )?" + re.escape(name) + r"(?![\w])", text)
        is not None)


class _Clearer(QObject):
    """Removes a mark when the field is edited."""

    def __init__(self, widget: QWidget) -> None:
        super().__init__(widget)
        self._widget = widget
        target = _target(widget)
        if isinstance(target, QLineEdit):
            target.textChanged.connect(self.clear)
        elif isinstance(target, QComboBox):
            target.currentIndexChanged.connect(self.clear)
            if target.isEditable():
                target.lineEdit().textChanged.connect(self.clear)

    def clear(self, *_) -> None:
        clear_mark(self._widget)


def mark(widget: QWidget, message: str) -> None:
    target = _target(widget)
    target.setProperty("invalid", True)
    refresh_style(target)
    widget.field_note.setText(message)
    widget.field_note.show()
    if getattr(widget, "_clearer", None) is None:
        widget._clearer = _Clearer(widget)


def clear_mark(widget: QWidget) -> None:
    target = _target(widget)
    if target.property("invalid"):
        target.setProperty("invalid", False)
        refresh_style(target)
    widget.field_note.clear()
    widget.field_note.hide()


class _LeaveCheck(QObject):
    """Tidies a field and reports its problem as soon as the cursor leaves it."""

    def __init__(self, widget: QWidget, key: str) -> None:
        super().__init__(widget)
        self._widget, self._key = widget, key
        line = widget.lineEdit() if isinstance(widget, QComboBox) else widget
        line.editingFinished.connect(self.check)

    def check(self) -> None:
        widget = self._widget
        combo = isinstance(widget, QComboBox)
        typed = widget.currentText() if combo else widget.text()
        tidy = normalise_extension(typed) if self._key == "ext" else clean_text(typed)
        if self._key == "date_of_birth" and len(tidy) == 8 and tidy.isdigit():
            tidy = f"{tidy[:4]}-{tidy[4:6]}-{tidy[6:]}"
        if tidy != typed:
            widget.setEditText(tidy) if combo else widget.setText(tidy)
        problem = field_problem(self._key, tidy)
        if problem:
            mark(widget, problem)
        else:
            clear_mark(widget)


def check_on_leave(widget: QWidget, key: str) -> None:
    """Summary: Validate a line edit or editable drop-down when it is left.

    Args:
        widget: A field created with a label (so it has a note under it).
        key: Its rule, as understood by validators.field_problem.
    """
    widget.leave_check = _LeaveCheck(widget, key)


def mark_problems(container: QWidget, message: str) -> int:
    """Summary: Mark every field of a form that one of the problem lines names.

    Returns:
        How many fields were marked.
    """
    fields = [w for w in container.findChildren(QWidget) if hasattr(w, "field_note")]
    for widget in fields:
        clear_mark(widget)
    marked = 0
    for line in message.splitlines():
        for widget in fields:
            if not widget.field_note.isVisibleTo(container) and _about(line, widget.field_label):
                mark(widget, line)
                marked += 1
                break
    return marked
