"""Main window: sidebar on the left, top bar and page on the right."""

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from app.core.config import APP_VERSION, APPLICATION_NAME, APPLICATION_SHORT_NAME
from app.views.theme import PALETTES
from app.views.widgets.account_menu import AccountMenu
from app.views.widgets.sidebar import Sidebar, SidebarItem
from app.views.widgets.toast import ToastManager

COMPACT_WIDTH = 1100      # below this the sidebar becomes an icon rail (small or scaled screens)
MINIMUM_WIDTH, MINIMUM_HEIGHT = 900, 480

# (key, title, delivery phase) or (key, title, delivery phase, group, icon)
ModuleSpec = tuple


class MainWindow(QMainWindow):
    """Shows the modules the signed-in user may open.

    Detailed:
        Which modules appear is decided by the controller from the user's
        permissions. The sidebar groups them and can collapse to an icon rail
        (by choice, and always in a narrow window). The top bar holds Back and
        Forward, the page title and one account menu. Until a module is built,
        its page names the phase that delivers it.
    """

    theme_toggle_requested = Signal()
    change_password_requested = Signal()
    sign_out_requested = Signal()
    close_requested = Signal()
    module_selected = Signal(str)
    back_requested = Signal()
    forward_requested = Signal()
    sidebar_collapse_changed = Signal(bool)   # the user's choice, to be remembered

    def __init__(self, full_name: str, role_name: str, modules: Sequence[ModuleSpec]) -> None:
        """Summary: Build the window.

        Args:
            full_name: Shown in the account menu.
            role_name: Shown under the name.
            modules: One entry per visible module: (key, title, phase[, group, icon]).
        """
        super().__init__()
        self.setWindowTitle(f"{APPLICATION_SHORT_NAME} — {APPLICATION_NAME}")
        screen = QGuiApplication.primaryScreen()
        width, height = 1180, 740
        if screen is not None:        # never open bigger than the screen
            available = screen.availableGeometry()
            width = min(width, int(available.width() * 0.96))
            height = min(height, int(available.height() * 0.96))
        self.resize(width, height)
        self.setMinimumSize(MINIMUM_WIDTH, MINIMUM_HEIGHT)

        self._theme = "light"
        self._collapsed_by_choice = False
        self._titles = {spec[0]: spec[1] for spec in modules}
        self._pages: dict[str, QWidget] = {}

        central = QWidget()
        central.setObjectName("page")
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(central)

        self.sidebar = Sidebar([
            SidebarItem(spec[0], spec[1], spec[3] if len(spec) > 3 else "",
                        spec[4] if len(spec) > 4 else "") for spec in modules])
        self.nav_buttons = self.sidebar.buttons
        self.sidebar.module_selected.connect(self.select_module)
        self.sidebar.collapse_requested.connect(self._collapse_chosen)
        layout.addWidget(self.sidebar)

        right = QVBoxLayout()
        right.setSpacing(0)
        right.addWidget(self._build_header(full_name, role_name))
        self.pages = QStackedWidget()
        self.pages.setFocusPolicy(Qt.FocusPolicy.StrongFocus)   # so no menu item looks "focused" at start
        right.addWidget(self.pages, 1)
        layout.addLayout(right, 1)

        for spec in modules:
            page = self._placeholder_page(spec[1], spec[2])
            self._pages[spec[0]] = page
            self.pages.addWidget(page)
        if modules:
            self.select_module(modules[0][0])
        self.toasts = ToastManager(central)
        version = QLabel(f"{APPLICATION_SHORT_NAME} {APP_VERSION}")
        version.setObjectName("muted")
        self.statusBar().addPermanentWidget(version)
        self._apply_collapse()

    # ------------------------------------------------------------
    # Top bar
    # ------------------------------------------------------------
    def _build_header(self, full_name: str, role_name: str) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 10, 20, 10)
        layout.setSpacing(4)

        self.back_button = QPushButton("‹")
        self.back_button.setToolTip("Back (Alt+Left)")
        self.back_button.setAccessibleName("Back")
        self.back_button.clicked.connect(self.back_requested)
        self.forward_button = QPushButton("›")
        self.forward_button.setToolTip("Forward (Alt+Right)")
        self.forward_button.setAccessibleName("Forward")
        self.forward_button.clicked.connect(self.forward_requested)
        for button in (self.back_button, self.forward_button):
            button.setObjectName("ghost")
            button.setProperty("arrow", True)
            button.setFixedWidth(36)
            button.setEnabled(False)
            layout.addWidget(button)
        for keys, signal in (("Alt+Left", self.back_requested),
                             ("Alt+Right", self.forward_requested)):
            QShortcut(QKeySequence(keys), self).activated.connect(signal)

        layout.addSpacing(8)
        self.page_title = QLabel()
        self.page_title.setObjectName("pageTitle")
        layout.addWidget(self.page_title)
        layout.addStretch()

        self.account_menu = AccountMenu(full_name, role_name)
        self.account_menu.theme_toggle_requested.connect(self.theme_toggle_requested)
        self.account_menu.change_password_requested.connect(self.change_password_requested)
        self.account_menu.sign_out_requested.connect(self.sign_out_requested)
        layout.addWidget(self.account_menu)
        return header

    @staticmethod
    def _placeholder_page(title: str, phase: int) -> QWidget:
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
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

    # ------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------
    def select_module(self, key: str) -> None:
        """Summary: Show a module's page and highlight its sidebar entry."""
        if getattr(self, "toasts", None) is not None:
            self.toasts.dismiss_errors()          # an old page's error is no longer relevant
        self.sidebar.select(key)
        self.pages.setCurrentWidget(self._pages[key])
        self.page_title.setText(self._titles[key])
        self.module_selected.emit(key)

    def set_history_state(self, can_back: bool, can_forward: bool) -> None:
        """Summary: Enable Back and Forward only when they have somewhere to go."""
        self.back_button.setEnabled(can_back)
        self.forward_button.setEnabled(can_forward)

    def set_badge(self, key: str, count: int) -> None:
        """Summary: Show how many things wait on a page as a pill in the sidebar."""
        self.sidebar.set_count(key, count)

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

    # ------------------------------------------------------------
    # Theme and collapse
    # ------------------------------------------------------------
    def set_theme_name(self, theme: str) -> None:
        """Summary: Update the account menu and the sidebar icons after a switch."""
        self._theme = theme if theme in PALETTES else "light"
        self.account_menu.set_theme(self._theme)
        self.sidebar.set_theme(self._theme)

    def set_sidebar_collapsed(self, collapsed: bool) -> None:
        """Summary: Apply the saved choice (does not emit sidebar_collapse_changed)."""
        self._collapsed_by_choice = collapsed
        self._apply_collapse()

    @property
    def sidebar_collapsed(self) -> bool:
        """Whether the sidebar is showing as an icon rail now."""
        return self.sidebar.collapsed

    def _collapse_chosen(self, collapsed: bool) -> None:
        self._collapsed_by_choice = collapsed
        self._apply_collapse()
        self.sidebar_collapse_changed.emit(collapsed)

    def _apply_collapse(self) -> None:
        narrow = self.width() < COMPACT_WIDTH
        self.sidebar.set_collapsed(self._collapsed_by_choice or narrow)
        self.sidebar.collapse_button.setVisible(not narrow)   # a narrow window cannot expand

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_collapse()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.focusWidget() is None or self.focusWidget() is self.sidebar.buttons.get(
                next(iter(self.sidebar.buttons), "")):
            self.pages.setFocus()

    def show_notice(self, text: str) -> None:
        """Summary: Show a short success message."""
        self.toasts.show(text, "success")

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        self.close_requested.emit()
