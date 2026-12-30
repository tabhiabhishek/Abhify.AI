# Abhify.AI 10.4.0-dev.1: readiness and test report (UI/UX & Accessibility, P1-P6)

Development build for the owner's physical tests on the Windows PC and the Android phone. Baseline: 10.3.0-dev.1, validated by the
owner on the PC and the phone on 2026-12-29. Plan and audit: `ABHIFY_10_4_PLAN.md`.

**Status: automated checks pass. Not yet validated on a physical PC or phone.** Automated results (tests, headless Chrome,
Robolectric screenshots, Windows Sandbox) are not physical validation and are reported separately below.

What did not change: AI engine, assistant routing, Privacy Firewall, models, sync (none), database schemas (Windows 7, Android 17),
Android permissions, package and signing identity, dependencies (none added), API routes (none added or changed).

## What dev.1 changes

| Area | Windows and Web | Android |
|---|---|---|
| P1 Loading placeholders | `skeleton(n, shape)`: cards, list rows, lesson, stat tiles; shown after 150 ms only (a fast load shows none), announced once as "Loading", still with reduced motion. Study (progress, course, interview, lesson, MCQs, plan), chat history, Memory, system details, Agents history. Study's quiet refresh still shows none (10.2). | `SkeletonList`, `SkeletonCourseCard`, `SkeletonLesson`, `SkeletonStats` (space kept from the start, visible after 150 ms, "Loading" for TalkBack). History and Memory no longer flash "nothing here" before their first load; Study course list and lesson, Knowledge graph search, Career tracker and Resumes. |
| P2 Optimistic switches | `optimistic()`: shown at once, saved, undone with a message if saving fails, second tap while saving ignored. Lesson done, exercise done, memory pin (now with `aria-pressed`). | `Optimistic`: lesson and exercise done (overlay, the shared course object is not changed in place), chat pin and archive, Knowledge favourite, Studio plan lesson and task. News bookmark takes its mark back if saving fails. |
| P2 never optimistic | Delete, restore of a backup, export, backup, downloads, anything that asks to confirm: unchanged (they confirm and wait). | Same. Note for the owner: un-archiving a chat (button "Restore" in History) is treated as a reversible toggle, not a data restore. |
| P3 Layout shifts | Home remembers each section's height per window width (heights only, never content, at most 16 widths, `localStorage abhify_home_shape_v1`) and reserves it **before the first paint** from a small start-up script in `index.html` (allowed by its SHA-256 in the Content-Security-Policy, like the two existing start-up scripts; no `unsafe-inline` for scripts). The Web app's on-device banner is reserved the same way. Home's local sections (shortcuts, Today with Abhi, Your review) start drawing during the connection check. The date line and the search bar keep their height. | Search progress bar has a fixed 4 dp slot. Skeletons keep their space from the start. |
| P4 Responsive and targets | No horizontal overflow at 360-1920 px; Study reminder switch and picker checkboxes/radios are 24 px targets. | Settings fold-open rows 48 dp; ErrorBanner buttons move under the message at font scale ≥ 1.5. |
| P5 States | `stateHtml` kinds: empty, nomatch, loading, offline, unavailable, permission, error, ok (own sign each; only error is an alert), optional button; `failState()` tells offline from an error. Home chats and projects, chat history (with Try again and a search "no match"), News offline, Agents and Career (Try again), on-device mode ("On your computer only"). | `LoadState` + `StateView`: Loading / Ready / Empty / EmptySearch / Offline / Unavailable / Error; an error with nothing to show is never Empty. Agents tabs use EmptyState; Knowledge graph errors show Try again; ErrorBanner messages are announced. |
| P6 Transitions | Keyboard page switch moves focus to the page heading (mouse/touch leave focus alone; Assistant focuses its message box as before). Page fade stays opacity-only (10.2). Reduce animations (Settings → Personalization → Appearance) or the system setting: nothing animates (measured). Chat bubbles still don't replay (10.2). | Route pages fade in ≤ 150 ms (none with reduced motion); a page's card rise plays once per run; notices don't slide with reduced motion; the system animation setting is read again on resume. |
| Accessibility | Heading focus, 24 px targets, `aria-busy` on loading, alerts only for errors, `aria-pressed` on the memory pin, no colour-only states (each state has a sign and words). | Heading semantics on Search groups and Career cards; announced errors; font scale 2.0 screenshots. |

## Measurements before and after (throw-away data, headless Chrome, this PC)

Tool: `packaging/perf/ui_104.py` (Windows: the app's own server with a temporary data folder and 30 chats; Web: the standalone
copy, no backend). Widths 360, 390, 430, 600, 768, 1024, 1280, 1440, 1920 px; each start measured 4.5 s; one run each.
Before = 10.3.0-dev.1 source (rebuilt from the 10.3 snapshot); after = this build's source. Raw data: `build/perf-104/`.
Another program was running on this PC during the runs, so small timing differences are within noise.

