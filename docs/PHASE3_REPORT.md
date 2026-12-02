# Phase 3 Report — Address, Households and Residents

Finished December 1, 2026, while you were away. **294 of 294 tests pass.**

## Try it

After turning the PC on, MySQL should start by itself (its Windows service is set to Automatic). Then:

```powershell
cd "D:\WebProjects\Baranggay Inhabitant Record Management System"
```

```powershell
.venv\Scripts\python.exe main.py
```

1. **Address:** add a zone, rename it, delete it. Then try to delete a street that a household uses: it is refused.
2. **Households:** Register household, tick *Add the household head now*, save.
3. **Inhabitants:** add a member, edit it, transfer it to a second household.
4. **Households → Members:** select a member, *Set as head*.
5. Archive a resident, switch the list to *Archived records*, restore it, archive it again, then *Delete permanently*.
6. Select a record and open **History** to show the audit trail.

## What was built

| Area | Done |
|---|---|
| Address | Streets, zones and sitios: add, rename, real delete (blocked while in use) |
| Households | Register with or without a head, edit, members, change head, archive, restore, purge, history |
| Residents | Add, edit, transfer, archive, restore, purge, history |
| Lists | Search, zone / sex / archived filters, header sorting, 50 per page |
| Rules | Validation in the form, the service and the database; duplicate-person check; one head per household |
| Transactions | Household with head, member numbering, transfer and head change are all-or-nothing |
| Concurrency | Row locks; two users cannot get the same member number or both set a head; stale edits are refused |

No database structure changed, so your existing data and Administrator account stay as they are.

## Decisions I made without you — please check

| Decision | Change it if |
|---|---|
| A Standard User's new resident goes to the approval queue, but **the screen to approve it is Phase 4** | You need approval sooner |
| A household with pending registrations cannot be archived (so, until Phase 4, it stays active) | — |
| Archiving requires a reason | You want it optional |
| An archived head cannot be restored while the household has a new head; change the new head first | You prefer an automatic relationship change |
| A household can be deleted permanently only after all its member records are deleted or transferred | — |
| Date of birth is typed as `YYYY-MM-DD` (no calendar pop-up) | Encoders prefer a calendar |
| New household numbers are suggested as `HH-0001`, and can be overwritten | Your barangay uses another format |
| Lists search and sort in the database; your own algorithms arrive in Phase 5 as planned | — |

## Problems found by testing and fixed

- **Register household crashed:** the suggested number failed on a value the database returned as a decimal.
- **Drop-down arrows disappeared** after styling; they now have their own images in both themes.
- **The household form was too tall** for small or scaled screens; its head section now scrolls when needed.

## Not verified

- No one has clicked through these screens on a real display. Tests operate them through code, and I reviewed rendered images in light and dark.
- Windows 125% / 150% scaling was not tried.
- Performance with thousands of records was not measured (demo data comes with Phase 5).
- You cannot create a Standard User in the app yet (Phase 4), so you can only try the Administrator view by hand. The Standard User rules are covered by tests.

## Next: Phase 4

User management (create, deactivate, unlock, reset password), the permission matrix editor, and the registration approval queue.
