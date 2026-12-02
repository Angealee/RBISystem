"""A quick check that the installed program has everything it needs.

Detailed:
    Run with `main.py --self-check` (or `RBISystem.exe --self-check`). It touches
    no database. It checks the theme images, the PDF font, chart drawing, PDF and
    Excel writing, password hashing, the Windows credential store and that Qt can
    draw a screen. The result is printed and also written to
    <settings folder>\\selfcheck.txt, because a windowed .exe has no console. The
    exit code is 0 when every check passed.
"""

import sys
import tempfile
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from app.core.config import APP_VERSION, APPLICATION_SHORT_NAME, config_directory
from app.core.paths import bundle_directory, install_directory, is_frozen


def _theme_images() -> str:
    from app.views.theme import asset_image
    names = ("chevron", "check_off", "check_on", "check_disabled")
    missing = [f"{n}_{t}" for t in ("light", "dark") for n in names
               if not asset_image(n, t).is_file()]
    if missing:
        raise RuntimeError("missing images: " + ", ".join(missing))
    return f"{len(names) * 2} images found"


def _fonts() -> str:
    import matplotlib
    folder = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
        if not (folder / name).is_file():
            raise RuntimeError(f"{name} not found")
    return "DejaVu Sans found"


def _charts() -> str:
    from app.exports import chart_renderer
    from app.models.reports import MonthCount, PyramidRow, ZoneCount
    pictures = [
        chart_renderer.pyramid_chart([PyramidRow(0, "0-4", "Male", 3)], "dark"),
        chart_renderer.zone_chart([ZoneCount(1, "Zone 1", 1, 3, 1, 2)]),
        chart_renderer.monthly_chart([MonthCount("2026-12", 3)]),
    ]
    if not all(p.startswith(b"\x89PNG") for p in pictures):
        raise RuntimeError("a chart was not a PNG picture")
    return "charts drawn"


def _documents() -> str:
    from app.exports import excel_exporter, pdf_exporter
    from app.exports.common import ReportHeader
    from app.exports.excel_exporter import SheetData
    from app.models.reports import ResidentRecord
    header = ReportHeader("Self check", "Test", "self-check", datetime.now())
    person = ResidentRecord(
        1, "HH-0001", 1, "Head", "Peña", "Ñandú", "Peña, Ñandú", date(1990, 1, 1), 36,
        "Adult (18-59)", "Test", "Male", "Single", "Filipino", None, "1", "Street", "Zone",
        None, "1 Street, Zone", datetime.now())
    with tempfile.TemporaryDirectory() as folder:
        pdf = Path(folder) / "check.pdf"
        pdf_exporter.masterlist(pdf, header, [person])
        xlsx = Path(folder) / "check.xlsx"
        excel_exporter.write_workbook(xlsx, header, [SheetData("A", ("x",), [("=1+1",)])], [])
        if not pdf.read_bytes().startswith(b"%PDF") or xlsx.stat().st_size < 1000:
            raise RuntimeError("a document was not written correctly")
    return "PDF and Excel written"


def _passwords() -> str:
    from app.core.security import hash_password, verify_password
    hashed = hash_password("Self-Check-Only-1!x")
    if not verify_password("Self-Check-Only-1!x", hashed) or verify_password("wrong", hashed):
        raise RuntimeError("password hashing does not work")
    return "bcrypt works"


def _credential_store() -> str:
    import keyring
    from app.core.credentials import get_database_password
    get_database_password("selfcheck_nobody")      # must answer None, not fail
    return f"credential store: {type(keyring.get_keyring()).__name__}"


def _app_font() -> str:
    from PySide6.QtWidgets import QApplication
    from app.views.theme import FONT_FAMILY, font_family, load_fonts
    QApplication.instance() or QApplication(sys.argv)
    missing = load_fonts()
    if missing or font_family() != FONT_FAMILY:
        raise RuntimeError("Inter could not be loaded: " + ", ".join(missing or [font_family()]))
    return "Inter loaded (4 weights)"


def _qt() -> str:
    from PySide6.QtWidgets import QApplication
    from app.views.login_view import LoginView
    from app.views.theme import build_stylesheet
    application = QApplication.instance() or QApplication(sys.argv)
    for theme in ("light", "dark"):
        application.setStyleSheet(build_stylesheet(theme))
        view = LoginView()
        picture = view.grab()
        view.deleteLater()
        if picture.isNull():
            raise RuntimeError("Qt could not draw a screen")
    application.setStyleSheet("")
    return "screens draw in both themes"


CHECKS: tuple[tuple[str, Callable[[], str]], ...] = (
    ("Theme images", _theme_images),
    ("PDF font", _fonts),
    ("Charts", _charts),
    ("PDF and Excel", _documents),
    ("Password hashing", _passwords),
    ("Windows credential store", _credential_store),
    ("Qt screens", _qt),
    ("Screen font", _app_font),
)


def run_self_check() -> int:
    """Summary: Run every check, print and save the result.

    Returns:
        0 when all checks passed, 1 otherwise.
    """
    lines = [
        f"{APPLICATION_SHORT_NAME} {APP_VERSION} self-check",
        f"Run from: {'packaged program' if is_frozen() else 'source'}",
        f"Program files: {bundle_directory()}",
        f"Installed in: {install_directory()}",
        "",
    ]
    failures = 0
    for name, check in CHECKS:
        try:
            lines.append(f"PASS  {name}: {check()}")
        except Exception as error:   # report every problem, not just the first
            failures += 1
            lines.append(f"FAIL  {name}: {type(error).__name__}: {error}")
    lines += ["", "All checks passed." if not failures else f"{failures} check(s) failed."]
    text = "\n".join(lines)
    print(text)
    try:
        folder = config_directory()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "selfcheck.txt").write_text(text + "\n", encoding="utf-8")
    except OSError:
        pass
    return 1 if failures else 0
