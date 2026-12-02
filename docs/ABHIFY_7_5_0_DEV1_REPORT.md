# Abhify.AI 7.5.0-dev.1: Personal Intelligence Hub report

**Abhi — Personal AI Assistant, powered by Abhify.AI.** Date: 2026-11-27. Branch `release/7.0.0` at `f833603`. All 7.3.x, 7.4 and 7.5 work is **uncommitted**, as you decided (D5).

**Evidence labels**
- **[auto]** automated tests;
- **[sim]** simulated (headless browser, JVM);
- **[sandbox]** Windows Sandbox;
- **[bench]** measured on the dev PC.

Nothing in this report is a physical-device result.

---

## 1. Executive summary

7.5 Personal Intelligence Hub is built on Windows, Web and Android, following your approved scope ([spec](ABHIFY_7_5_INTELLIGENCE_HUB_SPEC.md)):
- D1: Today with Abhi at the top of Home.
- D2: goal memories in the briefing, only with the memories permission.
- D3: local-model narration deferred.
- D4: habits without reminders.
- D5: no commit first.

| Area | Result |
|---|---|
| Today with Abhi (Home) | Done on all 3. It sits between the Ask box and the existing cards; every existing card is unchanged and in the same order |
| Goals | Done on all 3: milestones, progress, read-only links, done/archive/delete, goal from a memory |
| Habits | Done on all 3: daily, chosen weekdays or N a week; check-ins with a 7-day correction window; streaks; 7- and 30-day completion |
| Briefing | Extended on Windows and Android (existing sections kept, new ones appended). The Web app gets its first briefing |
| Tests | Backend 1109 passed / 0 failed / 3 skipped; Android 638 / 0 / 4, lint 0 errors; Web harnesses pass; browser E2E passes (desktop + Web); Sandbox 38/38 (upgrade from 7.2.1) + 31/31 (fresh) |
| Stop | **Waiting for your approval.** Nothing is committed, tagged, pushed or published |

## 2. Implemented features

1. **Today with Abhi.** Four cards:
   - **Agenda:** today's imported events in local time.
   - **Focus:** today and the last 7 days.
   - **Goals:** the three nearest by target date, with progress bars.
   - **Habits:** today's habits, each with a one-tap check-in button that announces its state.

   Empty cards link to the feature instead.
2. **Goals & habits page.**
   - Windows/Web: sidebar → Goals (after Focus), plus Ctrl+K "Goals & habits" and "Habits (check in)".
   - Android: More → Goals & habits (after Focus).
   - Goals have milestones (a tick updates progress), a target date, an optional "why", one read-only link, and "From a memory…".
   - Habits show the last 8 days as toggles, with streak, best streak, completion and archive.
3. **Briefing sections.** Today's agenda, Focus, Goals, Habits, Study (unfinished courses, most recently active first) and From your memories (only with `assistant.memories.local`).
   - Android lines can be skipped like other briefing lines.
4. **Shared rules.** `hub_core` is identical in Python, JS and Kotlin. It is checked against `hub_cases.json`: 8 habit cases, 5 check-in window cases, 7 progress cases, 1 agenda case with 10 events covering offsets, floating and all-day times, and 3 briefing cases.

## 3. Architecture changes

All additive, following the 7.4 pattern: a pure shared core plus a per-platform store and UI.
- **Windows:**
  - new `backend/hub_core.py` and `backend/hub.py`;
  - 13 new local-only routes;
  - `/briefing` gained an optional `offset` and an appending wrapper. Its record logic is unchanged and moved into `_briefing_records`.
- **Web:** new `frontend/hub-core.js` and `frontend/hub-ui.js`, loaded on first use. They reuse the 7.4 local stores read-only.
- **Android:**
  - new `hub/HubCore.kt`, `hub/HubStore.kt` and `ui/HubScreens.kt`;
  - `Route.GOALS` appended;
  - `vm.personalHub`: the name `hub` already belonged to the workspace hub, which is untouched;
  - `StudyService.hubCourses()` added (read-only);
  - `BrainState.makeBriefing` appends the sections, and falls back to the unchanged briefing on any error.
- **No database schema change, no new dependency, no new Android permission, no network call.**

## 4. Windows results

