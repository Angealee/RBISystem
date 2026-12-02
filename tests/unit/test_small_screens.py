"""Small and highly scaled screens (for example 1366x768 at 150%, about 911x512 usable)."""

from PySide6.QtWidgets import QLineEdit

from app.views.main_window import COMPACT_WIDTH, MINIMUM_HEIGHT, MINIMUM_WIDTH, MainWindow
from app.views.theme import build_stylesheet
from app.views.widgets.card_dialog import CardDialog
from app.views.widgets.form_dialog import FormDialog
from app.views.widgets.sidebar import COLLAPSED_WIDTH, EXPANDED_WIDTH

MODULES = [("dashboard", "Dashboard", 6, "Overview", "dashboard"),
           ("audit", "Audit log", 7, "Reports", "audit"),
           ("backup", "Backup & restore", 7, "Administration", "backup")]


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


def test_the_sidebar_becomes_an_icon_rail_in_a_narrow_window(gui):
    _themed(gui)
    window = MainWindow("Juana Dela Cruz", "Administrator", MODULES)
    window.show()
    window.resize(1250, 800)
    _settle(gui, window)
    assert not window.sidebar_collapsed and window.sidebar.width() == EXPANDED_WIDTH
    assert window.nav_buttons["audit"].text() == "Audit log"
    assert not window.sidebar.collapse_button.isHidden()

    window.resize(MINIMUM_WIDTH, MINIMUM_HEIGHT)
    _settle(gui, window)
    assert MINIMUM_WIDTH < COMPACT_WIDTH
    assert window.sidebar_collapsed and window.sidebar.width() == COLLAPSED_WIDTH
    assert window.nav_buttons["audit"].text() == ""                    # icon only ...
    assert window.nav_buttons["audit"].toolTip() == "Audit log"        # ... with the name in a tooltip
    assert window.sidebar.collapse_button.isHidden()                  # a narrow window cannot expand

    window.resize(1250, 800)
    _settle(gui, window)
    assert not window.sidebar_collapsed and window.nav_buttons["audit"].text() == "Audit log"


def test_the_collapse_choice_is_remembered_and_reported(gui):
    window = MainWindow("Juana Dela Cruz", "Administrator", MODULES)
    window.show()
    window.resize(1250, 800)
    _settle(gui, window)
    seen = []
    window.sidebar_collapse_changed.connect(seen.append)
    window.sidebar.collapse_button.click()
    assert window.sidebar_collapsed and seen == [True]
    window.sidebar.collapse_button.click()
    assert not window.sidebar_collapsed and seen == [True, False]
    window.set_sidebar_collapsed(True)                        # applying a saved choice reports nothing
    assert window.sidebar_collapsed and seen == [True, False]


def test_the_top_bar_has_only_arrows_title_and_the_account_button(gui):
    window = MainWindow("Juana Dela Cruz", "Administrator", MODULES)
    window.show()
    assert window.account_menu.text() == "JD"
    assert [a.text() for a in window.account_menu.menu.actions() if a.text()] == [
        "Dark mode", "Change password", "Sign out"]
    assert window.back_button.toolTip().startswith("Back") and window.back_button.accessibleName()
    window.set_theme_name("dark")
    assert window.account_menu.theme_action.text() == "Light mode"


def test_the_window_never_opens_bigger_than_the_screen(gui):
    from PySide6.QtGui import QGuiApplication
    available = QGuiApplication.primaryScreen().availableGeometry()
    window = MainWindow("A", "B", MODULES)
    assert window.width() <= max(available.width(), MINIMUM_WIDTH)
    assert window.height() <= max(available.height(), MINIMUM_HEIGHT)
    assert window.minimumWidth() == MINIMUM_WIDTH and window.minimumHeight() == MINIMUM_HEIGHT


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
