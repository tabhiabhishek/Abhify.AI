# Abhify.AI 9.2.0: Functional Test Results

Date: 2026-12-15. Source: branch `dev/9.1.0` with this audit's fixes (see the bugs report). All runs on the development PC with isolated, throw-away data unless marked **P** (physical).

## 1. Test suites (final runs, after the fixes)

| Suite | Result | Skipped (why) |
|---|---|---|
| Backend, Windows and Web logic (pytest, Node.js 22 for the JavaScript harnesses) | **1,327 passed, 0 failed** | 3: two need a live Ollama, one an old dev.2 installer |
| Android unit tests (Robolectric and pure Kotlin) | **774 passed, 0 failed** | 4: real provider, live feeds, cloud sign-in, semantic model download (need network, keys or downloads) |
| Android lint | **0 errors** | — |
| Android screen tests (every route and Settings category, dark and light, 360 dp; graph explorer) | **5 passed, 0 failed** (82 screens rendered; the new "Jump to" row seen under Assistant & voice). A first attempt crashed out of memory while other suites ran at the same time; rerun alone it passed | — |
| Music control (part of the Android unit tests) | **23 passed** (15 existing + 8 new) | — |
| Web/Windows page walk (headless Chrome): 27 pages incl. 7 Settings categories × light/dark × 390 px/1280 px = **108 views** | **0** elements outside the screen, **0** clipped texts, **0** undersized buttons, **0** overlaps, **0** JavaScript errors | — |
| Same rules on all platforms (shared case files) | Knowledge graph, firewall, adaptive task routing, actions, hub, research, skills, study, weather, wake forms: Python = JavaScript = Kotlin | — |

Earlier runs today that are **not** counted (see the bugs report, OBS-1): one without Node.js (JavaScript tests skipped), one under heavy memory load (4 failures, not reproduced), one that wrote into the real data folder (BUG-3, fixed).

## 2. Per-feature results

Legend as in the feature audit. "Workflow" = what the automated tests actually do.

| Feature | Workflow exercised | Persistence / failure / privacy checked | Result |
|---|---|---|---|
| Home and navigation | Every route opened; Tab/back stack; launcher lists every page | Last Settings category remembered | PASS |
| Chat | Send, stream, stop, continue, regenerate, edit-branch, private chat, feedback, citations | Saved and reloaded; private chat never saved; provider failure falls back | PASS (Web in-browser model: not run) |
| Adaptive AI | Question → category → suggested model (phone suggests, never switches by itself); Windows routing | Failed switch rolls back; same cases on Python and Kotlin | PASS |
| Model Hub, benchmark, CPU vs GPU | Benchmark record with temperature/thermal/emulator; GPU compare (2 runs per side, 10 % rule); Windows measured speeds shown as measured, catalog values as estimates | Saved and read back; estimates never shown as measurements | PARTIAL (real numbers need devices) |
| Model start guard | Interrupted start detected at next launch; GPU switched off for that model; blocked after 2; "Try starting again" | Marker survives restart | PARTIAL (real crash not reproduced) |
| Music control | Owner's sentence; allow/deny/revoke; signer change removes approval; several apps; unsupported controls; no access; play-from-search confirmed only when seen | Decisions survive restart; no song details saved or sent; not in backups | FAIL in 9.2.0-dev.1 on the phone → fixed in source, 23/23 |
| Knowledge graph | 21 shared cases: recorded links vs suggestions, search, kinds, dates, related-to, limit 60, confirm/hide/link/unlink, deleted items pruned | Corrections saved; hide/unlink never delete the items; Windows file not in backups; no sync | PASS |
| Memory and semantic search | Add/edit/confirm/expire; semantic and keyword search | Consent switch respected | PASS |
| Documents | Import, extract, OCR (Android), citations, library | Delete removes text and index | PASS |
| Study, MCQs, learning paths, career | Plans, lessons, quizzes, spaced repetition, resume, jobs | Progress saved | PASS |
| Projects, notes, tasks, AI tasks, goals, calendar (.ics), focus, routines | Create/edit/complete/delete; .ics import; Pomodoro; routine schedule | Saved and reloaded | PASS (Routines: not on Web by design) |
| Voice, wake word, transcription | Speech text handling, barge-in, wake forms, voice settings; transcription with a fake model | Voice data not saved | PARTIAL (no real microphone) |
| Privacy Firewall | Shared cases: private content stays local; only the current message may go online; uncertain → local; every outside request logged without content | Activity log has no prompt text | PASS |
| Online providers | Failover, cooldown, daily limit, ask-before-online | Keys never written to logs (log-redaction tests) | PARTIAL (no real provider called) |
| Settings | Every category; new "Jump to" row and "Open Music settings" | Saved per device | PASS |
| Backup and restore | Encrypted backup/restore; Drive policy; upgrade keeps data | Music decisions and graph corrections not in backups (by design) | PASS |
| Offline | Local answers, Web offline shell | — | PASS |
| Installation | Windows Sandbox fresh 34/34 and upgrade from 9.0.0 42/42 (at the 9.2.0-dev.1 build, installer unchanged since); Web cache upgrade; **P** phone update by USB kept data | — | PASS (Windows, Web); PARTIAL (Android tap-to-install refused, BUG-4) |

## 3. Regression tests added in this audit

| File | Covers |
|---|---|
| `android/.../MusicFix92Test.kt` (8) | Owner's sentence, open-and-play, YouTube ↔ YouTube Music, play-from-search confirmed/sent/opened, denied never started, plain "play" opens nothing, unapproved session still needs Allow, no-access case |
| `backend/tests/test_isolation_92.py` (2) | Tests always use a throw-away data folder; speed file and privacy log never point at the real folder |

## 4. Update: runs for the 9.2.0-dev.2 build (2026-12-15)

| Suite | Result | Note |
|---|---|---|
| Backend (pytest, Node.js 22) | **1,327 passed, 0 failed**, 3 skipped | Deliberately run **without** `ABHIFY_DATA_DIR`: the real data folder was byte-identical before and after (BUG-3 fix holds) |
| Android unit tests | **774 passed, 0 failed**, 4 skipped | Music: 15 + 8 = 23 pass |
| Android lint | 0 errors | — |
| Android screen tests | **5/5** (run alone) | The first run, after the other suites (1 h 53 min), had **1 failure** in `ScreensTest`. Its report was deleted by the clean APK build that followed, so the cause is unknown. Counted as an occurrence of OBS-1, not as a pass |
| Windows Sandbox | Fresh 34/34; upgrade from 9.0.0 42/42 | Installer `c2bb9e72…` |
| Web cache update (dev.1 → dev.2), offline, hosts | Pass | Headless Chrome |

No physical device test has been made with dev.2 yet.
