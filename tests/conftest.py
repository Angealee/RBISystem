"""Fixtures shared by every test.

Detailed:
    Qt runs "offscreen", so no window appears while testing, and settings and
    log files go to a temporary folder instead of the user's profile.
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_settings_folder(tmp_path, monkeypatch):
    """Keep tests away from the real %APPDATA% settings."""
    folder = tmp_path / "settings"
    monkeypatch.setenv("RBI_CONFIG_DIR", str(folder))
    return folder


@pytest.fixture(scope="session")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def gui(qt_app, monkeypatch):
    """The Qt application; the test fails if a signal handler raised an error."""
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *details: errors.append(details[1]))
    yield qt_app
    for widget in qt_app.topLevelWidgets():
        widget.hide()
        widget.deleteLater()
    # deleteLater needs this: without it every test leaves its windows behind, and
    # each later style change has to re-polish all of them.
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qt_app.processEvents()
    assert errors == []
