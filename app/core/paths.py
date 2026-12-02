"""Where the program's own files are, whether run from source or as an .exe.

Detailed:
    Two folders matter. The *bundle* folder holds files shipped inside the
    program (the SQL scripts, the theme images). The *install* folder is where
    the user's files live next to the program (i.env, backups).
    Run from source both are the project folder. In a PyInstaller build, the
    bundle is its unpack folder and the install folder is the folder of the .exe.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RELEASE_SUBFOLDERS = ("RBISystem", "RBISetup")


def is_frozen() -> bool:
    """Summary: Whether the program runs from a PyInstaller build."""
    return bool(getattr(sys, "frozen", False))


def bundle_directory() -> Path:
    """Summary: The folder with the files shipped inside the program."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return PROJECT_ROOT


def install_directory() -> Path:
    """Summary: The folder the user installed the program in.

    Detailed:
        In the release folder both programs sit in their own sub-folders
        (named RBISystem and RBISetup); the user's files (i.env, backups) belong in the
        release folder above them, so that is returned there.
    """
    if is_frozen():
        folder = Path(sys.executable).resolve().parent
        if folder.name in RELEASE_SUBFOLDERS:
            return folder.parent
        return folder
    return PROJECT_ROOT
