# Abhify.AI 10.2: page-switching speed (Windows and Web)

Measured 2026-12-29 with `packaging/perf/perf_navigation.py` on throw-away data only (300 chats of 10 messages, 25
projects, 150 memories, 3 courses, setup completed). The real data folder was checked before and after every run and was
unchanged. Headless Chrome 1366x900, animations on ("no preference"), 5 rounds per tab. "4x" = Chrome's CPU slowed four
times, to stand in for a modest laptop. These are automated measurements on this PC, not a physical test on yours.

## What the time is spent on (baseline = 10.1.0-dev.3)

| Per tab switch (median of revisits) | This PC | 4x slower CPU |
|---|---|---|
| Page content finished (settle) | 7 ms (Home 43 ms) | 41 ms (Home 172 ms) |
| Page finished moving (ready) | 348 ms (Home 550 ms) | 385 ms (Home 595 ms) |

The content is ready almost at once; the wait you see is the page entry animation (340 ms on every tab; Home's sections
also enter one after another, about 550 ms). Same on Web (345 ms / 547 ms).

Windows start-up: simple requests such as `/preferences`, `/projects` and `/plan` took about 1.3 s each on the server
(all about the same length). Stack sampling showed why: every HTTP client the app created built a new TLS context and
loaded the whole certificate bundle (about 150 ms of CPU each, holding Python's interpreter lock), and start-up creates
dozens (status checks, each news feed, the Ollama clients). Everything else waited meanwhile.

The first-run setup wizard also adds three Ollama-bound requests, but only on the first start; the measurements use a
returning user.

## Change 1 (done in source, not built): one shared TLS context

`backend/net_tls.py` builds httpx's own default context (certificate and host-name checks on, the same CA bundle) once;
the 27 httpx clients without their own transport and the Ollama chat and embedding clients use it. Nothing about what is
sent, where, or how it is verified changes; the privacy-firewall hooks are untouched. Test: `tests/test_net_tls_102.py`
(also fails if a future client forgets it).

| Measured | Before | After |
|---|---|---|
| Ten HTTP clients created | 1,457 ms | 2 ms |
| Building a chat model (each chat answer, lesson, MCQ set, news summary, AI task) | 302 ms CPU | 32 ms |
| Slowest start-up request, this PC | 2.2-2.5 s (`/preferences` 1.3 s server time) | 0.22 s |
| Slowest start-up request, 4x | 2.5-3.6 s | 0.81 s (the news feed, waiting on the internet) |
| Tab switch (ready, median) | 348 ms | 349 ms (unchanged: the animation sets it) |

## Change 2 (owner's choice 2026-12-29, done in source, not built): a short fade on page entry

- Every tab and the desktop full pages: a 120 ms opacity fade (`--dur-page`), no movement (was a 340 ms fade-and-rise).
- Home: its sections no longer rise one after another (about 550 ms); Home fades in like every page.
- Showing a page again restarted every CSS animation inside it, so chat bubbles, news cards and Home's cards slid in
  again on each visit. Each now plays its entry animation once, when it first appears (`.entered`); new messages and new
  news cards still animate when they arrive.
- Reduced motion (system setting): no animation at all, as before.
- Rendering and data loading never wait for the fade (CSS only). Other motion tokens are unchanged.
- The Web app's cache version is now `ui1020.1`, so browsers pick up the new styles.
- Test: `tests/test_page_fade_102.py`.

Final comparison (same probe, same data; before = the untouched 10.1.0-dev.3 copy, after = 10.2 source), "ready" =
the page complete and no longer moving, median of revisits (first visit in brackets):

| | Windows, this PC | Web, this PC | Windows, 4x slower CPU | Web, 4x slower CPU |
|---|---|---|---|---|
| Home | 560 -> 132 (548 -> 128) | 549 -> 130 | 586 -> 170 | 580 -> 161 |
| Chat | 345 -> 126 (374 -> 238) | 344 -> 124 | 359 -> 139 | 359 -> 139 |
| Study | 352 -> 129 | 347 -> 127 | 378 -> 154 | 367 -> 150 |
| News | 363 -> 141 | 344 -> 124 | 452 -> 203 | 364 -> 140 |
| More | 348 -> 128 | 347 -> 125 | 373 -> 150 | 361 -> 144 |
| All switches, median | 354 -> 131 | 347 -> 126 | 379 -> 156 | 364 -> 146 |
| All switches, 90th percentile | 555 -> 141 | 548 -> 131 | 582 -> 204 | 577 -> 160 |
| Slowest Windows start-up request | 2.2 s -> 0.20 s | (no server) | 2.3 s -> 0.21 s | (no server) |

The first Chat visit (238 ms) includes the welcome bubble's own entry animation, which plays once. Content time and
layout shift did not change (content settle median 8 -> 8 ms; shift 0 -> 0). With reduced motion: 6-8 ms per switch.

## Study review dates between midnight and 05:30 India time

Checked on all three apps: Windows grades and lists reviews with the PC's local date and the reminder uses the offset
the page sends; Web uses the browser's local day (`todayIso`); Android uses `LocalDate.now()`. The app was correct. The
two failing tests computed "today" in UTC (`check_reminders(0)` and `toISOString()` in the Web Study harness); both now
use the local day. New `tests/test_review_dates_102.py` pins 01:00 IST (still the 28th in UTC): a card graded Again
comes back on the 29th, the review list and the reminder count it on the 29th, and the Web day functions give the 29th
with TZ=Asia/Kolkata. The full suite passed at 01:57-02:01 IST.

## Audit of the remaining performance items (2026-12-29, nothing changed yet)

Same throw-away data (300 chats). Tools: `req_audit` (every fetch at start-up, per tab switch and during 75 s idle on
Home, plus DOM nodes added per page) and a sequential timing of each start-up endpoint. Real data unchanged.

| Finding | Windows | Web |
|---|---|---|
| Requests at start-up | 56 (23 different). Home's 7 endpoints are each fetched 3 times: `renderHome` runs on the tab switch, after the models load and again when health arrives | 3 (static files) |
| Wake-word chip polling | `/voice/wake` once a second while the window is visible (75 in 75 s) | - |
| Idle on Home, 75 s | the 30 s connection check re-renders all of Home whenever health arrives: the 7 Home endpoints again (3 x 7 = 21 requests) and about 110 nodes rebuilt each time | 0 requests, nothing rebuilt |
| Every Home visit | 7 requests, about 110 nodes rebuilt | 0 requests, 55 nodes |
| Every Study visit | 3 requests; the current view (Today, course or lesson) is rebuilt, Today shows a skeleton first | the view is rebuilt (92 nodes), no requests |
| Server time per endpoint, one at a time | 15-35 ms for all page endpoints (the floor is loopback overhead): database queries are not the bottleneck | - |
| Diagnostics | `/setup/recommendation` (on Home) runs the full diagnostics on the server's event loop: `nvidia-smi` as a blocking subprocess, a walk of the whole data folder for its size, package versions, the first internet probe (up to 3 s offline). About 100 ms here (no NVIDIA GPU, 1 MB data); it grows with the data folder and on GPU PCs, and stalls every other request meanwhile | - |
| Chat warm-up | `/chat/warm` holds one of the browser's 6 connections for about 16 s at start-up (loading the model) | - |

Proposed fixes (each needs the owner's OK; none removes a feature):
- P1 Home: re-render the status parts only when the connection status changes; refetch the Home cards at most once a
  minute (or after an action that changes them); one `renderHome` at start-up instead of three.
- P2 Wake chip: poll `/voice/wake` once a second only while wake word is on or its settings are open; otherwise every 15 s.
  Detection latency is unchanged when wake word is on.
- P3 Study: show the last view at once on a revisit and refresh in the background, replacing it only when the data
  changed (keeps the scroll position; no skeleton flash).
- P4 Diagnostics: run the blocking parts in a worker thread and cache the GPU list and data-folder size for 60 s.
- P5 Performance Center (new, local only): start-up time, page-switch time (from the app's own timings), model
  preparation time and tokens per second, memory use, local API latency. Windows full; Web shows what the browser can
  measure; Android a matching card. Nothing leaves the device.

## 10.2.0-dev.2: P1-P5 done (owner-approved 2026-12-29), measured before and after

Tool: `packaging/perf/perf_p1p5.py`, run on the same throw-away data (300 chats, temporary data folder) against a copy of
the 10.2.0-dev.1 source ("before") and the dev.2 source ("after"), headless Chrome on this PC. Raw results:
`build/perf/p1p5-dev1.json`, `p1p5-dev2.json`, and `p1p5-idle-dev{1,2}-{1,2}.json` (repeat idle runs). The real data
folder was fingerprinted before and after: unchanged.

| Measure (Windows unless noted) | dev.1 (before) | dev.2 (after) |
|---|---|---|
| Requests at start-up | 60 (37 repeats) | 30 (9 repeats) |
| `/voice/wake` at start-up | 21 | 1 |
| Requests while idle on Home, 75 s (wake word off) | 102 (`/voice/wake` 75, Home cards 3 x 7) | 19 (`/voice/wake` 5, Home cards 1 x 7) |
| Requests idle on Home, 60 s, two repeat runs | 79, 81 | 18, 18 |
| Home elements rebuilt while idle, 75 s | 330 | 83 (one refresh after the 60 s limit) |
| Server CPU while idle on Home, 60 s (server and child processes) | 0.125 s, 0.094 s | 0.0 s, 0.0 s (below the 15.6 ms timer step) |
| Page main-thread busy time while idle, 60 s | 5.31 s, 4.04 s | 5.14 s, 3.71 s (within run-to-run noise: no claim made) |
| `/voice/wake` with the wake word on, 30 s (responsiveness kept) | 31 | 30 |
| Return to Study (median of 5 returns): requests / skeleton placeholders / elements added | 4 / 3 / 104 | 0 / 0 / 1 |
| Return to Study, Web: requests / placeholders / elements added | 0 / 3 / 92 | 0 / 0 / 1 |
| 10 quick Study <-> Home switches: Study requests (all requests) | 15 (54) | 0 (1) |
| `/system/diagnostics`, first / repeat | 105 ms / 100 ms | 101 ms / 43 ms (cached hardware facts, age shown) |
| `/setup/recommendation` (on Home) | 97, 106, 94 ms | 36, 43, 46 ms |
| `/preferences` alone / while diagnostics run | 23 / 30 ms | 16 / 28 ms |
| Performance Center (new): time to open and draw | - | 76 ms (Windows), 87 ms (Web) |
| Web: start-up requests / idle requests | 3 / 0 | 3 / 0 (unchanged) |

Notes, honestly stated:
- This PC has no NVIDIA GPU and a 1 MB test data folder, so a hardware read is short (about 0.1 s) and the stall P4
  removes is small here. The tests (`tests/test_perf_102_dev2.py`) simulate a 0.4 s hardware read: before 10.2 that
  stalled every request; now the event loop keeps running (largest gap under 0.15 s), ten callers share one read, and
  `/preferences` answers during a diagnostics run without waiting for it.
- Study returns are measured inside the 60 s freshness window (4 s after leaving). After 60 s, or after any change
  (a grade, an edit, any non-housekeeping write), the return refreshes quietly in the background and replaces only what
  changed; course and lesson views reload as before.
- Home's cards still refresh at most once a minute while idle, at once after an action that changes them, and the Web
  Home (local data) still redraws on every visit, as before.
- Android: the wake word is event-driven (no status polling), so P2 needed no change there. The phone gets a
  Performance Center card (start-up, page drawing, answer speed, memory); CPU and GPU use are not readable without
  new permissions and are shown as not available.
