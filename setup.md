# Setting up RBI System on another PC

A step-by-step lesson, from an empty Windows PC to a running program.
Allow 45–60 minutes. You need an internet connection and permission to install programs.

Each lesson has the same shape: **why** you are doing it, **what to do**, and a
**checkpoint**. Do not move on until the checkpoint works.

All commands are for **PowerShell** (Start menu → type `powershell` → open "Windows PowerShell").
Run them one at a time.

---

## Lesson 0: Understand what you are building

The program is not one file. It is four pieces that talk to each other:

| Piece | What it is | Where it comes from |
|---|---|---|
| Python 3.13 | The language that runs the program | You install it |
| MariaDB (inside XAMPP) | The database server that keeps the records | You install it |
| The project code | Screens, rules, SQL scripts | `git clone` |
| The libraries | PySide6 (screens), PyMySQL, bcrypt, charts, PDF/Excel | `pip install` |

**What `git clone` does NOT bring**, on purpose:

| Not in Git | Why | What you do on the new PC |
|---|---|---|
| The database and its records | Data lives in MariaDB, not in the project folder | Build it (Lesson 7) |
| `.venv` (the libraries) | Large, and tied to one PC | Create it (Lesson 6) |
| `i.env` | Holds your database root password | Create it (Lesson 7) |
| `backups\` | Holds personal data | Copy by USB only if you need it |
| The database account passwords | Kept in Windows Credential Manager | Generated for you (Lesson 7) |

So a clone alone will not run. The lessons below put the missing pieces back.

---

## Lesson 1: Before you leave your home PC

**Why:** the other PC can only get what you pushed to GitHub and what you carry with you.

Open PowerShell in the project folder, then check that nothing is waiting to be committed or pushed:

```powershell
git status
```

You want to see `Your branch is up to date with 'origin/main'` and no list of changed files.

Next, decide what data you want on the other PC:

| You want | Do this now |
|---|---|
| An empty system (start fresh) | Nothing |
| Made-up demo residents (for practice or the defense) | Nothing. You create them again there (Lesson 9) |
| The records you typed on your home PC | Make a full copy now (below) |

### Making a full copy (only if you need your own records)

Start **MySQL** in the XAMPP Control Panel, then:

```powershell
New-Item -ItemType Directory -Force C:\rbi_move
```

```powershell
C:\xampp\mysql\bin\mariadb-dump.exe --protocol=TCP -h 127.0.0.1 -u root -p --single-transaction --routines --triggers --events --default-character-set=utf8mb4 --result-file=C:/rbi_move/rbi_full.sql --databases rbi_db
```

It asks for your **root** password. Copy `C:\rbi_move\rbi_full.sql` to a USB drive.

> This file holds personal data and password hashes. Do not upload it to GitHub, email or
> chat. Delete it once the other PC works.

> **Why not the Backup button inside the program?** That backup holds the records but not the
> user accounts. If any record was archived or submitted by an account that does not exist on
> the new PC, the restore is refused. The full copy above brings the accounts too.

---

## Lesson 2: Install Git

**Why:** Git downloads the project from GitHub.

1. Download from <https://git-scm.com/downloads/win> (64-bit installer).
2. Run it and keep the default choices (keep clicking **Next**).
3. **Close PowerShell and open it again**, so it notices the new program.

**Checkpoint:**

```powershell
git --version
```

You should see something like `git version 2.x`.

---

## Lesson 3: Install Python 3.13

**Why:** the program is written in Python. Use **3.13**, the version it was built and tested with.

1. Go to <https://www.python.org/downloads/release/python-31317/>.
2. At the bottom, download **Windows installer (64-bit)**.
3. Run it. Tick **Add python.exe to PATH**, then click **Install Now**.

**Checkpoint** (in a new PowerShell window):

```powershell
py -3.13 --version
```

You should see `Python 3.13.x`. `py` is the "Python launcher": it picks the right version even
if the PC has several.

---

## Lesson 4: Install XAMPP (the database server)

**Why:** XAMPP gives you **MariaDB**, the database server, with a simple control panel.
The setup scripts require MariaDB (not Oracle MySQL), version **10.11**.

1. Download **XAMPP for Windows 8.5.13** from <https://www.apachefriends.org/download.html>.
   It includes MariaDB 10.11.19, the same as the home PC. If the page offers a newer one, check
   that it still says MariaDB 10.11.
2. Install it to **`C:\xampp`** (the default). The scripts look there. Do not use `Program Files`.
3. You only need **MySQL** (that is MariaDB). Apache and phpMyAdmin are optional.
4. Open **XAMPP Control Panel** and click **Start** next to **MySQL**. The word `MySQL` turns green.
   If Windows Firewall asks, you may click **Cancel**: only this PC needs to reach the database.

**Checkpoint:**

```powershell
C:\xampp\mysql\bin\mysql.exe -u root -e "SELECT VERSION();"
```

You should see `10.11.…-MariaDB`.

> **MySQL will not start, or stops right away?** Another database server is probably using
> port 3306 (for example an installed "MySQL80" Windows service). Open **Services** (Start menu),
> stop that service, and try again.

---

## Lesson 5: Tune the database settings

**Why:** a fresh XAMPP is set up for easy practice, not for safety:

| Setting | What it does | Fresh XAMPP | We want |
|---|---|---|---|
| `sql_mode` | Whether bad data is **rejected** or silently cut and changed | Not strict | Strict |
| `bind-address` | Who can reach the server over the network | Everyone | Only this PC |
| `collation-server` | How text is compared and sorted | `general_ci` | `unicode_ci` |
| root password | Who can be the database administrator | **None** | Yours |

### 5A. Edit `my.ini`

In the XAMPP Control Panel, click **Stop** next to MySQL. Then make a safety copy of the file:

```powershell
Copy-Item C:\xampp\mysql\bin\my.ini C:\xampp\mysql\bin\my.ini.original
```

Open it:

```powershell
notepad C:\xampp\mysql\bin\my.ini
```

Use **Ctrl+F** to find each line and change it:

**1.** Find `bind-address`. Remove the `#` in front (a `#` means "ignore this line"):

