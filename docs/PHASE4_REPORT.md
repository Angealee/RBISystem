# Phase 4 Report — Users, Roles and Registration Approval

Finished December 2, 2026. **337 of 337 tests pass.** No database structure changed.

## Try it

```powershell
cd "D:\WebProjects\Baranggay Inhabitant Record Management System"
```

```powershell
.venv\Scripts\python.exe main.py
```

1. **Users & Roles → Accounts → Add user.** A temporary password appears once (use *Copy*). Sign out and sign in as that user: the app forces a new password.
2. As that Standard User, open **Inhabitants → Add resident**. It says the registration was sent for approval.
3. Sign in as the Administrator. **Registrations (1)** shows in the sidebar. Open it, *Review*, and approve or reject (a rejection needs remarks).
4. **Users & Roles → Roles and permissions:** tick a box, *Save changes*, enter your password. The change applies at once.
5. Select an account: *Change status*, *Unlock*, *Reset password*, *History*.

## What was built

| Area | Done |
|---|---|
| Accounts | Create, edit, change status, unlock, reset password, history. Accounts are never deleted |
| Roles | Permission matrix editor with a password check; the two permissions that keep the system manageable cannot be removed from the Administrator role |
| Approval queue | Reviewers see everyone's requests, oldest first, with a pending count beside the menu item; each request shows possible duplicate residents; approve creates the resident in one transaction; reject needs remarks |
| Submitters | A Standard User sees only their own requests and the decisions made on them |
| Safety | Live checks: a deactivated account, a password reset or a changed matrix stops an open session at the next action |

## Decisions I made — please check

| Decision | Change it if |
|---|---|
| New accounts get a **random temporary password**, shown once, handed over in person | You want the Administrator to type the first password |
| The Administrator's **password is asked again** for: reset password, role change, saving the permission matrix. Not asked for create, status change, unlock (those are audited) | You want it for more, or less |
| Nobody can change **their own** role or status, or reset their own password here | — |
| A reviewer cannot approve or reject **their own** submission | — |
| Approval **re-checks** duplicates and the one-head rule; if either now fails the reviewer rejects with remarks | You want a reviewer to be able to edit the request |
| Possible duplicates are found with **SQL** (same name and birth date, same surname and birth date, same first and last name). The "similar spelling" check is Phase 5 | — |
| The queue order is SQL (oldest first). Your own Queue data structure is wired in during Phase 5 | — |
| After a permission change, **actions** change immediately but **menu items** change at the person's next sign-in | You want menus to refresh live |
| The username cannot be changed after creation | — |

## Problems found by testing and fixed

- Selected rows lost their highlight after the list reloaded (accounts and registrations).
- Editing an account validated the unchangeable username, so any edit could fail.
- Test windows were never destroyed, so every later style change got slower (the suite took 8 minutes; it takes under 2 now).
- Unticked permission check boxes were almost invisible; they now have clear images in both themes.

## Not verified

- No one has clicked through the new screens on a real display, and Windows scaling of 125% or 150% was not tried.
- You are the only Administrator; with several Administrators, behaviour is covered by tests only.
- E-mail or other notification of new registrations does not exist; reviewers see the count beside the menu item.

## Next: Phase 5

Your own data structures and algorithms (Queue, Stack, Tree, Graph, hash table, sorting, searching, BFS/DFS, near-duplicate names), the Algorithm Insights screen, the Address Explorer tree, and demo data so the lists and charts have something to show.
