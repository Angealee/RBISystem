"""Main window: sidebar on the left, header and page on the right."""

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from app.core.config import APP_VERSION, APPLICATION_NAME, APPLICATION_SHORT_NAME
from app.views.theme import refresh_style, theme_button_text

SIDEBAR_WIDTH = 230
COMPACT_SIDEBAR_WIDTH = 188
COMPACT_WIDTH = 1100      # below this the header and sidebar shrink (small or scaled screens)
MINIMUM_WIDTH, MINIMUM_HEIGHT = 900, 480
STATUS_MILLISECONDS = 6000


class MainWindow(QMainWindow):
    """Shows the modules the signed-in user may open.

    Detailed:
        Which modules appear is decided by the controller from the user's
        permissions. Until a module is built, its page names the phase that
        delivers it. Closing the window is handled by the controller.
    """

    theme_toggle_requested = Signal()
    change_password_requested = Signal()
    sign_out_requested = Signal()
    close_requested = Signal()
    module_selected = Signal(str)
    back_requested = Signal()
    forward_requested = Signal()

    def __init__(
        self, full_name: str, role_name: str, modules: Sequence[tuple[str, str, int]]
    ) -> None:
        """Summary: Build the window.

        Args:
            full_name: Shown in the header.
            role_name: Shown beside the name.
            modules: (key, title, delivery phase) of each visible module.
        """
        super().__init__()
        self.setWindowTitle(f"{APPLICATION_SHORT_NAME} — {APPLICATION_NAME}")
        available = (QGuiApplication.primaryScreen().availableGeometry()
                     if QGuiApplication.primaryScreen() else None)
        width, height = 1180, 740
        if available is not None:        # never open bigger than the screen
            width, height = min(width, int(available.width() * 0.96)), min(height, int(available.height() * 0.96))
        self.resize(width, height)
        self.setMinimumSize(MINIMUM_WIDTH, MINIMUM_HEIGHT)

        self._compact = False
        self._theme = "light"
        self.nav_buttons: dict[str, QPushButton] = {}
        self._titles: dict[str, str] = {}
        self._pages: dict[str, QWidget] = {}

        central = QWidget()
        central.setObjectName("page")
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(central)

        layout.addWidget(self._build_sidebar(modules))
        right = QVBoxLayout()
        right.setSpacing(0)
        right.addWidget(self._build_header(full_name, role_name))
        self.pages = QStackedWidget()
        right.addWidget(self.pages, 1)
        layout.addLayout(right, 1)

        for key, title, phase in modules:
            page = self._placeholder_page(title, phase)
            self._pages[key] = page
            self.pages.addWidget(page)
        if modules:
            self.select_module(modules[0][0])
        self.statusBar().showMessage(f"Signed in as {full_name}", STATUS_MILLISECONDS)
        version = QLabel(f"{APPLICATION_SHORT_NAME} {APP_VERSION}")
        version.setObjectName("muted")
        self.statusBar().addPermanentWidget(version)

    def _build_sidebar(self, modules: Sequence[tuple[str, str, int]]) -> QFrame:
        sidebar = QFrame()
        self._sidebar = sidebar
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 18, 12, 12)
        layout.setSpacing(3)

        brand = QLabel(APPLICATION_SHORT_NAME)
        brand.setObjectName("brand")
        detail = QLabel("Barangay Inhabitant Records")
        self._brand_detail = detail
        detail.setObjectName("brandDetail")
        layout.addWidget(brand)
        layout.addWidget(detail)
        layout.addSpacing(16)

        group = QButtonGroup(sidebar)
        group.setExclusive(True)
        group.buttonClicked.connect(self._navigate)
        for key, title, _ in modules:
            button = QPushButton(title.replace("&", "&&"))  # a single & marks a shortcut
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # no focus ring after a mouse click
            button.setProperty("module", key)
            group.addButton(button)
            layout.addWidget(button)
            self.nav_buttons[key] = button
            self._titles[key] = title
        layout.addStretch()
        return sidebar

    def _build_header(self, full_name: str, role_name: str) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(22, 10, 16, 10)
        layout.setSpacing(8)

        self.back_button = QPushButton("‹ Back")
        self.back_button.setToolTip("Previous page (Alt+Left)")
        self.back_button.clicked.connect(self.back_requested)
        self.forward_button = QPushButton("Forward ›")
        self.forward_button.setToolTip("Next page (Alt+Right)")
        self.forward_button.clicked.connect(self.forward_requested)
        for button in (self.back_button, self.forward_button):
            button.setEnabled(False)
            layout.addWidget(button)
        for keys, signal in (("Alt+Left", self.back_requested),
                             ("Alt+Right", self.forward_requested)):
            QShortcut(QKeySequence(keys), self).activated.connect(signal)

        self.page_title = QLabel()
        self.page_title.setObjectName("pageTitle")
        layout.addWidget(self.page_title)
        layout.addStretch()

        self.name_label = QLabel(full_name)
        self.name_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.name_label)
        self.role_label = QLabel(role_name)
        self.role_label.setObjectName("badge")
        self.role_label.setToolTip(full_name)
        layout.addWidget(self.role_label)

        self.theme_button = QPushButton(theme_button_text("light"))
        self.theme_button.setObjectName("link")
        self.theme_button.clicked.connect(self.theme_toggle_requested)
        layout.addWidget(self.theme_button)
        self.password_button = QPushButton("Change password")
        self.password_button.clicked.connect(self.change_password_requested)
        layout.addWidget(self.password_button)
        self.sign_out_button = QPushButton("Sign out")
        self.sign_out_button.clicked.connect(self.sign_out_requested)
        layout.addWidget(self.sign_out_button)
        return header

    @staticmethod
    def _placeholder_page(title: str, phase: int) -> QWidget:
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 22, 22, 22)
        card = QFrame()
        card.setObjectName("card")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(24, 40, 24, 40)
        heading = QLabel(title)
        heading.setObjectName("title")
        note = QLabel(f"This screen arrives in Phase {phase}.")
        note.setObjectName("muted")
        for label in (heading, note):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            inner.addWidget(label)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _navigate(self, button: QAbstractButton) -> None:
        self.select_module(button.property("module"))

    def select_module(self, key: str) -> None:
        """Summary: Show a module's page and highlight its sidebar button."""
        self.nav_buttons[key].setChecked(True)
        self.pages.setCurrentWidget(self._pages[key])
        self.page_title.setText(self._titles[key])
        self.module_selected.emit(key)

    def set_history_state(self, can_back: bool, can_forward: bool) -> None:
        """Summary: Enable Back and Forward only when they have somewhere to go."""
        self.back_button.setEnabled(can_back)
        self.forward_button.setEnabled(can_forward)

    def set_badge(self, key: str, count: int) -> None:
        """Summary: Show a count beside a module's name, for example "Registrations (3)"."""
        title = self._titles[key] + (f" ({count})" if count else "")
        self.nav_buttons[key].setText(title.replace("&", "&&"))

    def set_page(self, key: str, page: QWidget) -> None:
        """Summary: Replace a module's placeholder with its real page."""
        previous = self._pages[key]
        was_current = self.pages.currentWidget() is previous
        self.pages.insertWidget(self.pages.indexOf(previous), page)
        self.pages.removeWidget(previous)
        previous.deleteLater()
        self._pages[key] = page
        if was_current:
            self.pages.setCurrentWidget(page)

    def current_module(self) -> str:
        """Summary: Key of the module on screen."""
        shown = self.pages.currentWidget()
        return next(key for key, page in self._pages.items() if page is shown)

    def set_theme_name(self, theme: str) -> None:
        """Summary: Update the theme button after a switch."""
        self._theme = theme
        self._show_theme_text()

    def _show_theme_text(self) -> None:
        text = theme_button_text(self._theme)
        self.theme_button.setText(text.split()[0] if self._compact else text)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_compact(event.size().width() < COMPACT_WIDTH)

    def _apply_compact(self, compact: bool) -> None:
        """Summary: Shrink the sidebar and shorten the header on narrow windows.

        Detailed:
            A 1366x768 screen at 150% scaling is only about 900 pixels wide, so the
            full header would not fit. Full texts return in the tooltips.
        """
        if compact == self._compact:
            return
        self._compact = compact
        self._sidebar.setFixedWidth(COMPACT_SIDEBAR_WIDTH if compact else SIDEBAR_WIDTH)
        self._brand_detail.setVisible(not compact)
        self.name_label.setVisible(not compact)
        self.back_button.setText("‹" if compact else "‹ Back")
        self.forward_button.setText("›" if compact else "Forward ›")
        self.password_button.setText("Password" if compact else "Change password")
        self.password_button.setToolTip("Change password")
        self._show_theme_text()
        for button in self.nav_buttons.values():
            button.setProperty("compact", compact)
            refresh_style(button)

    def show_notice(self, text: str) -> None:
        """Summary: Show a short message in the status bar."""
        self.statusBar().showMessage(text, STATUS_MILLISECONDS)

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.close_requested.emit()
