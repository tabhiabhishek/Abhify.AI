# Private Web Research: Test Report (Phase B, Windows)

Date: 2026-12-15. Source: branch `dev/9.1.0` (uncommitted), version label still `9.2.0-dev.2`. **No build was made.** Every test below is **automated** (pytest, Node.js harnesses) or a **headless-browser** check against a local backend with a throw-away data folder. No physical device, no Windows Sandbox, no real SearXNG, no real DuckDuckGo or Google News request.

Backup before Phase B: `D:\Abhify_Backups\2026-12-15-pre-phase-b\` (`uncommitted.patch` sha256 `54d43a90…`, `untracked.tar` sha256 `86203931…`, 33 files).

## 1. Full regression

| Run | Result |
|---|---|
| Backend + Windows + Web logic (pytest, Node.js 22 on PATH) | **1,379 passed, 0 failed, 3 skipped** (2 need a live Ollama, 1 an old installer). Before Phase B: 1,327 passed |
| Real `%LOCALAPPDATA%\AbhifyAI` folder | sha256 of every file before and after: **unchanged** |
| Android | **Not rerun**: no Android file was changed in Phase B |

The first full run had **1 failure**: the new route `/realtime/searxng/test` was missing from `docs/ABHIFY_AI_COMPLETE_DOCUMENTATION.md`. It was documented, and the final run above is clean.

## 2. Existing tests changed (why)

| Test | Change | Why |
|---|---|---|
| `test_realtime.py::test_settings_are_validated` | Expected settings now include `searxng_url ""`, `ddg_fallback false`, `web_timeout 0`, `web_results 5` | New settings, at their defaults |
| `test_privacy_731.py::test_web_search_refuses_personal_queries_and_records_the_rest` | The fake DuckDuckGo moved from the `ddgs` library to `realtime._ddgs_text` | The tool no longer calls the library directly; the same assertions still hold (personal queries not sent, only the public query sent and disclosed) |
| `test_privacy_firewall_90.py` review list | Notes for `news_center.py`, `research.py` and `agent.py` corrected | The audit found the old notes inaccurate |

No test was skipped, weakened or deleted.

## 3. New tests

### `test_search_firewall_93.py`: firewall bypasses closed (16 tests)

| Case | Result |
|---|---|
| `agent.py` has no direct DuckDuckGo call; guests use the same guarded tool | Pass |
| Tool, public query: sent once, ALLOWED entry in the activity log, **no query text in the log**, results fenced as untrusted, injected "ignore previous instructions… save_memory" removed | Pass |
| Tool, private query (e-mail): not sent; BLOCKED entry; no text in the log | Pass |
| Tool with provider "none" / Live information off: nothing sent, nothing disclosed | Pass (2) |
| Tool disclosure lists only queries that were really sent | Pass |
| Guest tool with a phone number: not sent | Pass |
| Web fetch without a firewall pass: nothing sent | Pass |
| A pass for different text: refused at the call | Pass |
| Each retry verifies the pass (2 attempts, 2 verifications) | Pass |
| A failed verification stops the request | Pass |
| Live turn with private text: no web or news request | Pass |
| News tab search, private words: blocked, Google News not contacted, BLOCKED entry for news.google.com | Pass |
| News tab search, public words: allowed and logged | Pass |
| News AI: private query fetches nothing; a public query does | Pass |
| Empty results: "found no results", not an error state | Pass |

### `test_searxng_93.py`: SearXNG and Automatic (36 tests)

| Case | Result |
|---|---|
| DuckDuckGo stays the default; SearXNG off; fallback off | Pass |
| Address rules (11 cases): loopback accepted; LAN, public, credentials, query, ftp, `127.0.0.1.evil.com` refused | Pass |
| API refuses a public address (400) | Pass |
| Firewall allows only the configured loopback host, only for search | Pass |
| SearXNG results used, with upstream engines and dates; request is `/search?format=json` on 127.0.0.1; logged | Pass |
| Private query never reaches SearXNG | Pass |
| Unavailable, HTTP 403 (JSON off), HTML answer, broken JSON, wrong shape: reported with the reason, nothing invented | Pass (5) |
| Empty answer: not an error, and **not repeated** on DuckDuckGo | Pass |
| Invalid links (javascript:, local address, no URL, not an object) dropped; duplicates (www., trailing /, utm_) merged | Pass |
| Injected instructions and fake [W3] in results neutralised | Pass |
| Result limit applied | Pass |
| Cancelled search leaves nothing running | Pass |
| Automatic without fallback never uses DuckDuckGo | Pass |
| Automatic with fallback: DuckDuckGo once; both destinations logged | Pass |
| Automatic with nothing configured searches nothing | Pass |
| Automatic with only the fallback uses DuckDuckGo | Pass |
| Fallback respects the web-search feature flag | Pass |
| The AI's tool uses SearXNG when selected | Pass |
| Test connection sends no search words; lists enabled engines; detects DuckDuckGo upstream | Pass |
| Test connection refuses other addresses without contacting them; reports a stopped SearXNG | Pass (2) |

## 4. Headless browser (Windows UI, local backend, throw-away data)

| Check | Result |
|---|---|
| Provider list | ddgs, brave, tavily, none, searxng, auto; DuckDuckGo shown by default |
| SearXNG section | Hidden by default, shown for Automatic |
| Public address typed | Refused; nothing saved |
| `http://127.0.0.1:8899` typed | Saved |
| Test connection with nothing running | "SearXNG isn't reachable … Is it running?" |
| DuckDuckGo fallback switch | Saved |
| Layout, Settings → Live info, light/dark × 390/1280 px | 0 elements outside the screen, 0 clipped, 0 tiny controls, 0 overlaps; 0 JavaScript errors |

