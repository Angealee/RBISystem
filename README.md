# RBI System: Barangay Inhabitant Record Management System

A Windows desktop application for keeping a barangay's inhabitant records: households, residents, registrations, reports and an audit trail. Built with **Python 3.13 + PySide6** on a single **MariaDB** database (XAMPP). It is the final requirement for *Advanced Database*, so it shows database integrity, role-based access control, security and a tamper-proof audit trail, together with the data structures and algorithms behind it.

**Status:** Version 1.0.0: all eight phases are built (database, sign-in, records, users and approvals, data structures and Algorithm Insights, dashboard and reports, audit log, backup and restore, hardening and packaging). Guides: [user manual](docs/USER_MANUAL.md), [installation of the packaged program](docs/INSTALL.md), [defense script](docs/DEFENSE_SCRIPT.md), [ERD](docs/rbi_erd_v2.svg). Phase reports are in [`docs/`](docs/).

## Features

| Area | What it does |
|---|---|
| Records | Households and residents: add, edit, transfer, set household head, archive, restore, delete permanently (Administrator), history per record |
| Approvals | A Standard User's new residents go to a first-in, first-out queue; the Administrator reviews, with duplicate and similar-name hints |
| Users and roles | Accounts (never deleted), lock/unlock, password reset, editable permission matrix |
| Dashboard | Key figures and four charts (light/dark aware), plus an Administrator monitoring panel |
| Reports | PDF for everyone (masterlist, by zone, demographic summary, resident record); Excel for the Administrator (the same, plus audit trail and accounts). Every export is audited |
| Audit Log | Filter and page through every recorded action; see old and new values; Standard Users see only their own |
| Backup & Restore | Backup the residents' data to a checksummed file; restore it with three confirmations and an automatic safety backup |
| Algorithm Insights | Linear, binary and hash search, merge and quick sort, BFS/DFS, duplicate detection, queue and stacks, measured live |
| Address Explorer | The barangay as a tree: zone, sitio, street, household, resident |

## Requirements

