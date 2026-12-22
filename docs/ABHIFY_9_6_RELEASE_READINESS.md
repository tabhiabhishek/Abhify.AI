# Abhify.AI 9.6.0: release readiness

**Date:** 2026-12-21 · **Build:** `release/Abhify.AI-9.6.0` (local, not published) · **Android:** versionCode `9060099`
**Baseline:** 9.3.0 (validated by the owner on the phone before this build). 9.3.0, 9.0.0 and every earlier release folder are untouched.

**Status: FINAL and VALIDATED.** On 2026-12-22 the owner validated 9.6.0 on the phone and the computer (physical validation, by the owner). Every automated check below passed as well.

## 1. What 9.6.0 contains
The approved 9.6 plan, steps dev.1 to dev.5 (see `CHANGELOG.md` and `ABHIFY_9_6_0_RELEASE_NOTES.md`):
- dev.1: correctness and safety fixes (expired memories, Hindi word matching, "remember that" checks, damaged-database copy).
- dev.2: personal context from earlier chats, goals and agenda (local only, one budget, a switch, labels); Hindi/Hinglish replies (D3).
- dev.3: memory checks on all platforms, corrections, "why it's useful", optional never-used review; Android Home cards you can hide and reorder with Next 7 days, Learning progress and Recently changed; the new Study course "Generative & Agentic AI Engineer" (asked for by the owner; inside Study only, the skills list used by Career is unchanged).
- dev.4: the last working model offered after a failed start (D4); Android memory-pressure handling, optional idle unload, interrupted AI tasks offered again; Windows read-only integrity check.
- dev.5: performance baselines (9.3.0 vs 9.6.0) and the Windows Storage page; Android Projects storage line.

## 2. Owner decisions applied
| | Decision | How |
|---|---|---|
| D1 | Commit 9.3.0, work on `dev/9.6.0` | 9.3.0 = `010da6f`; dev.1 = `d1c159d`, dev.2 = `67ef32e`. **dev.3 to 9.6.0 are not committed** (waiting for the owner's OK). |
| D2 | Earlier chats as context, on by default, local, shown, switchable | Done on all three platforms |
| D3 | Reply in the user's language | Hindi/Hinglish messages get a language note; English prompts unchanged |
| D4 | Offer the last working model | Android and Windows, one tap, never automatic |
| D5 | Schema v18 for phone tasks | **Not needed**: tasks already keep their state in `tasks.json`; schema stays v17 |
| D6 | Name it 9.6.0 | Done |
| D7 | Build only after the 9.3.0 phone test | The owner reported 9.3.0 passed on 2026-12-21 |

## 3. Checks (automated; output in `build/release-checks/9.6.0/`)
| Check | Result |
|---|---|
| Backend + Web tests (incl. Node runs of the Web modules and a syntax check of every Web file) | **1487 passed, 0 failed**, 3 skipped (two need a live Ollama by choice, one needs the dev.2 installer) |
| Android unit tests | **872, 0 failures** after fixing one outdated test pin (4 skipped as before) |
| Android lint | **0 errors** |
| Android screen tests | passed, 100 screenshots |
| Method sizes (ART safety) | largest method 16,230 code units (limit 30,000) |
| APK check vs 9.3.0 | same package and certificate, versionCode 9060099, **no permission added or removed**, all native libraries and kept classes present |
| Windows Sandbox fresh install | **34/34** |
| Windows Sandbox upgrade from 9.3.0 | **42/42** (memories kept) |
| Web update from 9.3.0 | passed: old cache dropped, new files served, opens offline, only its own host contacted, no errors |
| Web layout (360–1920 px, every tab) | passed: no overflow, no console errors or warnings |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | unchanged after every step |

Found and fixed during these checks: the Web app's service worker could have cached the new `/storage` API (now network-only); the dev.2 language rule had broken `app.js` in a development build (fixed in dev.3, now covered by a test). The first 9.6.0 Windows installer was built before the service-worker fix; it was moved, not deleted, to `dist/windows/9.6.0-build1`.

## 4. Performance (Windows, this PC, llama3.2 via Ollama, 5 runs each, medians; `build/perf/`)
| Measure | 9.3.0 | 9.6.0 | Limit |
|---|---|---|---|
| Context step before the model, 10 / 50 / 100 messages | 9.4 / 9.2 / 9.3 ms | 13.3 / 14.1 / 14.8 ms | +150 ms |
| First token, 10 / 50 / 100 messages | 0.26 / 0.28 / 0.29 s | 0.32 / 0.32 / 0.29 s | +150 ms |
| Prompt size at 100 messages | 7,271 chars | 7,738 chars | +15 % |
| Process memory | 146 MB | 146 MB | |

The benchmark question matches an earlier chat on purpose, so the +56 ms at 10 messages is the cost of the earlier-chat context when it applies. First-token times on this PC vary a lot between runs (0.26–1.46 s for the same prompt), which is why medians over several runs are used. **Phone timings were not measured on a phone** (only the unit-level checks above).

## 5. Privacy
- No new permission, service, dependency or download.
- All new personal context (earlier chats, Home topics, saved summary) goes into the on-device prompt only; tests check that it never reaches an online prompt on Android (`ChatPromptAssembler`, `validateOnline`), Windows (`stream_cloud`, guests) or the Web (in-browser AI only).
- Memory checks and corrections only suggest. Storage cleanups never touch the privacy activity log, a pending restore or recent chat files, and backups are deleted only one at a time after a confirmation.
- The integrity check is read-only.

## 6. Rollback
- Android: install the 9.3.0 APK over 9.6.0 (same package and key, same schema v17).
- Windows: install 9.3.0 over 9.6.0 (same schema v7); the data folder is kept.
- Web: serve the 9.3.0 `web/standalone` folder again.
- Source: 9.3.0 is commit `010da6f`; a byte-identical source backup is in `D:\Abhify_Backups\source-9.3.0-final-baseline-2026-12-21`.

## 7. Open items for the owner
1. ~~Physical check on the phone and the laptop~~: **done, passed (owner, 2026-12-22).**
2. ~~Commit dev.3 to 9.6.0 on `dev/9.6.0`~~: **committed locally after validation (owner's OK, 2026-12-22).** Nothing is pushed, tagged or published.
3. Optional: add the ~20 GenAI skill names (LangGraph, CrewAI, Pinecone, MCP…) to the Career skills list. You chose to keep them inside Study only.
4. `ABHIFY_UPDATE_HISTORY.md` still describes 9.0.0 (it wasn't updated for 9.3.0 either), so it isn't in this release's docs.
5. Stop here before 9.7, as the roadmap says.
