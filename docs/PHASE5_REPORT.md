# Phase 5 Report — Data Structures, Algorithms, Insights and Explorer

Finished December 2, 2026. **404 of 404 tests pass.** No database structure changed.

## Try it

```powershell
cd "D:\WebProjects\Baranggay Inhabitant Record Management System"
```

Your own database has no records yet, so build a separate demo database first (it asks for a password for a new `demo_admin` account; nothing is stored in a file):

```powershell
.venv\Scripts\python.exe scripts\seed_demo.py --households 800 --rebuild
```

Then open `%APPDATA%\RBI System\config.ini`, set `name = rbi_db_demo` under `[database]`, and start the app:

```powershell
.venv\Scripts\python.exe main.py
```

1. **Algorithm Insights** (sidebar): run each tab. *Search* compares linear, binary and hash search; *Sorting* compares merge sort, quick sort and Python's `sorted()`; *Quick find* takes `HH-0042` or a resident id; *Coverage* walks the zone–street graph; *Duplicates* lists names one letter apart; *Queue and history* shows the FIFO queue and the two stacks.
2. **Address → Explorer**: the barangay as a tree. *Expand all* / *Collapse all*.
3. Click a few pages, then **‹ Back** and **Forward ›** in the header (or Alt+Left, Alt+Right).
4. **Inhabitants → Add resident** with a name one letter different from someone born the same day: the form warns you; pressing Save again adds the person anyway.
5. **Registrations**: the line above the table names the next request to review; *Review oldest* opens it.

To go back to your real data, set `name = rbi_db` again.

## Where each graded item is used

| Item | Where it runs in the app |
|---|---|
| Queue (linked list, FIFO) | Registration queue label, *Review oldest*, Insights queue tab |
| Stack | Back / Forward (two stacks); iterative DFS; quick sort's pending ranges |
| Hash table (own, chaining, resizing) | Quick find, search lab, grouping people by birth date |
| Tree | Address Explorer |
| Graph (adjacency list) | Coverage tab |
| Set | Exact duplicates (identity keys) |
| Tuple | Immutable database rows before they become models |
| Linear / binary / hash search | Search tab, Quick find |
| Merge sort / quick sort | Explorer ordering (names, household numbers) and the Sorting tab |
| BFS / DFS | Tree level counts and graph coverage / Explorer drawing order |
| Duplicate detection | Insights, add-resident and register-household warnings, registration review matches |

The structures are in `app/structures/`, the algorithms in `app/algorithms/`. All are written from scratch and unit-tested against Python's built-ins on random data (44 tests). Every operation count shown on screen is a real counter.

## Decisions I made — please check

| Decision | Change it if |
|---|---|
| "Very similar" means the **same birth date** and a name (last + first) within **2 letters** (Levenshtein). It warns once, then the second press confirms | You want a different distance, or a hard block |
| The warning applies to everyone who adds a resident (Standard Users too) and to a new household's head | — |
| Demo data goes in a **separate** database `rbi_db_demo`; the script refuses any name that does not end in `_demo` or `_test` | You want the demo data in `rbi_db` |
| Demo people are made-up combinations of common Filipino names; about 2% are archived and a few near-duplicate pairs are planted. The same seed gives the same people | — |
| The algorithms run on an **in-memory copy** of the active records (loaded when Insights opens, *Reload data* refreshes) | — |
| Sorting and searching of the **paged lists** is still done by the database (indexed). Merge and quick sort are used where the app sorts in memory: Explorer and Insights | You want the lists sorted by the app's own algorithms; this would be slower |
| *Review oldest* ignores the search box and the page: it always opens the oldest pending request | — |
| Insights runs on the screen's thread; fine up to about 20,000 residents | You expect far more |

## For the defense — say this honestly

In production the database's indexes do searching and sorting. The custom structures and algorithms are used where the application works on a loaded copy of the data, and the Insights screen exists to show how they behave and what they cost, with exact comparison counts.

## Problems found by testing and fixed

- *Review oldest* used the search box text, so it could open a request that was not the oldest overall. It now ignores the search.
- A depth-first walk that marks nodes when they are pushed can order a graph differently from the textbook; it now marks them when taken off the stack.
- Alt+Arrow shortcuts were not firing with the first way of creating them.
- One older test submitted a name one letter off an existing one and now has to confirm it, as a person would.

## Not verified

- Nobody has clicked through the new screens on a real display at 125% or 150% Windows scaling. I looked at rendered pictures of every new screen in light and dark.
- Alt+Left and Alt+Right are tested by triggering the shortcut, not by pressing keys on a real keyboard.
- Insights with 100,000 or more residents was not tried.

## Next: Phase 6

Dashboard (KPI numbers and charts) and Reports (PDF for everyone, Excel for Administrators), with every export written to the audit trail.