- **Backend tests [auto]:** 1109 passed, 0 failed, 3 skipped (265.9 s).
- **New suites:** `test_hub_75.py` (32) and `test_hub_js_75.py` (7).
- **Browser E2E, desktop [sim]:**
  - sidebar order `tasks, calendar, focus, goals, projects, …`;
  - Home order hero → hub → existing cards;
  - empty states, calendar import, goal with 3 milestones (tick gives 33 %), daily and weekly habits, and check-ins on the page and on Home;
  - the briefing kept "Saved news" first and then appended Today's agenda, Goals and Habits;
  - Ctrl+K shows both entries, and Focus still opens;
  - 0 JS errors and 0 browser requests leaving 127.0.0.1;
  - no overflow at 390 px (dark).
- **Windows Sandbox [sandbox]:** build 2: upgrade from 7.2.1 **38/38** (39 s; memories kept; new steps `hub_goals_and_habits` and `backup_includes_goals_habits` pass) and fresh install **31/31**. Build 1 also passed 38/38 + 31/31 but was superseded (section 11).

## 5. Android results

- **[auto]:** 638 tests, 0 failures, 4 skipped (the same skips as before); lint 0 errors (125 warnings, 17 hints, all pre-existing types).
- **New suites:** `HubCore75Test` (7, shared cases) and `Hub75Test` (6: store, check-in window, restart, corrupt file kept aside, backups, briefing extension, wiring).
- **Updated:** the 7.4 `Productivity74Test.wiringIsAdditive` route-list pin now names the exact new list `…CALENDAR, FOCUS, GOALS }`. It is still an exact check, and it now covers the new route too.
- **APK:** version 7.5.0-dev.1 / 7050001.

## 6. Web results

- **Shared rules [auto]:** `hub_harness.js` passes 26/26 in the default, New York and Kolkata time zones.
- **Local store [auto]:** `hub_local_harness.js` passes 28/28 (default and Auckland). It covers goals, habits, the check-in window, Today, the briefing, the memories permission, nothing written while building, and 0 network or backend calls.
- **Browser E2E, Web build [sim]:**
  - the same flows as desktop, from this browser's storage;
  - the Web briefing shows Agenda, Goals, Habits and Study (from a stored course);
  - 0 JS errors, 0 external requests, no overflow at 390 px (light);
  - stored keys `abhify.goals.v1` and `abhify.habits.v1`.

## 7. Database changes

None:
- Windows SQLite v7, Android ChatDb v17 and Web IndexedDB v1 are unchanged.
- New files: `data/goals.json` and `data/habits.json` (Windows); `goals.json` and `habits.json` in app files (Android); localStorage `abhify.goals.v1` and `abhify.habits.v1` (Web). Each has `{"schema": 1, ...}`.

## 8. Migration and recovery results

- **Missing files** read as empty lists. An upgrade needs no migration.
- **Atomic writes:**
  - Windows: temp file + replace;
  - Android: temp file + rename.
- **Damaged files** are renamed `*.corrupt-<ts>.json` and never overwritten [auto, all 3].
- **Backups** include the new files on Windows and Android [auto; Sandbox 38/38 + 31/31]. Restoring a 7.4 backup gives empty goals and habits.
- **Restarts:** a new store reads the saved data back [auto, Android].

## 9. Privacy and security findings

- **No new outbound path.** The Web hub has no `fetch`, a test guards this, and E2E saw 0 external requests.
- **Memories in the briefing** are read only when `assistant.memories.local` is granted, checked on every request [auto, all 3].
- **The Assistant chat does not read goals or habits in 7.5**, so no consent cell was added.
- **Building is read-only:** Home and briefings write nothing [auto: Windows file listing, Web storage snapshot].
- **Risks added:** R-25 (habits are health-adjacent), R-26 (Home visible on a shared screen; a "hide details" switch was not built) and R-27 (time-zone changes). The access matrix has a 7.5 section.
- **Defects found and fixed during the cycle:**
  - Android name clash: `vm.hub` already existed. Caught at compile time, renamed, and a test guards it.
  - Spec text corrected to match what was built: the Assistant does not read goals and habits; there is no "delete everything" flow for them; the "hide details" switch was not built.

## 10. Test counts

