"""Backup and restore against a real database (a database of its own)."""

import datetime
import json
import zipfile

import pytest

from app.core.exceptions import AuthenticationError, PermissionDeniedError, ValidationError
from app.repositories.backup_repository import TABLES, BackupRepository
from app.services.backup_service import EXTENSION, MANIFEST
from tests.integration.helpers import household_form, letters, resident_form, run


def snapshot(root) -> dict:
    """Every row of the backed-up tables, as the database holds them now."""
    repository = BackupRepository(root)
    return {table: repository.read(table) for table in TABLES}


def audit_count(root) -> int:
    return root.query_one("SELECT COUNT(*) AS n FROM audit_trails")["n"]


def change_the_data(admin, staff):
    """Add, edit, archive and decide things, so the data no longer matches a backup."""
    household = admin.households.create(household_form(admin.database)).household_id
    resident = admin.inhabitants.add(household, resident_form(
        relationship_to_head="Head", last_name="Changed" + letters(5))).record_id
    other = admin.inhabitants.search(__import__("app.models.forms", fromlist=["ListQuery"]).ListQuery(
        page_size=1)).items[0]
    admin.inhabitants.archive(other.id, "Changed for the test")
    staff.inhabitants.add(household, resident_form(
        last_name="Queued" + letters(5), date_of_birth=datetime.date(1988, 8, 8)),
        confirm_similar=True)
    return household, resident


