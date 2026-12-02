r"""Build the Windows programs with PyInstaller.

Detailed:
    Produces, in dist\RBI-System-<version>\ and as a .zip beside it:
      RBISystem\RBISystem.exe   the application (windowed)
      RBISetup\RBISetup.exe     the setup tools: database, admin, barangay, demo (console)
      docs, README.md, i.env.example
    The build is repeatable: nothing is written outside build\ and dist\ (both
    ignored by Git). PyInstaller 6 is in requirements.txt.

Usage:
    .venv\Scripts\python.exe scripts\build_exe.py
    .venv\Scripts\python.exe scripts\build_exe.py --skip-check   (do not test the result)
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import APP_VERSION  # noqa: E402

BUILD = PROJECT_ROOT / "build"
DIST = PROJECT_ROOT / "dist"
RELEASE = DIST / f"RBI-System-{APP_VERSION}"
SEPARATOR = ";"      # PyInstaller's --add-data separator on Windows


def pyinstaller(*arguments: str) -> None:
    """Summary: Run PyInstaller with the shared options.

    Raises:
        subprocess.CalledProcessError: The build failed.
    """
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", str(BUILD / "out"), "--workpath", str(BUILD / "work"),
         "--specpath", str(BUILD / "spec"), "--paths", str(PROJECT_ROOT), *arguments],
        check=True, cwd=PROJECT_ROOT)


def build_application() -> None:
    assets = PROJECT_ROOT / "app" / "views" / "assets"
    pyinstaller(
        "--windowed", "--name", "RBISystem",
        "--add-data", f"{assets}{SEPARATOR}app/views/assets",
        "--hidden-import", "keyring.backends.Windows",
        "--copy-metadata", "keyring",
        "--exclude-module", "tkinter", "--exclude-module", "pytest",
        str(PROJECT_ROOT / "main.py"))


def build_setup_tool() -> None:
    sql = PROJECT_ROOT / "database"
    pyinstaller(
        "--console", "--name", "RBISetup",
        "--add-data", f"{sql}{SEPARATOR}database",
        "--hidden-import", "keyring.backends.Windows",
        "--copy-metadata", "keyring",
        "--exclude-module", "PySide6", "--exclude-module", "tkinter",
        "--exclude-module", "pytest",
        str(PROJECT_ROOT / "scripts" / "rbi_setup.py"))


def assemble() -> Path:
    """Summary: Put both programs and the documents into one release folder and zip it."""
    if RELEASE.exists():
        shutil.rmtree(RELEASE)
    RELEASE.mkdir(parents=True)
    for name in ("RBISystem", "RBISetup"):
        shutil.copytree(BUILD / "out" / name, RELEASE / name)
    docs = RELEASE / "docs"
    docs.mkdir()
    for name in ("USER_MANUAL.md", "DEFENSE_SCRIPT.md", "INSTALL.md"):
        source = PROJECT_ROOT / "docs" / name
        if source.is_file():
            shutil.copy(source, docs / name)
    for name in ("README.md", "i.env.example"):
        shutil.copy(PROJECT_ROOT / name, RELEASE / name)
    (RELEASE / "backups").mkdir()
    archive = shutil.make_archive(str(DIST / RELEASE.name), "zip", DIST, RELEASE.name)
    return Path(archive)


def check_result() -> None:
    """Summary: Run the built program's self-check and the setup tool's command list."""
    exe = RELEASE / "RBISystem" / "RBISystem.exe"
    outcome = subprocess.run([str(exe), "--self-check"], timeout=180)
    if outcome.returncode != 0:
        raise SystemExit("The built program's self-check failed. See selfcheck.txt in "
                         "%APPDATA%\\RBI System.")
    setup = RELEASE / "RBISetup" / "RBISetup.exe"
    listing = subprocess.run([str(setup)], capture_output=True, text=True, timeout=120)
    if "database" not in listing.stdout:
        raise SystemExit("The setup tool did not start correctly.")


def main() -> int:
    """Summary: Build, assemble and check the release.

    Returns:
        Process exit code: 0 on success.
    """
    parser = argparse.ArgumentParser(description="Build RBISystem.exe and RBISetup.exe.")
    parser.add_argument("--skip-check", action="store_true")
    arguments = parser.parse_args()

    if BUILD.exists():
        shutil.rmtree(BUILD)
    build_application()
    build_setup_tool()
    archive = assemble()
    if not arguments.skip_check:
        check_result()
    size = archive.stat().st_size / 1024 / 1024
    print(f"\nRelease folder: {RELEASE}\nZip file: {archive} ({size:,.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
