"""Backup files and the result of restoring one."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class BackupInfo:
    """One backup file as shown in the list."""

    path: Path
    created_at: datetime | None
    created_by: str
    size_bytes: int
    rows: int
    tables: dict[str, int]
    checksum: str             # "ok", "changed", "missing" or "unreadable"
    problem: str = ""

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def is_trustworthy(self) -> bool:
        """The checksum matches and the contents could be read."""
        return self.checksum == "ok" and not self.problem


@dataclass(frozen=True)
class FacetOptions:
    """Values the audit log filters offer."""

    actions: tuple[str, ...]
    modules: tuple[str, ...]
    tables: tuple[str, ...]


@dataclass(frozen=True)
class RestoreResult:
    """What a restore did."""

    rows: int
    tables: dict[str, int]
    safety_backup: Path