| Suite | Result |
|---|---|
| Backend (pytest) | 1109 passed, 0 failed, 3 skipped (265.9 s) |
| of which 7.5 | `test_hub_75.py` 32, `test_hub_js_75.py` 7 |
| Android JVM | 638 run, 0 failures, 4 skipped |
| Android lint | 0 errors |
| Web harnesses | hub 26/26 ×3 time zones, local 28/28 ×2 |
| Browser E2E | desktop + Web: all checks pass (section 4/6) |
| Sandbox | build 2: upgrade from 7.2.1 **38/38** (39 s; memories kept; new steps `hub_goals_and_habits` and `backup_includes_goals_habits` pass) and fresh install **31/31**. Build 1 also passed 38/38 + 31/31 but was superseded (section 11) |

## 11. Failed or skipped tests

- **No failures in the final runs.**
- **Earlier failures in this cycle, all fixed:**
  1. Two documentation gates: the changelog entry was added after the run started, and the new routes were missing from the complete documentation. Both were added.
  2. The 7.4 Android route pin (section 5).
- **Skips (unchanged from 7.4):** 3 backend tests (opt-in) and 4 Android tests.
- **Packaging defect found and fixed: Windows build 1 superseded.**
  - My first installer was built with `--site-packages-from backend/.venv`, not the hash-locked `requirements.lock` that 7.4 used.
  - That bundled packages outside the lock (`langchain_community`, `langchain_classic`, `sqlalchemy`, `httpx_sse`, `ormsgpack`, …) and the yanked `av 18.1.0`. There were 21,103 files against 15,501 in 7.4.
  - It passed the Sandbox, but I rebuilt from the lock as **build 2**: `av 18.1.1`, 15,505 files, and the Sandbox was re-run.
  - Build 1 was renamed `release/Abhify.AI-7.5.0-dev.1-build1-SUPERSEDED/`, with a `SUPERSEDED.txt` note. Nothing was deleted.

## 12. Performance benchmarks [bench]

Data set: 2,000 events (10 % repeating), 50 goals and 30 habits × 365 days (8,764 check-ins); `goals.json` 26 KB, `habits.json` 127 KB.

| Measure | Result (min / avg) |
|---|---|
| Windows `today_summary` (reads files and computes) | 46 / 55 ms |
| Windows reading the inputs | 10 / 11 ms |
| Briefing sections, Python / JS | 35 / 36 ms · 19 / 30 ms |
| Agenda over 2,000 events, Python / JS | 29 / 29 ms · 11 / 11 ms |
| Habit stats, 30 habits × 365 days | 6 ms |
| Python and JS produce the same sections | yes |

Android timing on a phone was not measured; it is part of the physical checklist.

## 13. Accessibility results

- **Labels [sim]:** 0 unlabelled controls in Goals & habits and in Today with Abhi (desktop and Web), and the dialog has the name "Goals and habits".
- **Announced state:**
  - Check-in buttons carry `aria-pressed` and a label such as "Run, done today".
  - Progress bars have `role=progressbar` with a value and name; Android uses `stateDescription` "N percent".
  - Day toggles announce the weekday, the date and "done/not done".
- **Text, not colour:** progress is always shown as text too.
- **Layout:** no horizontal overflow at 390 px on desktop or Web.
- **TalkBack:** not tested on a device.

## 14. Physical-device validation

**Not performed** (no phone or second PC available to me). Checklist:

| # | Device | Check |
|---|---|---|
| H1 | Laptop | Install over 7.4.0-dev.1 or 7.2.1; existing data kept; Home shows Today with Abhi above the usual cards |
| H2 | Laptop | Import your real `.ics`; today's events show at the right local times on Home and in the briefing |
| H3 | Laptop | Add a goal with milestones; tick one; progress updates on Home and in the briefing |
| H4 | Laptop | Add a daily and a weekly habit; check in on Home; correct yesterday on the page; streaks look right the next day |
| H5 | Laptop | With the memories permission on, a "goal" memory appears under From your memories; turn it off and it disappears |
| H6 | Laptop | Create a backup; `goals.json` and `habits.json` are inside |
| H7 | Phone | Install the APK over 7.4.0-dev.1 (same certificate); data kept; Home shows Today with Abhi |
| H8 | Phone | More → Goals & habits: add, tick, check in, archive, delete; TalkBack reads the check-in state |
| H9 | Phone | Briefing (Home → Today → Briefing) shows the new sections after the existing ones; skip one line |
| H10 | Browser (Web app) | Goals, habits and the Web briefing work offline after one load |
| H11 | All | The 7.4 checks P1–P13 in `ABHIFY_7_4_0_DEV1_REPORT.md` are still pending |

