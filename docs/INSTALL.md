# RBI System: Installation (release folder)

This is for the packaged program (`RBISystem.exe`). To run from source code instead, see the main README.

## Before you start

- Windows 10 or 11.
- **XAMPP** with MariaDB 10.11. Start **MySQL** in the XAMPP Control Panel. Give every `root` account a password (a fresh XAMPP root has none).
- Optional but recommended: in `C:\xampp\mysql\bin\my.ini` under `[mysqld]` add the lines below, then restart MySQL:

  ```ini
  sql_mode=STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION
  bind-address=127.0.0.1
  character-set-server=utf8mb4
  collation-server=utf8mb4_unicode_ci
  ```

## What is in the folder

| Item | Purpose |
|---|---|
| `RBISystem\RBISystem.exe` | The application |
| `RBISetup\RBISetup.exe` | Setup tools (run in a terminal) |
| `i.env.example` | Template for the database administrator login |
| `backups\` | Setup writes a safety dump here before replacing a database |
| `docs\` | This guide, the user manual, the defense script |

## Steps

Open PowerShell in the release folder.

1. **Database administrator login.** Copy `i.env.example` to `i.env` (in this folder, next to `RBISystem\`) and write your MariaDB `root` password after `DB_PASSWORD=` (remove the `#`). Without it the tools ask for the password each time.

   ```powershell
   Copy-Item i.env.example i.env
   ```

2. **Build the database.** It creates `rbi_db`, its tables, rules and three limited accounts. Their passwords are generated and kept in Windows Credential Manager (entry *RBI System*), never in a file.

   ```powershell
   .\RBISetup\RBISetup.exe database
   ```

3. **Set the real barangay name** (reports show it; until then they say SAMPLE BARANGAY):

   ```powershell
   .\RBISetup\RBISetup.exe barangay --region "Region III" --province "Bulacan" --city "Malolos" --barangay "Sumapang"
   ```

4. **Start the application** and create the Administrator on screen. Do this right away: whoever opens the program first on an empty database becomes the Administrator.

   ```powershell
   .\RBISystem\RBISystem.exe
   ```

5. Sign in, open **Address**, and replace the sample zones, sitios and streets with the real ones.

## Updating an existing database

After installing a newer version over one that already holds records, run this once. It writes a backup to `backups\` first and keeps every record.

```powershell
.\RBISetup\RBISetup.exe upgrade
```

## Checking the installation

```powershell
.\RBISystem\RBISystem.exe --self-check
```

It prints PASS or FAIL for each part (images, fonts, charts, PDF and Excel, password hashing, the Windows credential store, screens) and saves the result in `%APPDATA%\RBI System\selfcheck.txt`.

## Trying it with made-up data

```powershell
.\RBISetup\RBISetup.exe demo --households 800 --rebuild
```

This creates a **separate** database `rbi_db_demo` and a `demo_admin` account (you type its password). To use it, put `name = rbi_db_demo` under `[database]` in `%APPDATA%\RBI System\config.ini`. Remove that line (or set `rbi_db`) to return to the real data.

## Other commands

| Command | What it does |
|---|---|
| `RBISetup.exe admin` | Create the first Administrator in the terminal (forces a password change at first sign-in) |
| `RBISetup.exe database --rebuild` | Replace the database (a dump is saved in `backups\` first) |
| `RBISetup.exe defense --database rbi_db_demo` | Try forbidden actions as the application account; all are refused and rolled back |

## Moving to another computer

Install XAMPP and these files there, build the database (step 2), then **restore a backup** (Backup & Restore) made on the old computer. Accounts are not in backups: create the Administrator again (step 4) and add the other users.

## Do not share

`i.env` (database administrator password) and everything in `backups\` and in the backup folder (personal data).
