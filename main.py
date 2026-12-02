"""Start the Barangay Inhabitant Record Management System.

Detailed:
    Sets up logging, the Qt application and a handler for unexpected errors,
    then hands control to the application controller.

Usage:
    .venv\\Scripts\\python.exe main.py
    .venv\\Scripts\\python.exe main.py --self-check   (checks the installation)
    .venv\\Scripts\\python.exe main.py --smoke-test FOLDER   (visits every screen; test database only)
"""

import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from app.controllers.app_controller import AppController
from app.core.config import (
    APP_VERSION, APPLICATION_NAME, APPLICATION_SHORT_NAME, load_settings,
)
from app.core.logger import configure_logging, get_logger


def main() -> int:
    """Summary: Run the application until the user quits.

    Returns:
        The Qt exit code.
    """
    if "--self-check" in sys.argv:
        from app.selfcheck import run_self_check
        return run_self_check()
    if "--smoke-test" in sys.argv:
        from pathlib import Path

        from app.smoketest import run_smoke_test
        position = sys.argv.index("--smoke-test") + 1
        folder = Path(sys.argv[position]) if position < len(sys.argv) else Path("smoke-test")
        return run_smoke_test(folder)
    if "--version" in sys.argv:
        print(f"{APPLICATION_SHORT_NAME} {APP_VERSION}")
        return 0

    log_file = configure_logging()
    log = get_logger("main")

    application = QApplication(sys.argv)
    application.setApplicationName(APPLICATION_SHORT_NAME)
    application.setApplicationDisplayName(APPLICATION_SHORT_NAME)
    application.setApplicationVersion(APP_VERSION)
    application.setQuitOnLastWindowClosed(False)  # controllers decide when to quit

    def report_unexpected_error(error_type, error, traceback) -> None:
        # Details go to the log file; the screen shows nothing technical.
        log.error("Unexpected error", exc_info=(error_type, error, traceback))
        QMessageBox.critical(
            None, APPLICATION_NAME,
            f"Something went wrong. Details were written to:\n{log_file}",
        )

    sys.excepthook = report_unexpected_error

    controller = AppController(application, load_settings())
    controller.start()
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