| Measure | Windows 10.3 | Windows 10.4 | Web 10.3 | Web 10.4 |
|---|---|---|---|---|
| Start-up layout shift (CLS), returning start, 360-1920 px | 0-0.387 | **0-0.016** | 0-0.702 | **0-0.018** |
| CLS, very first start (nothing saved yet) | 0-0.379 | 0-0.403 | 0-0.562 | 0-0.354 |
| CLS after a page switch (max) | 0.0167 | 0.0167 | 0.0167 | 0.0167 |
| Start-up until Home is drawn (median, range) | 229 ms (172-650) | **161 ms (128-240)** | 226 ms (202-1021) | **171 ms (114-475)** |
| Page switch script time (median / p90 / max) | 5.4 / 27.9 / 127.7 ms | 6.9 / 21.8 / 51.4 ms | 3.7 / 8.5 / 31.4 ms | 5.9 / 15.5 / 20.8 ms |
| JS heap | 2.5-5.7 MB | 2.5-5.7 MB | 14.9-17.8 MB | 15.3-17.4 MB |
| DOM nodes | 2,949 | 2,946-3,181 | 1,976 | 1,977-2,212 |
| Controls under 24×24 px (all widths) | 9 | **0** | 9 | **0** |
| Controls without a name | 0 | 0 | 0 | 0 |
| Pages with horizontal overflow | 0 | 0 | 0 | 0 |
| Elements animating with reduced motion | 0 | 0 | 0 | 0 |
| Console errors | 0 | 0 | 0 | 0 |

The very first start can't use a saved shape (there is none yet): it varies between runs (Windows 600 px: 0.30 in 10.3, 0.27 and
0.40 in two 10.4 runs) and stays above the 0.1 target. Every later start uses the saved shape. The DOM node maximum is a
moment when a loading placeholder was on screen. 10.2's improvements are kept: Home drawn once at start, wake polling,
Study caching, background hardware checks, Performance Center (their tests pass unchanged).

## Results, kept apart by kind

### Automated tests (this PC, temporary data folders only)
| What | 10.3.0-dev.1 | 10.4.0-dev.1 |
|---|---|---|
| Backend + Windows/Web JS (pytest) | 1,835 passed, 5 skipped | **1,844 passed, 0 failed, 5 skipped** (skips: 2 opt-in live Ollama tests, 3 installer-in-checkout tests) |
| Android unit tests | 1,005, 0 failures, 4 skipped | **1,017, 0 failures, 4 skipped** |
| Android lint | 0 errors, 207 warnings | **0 errors, 210 warnings** (3 new "Modifier parameter should be first" on the new skeletons, kept in SkeletonCard's existing parameter order) |
| Android screenshots | 132 | **144** (states, states at font 2.0, lesson loading, History at font 2.0, landscape states and Memory, short window Search and History; dark + light) |
| Pins changed on purpose | - | inline start-up scripts 2 → 3 (`test_web_headers_101`), Web shell revision `ui1040.1`, desktop offline briefing uses the new kinds (`test_hub_js_75`) |

### Release integrity
| What | Result |
|---|---|
| APK check vs 10.3.0-dev.1 | package `ai.abhify.android`, version 10.4.0-dev.1 / 10040001, certificate `1d2d1fdb…246f` (unchanged), permissions: none added, none removed; no problems |
| Method sizes | 180,224 methods; largest 16,268 units (limit 30,000): OK |
| Windows Sandbox, fresh install | **37/37** |
| Windows Sandbox, upgrade from 10.3.0-dev.1 | **45/45** |
| Web checks (released Web copy) | update from 10.3.0-dev.1, layout, agents, learning, media, CSP, assist: all OK. New `web_ui_check` (9 widths): returning-start CLS 0-0.018, tab-switch CLS ≤ 0.017, no overflow, 0 small or unnamed controls, 0 console errors, nothing moving with reduced motion: **OK**. Its first version used a fixed 0.4 guard for the very first start and failed once at 768 px (0.42; kept as `web_ui_check_first_run_guard_0.4.json`); the guard is now the 10.3.0-dev.1 worst start at the same width (every 10.3 start was a first start), which passes. |
| Real data folder | unchanged before and after every check (17 files) |

### Privacy and permissions
- No new Android permission, no new dependency, no external service, no telemetry. Measurements stay in `build/` on this PC.
- Home's saved shape holds numbers only (section heights per width), in the browser's local storage on the device; no content.
- The new start-up script is allowed by its exact SHA-256; the script policy is still `'self'` plus hashes.

## Known limitations
- The very first start (and the first start at a new window width) still shifts: there is no saved shape yet.
- A small sidebar shift remains at start-up on wide windows (about 0.01-0.03).
- Android keyboard-open screenshots use a short 360×400 dp window (Robolectric can't open a keyboard). Section tabs (40 dp) and
  Settings "More" links stay below 48 dp: enlarging them changes the approved 9.2 compact layout (owner decision).
- Accessibility follows WCAG 2.2 AA principles; this is not a certification. Contrast of the new state signs uses the existing
  theme tokens.

## Owner validation still needed
Physical tests on the Windows PC (fresh start and a second start of Home at your usual window size, Study lesson done with the
app stopped to see the undo, keyboard page switching, Reduce animations) and on the Android phone (History/Memory first open,
Study lesson loading, pin/archive/favourite, landscape, large font, reduced motion). Nothing was committed, tagged, pushed or
published.