- Windows 10 or 11
- [XAMPP](https://www.apachefriends.org/) with **MariaDB 10.11** (the SQL uses MariaDB-only features)
- **Python 3.13**
- Git (to clone)

## Install

> **Setting up a new PC for the first time?** Follow the step-by-step lesson in [docs/SETUP_NEW_PC.md](docs/SETUP_NEW_PC.md).

> **Packaged program (no Python needed):** build it with `scripts\build_exe.py` (see **Build the .exe** below) and follow [docs/INSTALL.md](docs/INSTALL.md). The steps here are for running from source.

1. **MariaDB.** Install XAMPP and start **MySQL** in the XAMPP Control Panel. Set a password for every `root` account (a default XAMPP root has none). Recommended in `C:\xampp\mysql\bin\my.ini`, under `[mysqld]`, then restart MySQL:

   ```ini
   sql_mode=STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION
   bind-address=127.0.0.1
   character-set-server=utf8mb4
   collation-server=utf8mb4_unicode_ci
   ```

   The app and scripts set strict mode on their own connections as well.

2. **Get the code and the libraries.**

   ```powershell
   git clone https://github.com/Angealee/RBISystem.git
   ```

   ```powershell
   cd RBISystem
   ```

   ```powershell
   python -m venv .venv
   ```

   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. **Administrator login for setup.** Copy `i.env.example` to `i.env` and fill in your MariaDB `root` login. Without a `DB_PASSWORD` line the scripts ask for it. `i.env` is ignored by Git and is only for setup and tests; the application never reads it.

4. **Build the database.**

   ```powershell
   .venv\Scripts\python.exe scripts\setup_database.py
   ```

   It creates `rbi_db` with 13 tables, triggers, procedures and views, and three limited accounts (`rbi_owner`, `rbi_app`, `rbi_backup`). The generated passwords of `rbi_app` and `rbi_backup` are kept in **Windows Credential Manager** under *RBI System*, never in a file. Add `--rebuild` to replace an existing database (a backup goes to `backups\` first). If MariaDB is not in `C:\xampp\mysql\bin`, set the `RBI_MYSQL_BIN` environment variable to its `bin` folder.

## Run

```powershell
.venv\Scripts\python.exe main.py
```

On an empty database the app opens **Create the Administrator**. Do this right after installing: whoever opens the app first on an empty database claims that account. A terminal alternative that forces a password change at first sign-in:

```powershell
.venv\Scripts\python.exe scripts\create_admin.py
```

| Behaviour | Rule |
|---|---|
| Wrong password | The 5th failure in a row locks the account for 15 minutes |
| Inactivity | The screen locks after 15 minutes |
| Passwords | 12+ characters with upper, lower, number and symbol; the last 3 cannot be reused |
| Theme | Light or dark, remembered between runs |

Settings are in `%APPDATA%\RBI System\config.ini` (no passwords) and logs in `%APPDATA%\RBI System\logs\`. To try the idle lock quickly, set `idle_lock_minutes = 1` under `[security]`.

## Build the .exe

```powershell
.venv\Scripts\python.exe scripts\build_exe.py
```

It uses PyInstaller to produce `dist\RBI-System-1.0.0\` (and a `.zip`) with `RBISystem\RBISystem.exe` (the application), `RBISetup\RBISetup.exe` (database, administrator, barangay name, demo data, defense demo) and the documents, then runs the built program's self-check. `dist\` and `build\` are not committed. Check any installation with `main.py --self-check` or `RBISystem.exe --self-check`; `RBISystem.exe --smoke-test FOLDER` (needs `RBI_SMOKE_USER` and `RBI_SMOKE_PASSWORD` of a **test** account) walks through every screen and saves a picture of each.

Before real use, replace the sample barangay name (reports print it):

```powershell
.venv\Scripts\python.exe scripts\set_barangay.py --region "Region III" --province Bulacan --city Malolos --barangay Sumapang
```

## Roles

| | Administrator | Standard User |
|---|:-:|:-:|
| Dashboard | figures, charts, monitoring panel | figures, charts |
| Households and residents | full, including permanent delete | add, edit, transfer, archive (new residents need approval) |
| Registrations | review and decide | see their own |
| Reports | PDF and Excel, audit and account lists | PDF |
| Users, roles, address lists | manage | read only |
| Audit Log | everyone's entries | own entries |
| Backup & Restore | yes | no |
| Algorithm Insights, Explorer | yes | yes |

The permission matrix is stored in the database and editable by the Administrator.

## Backup and restore

Backups go to `Documents\RBI System Backups` (change it on the screen). A backup is a `.rbibackup` file with a `.sha256` checksum next to it: keep the two together. It holds streets, zones, sitios, households, residents and registrations, but **not** accounts, passwords or the audit trail. To restore, the Administrator enters their password, the MariaDB `root` login (typed each time, never saved) and the word `RESTORE`; the current data is saved as a safety backup first, and the whole restore is undone if anything fails. Backups contain personal information and are not encrypted.

The backup account `rbi_backup` is created by `scripts\setup_database.py`, and its password is kept in Windows Credential Manager on that computer.

## Demo data

Your real database starts empty. To fill a **separate** database with made-up households (your real one is never touched):

```powershell
.venv\Scripts\python.exe scripts\seed_demo.py --households 800 --rebuild
```

It asks for a password for a new `demo_admin` account. Then set `name = rbi_db_demo` under `[database]` in `config.ini` and sign in as `demo_admin`. Set it back to `rbi_db` for real use.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest
```

Unit tests need nothing else. Integration tests need `i.env` and rebuild only databases ending in `_test` (`rbi_db_test`, `rbi_db_records_test`, `rbi_db_demo_test`, `rbi_db_backup_test`, `rbi_db_firstrun_test`); they are skipped without it. The full suite (514 tests) takes about 3 minutes and never touches `rbi_db`.

## How it is built

Layers, top to bottom: **views** (Qt screens) → **controllers** → **services** (rules, permission checks, transactions) → **repositories** (the only place with SQL, parameterized) → **database**.

| Path | Contents |
|---|---|
| `main.py` | Entry point |
| `app/core/` | Settings, database and transactions, session, security, errors, log |
| `app/models/` | Dataclasses for tables, forms and report rows |
| `app/repositories/` | All SQL |
| `app/services/` | Business rules (including backup and restore) |
| `app/controllers/` | Connect screens to services |
| `app/views/` | Windows, pages, dialogs, widgets, themes |
| `app/structures/` | Queue, stack, hash table, tree, graph (written from scratch) |
| `app/algorithms/` | Searching, sorting, traversal, duplicate detection, benchmarks |
| `app/exports/` | Charts, PDF and Excel files |
| `database/` | SQL files in run order and notes ([`database/README.md`](database/README.md)) |
| `scripts/` | Database setup, first administrator, barangay name, demo data, defense demo, ERD drawing, `.exe` build |
| `tests/` | Unit and integration tests |
| `docs/` | Manual, installation guide, defense script, phase reports, ERD (`rbi_erd_v2.svg` is drawn from the real database by `scripts\draw_erd.py`) |
| `schema.sql` | Original first-version schema, kept for reference |

## Security in short

- Passwords are hashed with **bcrypt** (cost 12); policy, history, lockout and forced change are enforced.
- Every query is parameterized; sort columns come from fixed whitelists. A test fails the build if SQL is ever assembled from text.
- The application account has no right to change the audit trail. Data changes are recorded by **database triggers**, so edits made in Workbench or phpMyAdmin show up as `DIRECT_SQL`. Other events go through a stored procedure that accepts only a fixed list.
- Foreign keys are all `RESTRICT`; "delete" means archive; permanent delete is a procedure that re-checks the role and asks for the password.
- Permissions are checked in the service layer against the live database, so a deactivated account or changed matrix applies at once.
- Exports are audited, and Excel cells cannot carry formulas from typed names.
- `scripts\defense_demo.py` (or `RBISetup.exe defense`) shows the application account being refused 17 forbidden actions, all rolled back. Tests also run injection payloads against every search box, check the Standard User against every administrative action, and scan the code for secrets.

## Do not commit or share

`i.env` (the database administrator password) and `backups\` (personal data and password hashes). Both are in `.gitignore`, along with `.venv\`.

## Reports

[Phase 3](docs/PHASE3_REPORT.md) · [Phase 4](docs/PHASE4_REPORT.md) · [Phase 5](docs/PHASE5_REPORT.md) · [Phase 6](docs/PHASE6_REPORT.md) · [Phase 7](docs/PHASE7_REPORT.md) · [Phase 8](docs/PHASE8_REPORT.md) · [Phase 9](docs/PHASE9_REPORT.md): what was built, the choices made and what is not verified.

## Third-party assets

The screens use the **Inter** font by The Inter Project Authors (https://github.com/rsms/inter), bundled in `app/views/assets/fonts/` under the SIL Open Font License 1.1 (`OFL.txt` in the same folder). PDF reports use DejaVu Sans, shipped with matplotlib.
