# RBI System: User Manual

For barangay staff. Version 1.0.0. To install the program, read [INSTALL.md](INSTALL.md) first.

## 1. What the system does

It keeps the barangay's **households** and **residents** in one database, lets staff add and change them safely, shows a **dashboard**, prints **reports**, and records **every change** (who, what, when) in an audit trail that nobody, not even the Administrator, can edit.

There are two kinds of users:

| | Administrator | Standard User |
|---|---|---|
| Add residents | directly | sent to the Administrator for approval |
| Edit, transfer, archive residents and households | yes | yes |
| Delete permanently | yes (needs password) | no |
| Approve or reject registrations | yes | no |
| Streets, zones, sitios | add, rename, delete | view only |
| Accounts and permissions | yes | no |
| Reports | PDF and Excel | PDF |
| Audit Log | everyone's | their own |
| Backup and Restore | yes | no |

## 2. Signing in

1. Start **RBISystem.exe** and type your user name and password.
2. The first time, a new account must **choose its own password** (12 or more characters, with capital and small letters, a number and a symbol; it may not contain the user name or repeat the last three passwords).
3. **Five wrong passwords in a row lock the account for 15 minutes.** The Administrator can unlock it sooner (*Users & Roles → Unlock*).
4. After **15 minutes without activity** the screen locks. Type your password to continue, or sign out.
5. The window can be made as small as 900 × 480 (a 1366 × 768 laptop at 150% scaling); the top bar then shows short labels. **Dark mode / Light mode** is in the top bar. **Change password** and **Sign out** are there too. **‹ Back** and **Forward ›** (or Alt+Left, Alt+Right) move between pages you visited.

## 3. Dashboard

The first screen. It shows the number of residents and households, the average household size, seniors (60+), minors, adults, new residents this month and registrations waiting, plus four charts: population by age and sex, residents per zone, civil status, and registrations per month. **Show numbers** on a chart gives the figures in a table. **Refresh** reads the data again.

The Administrator also sees accounts, failed sign-ins in the last 24 hours, **changes made outside the application** (these deserve a question), the last backup and the latest audit entries.

## 4. Households

*Households → Register household.* Enter the household number (one is suggested), house number and street, plus the zone and sitio if your area uses them. Tick **Add the household head now** to enter the head at once. For a date of birth, type it as YYYY-MM-DD or use the calendar button in the field. A field with a problem is marked in red as soon as you leave it. A person under 18 can only be recorded as Single. If a Son or Daughter is not younger than the head, or a Father or Mother not older, you are asked to check; saving the same entries again keeps them. A household without a head can get one later: select it and choose **Add head** (also in the *Members* window).

| Button | What it does |
|---|---|
| Edit | Change the household's details |
| Members | List the members; **Set as head** changes the household head (you say what the former head becomes) |
| Add head | Shown for a household without a head: enter the new person as its head |
| Archive | Hides the household. It must have no active members first |
| Restore | Brings an archived record back (choose *Archived records* in the filter) |
| Delete permanently | Administrator only, archived records only, needs your password. Cannot be undone |
| History | Every change made to this record |

## 5. Residents

*Inhabitants → Add resident.* Choose the household (type its number to find it), fill in the name, date of birth (YYYY-MM-DD), place of birth, sex, civil status, citizenship and the relationship to the household head.

- A household has **one head**. Adding a second head is refused; use *Members → Set as head*.
- The same person (same name and birth date) cannot be added twice.
- If a **very similar name** with the same birth date exists (for example *Garsia* and *Garcia*), the form tells you who. If it is a different person, press the button **again** to add anyway.
- A Standard User's new resident is **sent for approval**; the message says so.
- **Transfer** moves a resident to another household. **Archive** is the normal way to "delete": the record is kept. Use the filter *Archived records* to find them.
- Search by name or household number; filter by zone or sex; click a column heading to sort; use *Previous / Next* to page (50 records per page).

## 6. Registrations (approvals)

The Administrator sees *Registrations (n)* in the menu when requests are waiting. Open it, select a request and press **Review** (or **Review oldest** to take the one that has waited longest). The window shows the request, the household, and **possible duplicates** already in the system. **Approve** adds the resident; **Reject** needs a reason. Standard Users see only their own requests and what was decided.

## 7. Address and Explorer

*Address → Streets, Zones, Sitios:* the Administrator can add, rename and delete. A name that households still use cannot be deleted. *Address → Explorer* shows the barangay as a tree: zone, sitio, street, household, resident, with the number of residents at each level.

