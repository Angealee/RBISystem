# Phase 8 Report — Hardening, Packaging, Manual and Defense

Finished December 2, 2026. **501 of 501 tests pass.** No database structure changed. The project is now **version 1.0.0**.

## Try it

1. **Self-check** (from source or from the program):

   ```powershell
   .venv\Scripts\python.exe main.py --self-check
   ```

2. **The packaged program.** It was built already in `dist\RBI-System-1.0.0\` (zip: `dist\RBI-System-1.0.0.zip`, 89 MB). To rebuild:

   ```powershell
   .venv\Scripts\python.exe scripts\build_exe.py
   ```

   Then follow `docs\INSTALL.md`. `RBISystem\RBISystem.exe` is the application; `RBISetup\RBISetup.exe` has the setup commands.
3. **Defense demo** (on the demo database, never on real data):

   ```powershell
   .venv\Scripts\python.exe scripts\defense_demo.py --database rbi_db_demo
   ```

   All 17 forbidden actions are refused and rolled back.
4. **Real barangay name** (reports still say SAMPLE BARANGAY until you do this):

   ```powershell
   .venv\Scripts\python.exe scripts\set_barangay.py
   ```

5. Read `docs\USER_MANUAL.md` and `docs\DEFENSE_SCRIPT.md`; open `docs\rbi_erd_v2.svg` in a browser.

## What was built

| Area | Done |
|---|---|
| Security tests across the whole app | 17 injection payloads (quotes, `UNION`, `DROP`, wildcards, null byte, 5,000 characters, script tags) against every search box and the sign-in; hostile sort columns; 18 administrative actions a Standard User must be refused (and each refusal is audited); nobody signed in can do nothing; a deactivated account is stopped |
| Code hygiene tests | No secrets in the code (bcrypt hashes, keys, passwords), no logging call that mentions a password, hash or SQL parameters, Git tracks no private file |
| Defense demo | `scripts\defense_demo.py`: 17 hostile statements as the application account, all refused, all rolled back; also a test |
| Packaging | `scripts\build_exe.py` builds `RBISystem.exe` (windowed) and `RBISetup.exe` (database, admin, barangay, demo, defense), assembles the release folder and zip, and tests the result |
| Self-check | `--self-check` tests theme images, PDF font, charts, PDF and Excel writing, bcrypt, the Windows credential store and that Qt can draw screens; result in `%APPDATA%\RBI System\selfcheck.txt` |
| Barangay name | `set_barangay.py` (the application cannot change it); audited, optionally under an account |
| Documents | User manual, installation guide, defense script, **ERD version 2** drawn from the real database |
| Version | 1.0.0, shown in the status bar |

## Decisions I made — please check

| Decision | Change it if |
|---|---|
| Two programs, not one: the application is **windowed**, the setup tools are a **console** program (a windowed program cannot print) | You want a single exe |
| The release folder is 205 MB unpacked (89 MB zipped): PySide6 and matplotlib are large | You need it smaller (a one-file exe would be slower to start, not smaller) |
| User files (`i.env`, `backups\`) live in the **release folder**, above the two program folders | — |
| The ERD is **generated** from the database, so it cannot disagree with it | You prefer a hand-drawn one |
| `dist\` and `build\` are **not committed** to Git (they are large and rebuildable) | You want to publish the zip: attach it to a GitHub Release by hand |
| The programs are **not code-signed** | — (see below) |
| I did not run a vulnerability scanner on the libraries: that needs downloading one | You want `pip-audit` run |

## Problems found by testing and fixed

- Packaged build: the setup tool looked for `i.env` and the SQL files next to the code. It now finds the SQL inside the program and `i.env` in the release folder.
- The secret scan first flagged a harmless constant and a text template; the pattern is stricter now (and has its own test that it would catch a real leak).
- The setup tool still told people to run a script that only exists in the source tree.

## Not verified

- The packaged program was **started** and passed its self-check, and the packaged setup tool built a database and ran the defense demo, but nobody has clicked through every screen **inside the .exe**, and it was not tried on a computer without Python or on 125% / 150% scaling.
- Windows SmartScreen or an antivirus may warn about an unsigned program, and PyInstaller programs are sometimes flagged wrongly. Signing needs a certificate.
- The manual and the defense script describe the screens as built; they have not been read by someone else.
- Performance with far more than 20,000 residents, and several people using the program at once from different computers, were not tested (locking is tested with threads).

## The whole project, in short

| Phase | Result |
|---|---|
| 1 Database | 13 tables, triggers, procedures, views, least-privilege accounts |
| 2 Core and login | Connection, bcrypt, policy, lockout, idle lock, themes |
| 3 Records | Address, households, residents, archive, history |
| 4 Users and approvals | Accounts, permission matrix, registration queue |
| 5 DSA | Queue, stack, hash table, tree, graph, searches, sorts, duplicates, Insights, Explorer |
| 6 Dashboard and reports | KPIs, charts, PDF and Excel, audited exports |
| 7 Audit and backup | Audit Log, checksummed backups, safe restore |
| 8 Hardening | Security test sweep, self-check, `.exe`, manual, defense script, ERD v2 |

What is left is yours: real zones, streets and sitios; a practice run of the defense; and, if wanted, a signed build and a GitHub Release with the zip.