## 15. Package paths

`release/Abhify.AI-7.5.0-dev.1/` (new folder; nothing was overwritten):

- `android/Abhify.AI-7.5.0-dev.1-debug.apk`
- `windows/installer/Abhify.AI-7.5.0-dev.1-Setup.exe` (from `dist/windows/7.5.0-dev.1-build2`), plus INSTALL.html and RELEASE_NOTES.md
- `windows/portable/Abhify.AI-7.5.0-dev.1-Portable.zip` (and the unzipped folder)
- `web/standalone/` (47 files, `abhify-platform=web`)
- `manifests/release-manifest.json`, `*/SHA256SUMS.txt`, `docs/`
- **Superseded, kept:** `release/Abhify.AI-7.5.0-dev.1-build1-SUPERSEDED/` and `dist/windows/7.5.0-dev.1/` (see section 11). Do not use them.

## 16. File sizes and SHA-256

| File | Bytes | SHA-256 |
|---|---|---|
| APK | 84,318,570 | `4e3fe232e2b4cf7484d9f37626d9773ab89a0ab153aa21749fa37dc2e635b239` |
| Installer (build 2) | 128,510,906 | `8e177894c6966646f99347f3bdd7be5c30c8e3b58af7ef758c22ab996b96a383` |
| Portable zip | 218,425,135 | `9f2547400b5c506b6869a927e8c49d94f9e62ceb81a86834c23578b55ccc8731` (15,505 files) |
| Web standalone | 47 files | per file in `web/SHA256SUMS.txt` |

## 17. Signing status

- **APK:** development (debug) certificate `1d2d1fdb…6246f`, the same as all 7.x builds, so it upgrades in place. It is **not production-signed**.
- **Windows installer:** not Authenticode-signed.
- No keys were created, requested or stored.

## 18. Known issues

1. Home shows goal and habit titles; there is no "hide details" switch yet (R-26).
2. The agenda uses each event's own offset at its start time. A repeating event that crosses a daylight-saving change in its own zone may show one hour off on the other side. This is the same limitation as 7.4's offsets.
3. On Windows and Android, Study streaks on Home count per-course activity days; Windows ignores wrong-answer dates in that count while Android includes them. This can differ slightly from the course dashboard.
4. The Web Study section lists only custom courses that carry their own outline. Built-in track courses keep their outline in app files, which the Hub doesn't load.
5. There are no habit reminders, by your decision (D4).

## 19. Deferred features

- **Local-model narration of the briefing** (D3).
- **Habit reminders** (D4).
- **A "hide details" switch for Home** (R-26).
- **The Assistant chat reading goals and habits.** This would use `assistant.records.local` and needs your approval.
- **7.6–8.0** are not started: Learning & Career, Knowledge & Research, Agents, Multimodal, Personal AI OS.
- **The older "Quality and trust" proposal** is kept on file and not scheduled.

## 20. Stable-baseline protection

- 7.2.1 is untouched: tag `v7.2.1`, `release/Abhify.AI-7.2.1`, the GitHub release and Pages.
- No existing release, installer, APK, backup, model or user data was modified or deleted. The `release/Abhify.AI-7.4.0-dev.1` folder is unchanged.
- **Existing behaviour is unchanged:**
  - Existing Home cards, briefing sections and the desktop "Not available offline" message all remain.
  - Navigation is additive only.
  - The Android workspace `hub` is untouched.

## 21. Git state

- Branch `release/7.0.0`, HEAD `f833603`.
- All 7.3.x, 7.4 and 7.5 work is uncommitted (your decision D5): 131 changed or new paths (`git status --porcelain`), LF line endings throughout (0 CRLF).
- Nothing was committed, tagged, pushed, merged or published.

## 22. Recommended next steps

1. Run the physical checklist (section 14) with `release/Abhify.AI-7.5.0-dev.1`, together with the pending 7.4 checks.
2. Approve a commit plan: reviewable commits for 7.3.x, 7.4 and 7.5, plus an optional local tag. Pushing is a separate approval.
3. Decide on the small 7.5 follow-ups: the "hide details" switch, habit reminders, and letting the Assistant read goals and habits.
4. Approve the scoping of **7.6 Learning & Career Intelligence** as its own release.