def rebuild(path, replace=None, add=None):
    """Copy a backup zip, changing members, and write a matching checksum."""
    import hashlib
    copy = path.with_name("edited_" + path.name)
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(copy, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if replace and item.filename in replace:
                data = replace[item.filename](data)
            target.writestr(item.filename, data)
        for name, data in (add or {}).items():
            target.writestr(name, data)
    digest = hashlib.sha256(copy.read_bytes()).hexdigest()
    (copy.with_name(copy.name + ".sha256")).write_text(f"{digest}  {copy.name}\n")
    return copy


# ------------------------------------------------------------
# Making a backup
# ------------------------------------------------------------
def test_backup_writes_a_verified_file_and_audits_it(backup_services, backup_root, tmp_path):
    admin = backup_services("admin")
    info = admin.backup.create(tmp_path / "folder")

    assert info.path.suffix == EXTENSION and info.path.parent == tmp_path / "folder"
    assert info.checksum == "ok" and info.is_trustworthy and info.created_by == "backup_admin"
    counts = {t: len(rows) for t, rows in snapshot(backup_root).items()}
    assert info.tables == counts and info.rows == sum(counts.values()) > 100
    assert (info.path.with_name(info.path.name + ".sha256")).read_text().split()[0]
    assert not list((tmp_path / "folder").glob("*.part"))

    event = backup_root.query_one(
        "SELECT * FROM audit_trails WHERE action = 'BACKUP' ORDER BY audit_id DESC LIMIT 1")
    assert event["user_id"] == admin.sessions.require().user_id and info.name in event["description"]
    assert str(tmp_path) not in event["description"]


def test_a_backup_holds_no_accounts_and_no_password_hashes(backup_services, tmp_path):
    info = backup_services("admin").backup.create(tmp_path)
    with zipfile.ZipFile(info.path) as archive:
        assert sorted(archive.namelist()) == sorted(
            [MANIFEST] + [f"data/{t}.jsonl" for t in TABLES])
        everything = b"".join(archive.read(name) for name in archive.namelist())
    assert b"password" not in everything.lower() and b"$2b$" not in everything


def test_listing_shows_status_and_newest_first(backup_services, tmp_path):
    admin = backup_services("admin")
    first = admin.backup.create(tmp_path, label="one")
    second = admin.backup.create(tmp_path, label="two")
    (tmp_path / "notes.txt").write_text("not a backup")
    listing = admin.backup.list_backups(tmp_path)
    assert [b.path for b in listing] == sorted([first.path, second.path], reverse=True)
    assert all(b.checksum == "ok" for b in listing)
    assert admin.backup.list_backups(tmp_path / "nowhere") == ()


def test_tampering_is_detected(backup_services, tmp_path):
    admin = backup_services("admin")
    info = admin.backup.create(tmp_path)
    sidecar = info.path.with_name(info.path.name + ".sha256")

    sidecar.write_text("0" * 64 + "  x\n")
    assert admin.backup.inspect(info.path).checksum == "changed"
    sidecar.unlink()
    assert admin.backup.inspect(info.path).checksum == "missing"
    broken = tmp_path / ("broken" + EXTENSION)
    broken.write_bytes(b"this is not a zip file")
    result = admin.backup.inspect(broken)
    assert not result.is_trustworthy and "damaged" in result.problem
    other = tmp_path / ("other" + EXTENSION)
    with zipfile.ZipFile(other, "w") as archive:
        archive.writestr("hello.txt", "hi")
    assert "not a backup made by this program" in admin.backup.inspect(other).problem


# ------------------------------------------------------------
# Restoring
# ------------------------------------------------------------
def test_restore_returns_the_data_to_the_backup(backup_services, backup_root, dba_settings, tmp_path):
    admin, staff = backup_services("admin"), backup_services("staff")
    info = admin.backup.create(tmp_path)
    expected = snapshot(backup_root)
    accounts_before = backup_root.query_all("SELECT user_id, password_hash FROM users ORDER BY user_id")
    audit_before = audit_count(backup_root)

    change_the_data(admin, staff)
    assert snapshot(backup_root) != expected

    steps = []
    result = admin.backup.restore(
        info.path, backup_root_password(), dba_settings.user, dba_settings.password,
        progress=lambda message, done, total: steps.append(message))

    assert snapshot(backup_root) == expected                      # every row, every timestamp
    assert result.rows == info.rows and result.tables == info.tables
    assert result.safety_backup.exists() and "before-restore" in result.safety_backup.name
    assert steps[0].startswith("Saving a safety backup") and steps[-1] == "Done"
    assert backup_root.query_all(
        "SELECT user_id, password_hash FROM users ORDER BY user_id") == accounts_before
    assert audit_count(backup_root) > audit_before                # history only ever grows
    for action in ("DB_RESTORE", "BACKUP"):
        assert backup_root.query_one(
            "SELECT COUNT(*) AS n FROM audit_trails WHERE action = %s AND user_id = %s",
            (action, admin.sessions.require().user_id))["n"] >= 1


def test_the_safety_backup_can_undo_a_restore(backup_services, backup_root, dba_settings, tmp_path):
    admin, staff = backup_services("admin"), backup_services("staff")
    old = admin.backup.create(tmp_path)
    change_the_data(admin, staff)
    changed = snapshot(backup_root)

    result = admin.backup.restore(old.path, backup_root_password(), dba_settings.user,
                                  dba_settings.password)
    assert snapshot(backup_root) != changed
    admin.backup.restore(result.safety_backup, backup_root_password(), dba_settings.user,
                         dba_settings.password)
    assert snapshot(backup_root) == changed


def test_restored_rows_are_audited_under_the_administrator(backup_services, backup_root,
                                                           dba_settings, tmp_path):
    admin = backup_services("admin")
    info = admin.backup.create(tmp_path)
    mark = audit_count(backup_root)
    admin.backup.restore(info.path, backup_root_password(), dba_settings.user, dba_settings.password)
    rows = backup_root.query_all(
        "SELECT user_id, username, source, db_account, action FROM audit_trails "
        "WHERE audit_id > %s AND table_name = 'inhabitants'", (mark,))
    assert rows and {r["username"] for r in rows} == {"backup_admin"}
    assert {r["source"] for r in rows} == {"TRIGGER"}
    assert all(r["db_account"].startswith(dba_settings.user) for r in rows)
    assert {"DELETE", "CREATE"} <= {r["action"] for r in rows}


def test_wrong_passwords_change_nothing(backup_services, backup_root, dba_settings, tmp_path):
    admin = backup_services("admin")
    info = admin.backup.create(tmp_path)
    before, files = snapshot(backup_root), sorted(tmp_path.iterdir())

    with pytest.raises(AuthenticationError):
        admin.backup.restore(info.path, "Wrong-Password-000!", dba_settings.user,
                             dba_settings.password)
    with pytest.raises(ValidationError, match="administrator login was refused"):
        admin.backup.restore(info.path, backup_root_password(), dba_settings.user,
                             "not-the-password")
    assert snapshot(backup_root) == before
    assert sorted(tmp_path.iterdir()) == files                    # no safety backup either
    failure = backup_root.query_one(
        "SELECT description FROM audit_trails WHERE action = 'DB_RESTORE' "
        "ORDER BY audit_id DESC LIMIT 1")
    assert "failed and changed nothing" in failure["description"]
    assert "not-the-password" not in failure["description"]


@pytest.mark.parametrize("damage", ["changed", "missing"])
def test_an_untrusted_backup_is_not_restored(backup_services, backup_root, dba_settings, tmp_path,
                                             damage):
    admin = backup_services("admin")
    info = admin.backup.create(tmp_path)
    sidecar = info.path.with_name(info.path.name + ".sha256")
    if damage == "missing":
        sidecar.unlink()
    else:
        info.path.write_bytes(info.path.read_bytes() + b"x")
    before = snapshot(backup_root)
    with pytest.raises(ValidationError, match="checksum"):
        admin.backup.restore(info.path, backup_root_password(), dba_settings.user,
                             dba_settings.password)
    assert snapshot(backup_root) == before


def test_a_forged_file_with_a_matching_checksum_is_still_checked(backup_services, backup_root,
                                                                dba_settings, tmp_path):
    admin = backup_services("admin")
    info = admin.backup.create(tmp_path)
    before = snapshot(backup_root)

    def extra_column(data: bytes) -> bytes:
        first, *rest = data.decode().splitlines()
        row = json.loads(first)
        row["password_hash"] = "x"
        return "\n".join([json.dumps(row), *rest]).encode()

    def dangerous_value(data: bytes) -> bytes:
        first, *rest = data.decode().splitlines()
        row = json.loads(first)
        row["name"] = {"nested": ["not", "text"]}
        return "\n".join([json.dumps(row), *rest]).encode()

    def wrong_count(data: bytes) -> bytes:
        return "\n".join(data.decode().splitlines()[:-1]).encode()

    for edit, message in ((extra_column, "unexpected columns"),
                          (dangerous_value, "unexpected value"),
                          (wrong_count, "row counts")):
        forged = rebuild(info.path, replace={"data/streets.jsonl": edit})
        assert admin.backup.inspect(forged).checksum == "ok"
        with pytest.raises(ValidationError, match=message):
            admin.backup.restore(forged, backup_root_password(), dba_settings.user,
                                 dba_settings.password)
    assert snapshot(backup_root) == before


def test_data_the_database_refuses_rolls_everything_back(backup_services, backup_root,
                                                         dba_settings, tmp_path):
    admin = backup_services("admin")
    info = admin.backup.create(tmp_path)
    before = snapshot(backup_root)
    tomorrow = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()

    def future_birth(data: bytes) -> bytes:
        lines = data.decode().splitlines()
        row = json.loads(lines[-1])
        row["date_of_birth"] = tomorrow
        return "\n".join([*lines[:-1], json.dumps(row)]).encode()

    forged = rebuild(info.path, replace={"data/inhabitants.jsonl": future_birth})
    with pytest.raises(ValidationError, match="refused some of the backed-up data"):
        admin.backup.restore(forged, backup_root_password(), dba_settings.user,
                             dba_settings.password)
    assert snapshot(backup_root) == before                        # the wipe was undone too


def test_a_backup_from_something_else_is_refused(backup_services, dba_settings, tmp_path):
    admin = backup_services("admin")
    info = admin.backup.create(tmp_path)

    def other_version(data: bytes) -> bytes:
        manifest = json.loads(data)
        manifest["format"] = 99
        return json.dumps(manifest).encode()

    forged = rebuild(info.path, replace={MANIFEST: other_version})
    with pytest.raises(ValidationError, match="different version"):
        admin.backup.restore(forged, backup_root_password(), dba_settings.user,
                             dba_settings.password)
    extra = rebuild(info.path, add={"data/users.jsonl": "[]"})
    with pytest.raises(ValidationError, match="not a backup made by this program"):
        admin.backup.restore(extra, backup_root_password(), dba_settings.user,
                             dba_settings.password)


# ------------------------------------------------------------
# Who may
# ------------------------------------------------------------
def test_a_standard_user_can_neither_back_up_nor_restore(backup_services, dba_settings, tmp_path):
    admin = backup_services("admin")
    info = admin.backup.create(tmp_path)
    staff = backup_services("staff")
    with pytest.raises(PermissionDeniedError):
        staff.backup.create(tmp_path)
    with pytest.raises(PermissionDeniedError):
        staff.backup.restore(info.path, "x", dba_settings.user, dba_settings.password)
    with pytest.raises(PermissionDeniedError):
        staff.backup.list_backups(tmp_path)


def test_without_connectors_backup_is_unavailable(admin, tmp_path):
    with pytest.raises(ValidationError, match="not set up"):
        admin.backup.create(tmp_path)


def test_a_missing_backup_account_is_explained(backup_services, tmp_path):
    from app.core.exceptions import DatabaseUnavailableError

    admin = backup_services("admin")

    def unavailable():
        raise DatabaseUnavailableError("no password")

    admin.backup._connectors = type(admin.backup._connectors)(
        unavailable, admin.backup._connectors.administrator)
    with pytest.raises(ValidationError, match="backup account is not available"):
        admin.backup.create(tmp_path)
    assert not list(tmp_path.glob("*"))


def test_an_unaudited_backup_leaves_no_file(backup_services, tmp_path, monkeypatch):
    admin = backup_services("admin")

    def refuse(*args, **kwargs):
        raise RuntimeError("audit trail unavailable")

    monkeypatch.setattr(admin.backup._audit, "log_event", refuse)
    with pytest.raises(RuntimeError):
        admin.backup.create(tmp_path)
    assert list(tmp_path.iterdir()) == []


_CURRENT: dict = {}


def backup_root_password() -> str:
    """The test administrator's own application password (set by the fixture below)."""
    return _CURRENT["password"]


@pytest.fixture(autouse=True)
def _remember_admin_password(backup_world):
    _CURRENT["password"] = backup_world.admin.password


def test_two_backups_in_the_same_second_keep_both_files(backup_services, tmp_path):
    admin = backup_services("admin")
    infos = [admin.backup.create(tmp_path) for _ in range(4)]
    assert len({info.path for info in infos}) == 4
    assert all(info.is_trustworthy for info in infos)
    assert len(list(tmp_path.glob("*.rbibackup"))) == 4
