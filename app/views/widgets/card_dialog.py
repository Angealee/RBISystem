"""Base window of the sign-in style screens: one centred card."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication, QKeyEvent, QShowEvent
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from app.core.config import APPLICATION_SHORT_NAME
from app.views.theme import refresh_style, theme_button_text
from app.views.widgets.elevation import apply_elevation
from app.views.widgets.field_marks import attach_note, mark_problems


class CardDialog(QDialog):
    """A window with a title, form fields, a message line and buttons.

    Detailed:
        The window never closes by itself. Closing it emits close_requested and
        the controller decides what that means (quit, cancel or sign out). The
        Escape key does nothing, so a screen is not lost by accident.
    """

    close_requested = Signal()
    theme_toggle_requested = Signal()

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        *,
        card_width: int = 420,
        theme_button: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(APPLICATION_SHORT_NAME)
        self.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 14, 20, 20)
        top = QHBoxLayout()
        top.addStretch()
        self.theme_button: QPushButton | None = None
        if theme_button:
            self.theme_button = QPushButton(theme_button_text("light"))
            self.theme_button.setObjectName("link")
            self.theme_button.setAutoDefault(False)
            self.theme_button.clicked.connect(self.theme_toggle_requested)
            top.addWidget(self.theme_button)
        outer.addLayout(top)

        self.card = QFrame()
        self.card.setObjectName("card")
        self.card.setFixedWidth(card_width)
        apply_elevation(self.card, 2)
        self._card_width = card_width
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(8)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("title")
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("muted")
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setVisible(bool(subtitle))
        layout.addWidget(self.subtitle_label)
        layout.addSpacing(6)

        self.body = QVBoxLayout()
        self.body.setSpacing(5)
        layout.addLayout(self.body)

        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        self.message_label.setTextFormat(Qt.TextFormat.PlainText)
        self.message_label.setProperty("banner", True)
        self.message_label.setContentsMargins(12, 10, 12, 10)
        self.message_label.hide()
        layout.addWidget(self.message_label)

        layout.addSpacing(6)
        self.button_row = QHBoxLayout()
        layout.addLayout(self.button_row)

        # The card sits in a scroll area: on a small or highly scaled screen a tall card
        # scrolls instead of being cut off.
        holder = QWidget()
        centred = QVBoxLayout(holder)
        centred.setContentsMargins(0, 0, 0, 0)
        centred.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.card)
        row.addStretch(1)
        centred.addLayout(row)
        centred.addStretch(1)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidget(holder)
        outer.addWidget(self._scroll, 1)

    def add_field(self, text: str, widget: QWidget, layout: QVBoxLayout | None = None) -> None:
        """Summary: Add a labelled input to the form (or to a given column)."""
        target = self.body if layout is None else layout
        label = QLabel(text)
        label.setBuddy(widget)
        target.addWidget(label)
        target.addWidget(widget)
        target.addWidget(attach_note(text, widget))

    def add_button(self, text: str, primary: bool = False) -> QPushButton:
        """Summary: Add a button; the primary one also answers the Enter key."""
        button = QPushButton(text)
        if primary:
            button.setObjectName("primary")
            button.setDefault(True)
        else:
            button.setAutoDefault(False)
        self.button_row.addWidget(button, 1)
        return button

    def show_error(self, text: str) -> None:
        """Summary: Show a problem below the form."""
        self._show_message(text, "error")

    def show_info(self, text: str) -> None:
        """Summary: Show a success note below the form."""
        self._show_message(text, "info")

    def clear_message(self) -> None:
        """Summary: Hide the message line."""
        self.message_label.clear()
        self.message_label.hide()
        self._fit_card()

    def set_theme_name(self, theme: str) -> None:
        """Summary: Update the theme button after a switch."""
        if self.theme_button is not None:
            self.theme_button.setText(theme_button_text(theme))

    def _show_message(self, text: str, kind: str) -> None:
        self.message_label.setObjectName(kind)
        refresh_style(self.message_label)
        self.message_label.setText(text)
        self.message_label.show()
        if kind == "error":
            mark_problems(self.card, text)
        self._fit_card()

    def _fit_card(self) -> None:
        """Summary: Reserve the height the card needs once its text has wrapped.

        Detailed:
            Without this Qt can underestimate wrapped labels and squeeze the
            inputs, for example when an error message appears.
        """
        layout = self.card.layout()
        layout.activate()
        needed = layout.totalHeightForWidth(self._card_width)
        if needed <= 0:
            needed = layout.totalSizeHint().height()
        self.card.setMinimumHeight(needed)
        self._scroll.setMinimumHeight(min(needed + 16, self._screen_limit() - 60))

    def _screen_limit(self) -> int:
        screen = self.screen() or QGuiApplication.primaryScreen()
        return int(screen.availableGeometry().height() * 0.92)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._fit_card()
        if self.height() > self._screen_limit():
            self.resize(self.width(), self._screen_limit())

    # Closing and Escape are decided by the controller.
    def reject(self) -> None:
        self.close_requested.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.close_requested.emit()
