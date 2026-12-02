# Phase 7 Report — Audit Log and Backup & Restore

Finished December 2, 2026. **479 of 479 tests pass.** No database structure changed.

## Try it

Use the demo database (it has plenty to look at), then:

```powershell
.venv\Scripts\python.exe main.py
```

1. **Audit Log** (sidebar). Filter by action, module, table, source, user, dates or record id; click a row to see what changed (old → new) and which database login did it. In *Action* choose `UPDATE`: edits made outside the app show as `DIRECT_SQL`.
2. Sign in as a Standard User: the Audit Log shows **only that person's own activity**, and there is no Backup & Restore.
3. **Backup & Restore → Back up now.** A `.rbibackup` file and its `.sha256` checksum appear in `Documents\RBI System Backups` (*Change…* picks another folder, which is remembered).
4. Add or change a resident, then select the backup and press **Restore selected…**. Enter your password, the database administrator login (`root` and its password, used only for this restore) and type `RESTORE`. A safety backup of the data you are replacing is saved first.
5. Damage a backup (open it in an editor and add a letter) and press **Check selected**: it is marked *Changed after it was made* and cannot be restored.
6. In **Reports → Audit trail** (Excel) the `BACKUP` and `DB_RESTORE` events are listed. The Dashboard's **Last backup** now shows a date.

## What was built

| Area | Done |
|---|---|
| Audit Log | Filters (description, user, action, module, table, source, record id, from/to date), paging, sort by column, details with old and new values, Standard Users limited to their own entries |
| Backup | One click; a zip with one JSON-lines file per table plus a manifest; SHA-256 checksum file; written under a temporary name and renamed only after the audit entry is saved |
| Check | The list shows each backup's date, rows, size and status: *Verified*, *Changed*, *No checksum file* or *damaged* |
| Restore | Needs your password, the database administrator login and typing `RESTORE`; safety backup first; all-or-nothing; row counts compared with the manifest afterwards |
| Audit | `BACKUP`, `DB_RESTORE` (also for a failed attempt), and every restored row is recorded by the database triggers under the administrator |

## Decisions I made — please check

| Decision | Change it if |
|---|---|
| A backup holds **only the residents' data**: streets, zones, sitios, households, residents, registrations. **Not** accounts, passwords, roles, the barangay or the audit trail. So a backup contains no password hashes, and a restore can never lock anyone out or rewrite history | You want accounts in backups (a restore would then need extra rules) |
| I wrote **my own backup format** instead of calling `mysqldump`: no password on a command line, no dependence on XAMPP's tools, and a restore **never runs SQL from the file**: rows are inserted one by one with parameters. A tampered file can only add rows the database's own rules accept | Your panel expects a `.sql` dump |
| Restore keeps all triggers on. Each restored row, and each row it replaces, is therefore audited: about **two audit entries per row** (12,775 rows added 25,552 entries). Nothing is hidden, but the log grows | You prefer a quiet restore (this would need a database change) |
| The database administrator login is **typed for each restore and never stored**. Your own password is checked as well, and so is the word `RESTORE` | — |
| The safety backup is saved **in the same folder** as the backup you restore, named `…_before-restore`. Restoring it undoes the restore | — |
| A backup with a missing or wrong checksum is **refused**, not restored with a warning | — |
| The audit log screen is read-only and has no export button; use **Reports → Audit trail** (newest 50,000 entries) | You want an export of the filtered result |
| Backups and restores run on the screen's thread, with a progress bar | Your barangay is far larger (12,775 rows: backup 0.3 s, restore 6.6 s) |

## Problems found by testing and fixed

- The selected backup lost its highlight when the list reloaded, which disabled *Restore*. The table now recognises rows by file.
- Restore opens the administrator connection **before** writing the safety backup, so a mistyped password no longer leaves an extra file behind.
- The layering test now also accepts `SQL_TABLE[name]` lookups in a constant dictionary (it still rejects anything built from text).

## Limits and not verified

- A restore stops with a message, and changes nothing, if a backed-up registration refers to a person who no longer has the permission the database checks (submit or review). That is the database's rule; the backup itself is fine.
- A backup made on a different database (different account ids) is refused for the same reason.
- Backups are not encrypted; keep the folder safe. The checksum detects damage and edits, but someone who can change the backup folder could also replace the checksum file.
- I looked at the screens as pictures. The Windows folder dialog (*Change…*) was not exercised (tests answer for it), nor was 125% or 150% screen scaling.
- Scheduled or automatic backups do not exist; they are made by pressing the button.

## Next: Phase 8

Hardening and packaging: the full security test run, an `.exe` with PyInstaller (including the theme images and matplotlib's fonts), the user manual and a defense script.
