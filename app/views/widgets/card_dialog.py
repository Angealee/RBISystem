"""Base window of the sign-in style screens: a brand panel beside one card."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication, QKeyEvent, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from app.core.config import APPLICATION_SHORT_NAME
from app.views.theme import refresh_style, theme_button_text
from app.views.widgets.elevation import apply_elevation
from app.views.widgets.field_marks import attach_note, mark_problems

PRODUCT_NAME = "Barangay Inhabitant Records"
WELCOME_LINE = "Residents, households and reports in one place."
PANEL_WIDTH = 320
SPLIT_FROM = 900  # narrower windows show the form only


class BrandPanel(QFrame):
    """The accent panel on the left: which program this is, and for which barangay."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("brandPanel")
        self.setFixedWidth(PANEL_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 36, 36, 36)
        layout.setSpacing(8)
        layout.addStretch(1)
        self.name_label = self._line(layout, APPLICATION_SHORT_NAME, "panelTitle")
        self.product_label = self._line(layout, PRODUCT_NAME, "panelText")
        self.place_label = self._line(layout, "", "panelPlace")
        self.place_label.hide()
        layout.addSpacing(16)
        self.welcome_label = self._line(layout, WELCOME_LINE, "panelText")
        layout.addStretch(2)

    @staticmethod
    def _line(layout: QVBoxLayout, text: str, name: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName(name)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(label)
        return label


class CardDialog(QDialog):
    """A window with a title, form fields, a message line and buttons.

    Detailed:
        A wide window shows the brand panel beside the form; a narrow one (or a
        window opened over the application) shows the form only.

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
        self._card_width = card_width
        # Set explicitly, so a visible brand panel does not stop the window narrowing.
        self.setMinimumWidth(card_width + 60)

        split = QHBoxLayout(self)
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(0)
        # A window opened over the application is a dialog, not a sign-in screen.
        self.brand_panel: BrandPanel | None = None
        if parent is None:
            self.brand_panel = BrandPanel()
            self.brand_panel.hide()
            split.addWidget(self.brand_panel)

        outer = QVBoxLayout()
        outer.setContentsMargins(20, 14, 20, 20)
        split.addLayout(outer, 1)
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
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(8)

        # Names the program when the brand panel is not there to do it.
        self.product_caption = QLabel(PRODUCT_NAME)
        self.product_caption.setObjectName("caption")
        self.product_caption.setVisible(parent is None)
        layout.addWidget(self.product_caption)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("title")
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("muted")
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setVisible(bool(subtitle))
        layout.addWidget(self.subtitle_label)
        layout.addSpacing(8)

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

        layout.addSpacing(8)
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

    # ------------------------------------------------------------
    # Building the form
    # ------------------------------------------------------------
    def add_field(self, text: str, widget: QWidget, layout: QVBoxLayout | None = None,
                  help_text: str = "") -> None:
        """Summary: Add a labelled input to the form (or to a given column)."""
        target = self.body if layout is None else layout
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        label.setBuddy(widget)
        target.addWidget(label)
        target.addWidget(widget)
        if help_text:
            note = QLabel(help_text)
            note.setObjectName("caption")
            note.setWordWrap(True)
            widget.setAccessibleDescription(help_text)
            target.addWidget(note)
        target.addWidget(attach_note(text, widget))
        target.addSpacing(7)  # a field must sit closer to its own label than to the next

    def add_button(self, text: str, primary: bool = False) -> QPushButton:
        """Summary: Add a button; the primary one also answers the Enter key."""
        button = QPushButton(text)
        if primary:
            button.setObjectName("primary")
            button.setDefault(True)
        else:
            button.setObjectName("ghost")
            button.setAutoDefault(False)
        self.button_row.addWidget(button, 1)
        return button

    def set_size(self, width: int, height: int) -> None:
        """Summary: Open at this size, never larger than the screen."""
        screen = self.screen() or QGuiApplication.primaryScreen()
        available = screen.availableGeometry()
        self.resize(min(width, available.width()), min(height, self._screen_limit()))

    def set_place(self, place: str) -> None:
        """Summary: Name the barangay on the brand panel ("" hides the line)."""
        if self.brand_panel is not None:
            self.brand_panel.place_label.setText(place)
            self.brand_panel.place_label.setVisible(bool(place))

    # ------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------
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

    # ------------------------------------------------------------
    # Size
    # ------------------------------------------------------------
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

    def _arrange(self, width: int) -> None:
        """Show the brand panel when the window has room for it and the card."""
        if self.brand_panel is None:
            return
        wide = width >= max(SPLIT_FROM, PANEL_WIDTH + self._card_width + 80)
        self.brand_panel.setVisible(wide)
        self.product_caption.setVisible(not wide)
        self._fit_card()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._arrange(event.size().width())

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._arrange(self.width())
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
