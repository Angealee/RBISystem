"""Walk through every screen of the real application and save a picture of each.

Detailed:
    `RBISystem.exe --smoke-test FOLDER` (or `main.py --smoke-test FOLDER`) starts the
    application against the configured database, signs in with the account named in
    the environment variables RBI_SMOKE_USER and RBI_SMOKE_PASSWORD (never on the
    command line), opens every sidebar page in light and dark, opens the main
    dialogs, and in a narrow window checks the compact layout. A picture of each
    step and report.txt go into FOLDER. The exit code is 0 when every step worked
    and no page showed an error. It changes no data: dialogs are opened and cancelled.
    Use a test database, never real data.
"""

import os
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.controllers.app_controller import AppController
from app.core.config import APP_VERSION, APPLICATION_SHORT_NAME, load_settings
from app.core.paths import is_frozen

NARROW = (900, 480)
DIALOGS = (("inhabitants", "add"), ("households", "add"))


def _settle(application: QApplication) -> None:
    for _ in range(10):
        application.processEvents()


def run_smoke_test(folder: Path) -> int:
    """Summary: Visit every page and dialog; return 0 when all of it worked."""
    user, password = os.environ.get("RBI_SMOKE_USER"), os.environ.get("RBI_SMOKE_PASSWORD")
    if not user or not password:
        print("Set RBI_SMOKE_USER and RBI_SMOKE_PASSWORD (a test account) first.")
        return 2
    folder.mkdir(parents=True, exist_ok=True)
    lines = [f"{APPLICATION_SHORT_NAME} {APP_VERSION} smoke test "
             f"({'packaged program' if is_frozen() else 'source'})"]
    failures = 0

    def record(ok: bool, text: str) -> None:
        nonlocal failures
        failures += 0 if ok else 1
        lines.append(("PASS  " if ok else "FAIL  ") + text)

    application = QApplication.instance() or QApplication(sys.argv)
    application.setQuitOnLastWindowClosed(False)
    app = AppController(application, load_settings())
    app.start()
    window = app.window
    if not hasattr(window, "username_input"):
        record(False, "the sign-in screen did not open (is MySQL running?)")
        return _finish(folder, lines, failures)
    window.username_input.setText(user)
    window.password_input.set_text(password)
    window.sign_in_button.click()
    _settle(application)
    window = app.window
    if not hasattr(window, "nav_buttons"):
        record(False, "sign-in did not reach the main window")
        return _finish(folder, lines, failures)
    record(True, f"signed in; {len(window.nav_buttons)} pages in the sidebar")

    pages = app.controller.pages
    for theme in ("light", "dark"):
        if app.theme.theme != theme:
            app.toggle_theme()
            _settle(application)
        window.resize(1280, 800)
        for key, button in window.nav_buttons.items():
            button.click()
            _settle(application)
            picture = window.grab()
            picture.save(str(folder / f"{theme}_{key}.png"))
            page = getattr(pages.get(key), "page", None)
            message = getattr(page, "message_line", None)
            shown = "" if message is None or message.isHidden() else message.text()
            ok = not picture.isNull() and not (message is not None and message.objectName() == "error"
                                               and shown)
            record(ok, f"{theme} {key}" + ("" if ok else f": {shown}"))

    window.resize(*NARROW)
    _settle(application)
    for key in window.nav_buttons:
        window.nav_buttons[key].click()
        _settle(application)
        window.grab().save(str(folder / f"narrow_{key}.png"))
    record(window.minimumWidth() <= NARROW[0] and window.width() >= NARROW[0] - 1,
           f"narrow window {NARROW[0]}x{NARROW[1]}")
    window.resize(1280, 800)

    for key, action in DIALOGS:
        controller = pages.get(key)
        if controller is None or action not in controller.page.action_buttons:
            continue
        window.nav_buttons[key].click()
        _settle(application)
        controller.page.action_buttons[action].click()
        _settle(application)
        if controller.dialog is None:
            record(False, f"{key} {action} dialog did not open")
            continue
        controller.dialog.grab().save(str(folder / f"dialog_{key}_{action}.png"))
        controller.close_dialog()
        record(True, f"{key} {action} dialog opens and closes")

    app.shutdown()
    return _finish(folder, lines, failures)


def _finish(folder: Path, lines: list[str], failures: int) -> int:
    lines += ["", "All steps worked." if not failures else f"{failures} step(s) failed."]
    text = "\n".join(lines)
    print(text)
    (folder / "report.txt").write_text(text + "\n", encoding="utf-8")
    return 1 if failures else 0
