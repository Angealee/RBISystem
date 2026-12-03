"""End to end: the Audit Log and Backup and Restore screens, driven like a user would."""

import datetime

from PySide6.QtCore import QDate

from app.core.config import load_settings
from app.repositories.backup_repository import TABLES, BackupRepository
from tests.integration.helpers import household_form, letters, resident_form
from tests.integration.ui_helpers import go, press


def _choose(box, data):
    position = box.findData(data)
    assert position >= 0, data
    box.setCurrentIndex(position)


# ------------------------------------------------------------
# Audit Log
# ------------------------------------------------------------
def test_audit_log_filters_and_details(open_demo_app):
    app = open_demo_app()
    audit = go(app, "audit")
    page = audit.page
    assert page.table.records.rows and page.pager.isVisible() or page.table.records.rows
    assert not page.user_input.isHidden() and page.scope_note.isHidden()
    assert page.action_filter.findData("CREATE") >= 0 and page.table_filter.findData("inhabitants") >= 0

    _choose(page.action_filter, "ARCHIVE")
    rows = page.table.records.rows
    assert rows and {r.action for r in rows} == {"ARCHIVE"}
    assert page.details.isHidden()                       # nothing chosen: the list has the room
    page.table.selectRow(0)
    panel = page.details
    assert not panel.isHidden() and panel.description.text() == rows[0].description
    assert "database trigger" in panel.facts.text() and "Computer:" in panel.facts.text()
    assert rows[0].db_account in panel.facts.text()
    assert "archived at" in [field for field, _before, _after in panel.rows()]
    panel.close_button.click()
    assert panel.isHidden() and page.table.selected() is None

    page.clear_filters()
    assert page.action_filter.currentData() is None and len(page.table.records.rows) == 50

    page.user_input.setText("demo_adm")
    page.user_input.returnPressed.emit()
    assert {r.username for r in page.table.records.rows} == {"demo_admin"}
    page.user_input.setText("zzzzzz")
    page.user_input.returnPressed.emit()
    assert page.table.records.rows == ()
    page.clear_filters()

    today = datetime.date.today()
    page.date_from.setDate(QDate(today.year, today.month, today.day).addDays(1))
    assert page.table.records.rows == ()
    page.clear_filters()
    page.record_input.setText("1")
    page.record_input.returnPressed.emit()
    assert all(r.record_id == 1 for r in page.table.records.rows)


def test_audit_log_paging_sorting_and_wrong_dates(open_demo_app):
    app = open_demo_app()
    page = go(app, "audit").page
    first_page = [r.audit_id for r in page.table.records.rows]
    page.pager.page_requested.emit(2)
    second_page = [r.audit_id for r in page.table.records.rows]
    assert second_page and set(first_page).isdisjoint(second_page)

    page.clear_filters()
    header = page.table.horizontalHeader()
    header.sectionClicked.emit(2)                      # sort by action
    actions = [r.action for r in page.table.records.rows]
    assert actions == sorted(actions, reverse=True) or actions == sorted(actions)

    page.date_from.setDate(QDate(2030, 1, 1))
    page.date_to.setDate(QDate(2029, 1, 1))
    assert "first date" in page.message_line.text()


def test_standard_user_sees_only_their_own_log(open_app, admin):
    admin.households.create(household_form(admin.database))
    app = open_app("staff")
    page = go(app, "audit").page
    assert page.user_input.isHidden() and "Only your own" in page.scope_note.text()
    rows = page.table.records.rows
    assert rows and len({r.user_id for r in rows}) == 1


# ------------------------------------------------------------
# Backup and Restore
# ------------------------------------------------------------
def test_standard_user_has_no_backup_screen(open_app):
    app = open_app("staff")
    assert "backup" not in app.window.nav_buttons


def test_backup_then_restore_on_screen(open_backup_app, backup_services, backup_root, backup_world,
                                      dba_settings, tmp_path, monkeypatch):
    app = open_backup_app()
    backup = go(app, "backup")
    page = backup.page
    folder = tmp_path / "my backups"
    monkeypatch.setattr(page, "ask_folder", lambda current: str(folder))

    # Choose a folder: it is remembered in the settings
    page.change_folder.click()
    assert page.folder.text() == str(folder) and page.table.records.rows == ()
    assert load_settings().backup_folder == str(folder)
    assert page.table.empty.title.text() == "No backups yet"
    assert not page.action_buttons["restore"].isEnabled()

    # Back up
    page.action_buttons["backup"].click()
    rows = page.table.records.rows
    assert len(rows) == 1 and rows[0].is_trustworthy and rows[0].rows > 100
    assert "Backed up" in page.message_line.text() and not page.progress_bar.isVisible()
    page.table.selectRow(0)
    assert "households" in page.detail.text() and page.action_buttons["restore"].isEnabled()
    page.action_buttons["verify"].click()
    assert "checksum matches" in page.message_line.text()

    expected = {t: BackupRepository(backup_root).read(t) for t in TABLES}
    admin, staff = backup_services("admin"), backup_services("staff")
    admin.households.create(household_form(admin.database))
    admin.inhabitants.add(admin.households.options()[0].id, resident_form(
        last_name="Later" + letters(5), date_of_birth=datetime.date(1970, 1, 1)))
    assert {t: BackupRepository(backup_root).read(t) for t in TABLES} != expected

    # Restore asks for three things
    dialog = press(backup, "restore", page)
    dialog.password.set_text(backup_world.admin.password)
    dialog.administrator_password.set_text(dba_settings.password)
    dialog.submit_button.click()
    assert backup.dialog is dialog and "Type RESTORE" in dialog.message_label.text()

    dialog.confirm.setText("RESTORE")
    dialog.password.set_text("Wrong-Password-000!")
    dialog.submit_button.click()
    assert backup.dialog is dialog and "Incorrect password" in dialog.message_label.text()
    assert dialog.password.text() == "" and dialog.administrator_password.text() == ""

    dialog.password.set_text(backup_world.admin.password)
    dialog.administrator.setText(dba_settings.user)
    dialog.administrator_password.set_text("not-the-password")
    dialog.submit_button.click()
    assert "administrator login was refused" in dialog.message_label.text()

    dialog.password.set_text(backup_world.admin.password)
    dialog.administrator_password.set_text(dba_settings.password)
    dialog.submit_button.click()
    assert backup.dialog is None, dialog.message_label.text()
    assert "Restored" in page.message_line.text() and "before-restore" in page.message_line.text()
    assert {t: BackupRepository(backup_root).read(t) for t in TABLES} == expected
    names = [b.name for b in page.table.records.rows]
    assert len(names) == 2 and any("before-restore" in n for n in names)


def test_a_damaged_backup_cannot_be_restored_from_the_screen(open_backup_app, tmp_path, monkeypatch):
    app = open_backup_app()
    backup = go(app, "backup")
    page = backup.page
    monkeypatch.setattr(page, "ask_folder", lambda current: str(tmp_path / "damaged"))
    page.change_folder.click()
    page.action_buttons["backup"].click()
    file = page.table.records.rows[0].path
    file.write_bytes(file.read_bytes() + b"tampered")
    page.table.selectRow(0)
    page.action_buttons["verify"].click()
    assert "do not use" in page.message_line.text()
    page.action_buttons["restore"].click()
    assert backup.dialog is None and "cannot be restored" in page.message_line.text()
