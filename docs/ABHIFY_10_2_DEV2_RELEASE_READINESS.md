# Abhify.AI 10.2.0-dev.2: readiness and test report (Performance and Stability, P1-P5)

Built 2026-12-29 on the build PC from `dev/10.2.0` (local commit 1f7644f plus uncommitted changes), after the owner's
physical PC and phone validation of 10.2.0-dev.1 and approval of P1-P5. Not committed, tagged, pushed or published.
**No database schema change (Windows 7, Android 17), no new Android permission, no new dependency, nothing sent online:
every measurement stays on the device.** 10.2.0-dev.1 and all earlier releases are untouched.

## What dev.2 changes

| Area | Change | Platforms |
|---|---|---|
| P1 Home | Drawn once at start-up (was three times). The 30 s connection check redraws only the status unless the connection was lost or came back. Cards reload at most once a minute when idle and at once after an action that changes them; loads never overlap; unchanged sections are not rebuilt. Order, customization and data unchanged | Windows (the Web Home redraws local data on every visit, as before) |
| P2 Wake word | The page checks the status every second while the wake word is on, a test runs or Settings is open (as before); every 15 s otherwise; one timer. The server's watchdog doesn't run while the wake word is off. No microphone use while off, no firewall change, nothing sent online | Windows; the phone was already event-driven (no change) |
| P3 Study | A return shows the page as left (view, course, lesson, scroll), no placeholders; a quiet refresh after 60 s or after a change replaces only what changed and never overwrites a page in use. Storage of progress, flashcards and scheduling unchanged; grading updates at once; offline unchanged | Windows, Web |
| P4 Hardware checks | GPU list, data-folder size, free space and packages are read in a worker thread, one read at a time, kept 60 s; an older result is returned at once (with its age) while a new one is read; `?fresh=1` measures again; missing `nvidia-smi` = no GPU. Model selection, loading and inference unchanged; read only | Windows |
| P5 Performance Center | Windows: start-up, page switches, Home/Study load, API response times, active model, preparation, first words, tokens/s, answer time, CPU/RAM/GPU/model memory, data-folder size, hardware age, history with Clear history. Web: browser-measurable values only. Android (AI models → In use): start-up, page drawing, answer speed, memory; CPU/GPU "Not available". Refresh on demand; local history only | all three |
| What's new | Lists the 10.2 changes on all three platforms; the Windows/Web card opens the Performance Center | all three |

## Measurements (throw-away data, headless Chrome on the build PC; before = 10.2.0-dev.1)

| Measure | dev.1 | dev.2 |
|---|---|---|
| Windows start-up requests | 60 | 30 |
| Requests idle on Home, 75 s (wake word off) | 102 | 19 |
| `/voice/wake` idle 75 s / with wake word on, 30 s | 75 / 31 | 5 / 30 |
| Server CPU idle on Home, 60 s (two runs) | 0.125 s, 0.094 s | 0.0 s, 0.0 s |
| Return to Study: requests / placeholders | 4 / 3 | 0 / 0 |
| 10 quick Study/Home switches: Study requests | 15 | 0 |
| Repeat `/system/diagnostics` / `/setup/recommendation` | 100 / about 97 ms | 43 / about 43 ms |
| Performance Center open (Windows / Web) | - | 76 / 87 ms |

Page main-thread time while idle varied more between runs than between versions: no improvement is claimed for it.
This PC has no NVIDIA GPU and a small data folder, so the event-loop stall P4 removes is small here; the tests simulate
a slow (0.4 s) hardware read and show other requests no longer wait for it. Details: `ABHIFY_10_2_PERF.md`.

## Results, kept apart by kind

