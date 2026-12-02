# Phase 6 Report — Dashboard and Reports

Finished December 2, 2026. **450 of 450 tests pass.** No database structure changed.

## Try it

Use the demo database from Phase 5 (it has residents to show). If you have not built it yet:

```powershell
cd "D:\WebProjects\Baranggay Inhabitant Record Management System"
```

```powershell
.venv\Scripts\python.exe scripts\seed_demo.py --households 800 --rebuild
```

Set `name = rbi_db_demo` under `[database]` in `%APPDATA%\RBI System\config.ini`, then:

```powershell
.venv\Scripts\python.exe main.py
```

1. Sign in. The **Dashboard** opens first: eight figures, four charts, and (Administrator only) a panel with accounts, failed sign-ins, changes made outside the app, last backup and the newest audit entries.
2. Press **Dark mode**: the charts redraw in the dark colours. On any chart, **Show numbers** swaps the picture for a table of the same numbers.
3. **Reports**: pick *Masterlist by household*, press **Save as PDF…**, choose a place. Open the file. Do the same with **Save as Excel…**.
4. Pick *Individual resident record*, search a name, choose the resident, save the PDF.
5. **Audit trail** report (Excel) lists your exports: every report you saved is there as `EXPORT_PDF` or `EXPORT_EXCEL`.
6. Sign in as a Standard User: the Dashboard has no Administrator panel, and Reports offers PDF only (four reports).

## What was built

| Area | Done |
|---|---|
| Dashboard | Eight KPIs from the `v_dashboard_kpis` view; population pyramid, residents per zone, civil status, residents registered per month (last 12); a table view of every chart; Administrator monitoring panel |
| Reports | Masterlist by household (PDF, Excel), Residents by zone (PDF, Excel), Demographic summary with charts (PDF, Excel), Individual resident record (PDF), Audit trail (Excel), User accounts (Excel) |
| Who may | PDF: anyone with `report.pdf`. Excel: `report.excel`. Audit and account sheets also need `audit.view_all` / `user.manage` |
| Audit | Every export is written to the audit trail (report, row count, file name; for one resident also whose record) before the file appears |
| Files | PDF pages carry the barangay, the report title, a Data Privacy Act notice, who generated it and when, and "Page x of y". Excel files start with an About sheet; data sheets have styled headers, frozen header row and filter buttons |

## Decisions I made — please check

| Decision | Change it if |
|---|---|
| **Civil status is a bar chart, not a donut.** Bars are easier to compare and need no extra colours | You want the donut from the plan |
| Charts use one blue, or blue and orange for male/female (checked for colour-blind readers). Values are written on the bars | You have school colours |
| A Standard User sees the figures and charts, but not the Administrator panel | Standard Users should see only the numbers |
| The **Audit trail** Excel report holds the newest 50,000 entries and leaves out the old/new values (they contain personal data). The **User accounts** report never reads password hashes | You want the full values |
| The file is written under a temporary name and renamed **only after** the audit entry is saved. If the audit entry fails, no file is left | — |
| The audit entry says the report name, row count and file name, never the folder or the contents | — |
| Excel text that starts with `=`, `+`, `-` or `@` gets an apostrophe in front so a typed name can never run as a formula | — |
| The masterlist is in address order (zone, sitio, street, household, member) using your own merge sort | — |
| PDFs are always light-coloured (for printing), whatever the app theme | — |
| Reports run on the screen's own thread with a wait cursor. 20,000 residents: masterlist PDF about 9 seconds, zone PDF about 6, Excel under 2 | Your barangay is much larger than that |
| Saving asks for a place with the normal Windows dialog, starting in Documents | — |

## Problems found by testing and fixed

- A big PDF table slowed down sharply (6,000 residents took 60 seconds). Tables are now cut every 280 rows and plain text is used where it fits: 20,000 residents take 9 seconds.
- PDF fonts must be registered before any text is created; the first run failed on that.
- A household heading could be left alone at the bottom of a page; it now stays with its first member.
- Scroll bars were heavy outlined boxes; they are now thin and follow the theme.

## Not verified

- The files were rendered with Qt's PDF viewer and read back with openpyxl, but not opened in Microsoft Excel, Adobe Reader or a printer.
- The Windows *Save as* dialog itself is not tested (the tests answer for it). Looking at the screens on a real display at 125% or 150% scaling was not done.
- The monthly chart looks like one tall bar on demo data because every demo resident was created today. With real use it fills in month by month.
- Last backup shows "never" until Phase 7 adds backups.
- Phase 8 packaging must include matplotlib's data files: the PDFs use its DejaVu font.

## Next: Phase 7

Audit log viewer (filters, old/new values, per-user view for Standard Users) and Backup and Restore (data-only backups, checksum, safety backup before a restore, restore asks for the root password).
