# RBI System: Defense Script

For the *Advanced Database* final defense. Plan about 15 minutes for the demo and 10 for questions.

## 1. The 60-second pitch

> "RBI is a desktop system for a barangay's inhabitant records, built in Python and Qt on one MariaDB database. The interesting part is that **the database enforces the rules, not only the screens**: integrity is in constraints and triggers, permissions are checked in the service layer against the live database, and every change is written to an append-only audit trail by the database itself. On top of that we show our own data structures and algorithms working on real data."

## 2. Requirement → where to see it

| Requirement | Where | Proof to show |
|---|---|---|
| CRUD with integrity | Residents, Households, Address | Archive instead of delete; FK `RESTRICT` blocks deleting a used street; `defense` script |
| Transactions, validation | Register household with head; approve registration; restore | One transaction each; failure leaves nothing behind (tests) |
| RBAC | Users & Roles → Roles and permissions | Matrix stored in tables; Standard User has no Users, Backup, Excel |
| Dashboard and reports | Dashboard, Reports | KPIs from SQL views; PDF and Excel; each export audited |
| DB administration | Audit Log, Backup & Restore, Users | `DIRECT_SQL` detection; checksummed backup; restore with safety backup |
| Secure authentication | Sign-in | bcrypt cost 12, policy, history, 5-strikes lockout, idle lock |
| SQL injection protection | Sign-in, any search box | `' OR '1'='1` is just text; code review: all SQL is parameterized, a test enforces it |
| Tamper-proof audit | Audit Log | App account has no right to change `audit_trails`; triggers write it |
| Data structures and algorithms | Algorithm Insights, Address Explorer, Back/Forward, Registrations | Queue, stack, hash table, tree, graph, set, tuple, linear/binary/hash search, merge/quick sort, BFS/DFS, duplicates |
| Database design | ERD v2 (`docs\rbi_erd_v2.svg`) | 13 tables, 3NF, generated columns, 16 foreign keys |

## 3. Before the demo (checklist)

1. MySQL running in XAMPP. Demo database built: `RBISetup.exe demo --households 800 --rebuild` (note the `demo_admin` password somewhere private). Set `name = rbi_db_demo` in `config.ini`.
2. Create a **Standard User** in the app (*Users & Roles → Add user*), sign in once to set its password.
3. Have phpMyAdmin (or Workbench) open, logged in as `root`.
4. Open `docs\rbi_erd_v2.svg` in a browser tab.
5. Run `main.py --self-check` to be sure everything works on this computer. Optional: `RBISystem.exe --smoke-test pictures` (with `RBI_SMOKE_USER` / `RBI_SMOKE_PASSWORD` of the demo admin) visits every screen.
6. Set `idle_lock_minutes = 1` in `config.ini` if you want to show the lock quickly.

## 4. Live demo (about 15 minutes)

### A. Security first (4 min)

1. **SQL injection.** On the sign-in screen enter `admin' OR '1'='1` as user and password. → "Invalid username or password" (the same message for any failure; no hint which part was wrong).
   *Say:* every query uses `%s` parameters; sort columns come from fixed whitelists; a unit test fails the build if SQL is built from text.
2. **Lockout.** Fail the Standard User's password 5 times → locked 15 minutes; the Administrator unlocks it later (*Users & Roles → Unlock*). Mention the dummy bcrypt check so unknown names take the same time.
3. **Password policy.** Change password to `password123` → the live checklist shows what is missing.
4. **Idle lock.** Wait for the lock screen (or set 1 minute earlier); it hides the data and needs the password.

### B. RBAC (2 min)

5. Sign in as the **Standard User**: no *Users & Roles*, no *Backup & Restore*, Reports offers PDF only, Audit Log shows only their own activity. Add a resident → "sent for approval".
6. Sign in as **Administrator** → *Registrations (1)* → review shows possible duplicates → Approve.
7. *Roles and permissions*: tick one permission, save (asks the password), explain it applies at once, even to open sessions.

### C. Integrity and the audit trail (4 min)

8. Try to add a **second head** to a household and a resident born tomorrow → refused with a clear message (unique key and trigger).
9. **Archive** a resident, show it under *Archived records*, then *Restore*. Show **Delete permanently** needs the Administrator's password and an archived record.
10. In **phpMyAdmin** (as root) change a resident's occupation. In the app: *Audit Log* → Action `UPDATE` → the row is attributed to **DIRECT_SQL**, with old → new values; the Dashboard's "Changes outside the app" went up.
11. **Tamper attempt.** In a terminal:

    ```powershell
    .\RBISetup\RBISetup.exe defense --database rbi_db_demo
    ```

    (from source: `.venv\Scripts\python.exe scripts\defense_demo.py --database rbi_db_demo`). It connects as the application's own account and tries to rewrite or delete the audit trail, forge entries, drop tables, create users, add a future birth date, a second head, and so on. **All 17 are refused** and everything is rolled back.

