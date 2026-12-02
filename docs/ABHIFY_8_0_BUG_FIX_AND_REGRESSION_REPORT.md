# Abhify.AI 8.0.0: bug fixes and regression results (stabilization cycle)

| Item | Value |
|---|---|
| Date | 2026-12-01 |
| Version | No version change |
| Builds | No new builds |
| Commits | None |

## 1. Bugs found in this cycle

| ID | Severity | Platform | Bug | Since | Root cause | Fix | Proof |
|---|---|---|---|---|---|---|---|
| S1 | **High** | Web (standalone package, GitHub Pages demo) | **The offline cache never installed:** the service worker ended "redundant" | At least 7.2.1: every standalone Web package checked (7.2.1, 7.5.0-dev.1, 7.8.0-dev.1, 8.0.0) lacks `mock-data.js` while its `sw.js` lists it. The 7.2.1 offline reload was likely served from the browser's ordinary cache | `sw.js` cached the shell with `addAll`; one 404 (`mock-data.js`, deliberately left out of the Web package) rejected the whole install | `frontend/sw.js`: each file is cached separately. `OPTIONAL_SHELL = {mock-data.js}` may be missing; any other missing file still fails the install | `sw_check.py`: 8.0.0 release build → "redundant"; fixed build → "activated"; fixed build with a required file missing → "redundant". Test `test_service_worker_installs_without_desktop_only_files` |
| S2 | High (access) | Windows / Web at phone width | **7.4–8.0 pages not reachable from More** (Calendar, Focus, Goals & habits, Skills & jobs, Research, Abhi actions, overview, voice-first, image questions) | 7.4.0-dev.1 → 8.0.0 | New pages were added to the sidebar only; phones don't show the sidebar | `renderMore()`: "Plan & track" and "Abhi" groups | Test `test_phones_reach_every_sidebar_page_from_more`; screenshot `vp80b/360-more.png` |
| S3 | Low | Windows / Web | Navigation labels 10.5–10.9 px on small phones and the tablet rail | 7.0 | Media-query sizes | 11.5 px and 11 px | Viewport sweep: no longer flagged, no overflow |

## 2. Bugs fixed in the previous cycle (re-verified now)

| Bug | Re-verified by |
|---|---|
| Desktop sidebar Knowledge entry dead since 7.4.0-dev.1 | F (opens from the sidebar) + test |
| False "action done" answers | T + E |
| Android Auto ignored the selected provider; Auto chip and label refresh | T |
| Chat answers clipped on phones; nested lists | V (276/276 clean) + E |
| Home "New chat" shortcut | E |

## 3. Bugs not fixed, and why

| Item | Why not fixed |
|---|---|
| The default **user** name is "Abhi" (`database.DEFAULT_PREFS`, since 7.2.1), the same as the assistant's product identity "Abhi". The default assistant name is "Abhify" | Changing defaults changes existing behaviour: approval needed |
| Android sync quirk A5 (a synced `ai_mode` only takes effect after a restart) | Legacy server sync is hidden/off. Documented |
| Android Continue label A6 (may show the old model) | Rare. Documented |
| Service worker inside the full verification browser flow | Harness-specific: the same folder activates in the standalone check. Recorded as NOT VERIFIED in that flow |

## 4. Regression results (exact counts)

| Suite | Command | Result |
|---|---|---|
| Backend + JS harnesses | `PATH=<node>:$PATH backend/.venv/Scripts/python -m pytest -q -p no:cacheprovider backend/tests` | **1,156 passed, 0 failed, 3 skipped** |
| Android unit tests | `./gradlew --offline -q testDebugUnitTest --rerun lintDebug` (JAVA_HOME = JDK 17, ANDROID_USER_HOME unset) | **669 run, 0 failed, 4 skipped** (148 suites) |
| Android lint | (same) | **0 errors** (128 warnings, pre-existing kinds) |
| Functional verification | `scratchpad/verify80.py` | **Desktop 42/42**, Web 11/12 (the 12th: the service worker in that harness flow, see above) |
| Viewport sweep | `scratchpad/viewports80.py` | **276/276**: no overflow or clipping, 0 JS errors |
| Service-worker checks | `scratchpad/sw_check.py` | As in S1 |

**New tests:**
- `test_service_worker_installs_without_desktop_only_files`
- `test_phones_reach_every_sidebar_page_from_more`

No test was weakened or removed.

## 5. Kinds of testing performed

| Kind | Done |
|---|---|
| Unit / integration (pytest, JVM, JS harnesses) | Yes |
| Browser (headless Chrome, desktop app and standalone Web) | Yes |
| Windows Sandbox | **Not re-run**: it needs an installer, and new builds aren't allowed in this cycle. Last run: 8.0.0 build, 41/41 + 34/34 |
| Android emulator | **Not available** (no system image installed) |
| Physical Android phone / Windows laptop | **Not performed** |
