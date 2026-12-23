# Abhify.AI 9.8.0: release readiness

**Status: FINAL, validated by the owner on the phone and the computer (2026-12-23).** On 2026-12-23 the owner recorded 9.7.0 as validated and approved building 9.8.0. 9.8.0 was built as a local release in `release/Abhify.AI-9.8.0` (not published), signed with the same development key as 9.7.0. Every automated check below passed, and the owner then validated it on the phone and the computer.

## 1. What 9.8.0 contains
- **dev.1** (`fa4ea01`): the shared Learning & Career rules (review scheduler with migration, Due today queue, forecast, statistics, job gap → module, dashboard series) and the phone Home learning-card fix.
- **dev.2** (`013292c`): four-button review, one Due today list of at most 50 a day, statistics and the review reminder (off by default) on all three platforms.
- **dev.3** (`166e624`): practice interviews on a course or module, with 61 written GenAI questions and answer outlines, and history per course.
- **dev.4** (`b31ecf4`): "What do I still need for this job?" with Learn / Practise / Plan for every gap. On the phone it uses Career's existing saved job descriptions (a second saved-jobs list was not added).
- **dev.5** (`982db62`): the Learning progress page with charts on all three platforms.

## 2. Owner decisions applied
- **D1–D10 as recommended (2026-12-22), with D1 changed by the owner ("begin 9.8"):** 9.8 started before 9.7.0 was validated; 9.7.0 was validated on 2026-12-23, before this build.
  - D2: one four-button scheduler with migration; D3: Studio decks join the Due today count on the phone; D4: at most 50 reviews a day.
  - D5: about 60 written GenAI questions with answer outlines (61 written).
  - D6: the job check uses My skills first, the résumé only when chosen.
  - D7: built-in SVG and Compose Canvas charts; D8: Web voice unchanged; D9: reminders off by default; D10: the name 9.8.0.
- **Accepted with dev.2:** a new card answered Good comes back in 1 day (was 3); cards are no longer retired after 5 right answers.

## 3. Checks (automated; output in `build/release-checks/9.8.0/`)
| Check | Result |
|---|---|
| Backend + Web tests (incl. Node runs of the Web modules and the 82 shared learning cases) | **1550 passed, 0 failed**, 3 skipped (as before) |
| Android unit tests | **927, 0 failures** (4 skipped as before) |
| Android lint | **0 errors** |
| Android screen tests | passed, 102 screenshots |
| Method sizes (ART safety) | largest method 16,230 code units (limit 30,000) |
| APK check vs 9.7.0 | same package and certificate, versionCode 9080099, **no permission added or removed**, all native libraries and kept classes present |
| Windows Sandbox fresh install | **34/34** |
| Windows Sandbox upgrade from 9.7.0 | **42/42** (memories kept) |
| Web update from 9.7.0 | passed: old cache dropped, new files served, opens offline, only its own host contacted, no errors |
| Web layout (360–1920 px, every tab) | passed: no overflow, no console errors |
| Web Agents page (390 and 1366 px) | passed, as in 9.7.0 |
| Web Learning & Career (new `web_learning_check.py`, 390 and 1366 px) | passed: Due today with four buttons, the reminder off, a course practice interview starting at once, the job check linking RAG to the GenAI course's RAG module, the Progress page with its chart summaries; no overflow, no errors, one host |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | unchanged after every step |

**Found and fixed before the build** (by looking at the browser-check screenshots, 2026-12-23): job-check gap rows overflowing at phone width, charts stretching on wide screens, and the interview header repeating the module name.

## 4. Performance
**Windows (this PC, llama3.2 via Ollama, throw-away data, 3 runs each alternating, medians; `build/perf/windows-9.7.0-final-r*` vs `windows-9.8.0-r*`; the 9.7.0 source is a scratch copy of the verified backup):**

| Measure | 9.7.0 | 9.8.0 | Change |
|---|---|---|---|
| Start-up | 4.22 s | 4.20 s | 0 % |
| Context step before the model, 10 / 50 / 100 messages | 15.4 / 14.9 / 17.3 ms | 14.2 / 14.8 / 16.6 ms | −8 / −1 / −4 % |
| First token, 10 / 50 / 100 messages | 0.317 / 0.319 / 0.326 s | 0.305 / 0.329 / 0.336 s | −4 / +3 / +3 % |
| Prompt size, 10 / 100 messages | 6,492 / 7,738 chars | 6,492 / 7,738 chars | 0 % |
| Process memory | 148.2 MB | 147.4 MB | −1 % |

`compare.py` found **no regressions**. The chat prompt is unchanged; the differences are within this PC's run-to-run variation.

**Progress page speed:** the Windows test builds it with a full 5,000-entry review log well inside its limit; the plan's 300 ms target on the phone is measured on the device only.

**Phone: not measured yet.** The owner can run **Speed check** (Model Hub → In use) on 9.8.0; it compares with the 9.6.0 baseline when the model and settings match. 9.8 adds nothing to the chat path. Emulator numbers are never used as phone numbers.

## 5. Privacy
- No new permission, service, dependency or download.
- **No database change:** additive fields in the existing Study files; a damaged file is kept aside, as before.
- **Nothing new leaves the device:** reviews, interview questions, the job check and the charts are computed locally. A pasted résumé is used for one check only and never stored (a test checks that no file contains it).
- **Reminders are off by default.** The Web reminder shows only inside the open app.

## 6. Rollback
- Android: install the 9.7.0 APK over 9.8.0 (same package and key, same database schema; the new Study fields are ignored by 9.7.0).
- Windows: install 9.7.0 over 9.8.0 (same schema); the data folder is kept.
- Web: serve the 9.7.0 `web/standalone` folder again.
- Source: 9.7.0 is commit `9ae0521`; a source backup is in `D:\Abhify_Backups\source-9.7.0-built-2026-12-22`.

## 7. Open items for the owner
1. ~~OK to build 9.8.0~~: **built (owner's OK, 2026-12-23)**; all checks above passed.
2. ~~Physical check on the phone and the laptop~~: **validated by the owner (2026-12-23).**
3. ~~Commit the release locally~~: **committed locally on `dev/9.8.0` with the owner's OK (2026-12-23).**
4. `packaging/release/` is ignored by git, so the release tools (including the new `web_learning_check.py`) are not committed. Decide whether to track them.
5. Stop after 9.8.0, before 9.9, as the roadmap says.