### Adding branches to the Explorer

The Explorer cannot be typed into. It draws itself from households, in the order barangay, zone, sitio, street, household, resident.

1. **Add the address names** (Administrator): open *Address*, choose *Streets*, *Zones* or *Sitios*, press **+ Add street** (or zone, or sitio), type the name and save. Zones and sitios are optional.
2. **Register a household** that uses them: *Households* → **+ Register household**. Enter the household and house numbers, choose the street, and the zone and sitio if there are any. Save.
3. **Add its people:** *Residents* → **+ Add resident**, choose the household and fill in the details. The first can be the head (also *Households* → **··· More** → **Add head**).
4. **See it:** *Address* → *Explorer* → **Reload**.

A name appears only once a household uses it. A household without a zone is listed under "(no zone)", and without a sitio under "(no sitio)". The counts above the tree count branches, so a sitio used in two zones is counted twice.

The system holds **one barangay**, the top of the tree. Its name is set by the database administrator (see the installation guide); a second barangay cannot be added.

## 8. Reports

*Reports:* choose a report, press **Save as PDF…** or **Save as Excel…**, and choose where to save.

| Report | PDF | Excel |
|---|:-:|:-:|
| Masterlist by household | ✔ | ✔ |
| Residents by zone | ✔ | ✔ |
| Demographic summary (with charts) | ✔ | ✔ |
| Individual resident record | ✔ | |
| Audit trail (newest 50,000 entries) | | Administrator |
| User accounts (no passwords) | | Administrator |

Reports hold personal information (Data Privacy Act of 2012). Each page says so. **Every report you save is recorded in the audit trail.** Keep the files safe and share them only for official purposes.

## 9. Users and roles (Administrator)

*Users & Roles → Accounts:* **Add user** creates the account and shows a **temporary password once** (copy it and hand it over in person). **Change status** makes an account Inactive (accounts are never deleted), **Unlock** ends a lockout, **Reset password** gives a new temporary password (asks for your password). *Roles and permissions:* tick what each role may do; **Save changes** asks for your password and applies at once. You cannot remove your own ability to manage users.

## 10. Audit Log

*Audit Log* lists everything that was recorded. Filter by words in the description, user, action, module, table, source, dates or record number; click a row to see **what changed (old → new)** and which database login did it. Entries cannot be edited or deleted. A Standard User sees only their own activity. An entry from `DIRECT_SQL` means somebody changed the data **outside the application** (for example with phpMyAdmin).

## 11. Backup and Restore (Administrator)

**Back up regularly** (for example every Friday and before any big change), and copy the files to another drive.

1. *Backup & Restore → Back up now.* A file such as `rbi_20261202_153000.rbibackup` and a small `.sha256` file appear in the folder shown (*Change…* picks another). **Keep the two together.**
2. The list shows each backup's date, rows and **Check**: *Verified* is good; *Changed* means the file was altered or damaged and must not be used.
3. A backup holds streets, zones, sitios, households, residents and registrations. It does **not** hold accounts, passwords or the audit trail.

**To restore:** select the backup, press **Restore selected…**, then enter your password, the database administrator (`root`) login and password, and type `RESTORE`. First the program saves today's data as `…_before-restore`, so a mistake can be undone by restoring that file. If anything fails, nothing is changed. Everything restored is recorded in the audit trail under your name.

## 12. Algorithm Insights

For the course: shows the project's own data structures and algorithms at work (linear, binary and hash search, merge and quick sort, a graph of zones and streets, duplicate detection, the registration queue, and the Back/Forward stacks), with exact comparison counts and times.

## 13. When something goes wrong

| What you see | What to do |
|---|---|
| "Cannot connect to the database" | Start **MySQL** in the XAMPP Control Panel, then press **Connect** |
| "Invalid username or password" | Check the spelling; five failures lock the account for 15 minutes |
| "This account is locked" | Wait 15 minutes or ask the Administrator to unlock it |
| "…no longer active" | The Administrator made the account Inactive |
| "This record was changed by someone else" | Close the window, open the record again, and redo your change |
| "…already registered" | That person (or household number) exists; search for them, also in *Archived records* |
| A backup says *Changed* | Do not restore it. Use another backup |
| Something else | Details are written to `%APPDATA%\RBI System\logs\rbi.log`. Run `RBISystem.exe --self-check` to check the installation |