### D. Backup and restore (2 min)

12. *Backup & Restore → Back up now.* Show the `.rbibackup`, its checksum, and that it contains **no accounts or password hashes**.
13. Archive or add a record. Select the backup → **Restore selected…** → password, `root` login, type `RESTORE`. The record change is undone; a `before-restore` safety backup appeared. In the Audit Log find `BACKUP` and `DB_RESTORE`.
14. Optionally open a backup in an editor, change one letter, press *Check selected* → "Changed after it was made: do not use".

### E. Reports and algorithms (3 min)

15. *Reports → Demographic summary → Save as PDF…* Open it: charts, confidentiality footer, who generated it. Then *Audit trail → Excel*: the export just made is listed.
16. *Algorithm Insights → Search*: type `san`; linear scans every resident, binary search needs the sorted list, the hash table jumps to the key. *Sorting*: merge vs quick vs built-in. *Quick find*: `HH-0042`. *Duplicates*: names one letter apart. *Address → Explorer*: the tree. Header **Back/Forward**: two stacks.

## 5. Likely questions

| Question | Answer |
|---|---|
| Why triggers for the audit trail? | The application cannot forget or fake them, and they also catch changes made in phpMyAdmin (`DIRECT_SQL`). The application account has no INSERT/UPDATE/DELETE on `audit_trails`; two triggers also refuse updates and deletes |
| Why archive instead of delete? | Residents are legal records. Archive keeps history; permanent delete is a stored procedure that re-checks the role and that the record is archived |
| Why `RESTRICT` on every foreign key? | Cascades and `SET NULL` do not fire triggers, so they could silently change data without an audit row |
| How do you prevent two encoders getting the same member number? | `SELECT ... FOR UPDATE` on the household row inside a transaction, then `MAX(member_number)+1`. Lock order is always households by id, then the resident |
| How do you detect that two people edit the same record? | `updated_at` is compared on save; the second person gets "changed by someone else" |
| Is the data in 3NF? | Yes. Age is never stored (computed in views from the birth date); address lookups are separate tables; roles, permissions and their links are separate |
| Why bcrypt and not SHA-256? | bcrypt is deliberately slow and salted (cost 12). A fast hash is easy to brute-force |
| Can the Administrator edit the audit trail? | No. No database account used by the application can. Only the database `root` could, and that would be a visible `DIRECT_SQL`-style change, and the backup copy and the triggers show it |
| Why your own backup format, not `mysqldump`? | A restore never executes SQL from a file: rows are inserted with parameters, so a tampered file cannot run commands. No passwords on command lines, no dependence on XAMPP tools |
| What does a restore not do? | Accounts, roles and the audit trail are untouched. A restore only replaces residents' data |
| Where are database passwords stored? | Windows Credential Manager (keyring), generated by the setup script. The `root` login is typed for a restore and never saved |
| What about many users at once? | Tests run 9 sessions together (adding, filing, approving, reading, backing up): no lost or duplicate rows, no deadlock; member numbers come from a row lock inside a transaction, heads from a unique key. Backups read all tables inside one transaction, so they are one moment in time |
| Did you really write the algorithms? | Yes, in `app/structures` and `app/algorithms`, tested against Python's built-ins on random data |

## 6. Say this honestly

- In production the **database indexes** do the searching and sorting. The custom algorithms run on an in-memory copy, which is what Algorithm Insights measures.
- The audit trail's `@app_user_id` is supplied by the client. Someone holding the application account's password could claim another user's id; the `db_account` column still records which login did it, and the password is not on disk.
- Backups are not encrypted, and the checksum can be replaced by anyone who can change the backup folder.
- Reports and backups run on the screen's own thread (12,775 rows restore in about 7 seconds; 20,000 residents print in about 9).
- Single database server, single desktop installation: no replication or high availability.

## 7. If something breaks during the demo

| Problem | Quick fix |
|---|---|
| "Cannot connect" | Start MySQL in XAMPP; press **Connect** |
| Forgot the demo password | `RBISetup.exe demo --rebuild` and set a new one |
| Locked yourself out | Another Administrator unlocks you; or rebuild the demo |
| Window looks wrong | `main.py --self-check`; then restart |