### Automated tests (this PC, temporary data folders only)
| What | Result |
|---|---|
| Windows backend and Web: `pytest backend/tests` | **1,760 passed, 0 failed, 3 skipped**. Skipped: the opt-in live-Ollama test and installers not in this checkout |
| ...new in dev.2: `test_perf_102_dev2.py` (16) and `js/perf_harness.js` (27 checks) | hardware read once for 10 concurrent callers, cached 60 s, stale result at once with background refresh, `fresh`, missing `nvidia-smi`, event loop not blocked, `/preferences` answers during diagnostics, reading changes no file; `/system/perf-center` this computer only and without paths; wake watchdog only while on; adaptive polling; Home and Study rules; Performance Center sends nothing |
| Android: `testDebugUnitTest` + `lintDebug` | **990 tests, 0 failures, 4 skipped; lint 0 errors**; new `PerfCenter102Test` (4) |
| Android screens (Robolectric screenshots) | all pass (126 screenshots) |
| APK check vs 10.2.0-dev.1 | `problems: []`. Same package `ai.abhify.android` and signing certificate (`1d2d1fdb...`); **no permission added or removed**; versionCode 10020002. Optimized APK 30,765,427 bytes (dev.1: 30,752,175) |
| Method sizes | 178,974 methods; largest 16,264 units (limit 30,000) |
| Windows installer | `Abhify.AI-Setup-10.2.0-dev.2.exe`, 123 MB, sha256 `3be41738...`, not signed |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | listed before and after every build, check and measurement step: unchanged |

### Windows Sandbox (a clean, throw-away Windows; not a physical test)
| What | Result |
|---|---|
| Fresh install | **37/37 steps passed**, including diagnostics (`gpus=0`, recommended profile), the encrypted `--backup` copy, uninstall keeping data |
| Upgrade from 10.2.0-dev.1 | **45/45 steps passed**: conversation, setting, goal, event, document, project and memories kept; encrypted pre-upgrade copy made; privacy choices kept as before; remote tokens still can't read system pages (including `/system/diagnostics`) |
| Note | the first combined run's upgrade step could not start because the fresh-install Sandbox still held its results folder; the upgrade was run again on its own (same installer and command) and passed |

### Browser (headless Chrome on this PC; not a phone)
| Check | Result |
|---|---|
| Update from 10.2.0-dev.1's Web copy | ok (old cache dropped, new files served, opens offline, one host, no errors) |
| Layout (6 widths), agents, learning, media | all ok, no errors |
| Security headers and CSP (negative control) | ok; the injected inline script was caught |
| Performance Center in the released Web copy (with its CSP) | opens with no errors: start-up, page switch per page, Home loading, page load, files, page memory, history; Windows-only sections hidden; "Study loading: Not available" until measured |
| Study return and quick switching (Web) | 0 requests, 0 placeholders per return (see measurements) |

### Physical devices: **not done yet (the owner's step)**
| Device | Status |
|---|---|
| The owner's Windows PC | not tested |
| The owner's Android phone (APK) | not tested |

## What to test on the real PC and phone

1. Windows: install over 10.2.0-dev.1; settings, chats, model choice and data are kept.
2. Home: start the app; Home appears once without flicker. Leave it open a few minutes: it does not visibly redraw on
   its own; after you add a task or finish a chat, Home shows it when you come back.
3. Wake word off: nothing changes. Turn it on in Settings: "Hey Abhi" responds as quickly as in dev.1. Turn it off again.
4. Study: open a course lesson, scroll, go to Home and back: same lesson, same place, no loading placeholders. Grade a
   card: the count updates at once. Start a revision or mock interview, switch away and back: it is still there.
5. More → Performance: start-up, page times, response times and answer speed after one chat; "Hardware checked …"
   shows its age; Refresh measures again; Clear history empties the history.
6. System & data: diagnostics show "Hardware checked just now / N s ago".
7. Web: the same Study return; More → Performance shows only browser values; opens offline after one visit.
8. Phone: install the APK over 10.2.0-dev.1 (no uninstall). AI models → In use shows the Performance Center card;
   after a chat it shows answer speed; Clear history works. Wake word, music, chat and Study behave as in dev.1; no new
   permission is asked.
9. Backups, Restore preview and phone pairing work as in 10.1 and dev.1.

## Not in this candidate

Voice and speech (10.3) and UI/UX (10.4) follow the approved order.
