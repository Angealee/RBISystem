"""Base window of the record forms: title, fields, message and buttons."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from app.views.theme import refresh_style
from app.views.widgets.field_marks import attach_note, mark_problems


def labelled(text: str, widget: QWidget, help_text: str = "") -> QVBoxLayout:
    """Summary: A column holding a label above its input, and any helper text below it."""
    column = QVBoxLayout()
    column.setSpacing(4)
    label = QLabel(text)
    label.setObjectName("fieldLabel")
    label.setBuddy(widget)
    column.addWidget(label)
    column.addWidget(widget)
    if help_text:
        note = QLabel(help_text)
        note.setObjectName("caption")
        note.setWordWrap(True)
        widget.setAccessibleDescription(help_text)
        column.addWidget(note)
    column.addWidget(attach_note(text, widget))
    return column


def field_row(*fields: tuple) -> QHBoxLayout:
    """Summary: Labelled inputs side by side, each given the same width.

    Args:
        fields: (label, widget) or (label, widget, helper text) tuples.
    """
    row = QHBoxLayout()
    row.setSpacing(12)
    for text, widget, *help_text in fields:
        column = labelled(text, widget, *help_text)
        if len(fields) > 1:
            column.addStretch()  # fields stay level when one has helper text
        row.addLayout(column, 1)
    return row


def choice_box(values, placeholder: str = "Select…") -> QComboBox:
    """Summary: A drop-down whose first entry means "nothing chosen"."""
    box = QComboBox()
    box.addItem(placeholder, None)
    for value in values:
        box.addItem(str(value), str(value))
    return box


def select_data(box: QComboBox, value) -> None:
    """Summary: Select the entry that carries a value; keep the first if absent."""
    position = box.findData(value)
    box.setCurrentIndex(max(position, 0))


class FormDialog(QDialog):
    """A modal form. It stays open until the controller closes it.

    Detailed:
        The primary button emits `submitted`; the controller validates through
        a service and either shows the problem here or closes the window.
        With submit_text=None the dialog only displays information.
    """

    submitted = Signal()

    def __init__(
        self,
        title: str,
        submit_text: str | None = "Save",
        parent: QWidget | None = None,
        width: int = 520,
        danger: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(width)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)

        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        self.message_label.setTextFormat(Qt.TextFormat.PlainText)
        self.message_label.setProperty("banner", True)   # a toast that pushes the form down
        self.message_label.setContentsMargins(12, 10, 12, 10)  # counted in the wrapped height
        self.message_label.hide()
        layout.addWidget(self.message_label)

        # The fields sit in a scroll area, so on a small or highly scaled screen (for example
        # 1366x768 at 150%) a tall form scrolls instead of being cut off.
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        self.body.setContentsMargins(0, 0, 8, 0)
        self._content = QWidget()
        self._content.setLayout(self.body)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setWidget(self._content)
        layout.addWidget(self._scroll, 1)


        buttons = QHBoxLayout()
        self.button_row = buttons
        buttons.addStretch()
        self.cancel_button = QPushButton("Cancel" if submit_text else "Close")
        if submit_text:
            self.cancel_button.setObjectName("ghost")  # the quieter choice beside the main one
        self.cancel_button.setToolTip("Esc")
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        self.submit_button: QPushButton | None = None
        if submit_text:
            self.submit_button = QPushButton(submit_text)
            # A destructive confirmation is red; everything else is the teal primary.
            self.submit_button.setObjectName("danger" if danger else "primary")
            self.submit_button.setDefault(True)
            self.submit_button.clicked.connect(self._submit)
            buttons.addWidget(self.submit_button)
        layout.addLayout(buttons)

    def set_danger(self, danger: bool) -> None:
        """Summary: Show the main button as destructive (red) or normal (teal)."""
        if self.submit_button is not None:
            self.submit_button.setObjectName("danger" if danger else "primary")
            refresh_style(self.submit_button)

    def add_action_button(self, text: str) -> QPushButton:
        """Summary: Add another button to the left of Cancel (for example Reject)."""
        button = QPushButton(text)
        button.setAutoDefault(False)
        self.button_row.insertWidget(1, button)
        return button

    def add_note(self, text: str) -> QLabel:
        """Summary: Add a wrapped explanation line."""
        label = QLabel(text)
        label.setObjectName("muted")
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        self.body.addWidget(label)
        return label

    def add_row(self, *fields: tuple) -> None:
        """Summary: Add labelled inputs side by side (see field_row)."""
        self.body.addLayout(field_row(*fields))

    def show_error(self, text: str) -> None:
        """Summary: Show why the form was not accepted."""
        self.message_label.setObjectName("error")
        refresh_style(self.message_label)
        self.message_label.setText(text)
        self.message_label.show()
        mark_problems(self._content, text)
        self.fit_height()

    def clear_message(self) -> None:
        """Summary: Hide the message line."""
        self.message_label.clear()
        self.message_label.hide()

    def _screen_limit(self) -> int:
        screen = self.screen() or QGuiApplication.primaryScreen()
        return int(screen.availableGeometry().height() * 0.92)

    def fit_height(self) -> None:
        """Summary: Grow so that wrapped text never squeezes the inputs, but never past the screen.

        Detailed:
            When the form is taller than the screen the fields scroll.
        """
        layout = self.layout()
        width = max(self.width(), self.minimumWidth())
        content = self.body.totalHeightForWidth(max(width - 52, 100))
        if content <= 0:
            content = self._content.sizeHint().height()
        self._scroll.setMinimumHeight(content + 2)
        layout.activate()
        needed = layout.totalHeightForWidth(width)
        if needed <= 0:
            needed = layout.totalSizeHint().height()
        limit = self._screen_limit()
        if needed > limit:
            self._scroll.setMinimumHeight(max(120, content + 2 - (needed - limit)))
            layout.activate()
            needed = limit
        target = min(needed, limit)
        if target > self.height() or self.height() > limit:
            self.resize(width, target)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.fit_height()
        self._focus_first_field()

    def _focus_first_field(self) -> None:
        """Summary: Put the cursor in the first input, so typing can start at once."""
        if self.submit_button is None:
            return
        widget = self.nextInFocusChain()
        while widget is not self:
            if (isinstance(widget, (QLineEdit, QComboBox, QCheckBox))
                    and self._content.isAncestorOf(widget)
                    and widget.isVisibleTo(self) and widget.isEnabled()
                    and not (isinstance(widget, QLineEdit) and widget.isReadOnly())):
                widget.setFocus(Qt.FocusReason.OtherFocusReason)
                return
            widget = widget.nextInFocusChain()

    def _submit(self) -> None:
        self.submitted.emit()
