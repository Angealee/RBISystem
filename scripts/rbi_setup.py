r"""One entry point for the setup tools (this is what RBISetup.exe runs).

Usage:
    RBISetup.exe database [--rebuild] [--database NAME]   build the database
    RBISetup.exe upgrade [--database NAME]                update a database, keeping its records
    RBISetup.exe admin                                    create the first Administrator
    RBISetup.exe barangay [--region ...]                  set the real barangay name
    RBISetup.exe demo [--households N] [--rebuild]        fill a separate demo database
    RBISetup.exe defense [--database NAME]                try forbidden actions, all refused
    From source:  .venv\Scripts\python.exe scripts\rbi_setup.py database
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts import (  # noqa: E402
    create_admin, defense_demo, seed_demo, set_barangay, setup_database, upgrade_database,
)

COMMANDS = {
    "database": (setup_database.main, "build (or rebuild) the database"),
    "upgrade": (upgrade_database.main, "update an older database, keeping its records"),
    "admin": (create_admin.main, "create the first Administrator from the terminal"),
    "barangay": (set_barangay.main, "set the real barangay name"),
    "demo": (seed_demo.main, "fill a separate demo database with made-up data"),
    "defense": (defense_demo.main, "show that the application account is refused forbidden actions"),
}


def main(arguments: list[str] | None = None) -> int:
    """Summary: Run one setup command.

    Returns:
        The command's exit code; 2 when the command is unknown.
    """
    arguments = sys.argv[1:] if arguments is None else arguments
    if not arguments or arguments[0] not in COMMANDS:
        print("RBI System setup. Commands:")
        for name, (_, text) in COMMANDS.items():
            print(f"  {name:10} {text}")
        return 2
    command, *rest = arguments
    sys.argv = [f"rbi_setup {command}", *rest]
    return COMMANDS[command][0]()


if __name__ == "__main__":
    sys.exit(main())
