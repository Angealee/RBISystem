"""Backup and restore of the residents' data.

Detailed:
    WHAT IS BACKED UP. Streets, zones, sitios, households, residents and
    registrations (see app.repositories.backup_repository). Accounts, roles, the
    barangay and the audit trail are not included, so a backup holds no password
    hashes, and restoring one can never lock people out or rewrite the history.

    FILE. A .rbibackup file is a zip with a manifest and one JSON-lines file per
    table, next to a .sha256 file holding its SHA-256 checksum. Backups are read
    with the read-only rbi_backup account inside one transaction, so all tables
    belong to the same moment.

    RESTORE. The file is checked first (checksum, structure, every value is a
    plain number, text or null) and is never executed: rows are written with
    parameterized statements, so a tampered file can at worst insert rows that the
    database's own rules accept. Then, in this order: the administrator's password
    is checked again, a safety backup of the current data is written, the database
    administrator login typed for this restore is used for one transaction that
    empties the tables and writes the backed-up rows, and the row counts are
    compared with the manifest. Any failure rolls everything back. The login is
    never stored. Every backup and restore is recorded in the audit trail; the
    restored rows are audited by the database triggers under the administrator.
"""

import hashlib
import json
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from app.core.database import Database
from app.core.exceptions import DatabaseUnavailableError, RbiError, ValidationError
from app.core.logger import get_logger
from app.core.permissions import Permission
from app.models.audit_trail import AuditEvent
from app.models.backup import BackupInfo, RestoreResult
from app.repositories.audit_repository import AuditRepository
from app.repositories.backup_repository import COLUMNS, TABLES, BackupRepository
from app.services.access_service import AccessService
from app.services.auth_service import AuthService

log = get_logger(__name__)

EXTENSION = ".rbibackup"
CHECKSUM_SUFFIX = ".sha256"
MANIFEST = "manifest.json"
FORMAT_VERSION = 1
MODULE = "Backup"
MAXIMUM_UNPACKED_BYTES = 1024 * 1024 * 1024
MAXIMUM_MANIFEST_BYTES = 1024 * 1024
SAFETY_LABEL = "before-restore"

Progress = Callable[[str, int, int], None]


@dataclass(frozen=True)
class DatabaseConnectors:
    """How the service opens the two extra database connections it needs."""

    backup: Callable[[], Database]                 # read-only rbi_backup account
    administrator: Callable[[str, str], Database]  # (user, password) typed at restore time


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _checksum_file(path: Path) -> Path:
    return path.with_name(path.name + CHECKSUM_SUFFIX)


def _encode(value: object) -> str:
    """JSON text of a date or time value."""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"cannot back up a {type(value).__name__}")


