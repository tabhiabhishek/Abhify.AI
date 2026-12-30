# Abhify.AI 10.2.0-dev.1: readiness and test report (Performance and Stability, first build)

Built 2026-12-29 on the build PC from `dev/10.2.0` (local commit 1f7644f plus uncommitted changes), as the owner decided
on 2026-12-29: a physically tested 10.2 baseline before the next optimizations (P1-P5, planned for 10.2.0-dev.2).
Not committed, tagged, pushed or published. **No database schema change (Windows 7, Android 17), no new Android
permission, no new dependency, nothing new sent online.**

## What dev.1 changes

| Area | Change | Platforms |
|---|---|---|
| Page switching | Every page enters with a 0.12 s opacity fade, no movement (was a 0.34 s fade-and-rise). Home's sections no longer enter one after another. Chat messages, news cards and Home's cards play their entry animation once, when they first appear. Reduced motion (system setting): no animation. Rendering and data loading never wait for the fade | Windows, Web |
| Windows start-up | One shared TLS context (httpx's own default: certificate and host-name checks on, same CA bundle) for the app's HTTP clients and the Ollama clients, instead of one per client (about 150 ms of CPU each, which blocked the other requests) | Windows |
| Study review dates | Checked between 00:00 and 05:30 IST: the app already used the local date on all three platforms. Two tests that computed "today" in UTC were fixed; new tests pin 01:00 IST | tests only |
| What's new | Windows and Web list the speed changes. The phone keeps its 10.1 card (no phone change in this build) | Windows, Web |

Measurements (throw-away data, headless Chrome on the build PC; before = 10.1.0-dev.3): median tab switch Windows
354 -> 131 ms, Web 347 -> 126 ms; with a 4x slower CPU 379 -> 156 ms and 364 -> 146 ms; Home about 550 -> 130 ms;
slowest Windows start-up request about 2.2 s -> 0.2 s. Details: `ABHIFY_10_2_PERF.md`.

## Results, kept apart by kind

### Automated tests (this PC, temporary data folders only)
| What | Result |
|---|---|
| Windows backend and Web: `pytest backend/tests` | **1,742 passed, 0 failed, 5 skipped** on the final version. Skipped: two opt-in live-Ollama tests, and three that need installers inside the source folder |
| ...new in 10.2: `test_net_tls_102.py`, `test_page_fade_102.py`, `test_review_dates_102.py` | the shared TLS context verifies certificates and host names, is built once and is used by every client; the fade is 120 ms, opacity only, reduced motion intact, entry animations once; review dates at 01:00 IST on Windows and Web |
| Android: `testDebugUnitTest` + `lintDebug` | **986 tests, 0 failures, 4 skipped; lint 0 errors** |
| Android screens (Robolectric screenshots) | all pass |
| APK check vs 10.1.0-dev.3 | `problems: []`. Same package `ai.abhify.android` and signing certificate (`1d2d1fdb...`); **no permission added or removed**; versionCode 10020001. Optimized APK 30,752,175 bytes (dev.3: 30,752,187) |
| Method sizes | 178,880 methods; largest 16,262 units (limit 30,000) |
| Windows installer | `Abhify.AI-Setup-10.2.0-dev.1.exe`, 123 MB, sha256 `42841098...`, not signed |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | listed before and after every build and check step: unchanged |

### Windows Sandbox (a clean, throw-away Windows; not a physical test)
| What | Result |
|---|---|
| Fresh install | **37/37 steps passed**, including the encrypted `--backup` copy |
| Upgrade from 10.1.0-dev.3 | **45/45 steps passed**; data kept; encrypted pre-upgrade copy made; privacy choices kept as before |

### Browser (headless Chrome on this PC; not a phone)
| Check | Result |
|---|---|
| Update from 10.1.0-dev.3's Web copy | ok (old cache dropped, new files served, opens offline, one host, no errors) |
| Layout (6 widths), agents, learning, media | all ok, no errors |
| Security headers and CSP (negative control) | ok; the injected inline script was caught |

### Physical devices: **not done yet (the owner's step)**
| Device | Status |
|---|---|
| The owner's Windows PC | not tested |
| The owner's Android phone (APK) | not tested |

## What to test on the real PC and phone

1. Windows: install over 10.1.0-dev.3. Start the app: Home should appear quickly, without the earlier wait of a second or two.
2. Switch between Home, Chat, Study, News and More several times: each page should appear almost at once with a
   short fade and no sliding; chat messages should not slide in again when you return to Chat.
3. With Windows "Animation effects" off (Settings > Accessibility > Visual effects), pages appear instantly.
4. Web: open the Web copy; the same quick switching; it still opens offline after one visit.
5. Study: review cards due today show and can be graded (any time of day, including after midnight).
6. Phone: install the APK over 10.1.0-dev.3; it should behave exactly like dev.3 (only the version changed).
7. Backups, Restore preview and phone pairing work as in 10.1.

## Not in this candidate

P1-P5 (Home refetch and redraw on connection checks, adaptive wake-word polling, Study page state, background hardware
checks, Performance Center): approved for 10.2.0-dev.2 after this build is validated. Voice (10.3) and UI/UX (10.4)
later.
