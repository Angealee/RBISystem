# Phase 9 Report — Verify and Polish

Finished December 2, 2026. **514 of 514 tests pass.** No database structure changed. Version stays 1.0.0 (these are fixes and checks).

## Try it

1. **Walk through every screen of the packaged program** (use a test database, never real data). The program reads the account from two environment variables, never from the command line:

   ```powershell
   $env:RBI_SMOKE_USER = "your_test_admin"
   $env:RBI_SMOKE_PASSWORD = "its password"
   .\dist\RBI-System-1.0.0\RBISystem\RBISystem.exe --smoke-test pictures
   ```

   It signs in, opens all ten pages in light and dark, opens the *Add resident* and *Register household* windows, checks a narrow window, saves a picture of each step in `pictures\` and writes `report.txt`. Exit code 0 means every step worked.
2. **Small screen.** Drag the application window down to 900 × 480: the header and sidebar shrink, the dashboard uses fewer columns, and tall forms scroll.
3. The full suite: `.venv\Scripts\python.exe -m pytest`.

## Results

| Check | Result |
|---|---|
| Known vulnerabilities in the installed libraries (`pip-audit`, run from a separate scratch environment) | **None found** |
| Many people at once | 9 sessions at the same time (3 administrators adding residents, 2 Standard Users filing registrations, a reviewer approving as they arrive, someone registering households, someone reading): no lost row, no duplicate, member numbers 1…N without gaps, one head per household, every change audited under a real user, no deadlock |
| Backups taken while 3 people keep writing | 5 backups, each internally consistent (every resident belongs to a household in the same file, member numbers complete): the "one moment in time" claim holds |
| Packaged program | Passed its self-check and the smoke test **inside the .exe** (24 steps), against a throwaway database |
| Small and scaled screens | Fixed (below) and tested at the sizes of a 1366 × 768 laptop at 125% and 150% |

## Problems found and fixed

- **Two backups in the same second overwrote each other** (the name had only whole seconds). Names now get `-2`, `-3` … so both files are kept. Found by the stress test.
- **Windows scaling.** A 1366 × 768 screen at 150% has only about 911 × 512 usable pixels, but the window opened 1180 × 740 and its header was cut off, and the *Add resident* form (555 px tall) ran off the bottom. Now:
  - the window opens no bigger than the screen and can shrink to **900 × 480**; below 1100 px the sidebar narrows and the header uses short labels (*‹ ›*, *Password*, *Dark*), with the full words in tooltips;
  - forms and sign-in cards **scroll** when taller than the screen, with the buttons always in view;
  - the dashboard uses 2 columns of figures and 1 of charts in a narrow window instead of a sideways scroll bar.
- Scroll bars and the pickers on a narrow page were checked in pictures, light and dark.

## Decisions I made — please check

| Decision | Change it if |
|---|---|
| The smoke test is **built into the program** (`--smoke-test`). It needs a valid account, changes no data, and ships in the release | You do not want a test mode in the program |
| In a narrow window the user's name is hidden from the header (it is in the tooltip of the role badge) | — |
| 900 × 480 is the smallest window. A 1280 × 720 screen at 150% (853 px wide) is still too small; that is a rare combination | You must support it |

## Not done

- **GitHub release.** The `gh` command-line tool is not installed here and I have no GitHub login, so I could not create the release. The zip is `dist\RBI-System-1.0.0.zip`; see the last section of this file for doing it by hand, or tell me to open GitHub in the browser pane and you sign in.
- I could not click through the packaged program with mouse and keyboard (the screen-control tool only controls installed applications). The built-in smoke test drives the real screens inside the program instead, which covers the same ground except real Windows mouse events and the native folder and file dialogs.

## Making the GitHub release by hand

1. Open https://github.com/Angealee/RBISystem/releases/new
2. Tag `v1.0.0`, target `main`, title *RBI System 1.0.0*.
3. Drag `dist\RBI-System-1.0.0.zip` (89 MB) into the files box. Check the zip first: it holds the two programs, the guides and `i.env.example`, and no `i.env` or backups.
4. Publish.