```ini
bind-address="127.0.0.1"
```

**2.** Find `sql_mode`. **Replace** the whole line (do not add a second one):

```ini
sql_mode=STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION
```

**3.** Find `collation-server`. Change it, and check the line above it:

```ini
character-set-server=utf8mb4
collation-server=utf8mb4_unicode_ci
```

Save (**Ctrl+S**), close Notepad, and click **Start** next to MySQL again.

**Checkpoint:**

```powershell
C:\xampp\mysql\bin\mysql.exe -u root -e "SELECT @@sql_mode, @@bind_address, @@collation_server;"
```

You should see `STRICT_ALL_TABLES…`, `127.0.0.1` and `utf8mb4_unicode_ci`.

> If MySQL will not start after editing, you made a typing mistake. Put the safety copy back
> and edit again:
>
> ```powershell
> Copy-Item C:\xampp\mysql\bin\my.ini.original C:\xampp\mysql\bin\my.ini -Force
> ```

### 5B. Give `root` a password

`root` is the database's all-powerful administrator. XAMPP creates it with no password, and it
exists several times (once for each "place it connects from"). All of them need one.

Open the database prompt:

```powershell
C:\xampp\mysql\bin\mysql.exe -u root
```

The prompt changes to `MariaDB [(none)]>`. You are now typing **SQL**, not PowerShell.
First, see which `root` rows you have:

```sql
SELECT User, Host FROM mysql.user WHERE User = 'root';
```

For **each** row listed, run the matching line. Replace `YourPasswordHere` with your own
password (use the same one each time, and avoid quote characters):

```sql
ALTER USER 'root'@'localhost' IDENTIFIED BY 'YourPasswordHere';
ALTER USER 'root'@'127.0.0.1' IDENTIFIED BY 'YourPasswordHere';
ALTER USER 'root'@'::1' IDENTIFIED BY 'YourPasswordHere';
```

Each should answer `Query OK`. Then leave the prompt:

```sql
exit
```

**Write this password down somewhere safe.** You need it to build and restore the database.

**Checkpoint** (`-p` means "ask me for the password"):

```powershell
C:\xampp\mysql\bin\mysql.exe -u root -p -e "SELECT 'password works';"
```

### 5C. Only if you want phpMyAdmin

phpMyAdmin will now say *Access denied*, because it still tries an empty password. Open its settings:

```powershell
notepad C:\xampp\phpMyAdmin\config.inc.php
```

Find the `auth_type` line and change `'config'` to `'cookie'`, so it shows a sign-in page:

```php
$cfg['Servers'][$i]['auth_type'] = 'cookie';
```

The program itself does not need phpMyAdmin.

---

## Lesson 6: Get the project and its libraries

**Why:** now you download your code, then give it a private set of libraries.

### 6A. Clone

Choose a normal local folder (avoid OneDrive: it can lock files while syncing).

```powershell
New-Item -ItemType Directory -Force C:\Projects
```

```powershell
cd C:\Projects
```

```powershell
git clone https://github.com/Angealee/RBISystem.git
```

If a GitHub sign-in window appears, the repository is private: sign in with your account.
On a shared or school PC, sign out and remove the saved GitHub login from
**Control Panel → Credential Manager → Windows Credentials** when you are done.

```powershell
cd C:\Projects\RBISystem
```

**Stay in this folder for every command from here on.**

### 6B. Create the virtual environment

A **virtual environment** (`.venv`) is a private box of libraries for this project only, so it
cannot clash with other Python programs.

