"""Widget behaviour that needs no database."""

import time

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QImage, QKeyEvent
from PySide6.QtWidgets import QLineEdit, QPushButton

from app.views.change_password_view import ChangePasswordView
from app.views.connection_view import ConnectionView
from app.views.first_admin_view import FirstAdminView
from app.views.lock_view import LockView
from app.views.login_view import LoginView
from app.views.theme import PALETTES, ThemeManager, arrow_image, asset_image, build_stylesheet
from app.views.widgets.idle_monitor import IdleMonitor
from app.views.widgets.password_checklist import PasswordChecklist
from app.views.widgets.password_field import PasswordField


def _wait(application, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        application.processEvents()
        time.sleep(0.01)


def _press(application, widget, key=Qt.Key.Key_A):
    application.sendEvent(widget, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier(0)))


def test_idle_monitor_fires_once_after_inactivity(gui):
    monitor, fired = IdleMonitor(200), []
    monitor.idle_timeout.connect(lambda: fired.append(True))
    monitor.start()
    _wait(gui, 0.6)
    assert fired == [True]
    assert not monitor.running


def test_activity_postpones_the_idle_timeout(gui):
    monitor, fired, target = IdleMonitor(300), [], QLineEdit()
    monitor.idle_timeout.connect(lambda: fired.append(True))
    monitor.start()
    for _ in range(6):
        _wait(gui, 0.1)
        _press(gui, target)
    assert fired == []
    monitor.stop()
    _wait(gui, 0.5)
    assert fired == []


def test_input_after_the_deadline_does_not_reach_the_widget(gui):
    monitor, target = IdleMonitor(60_000), QLineEdit()
    monitor.start()
    monitor._last_activity -= 120
    _press(gui, target)
    assert target.text() == ""
    assert not monitor.running


def test_password_field_masks_text(gui):
    field = PasswordField()
    field.set_text("secret")
    assert field.input.echoMode() == QLineEdit.EchoMode.Password
    field.toggle.click()
    assert field.input.echoMode() == QLineEdit.EchoMode.Normal
    field.clear()
    assert field.input.echoMode() == QLineEdit.EchoMode.Password


def test_checklist_follows_the_password(gui):
    checklist = PasswordChecklist()
    assert checklist.bar.value() == 0
    checklist.update_for("abc", "clerk")
    assert checklist.strength_label.text() == "Weak"
    checklist.update_for("Sample-Passphrase-42!", "clerk")
    assert checklist.strength_label.text() == "Strong"
    assert all(label.objectName() == "rulePassed"
               for label in checklist.rule_labels if not label.isHidden())


def test_escape_keeps_a_screen_open_and_close_is_reported(gui):
    view, closed = LoginView(), []
    view.close_requested.connect(lambda: closed.append(True))
    view.show()
    _press(gui, view, Qt.Key.Key_Escape)
    assert view.isVisible() and closed == []
    view.close()
    assert view.isVisible() and closed == [True]


@pytest.mark.parametrize("make_view", [
    LoginView,
    FirstAdminView,
    lambda: ChangePasswordView("clerk", forced=True),
    lambda: LockView("Juana Dela Cruz"),
    lambda: ConnectionView("127.0.0.1", 3306, "rbi_db"),
], ids=["login", "first-admin", "change-password", "lock", "connection"])
def test_long_messages_never_squash_the_form(gui, make_view):
    ThemeManager(gui, "light")
    view = make_view()
    view.show()
    view.show_error("A long explanation that needs several lines. " * 4)
    for _ in range(3):
        gui.processEvents()
    for widget in view.findChildren(QLineEdit) + view.findChildren(QPushButton):
        assert widget.height() >= widget.minimumSizeHint().height() >= 18, widget
        assert widget.height() >= 30, (widget, widget.height())


@pytest.mark.parametrize("theme", sorted(PALETTES))
@pytest.mark.parametrize("name", ["chevron", "check_off", "check_on", "check_disabled"])
def test_theme_images_load(gui, theme, name):
    path = asset_image(name, theme)
    assert not QImage(str(path)).isNull()
    assert path.as_posix() in build_stylesheet(theme)
    assert arrow_image(theme) == asset_image("chevron", theme)


def test_both_themes_style_everything(gui):
    for name in PALETTES:
        assert "{" in build_stylesheet(name) and "{{" not in build_stylesheet(name)
    manager = ThemeManager(gui, "light")
    assert manager.toggle() == "dark"
    assert manager.toggle() == "light"