class BackupService:
    """Creates, lists, checks and restores backups."""

    def __init__(
        self, database: Database, access: AccessService, auth: AuthService,
        connectors: DatabaseConnectors | None,
    ) -> None:
        self._access = access
        self._auth = auth
        self._audit = AuditRepository(database)
        self._connectors = connectors

    # ------------------------------------------------------------
    # Listing and checking
    # ------------------------------------------------------------
    def list_backups(self, folder: Path | str) -> tuple[BackupInfo, ...]:
        """Summary: The backups in a folder, newest first, each with its checksum status."""
        if not (self._access.allows(Permission.BACKUP_CREATE)
                or self._access.allows(Permission.BACKUP_RESTORE)):
            self._access.require(Permission.BACKUP_CREATE)
        folder = Path(folder)
        if not folder.is_dir():
            return ()
        files = sorted(folder.glob(f"*{EXTENSION}"), key=lambda path: path.name, reverse=True)
        return tuple(self.inspect(path) for path in files)

    def inspect(self, path: Path | str) -> BackupInfo:
        """Summary: Read a backup file's manifest and compare its checksum.

        Detailed:
            Never raises for a damaged file: the result says what is wrong.
        """
        path = Path(path)
        try:
            size = path.stat().st_size
            checksum = self._checksum_status(path)
        except OSError as error:
            return BackupInfo(path, None, "", 0, 0, {}, "unreadable", f"Cannot read: {error.strerror}")
        try:
            manifest = self._read_manifest(path)
        except ValidationError as error:
            return BackupInfo(path, None, "", size, 0, {}, checksum, "; ".join(error.problems))
        tables = {table: manifest["tables"][table] for table in TABLES}
        return BackupInfo(
            path, datetime.fromisoformat(manifest["created_at"]), manifest.get("created_by", ""),
            size, sum(tables.values()), tables, checksum)

    @staticmethod
    def _checksum_status(path: Path) -> str:
        sidecar = _checksum_file(path)
        if not sidecar.is_file():
            return "missing"
        try:
            expected = sidecar.read_text(encoding="utf-8").split()[0].lower()
        except (OSError, IndexError):
            return "missing"
        return "ok" if expected == _sha256(path) else "changed"

    @staticmethod
    def _read_manifest(path: Path) -> dict:
        """The manifest of a backup, checked for structure."""
        try:
            with zipfile.ZipFile(path) as archive:
                wanted = {MANIFEST, *(f"data/{table}.jsonl" for table in TABLES)}
                members = {info.filename: info for info in archive.infolist()}
                if set(members) != wanted:
                    raise ValidationError("This is not a backup made by this program.")
                if sum(info.file_size for info in members.values()) > MAXIMUM_UNPACKED_BYTES:
                    raise ValidationError("The backup is larger than the allowed size.")
                if members[MANIFEST].file_size > MAXIMUM_MANIFEST_BYTES:
                    raise ValidationError("The backup's manifest is damaged.")
                manifest = json.loads(archive.read(MANIFEST).decode("utf-8"))
            tables = manifest["tables"]
            if (manifest["format"] != FORMAT_VERSION or set(tables) != set(TABLES)
                    or not all(isinstance(tables[t], int) and tables[t] >= 0 for t in TABLES)):
                raise ValidationError("This backup was made by a different version.")
            datetime.fromisoformat(manifest["created_at"])
        except (zipfile.BadZipFile, KeyError, ValueError, TypeError, UnicodeDecodeError):
            raise ValidationError("The backup file is damaged or is not a backup.") from None
        return manifest

    # ------------------------------------------------------------
    # Backup
    # ------------------------------------------------------------
    def create(self, folder: Path | str, label: str = "") -> BackupInfo:
        """Summary: Write a backup of the residents' data into a folder.

        Args:
            folder: Where to save (created when missing).
            label: Optional text added to the file name.

        Raises:
            PermissionDeniedError: The user may not create backups.
            ValidationError: The folder cannot be used or the backup account is missing.
        """
        session = self._access.require(Permission.BACKUP_CREATE)
        return self._create(Path(folder), label, session.user_id, session.username)

    def _create(self, folder: Path, label: str, user_id: int, username: str) -> BackupInfo:
        if self._connectors is None:
            raise ValidationError("Backup is not set up on this computer.")
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise ValidationError(
                f"The backup folder cannot be used ({error.strerror}).") from None
        stamp = datetime.now()
        base = f"rbi_{stamp:%Y%m%d_%H%M%S}" + (f"_{label}" if label else "")
        name, number = base + EXTENSION, 1
        while (folder / name).exists():      # two backups in the same second keep both files
            number += 1
            name = f"{base}-{number}{EXTENSION}"
        path = folder / name
        temporary = path.with_name(name + ".part")
        sidecar = _checksum_file(path)

        try:
            source = self._open_backup_account()
            try:
                counts = self._write_archive(temporary, source, stamp, username)
            finally:
                source.close()
            digest = _sha256(temporary)
            sidecar.write_text(f"{digest}  {name}\n", encoding="utf-8")
            self._audit.log_event(
                AuditEvent.BACKUP, MODULE,
                f"Backed up {sum(counts.values()):,} rows to {name}", user_id=user_id)
            temporary.replace(path)
        except OSError as error:
            self._discard(temporary, sidecar)
            raise ValidationError(
                f"The backup could not be saved ({error.strerror or 'access denied'}).") from None
        except BaseException:
            self._discard(temporary, sidecar)
            raise
        return self.inspect(path)

    @staticmethod
    def _discard(*files: Path) -> None:
        for file in files:
            file.unlink(missing_ok=True)

    def _open_backup_account(self) -> Database:
        try:
            return self._connectors.backup()
        except DatabaseUnavailableError:
            raise ValidationError(
                "The backup account is not available on this computer. Run "
                "scripts\\setup_database.py, and check that MySQL is running.") from None

    @staticmethod
    def _write_archive(path: Path, source: Database, stamp: datetime, username: str) -> dict:
        """Read every table in one transaction (one moment in time) and zip it."""
        repository = BackupRepository(source)
        counts = {}
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            with source.transaction():
                for table in TABLES:
                    rows = repository.read(table)
                    counts[table] = len(rows)
                    lines = (json.dumps(row, default=_encode, ensure_ascii=False) for row in rows)
                    archive.writestr(f"data/{table}.jsonl", "\n".join(lines))
            archive.writestr(MANIFEST, json.dumps({
                "format": FORMAT_VERSION, "application": "RBI System",
                "created_at": stamp.isoformat(timespec="seconds"), "created_by": username,
                "tables": counts,
            }, indent=2))
        return counts

    # ------------------------------------------------------------
    # Restore
    # ------------------------------------------------------------
    def restore(
        self, path: Path | str, admin_password: str, dba_user: str, dba_password: str,
        progress: Progress | None = None,
    ) -> RestoreResult:
        """Summary: Replace the residents' data with the contents of a backup.

        Args:
            path: The .rbibackup file.
            admin_password: The signed-in administrator's own password.
            dba_user: Database administrator login, typed for this restore only.
            dba_password: Its password, never stored.
            progress: Called with (what is happening, rows done, rows in total).

        Returns:
            The rows restored per table and where the safety backup is.

        Raises:
            PermissionDeniedError: The user may not restore.
            AuthenticationError: Wrong administrator password.
            ValidationError: The file is not trustworthy, or the database refused the data.
        """
        session = self._access.require(Permission.BACKUP_RESTORE)
        self._auth.verify_current_password(admin_password, "Restore backup")
        if self._connectors is None:
            raise ValidationError("Restore is not set up on this computer.")
        path = Path(path)
        try:
            return self._restore(path, session, dba_user, dba_password, progress or _ignore)
        except RbiError as error:
            self._record_failure(path, session.user_id, error)
            raise

    def _restore(self, path, session, dba_user, dba_password, progress) -> RestoreResult:
        info = self.inspect(path)
        self._require_trustworthy(info)
        manifest, rows = self._load(path, info)

        total = sum(len(table_rows) for table_rows in rows.values())
        # Open the administrator connection first: a wrong login must not leave a safety file.
        try:
            target = self._connectors.administrator(dba_user.strip(), dba_password)
        except DatabaseUnavailableError:
            raise ValidationError(
                "The database administrator login was refused, or MySQL is not running. "
                "Nothing was changed.") from None
        try:
            progress("Saving a safety backup of the current data", 0, total)
            safety = self._create(path.parent, SAFETY_LABEL, session.user_id, session.username)
        except BaseException:
            target.close()
            raise
        try:
            target.set_audit_user(session.user_id)
            repository = BackupRepository(target)
            done = 0
            with target.transaction():
                progress("Removing the current data", 0, total)
                repository.wipe()
                for table in TABLES:
                    for row in rows[table]:
                        repository.insert(table, row)
                        done += 1
                        if done % 100 == 0:
                            progress(f"Restoring {table.replace('_', ' ')}", done, total)
                for table in TABLES:
                    if repository.count(table) != manifest["tables"][table]:
                        raise ValidationError(
                            f"The restored {table} do not match the backup. Nothing was changed.")
            progress("Done", total, total)
        except RbiError:
            raise
        except Exception as error:      # the database's rules refused a row
            log.warning("Restore failed: %s", error)
            raise ValidationError(
                "The database refused some of the backed-up data, so nothing was changed. "
                f"({error.args[1] if len(error.args) > 1 else error})") from None
        finally:
            target.close()

        self._audit.log_event(
            AuditEvent.DB_RESTORE, MODULE,
            f"Restored {total:,} rows from {path.name}; safety backup {safety.name}",
            user_id=session.user_id)
        return RestoreResult(total, {t: len(rows[t]) for t in TABLES}, safety.path)

    @staticmethod
    def _require_trustworthy(info: BackupInfo) -> None:
        if info.problem:
            raise ValidationError(info.problem)
        messages = {
            "missing": "The checksum file (.sha256) is missing, so the backup cannot be "
                       "verified. Keep it next to the backup.",
            "changed": "The backup does not match its checksum: it was changed or damaged "
                       "after it was made. It was not restored.",
            "unreadable": "The backup could not be read.",
        }
        if info.checksum != "ok":
            raise ValidationError(messages[info.checksum])

    @staticmethod
    def _load(path: Path, info: BackupInfo) -> tuple[dict, dict[str, list[dict]]]:
        """Read and check every row before the database is touched."""
        manifest = BackupService._read_manifest(path)
        rows: dict[str, list[dict]] = {}
        try:
            with zipfile.ZipFile(path) as archive:
                for table in TABLES:
                    text = archive.read(f"data/{table}.jsonl").decode("utf-8")
                    table_rows = [json.loads(line) for line in text.splitlines() if line.strip()]
                    rows[table] = table_rows
                    if len(table_rows) != manifest["tables"][table]:
                        raise ValidationError("The backup's row counts do not match its manifest.")
                    for row in table_rows:
                        BackupService._check_row(table, row)
        except (zipfile.BadZipFile, ValueError, UnicodeDecodeError):
            raise ValidationError("The backup file is damaged.") from None
        return manifest, rows

    @staticmethod
    def _check_row(table: str, row: object) -> None:
        if not isinstance(row, dict) or set(row) != set(COLUMNS[table]):
            raise ValidationError(f"The backup's {table} rows have unexpected columns.")
        for value in row.values():
            if value is not None and (isinstance(value, bool) or not isinstance(value, int | str)):
                raise ValidationError(f"The backup's {table} contain an unexpected value.")

    def _record_failure(self, path: Path, user_id: int, error: RbiError) -> None:
        """Best effort: write the failed attempt to the audit trail."""
        try:
            problem = "; ".join(error.problems) if isinstance(error, ValidationError) else str(error)
            self._audit.log_event(
                AuditEvent.DB_RESTORE, MODULE,
                f"Restore of {path.name} failed and changed nothing: {problem}"[:500],
                user_id=user_id)
        except Exception as problem_error:    # never hide the original error
            log.warning("Failed restore could not be audited: %s", problem_error)


def _ignore(_message: str, _done: int, _total: int) -> None:
    """Progress callback that does nothing."""