```powershell
py -3.13 -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

This downloads the libraries and takes a few minutes. Always run the project with
`.venv\Scripts\python.exe`, not plain `python`. (You do not need to "activate" anything.)

**Checkpoint:** the program checks its own parts, without touching any database:

```powershell
.venv\Scripts\python.exe main.py --self-check
```

The last line should be `All checks passed.`

---

## Lesson 7: Build the database

**Why:** the new PC has a database *server* but no RBI database yet. A script builds it from
the SQL files in `database\`.

### 7A. Tell the script your root password

```powershell
Copy-Item i.env.example i.env
```

```powershell
notepad i.env
```

Remove the `#` before `DB_PASSWORD` and put your root password after the `=`:

```ini
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USERNAME=root
DB_PASSWORD=YourPasswordHere
DB_DATABASE=rbi_db
```

Save and close. `i.env` is only used by the setup scripts and the tests, and Git ignores it.
Never share it. (If you skip this file, the scripts simply ask for the password.)

### 7B. Run the setup script

```powershell
.venv\Scripts\python.exe scripts\setup_database.py
```

You should see:

```text
Server: 10.11.19-MariaDB
Created empty database rbi_db
Applied 01_schema.sql
Applied 02_seed.sql
Applied 03_owner_account.sql
Applied 04_procedures.sql
Applied 05_triggers.sql
Applied 06_views.sql
Applied 07_accounts.sql
Recorded the DB_INITIALIZE audit event
Done. Start the application and create the first Administrator on screen (or run: rbi_setup admin).
```

What just happened:

| File | Creates |
|---|---|
| `01_schema` | Tables, keys and constraints |
| `02_seed` | Roles, permissions, and *sample* barangay, zone and street names |
| `03_owner_account` | A locked account that owns the procedures and triggers |
| `04_procedures`, `05_triggers`, `06_views` | The database's own logic, including the audit trail |
| `07_accounts` | Limited accounts: `rbi_app` (the program) and `rbi_backup` (backups) |

The passwords of `rbi_app` and `rbi_backup` are generated at random and saved in
**Windows Credential Manager**. You never type them. This is **least privilege**: the program
never connects as `root`.

> The saved passwords belong to the Windows user who ran the script. Run the program with that
> same Windows user.

**Bringing your own records?** Do Lesson 10 now, before starting the program.

---

## Lesson 8: First run (fresh start)

```powershell
.venv\Scripts\python.exe main.py
```

The first screen is **Create the Administrator**. Fill it in right away: whoever opens an empty
system first can claim this account. The password needs 12 or more characters with an uppercase
letter, a lowercase letter, a number and a symbol.

Then replace the sample location with the real one (it is printed on reports). Close the program
or open a second PowerShell window in the project folder:

```powershell
.venv\Scripts\python.exe scripts\set_barangay.py
```

It asks for the region, province, city or municipality, and barangay.

**Checkpoint:** you can sign in, add a household with a resident, and see it on the Dashboard.

---

## Lesson 9: Demo data (optional)

**Why:** a demo is better with residents on screen. They go into a **separate** database,
`rbi_db_demo`, so your real one is never touched.

50 made-up residents with addresses in Capas, Tarlac:

```powershell
.venv\Scripts\python.exe scripts\seed_demo.py --capas
```

Or a large set (800 households) to show the searching and sorting:

```powershell
.venv\Scripts\python.exe scripts\seed_demo.py
```

It asks you to choose a password for the account `demo_admin`. If it says the demo database
already exists, or your password was refused, run the same command again with `--rebuild` added.

Now point the program at the demo database. Close the program, then open its settings file:

```powershell
notepad "$env:APPDATA\RBI System\config.ini"
```

If Notepad offers to create a new file, say yes. Under `[database]` (add the section if it is
missing), set:

```ini
[database]
name = rbi_db_demo
```

Save, start the program, and sign in as `demo_admin`. To return to your real records, change
the line back to `name = rbi_db`.

---

## Lesson 10: Bring your home PC's records (optional)

Do this **after Lesson 7**, with the file from Lesson 1. It **replaces** everything in
`rbi_db` on this PC.

