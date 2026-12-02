"""Small and highly scaled screens (for example 1366x768 at 150%, about 911x512 usable)."""

from PySide6.QtWidgets import QLineEdit

from app.views.theme import build_stylesheet
from app.views.main_window import COMPACT_WIDTH, MINIMUM_HEIGHT, MINIMUM_WIDTH, MainWindow
from app.views.widgets.card_dialog import CardDialog
from app.views.widgets.form_dialog import FormDialog

MODULES = [("dashboard", "Dashboard", 6), ("audit", "Audit Log", 7), ("backup", "Backup & Restore", 7)]


def _themed(gui):
    """Use the real stylesheet: button sizes depend on its padding."""
    gui.setStyleSheet(build_stylesheet("light"))


def _settle(gui, widget):
    for _ in range(4):
        gui.processEvents()


def test_a_tall_form_scrolls_instead_of_running_off_the_screen(gui, monkeypatch):
    monkeypatch.setattr(FormDialog, "_screen_limit", lambda self: 360)
    dialog = FormDialog("Tall form", "Save")
    for number in range(14):
        dialog.add_row((f"Field {number}", QLineEdit()))
    dialog.show()
    _settle(gui, dialog)
    assert dialog.height() <= 360
    scroll = dialog._scroll
    assert scroll.verticalScrollBar().maximum() > 0           # the rest is reachable by scrolling
    assert dialog.submit_button.isVisible()                    # the buttons stay in view
    dialog.show_error("A long problem. " * 20)                 # an error message must not push them off
    _settle(gui, dialog)
    assert dialog.height() <= 360 and dialog.submit_button.isVisible()


def test_a_short_form_does_not_scroll(gui):
    dialog = FormDialog("Short form", "Save")
    dialog.add_row(("Name", QLineEdit()))
    dialog.show()
    _settle(gui, dialog)
    assert dialog._scroll.verticalScrollBar().maximum() == 0


def test_a_tall_sign_in_card_scrolls(gui, monkeypatch):
    monkeypatch.setattr(CardDialog, "_screen_limit", lambda self: 320)
    dialog = CardDialog("Create account", "Choose a password")
    for number in range(9):
        dialog.add_field(f"Field {number}", QLineEdit())
    dialog.add_button("Create", primary=True)
    dialog.show()
    _settle(gui, dialog)
    assert dialog.height() <= 320
    assert dialog._scroll.verticalScrollBar().maximum() > 0


def test_main_window_shrinks_its_header_and_sidebar_when_narrow(gui):
    _themed(gui)
    window = MainWindow("Juana Dela Cruz", "Administrator", MODULES)
    window.show()
    window.resize(1250, 800)
    _settle(gui, window)
    assert window.back_button.text() == "‹ Back" and not window.name_label.isHidden()
    assert window.password_button.text() == "Change password"
    wide = window._sidebar.width()

    window.resize(MINIMUM_WIDTH, MINIMUM_HEIGHT)
    _settle(gui, window)
    assert MINIMUM_WIDTH < COMPACT_WIDTH
    assert window.back_button.text() == "‹" and window.name_label.isHidden()
    assert window.password_button.text() == "Password" and window.password_button.toolTip()
    assert window.theme_button.text() in {"Dark", "Light"}
    assert window._sidebar.width() < wide
    assert window.role_label.toolTip() == "Juana Dela Cruz"      # the name is still reachable

    window.set_theme_name("dark")
    assert window.theme_button.text() == "Light"
    window.resize(1250, 800)
    _settle(gui, window)
    assert window.theme_button.text() == "Light mode" and window.forward_button.text() == "Forward ›"


def test_the_window_never_opens_bigger_than_the_screen(gui):
    from PySide6.QtGui import QGuiApplication
    available = QGuiApplication.primaryScreen().availableGeometry()
    window = MainWindow("A", "B", MODULES)
    assert window.width() <= max(available.width(), MINIMUM_WIDTH)
    assert window.height() <= max(available.height(), MINIMUM_HEIGHT)
    assert window.minimumWidth() == MINIMUM_WIDTH and window.minimumHeight() == MINIMUM_HEIGHT


def test_the_narrow_header_needs_much_less_room(gui):
    """Fonts differ between computers, so compare the two modes instead of fixed pixels."""
    _themed(gui)
    window = MainWindow("Juana Dela Cruz", "Administrator", MODULES)
    window.show()
    window.resize(1250, 800)
    _settle(gui, window)
    wide = window.minimumSizeHint().width()
    window.resize(MINIMUM_WIDTH, MINIMUM_HEIGHT)
    _settle(gui, window)
    narrow = window.minimumSizeHint().width()
    assert narrow < wide - 120


def test_the_dashboard_uses_fewer_columns_in_a_narrow_page(gui):
    from app.views.dashboard_page import DashboardPage
    page = DashboardPage()
    page.show()
    page.resize(1100, 700)
    _settle(gui, page)
    assert page._columns == (4, 2)
    page.resize(700, 480)
    _settle(gui, page)
    assert page._columns == (2, 1)
    assert max(page._tile_grid.getItemPosition(i)[1] for i in range(8)) == 1
    assert page._tile_grid.count() == 8 and page._chart_grid.count() == 4     # nothing was lost
    page.resize(1100, 700)
    _settle(gui, page)
    assert page._columns == (4, 2)