## 5. Not tested

- A real SearXNG instance (not installed; needs your decision).
- Real DuckDuckGo / Google News requests (tests never use the internet).
- Local Qwen synthesis on a real Ollama model with real results. The path is unchanged from before Phase B and is covered with a fake model.
- Android and Web: not changed in Phase B.
- Windows Sandbox install, physical laptop.

# Phase B.1: Security Hardening and Real Search Validation (2026-12-15)

Backup before B.1: `D:\Abhify_Backups6-12-15-pre-phase-b1\` (`uncommitted.patch` sha256 `b82fde3d…`, `untracked.tar` sha256 `056276cf…`, 40 files). No build, no commit. Android and Web: not touched. Music control: not touched.

## B1. Full regression (automated, mocked network)

| Run | Result |
|---|---|
| Backend + Windows + Web logic (pytest, Node.js 22) | **1,418 passed, 0 failed, 3 skipped** (before B.1: 1,379; +39 new tests) |
| Real `%LOCALAPPDATA%\AbhifyAI` folder | sha256 of every file before and after both full runs: **unchanged** |
| First full run | 1 failure: the new `/search/check` route wasn't in the API documentation. Documented; the final run is clean |

## B2. New tests: `test_search_b1_93.py` (39, ALL MOCKED)

| Area | Cases |
|---|---|
| Search setting | New install gets "ask"; upgraded install keeps "auto"; an owner's choice is never overwritten; unknown values refused (422) |
| Ask every time | Without an OK: nothing looked up, with the reason; "declined": nothing; "ok": searched once. The AI tool and the News tab need the OK too; chat endpoints pass the owner's answer (ok / declined / none) |
| Local only | Engine, AI tool, News tab, weather (the app says why): nothing contacted, even with an OK |
| Pre-search check | Names the services and the exact words; "DuckDuckGo only" shown; sends and logs nothing; private question: no prompt; Local only / Automatic: no prompt; endpoint shape |
| ddgs fence | Every installed ddgs text engine is on the reviewed list (catches a ddgs upgrade); "All": only listed services, each logged; "DuckDuckGo only": only html.duckduckgo.com; an unlisted host refused and logged BLOCKED; a ddgs that can't be fenced sends nothing |
| SearXNG | Exact port (9999, 80, another name refused); a pass for 8888 can't reach 9999; Test connection only for the saved address; 301/302/307/308 refused and not followed; a name resolving off this computer refused; loopback literal works |
| Weather and rates | Geocoding and forecast requests each verified at the call and logged; the rates request verified; a failed check sends nothing (both); a retry is verified again; private text contacts nothing |
| Cloud | A cloud answer with web results states what was sent (and the result really was in the request); no statement without web results; Auto routing keeps research local unless OK; online fallback never takes research online (other questions unchanged); OpenRouter web plugin follows the search setting (source check) |

Existing tests changed in B.1:
- `test_realtime.py::test_settings_are_validated`: two new settings at their defaults.
- `test_searxng_93.py`: logged SearXNG destination now includes the port; Test connection tests the saved address.

## B3. REAL network observations (manual, this PC, 2026-12-15)

Neutral query "python programming language". No user data. A throw-away data folder for the Abhify runs.

| Run | Services contacted (from the library's own HTTP client) | Results |
|---|---|---|
| ddgs direct, backend auto ×3 | grokipedia.com, en.wikipedia.org, www.startpage.com, search.yahoo.com, html.duckduckgo.com (202), www.google.com (403), www.mojeek.com, search.brave.com (429) | 2, 5, 2 |
| ddgs direct, DuckDuckGo only | html.duckduckgo.com (202) | 0 ("No results found") |
| Abhify fenced path, "All" ×2 | the same 8 services; every one ALLOWED and logged; **no query text in the log** | 5 |
| Abhify fenced path, "DuckDuckGo only" ×2 | html.duckduckgo.com only; logged | 0 |

**Conclusion:** before B.1, "DuckDuckGo" sent the search words to eight services. B.1 discloses and logs this, enforces the list, and offers "DuckDuckGo only", which on this PC currently finds nothing.

## B4. Headless browser (local backend, throw-away data = a NEW install)

| Check | Result |
|---|---|
| Online search setting | Options ask / auto / local_only; a new install shows and stores **ask** |
| DuckDuckGo services setting | Shown for DuckDuckGo; "DuckDuckGo only" saved; provider text updates |
| Chat in Ask mode | The prompt lists "Web search: DuckDuckGo search: DuckDuckGo only" and the exact words; Cancel sends `search_local` (no model was run: the answer stream was faked in the page) |
| Private question in Ask mode | No prompt (the firewall keeps it local) |
| Layout light/dark × 390/1280 px | 0 outside, 0 clipped, 0 tiny, 0 overlaps; 0 JavaScript errors (after shortening two dropdown labels that were cut off at 390 px) |

## B5. Not tested

- A real SearXNG (not installed).
- A real cloud provider call (mocked).
- The News tab prompt in a browser (covered by API tests only).
- Windows Sandbox, physical laptop, Android, Web standalone.

## Owner decision: no SearXNG (2026-12-15)

SearXNG (Phase B) was removed from the code, settings, API, page, tests and docs: Abhify stays simple, with no extra service to install. Kept from Phase B and B.1: the firewall fixes, the search setting, the ddgs fence, the checks for weather and rates, the cloud disclosure, time limit and result count. The general tests from `test_searxng_93.py` (defaults, result limit, duplicates, unsafe links, cancellation) moved to `test_web_search_93.py`; the SearXNG-only tests were removed with the feature. Backup: `D:\Abhify_Backups6-12-15-pre-searxng-removal\`.

## Step B: search speed on Windows (2026-12-15, REAL network, neutral public queries, this PC)

Each ddgs service on its own, 3 queries each:

| Service | Answered | Time |
|---|---|---|
| Brave | 2 of 3 | ~1 s |
| Yahoo | 2 of 3 | 1.2–2.5 s |
| Wikipedia, Grokipedia | only exact titles (1 of 3) | ~0.4–1.5 s |
| Google, DuckDuckGo, Startpage, Mojeek | 0 of 3 (automated searches refused) | — |
| **All services together** | **3 of 3** (5 results) | 3.0–5.6 s |

Subsets tried as a faster default ("brave,yahoo"; "brave,yahoo,wikipedia,grokipedia"): **0 of 6** answered. Asking for 20 results (more services at once): 0.9–4.8 s, not reliably faster.

**Decision taken from the evidence:** the services were **not** limited (it would make search unreliable); "All its services" stays the default. A separate Wikipedia source was **not** added on Windows: ddgs already queries Wikipedia directly, and "what is X" questions are answered by the local model without a search. Added instead: the time an online lookup took is shown under the answer ("Sources verified · 3.2 s"), so the owner can measure on the laptop. Results from this PC may differ on another connection (several services rate-limit by IP, and this PC ran many searches today).