Copy `rbi_full.sql` from your USB drive into a new folder `C:\rbi_move\`. Then load it:

```powershell
C:\xampp\mysql\bin\mysql.exe --protocol=TCP -h 127.0.0.1 -u root -p --default-character-set=utf8mb4 -e "source C:/rbi_move/rbi_full.sql"
```

Loading the copy removes three permissions from the program's account. **Give them back**,
or nobody will be able to sign in:

```powershell
C:\xampp\mysql\bin\mysql.exe --protocol=TCP -h 127.0.0.1 -u root -p -e "GRANT EXECUTE ON PROCEDURE rbi_db.sp_log_event TO 'rbi_app'@'localhost'; GRANT EXECUTE ON PROCEDURE rbi_db.sp_purge_inhabitant TO 'rbi_app'@'localhost'; GRANT EXECUTE ON PROCEDURE rbi_db.sp_purge_household TO 'rbi_app'@'localhost';"
```

Bring the copy up to date, in case it came from an older version of the program (safe to run
even if it did not):

```powershell
.venv\Scripts\python.exe scripts\upgrade_database.py
```

Start the program and sign in with the **same username and password as on your home PC**.
Do not create a new Administrator: your accounts came with the copy. When it works, delete
`rbi_full.sql` from the USB drive and from `C:\rbi_move\`.

---

## Lesson 11: Everyday use and updates

**Each time you want to use the program:**

1. XAMPP Control Panel → **Start** MySQL.
2. In PowerShell:

```powershell
cd C:\Projects\RBISystem
```

```powershell
.venv\Scripts\python.exe main.py
```

**When you push new code from home**, on this PC:

```powershell
git pull
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
.venv\Scripts\python.exe scripts\upgrade_database.py
```

The last command changes the database only if it is behind, keeps your records, and writes a
safety copy into `backups\` first.

> Never use `setup_database.py --rebuild` to "update": it **erases** the records and builds an
> empty database (it saves a copy in `backups\` first).

**Optional, a double-click shortcut:** right-click the desktop → New → Shortcut, and enter
`C:\Projects\RBISystem\.venv\Scripts\pythonw.exe C:\Projects\RBISystem\main.py`.
Name it `RBI System`. MySQL must still be started first.

---

## Lesson 12: Extras (only if you need them)

**Run the automated tests** (needs `i.env`; they use only databases ending in `_test`;
takes a few minutes):

```powershell
.venv\Scripts\python.exe -m pytest
```

**Build the `.exe` version**, for a PC where you do not want to install Python
(that PC still needs XAMPP; see [INSTALL.md](INSTALL.md)):

```powershell
.venv\Scripts\python.exe scripts\build_exe.py
```

The result is in `dist\`.

---

## When something goes wrong

| What you see | Likely cause | Fix |
|---|---|---|
| `git`, `py` is "not recognized" | PowerShell was open during the install | Close it and open a new one |
| `can't open file … main.py` | You are not in the project folder | `cd C:\Projects\RBISystem` |
| `No module named PySide6` | Used plain `python`, or Lesson 6B was skipped | Use `.venv\Scripts\python.exe` |
| `pip` fails to download | No internet, or a school network blocks it | Try another network |
| `DLL load failed` | Missing Microsoft runtime | Install "Visual C++ Redistributable 2015–2022 (x64)" from Microsoft |
| `Access denied for user 'root'` | Wrong password in `i.env` | Check `DB_PASSWORD`, and that the `#` is removed |
| `…mysql.exe was not found` | XAMPP is not in `C:\xampp` | Reinstall there |
| `require MariaDB; this server reports …` | A different MySQL server answered | Stop it in Services, start XAMPP's MySQL |
| `rbi_db already contains … tables` | The database is already built | Nothing to do. Use `upgrade_database.py` to update |
| Warning: `global sql_mode is not strict` | `my.ini` not changed or MySQL not restarted | Redo Lesson 5A |
| "Database connection" screen at start | MySQL is not running | Start it, then click **Connect** |
| Same screen, MySQL is running | Database not built, or another Windows user | Run Lesson 7 as this user |
| Nobody can sign in after Lesson 10 | The three permissions were not given back | Run the `GRANT` command |
| "Create the Administrator" appears unexpectedly | `config.ini` points at an empty database | Check `name =` under `[database]` |
| Account locked | 5 wrong passwords | Wait 15 minutes, or another Administrator unlocks it |
| Anything unexplained | | Read `%APPDATA%\RBI System\logs\rbi.log` |

---

## Final checklist

- [ ] `git --version` and `py -3.13 --version` answer
- [ ] MySQL starts in XAMPP and reports 10.11
- [ ] `my.ini` changed; strict mode, `127.0.0.1`, `unicode_ci` confirmed
- [ ] Every `root` row has a password
- [ ] Project cloned, libraries installed, self-check passed
- [ ] `i.env` created, database built
- [ ] Signed in to the program
- [ ] USB and temporary copies of `rbi_full.sql` deleted (if used)

## Check yourself (likely defense questions)

1. Why does `git clone` not bring the records? *Code is versioned; data and secrets are not.*
2. Why does the program not connect as `root`? *Least privilege: `rbi_app` can only do what the
   program needs.*
3. Why turn on strict mode? *So the database rejects bad values instead of silently changing them.*
4. Why bind to `127.0.0.1`? *So other computers on the network cannot reach the database.*
5. What is a virtual environment for? *The same library versions on every PC, isolated from
   other projects.*
