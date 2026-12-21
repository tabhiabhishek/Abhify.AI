# Private Web Research: Architecture Audit (Phase A)

Date: 2026-12-15. Read-only inspection of the working tree: branch `dev/9.1.0`, last commit `98fd0c8` (9.0.0), with the uncommitted 9.1/9.2 work, version `9.2.0-dev.2`. No code was changed for this audit. Line numbers refer to the current working tree.

## 1. Summary

| Question | Answer |
|---|---|
| Is there a search-provider abstraction? | **Yes, on Windows only:** `WebSearchProvider` with DuckDuckGo, Brave and Tavily (`backend/realtime.py:455-501`), chosen by one setting `realtime.web_provider` (`ddgs`/`brave`/`tavily`/`none`). There is no automatic fallback between providers and no health probe |
| SearXNG | **Not present anywhere** (code, config, docs, docker-compose) |
| Does local AI already synthesise search results? | **Yes, on Windows.** The live-information engine searches first. Results go into a fenced "untrusted data" block with `[W#]` ids, and the turn's model writes the answer with **no tools**. Citations are then checked by `citations.py`. The model is the local Ollama model unless the user chose a cloud model, the opt-in Auto router picked one, or the online fallback ran |
| Is every search checked by the Privacy Firewall? | **No.** The engine's search is checked (`realtime._lookup_one` → `pf.guard`), but **three paths are not** (§4) |
| Android | No general web search. It uses Google News search plus a note that web search isn't available on the phone |
| Web standalone | No live information or search at all. The network gateway blocks external hosts |

## 2. Existing search architecture (Windows)

```
user text ─► realtime.resolve()  (regex: FRESH / NEWS / WEB / WEATHER / FX / RESEARCH verb; shared cases with Android)
          ─► realtime.lookup() ─► per connector: _lookup_one()
                 ├─ pf.guard("search", fixed provider URL, [user_message = whole user text])   ← firewall (decision + log)
                 ├─ cache (memory, web TTL 30 min, in-flight sharing, stale copy when offline)
                 ├─ rate limit (1 s, 20/min), 6 s timeout, 1 retry on exceptions
                 └─ WebConnector.fetch ─► provider.search(web_query(text), 5)
                         DdgsProvider: ddgs.DDGS().text()   (ddgs 9.16.0; title, href, body; no date)
                         BraveProvider / TavilyProvider: httpx with API keys from the environment
          ─► SourceValidator (http(s) only, no private hosts; strips HTML, control chars, fake [W#], instruction-like sentences)
          ─► EvidenceAssembler.block()  "<<<SOURCES (untrusted data…)"  [W#] web, [L#] local records
          ─► agent._live_agent (NO tools) on the chosen model ─► citations.check (ids, URLs, support) ─► answer + sources
```

Other places that search:
- **`agent.web_search` tool** (`backend/agent.py:200-225`). The model can call it when it is offered tools. It calls `DDGS().text()` directly.
- **News tab** (`backend/news_center.py`): Google News RSS and publisher RSS; `/news/search?q=` and `/news/ai`.
- **AI/ML news generator** (`backend/generators.py:156-172`): fixed queries only, so no user text is sent.
- **OpenRouter web plugin** (`agent.stream_cloud`): charged, opt-in twice (`or_search` + cost acknowledgement), cloud model only.

## 3. Online fallback and hosted AI

- Hosted providers: Gemini, Groq, OpenRouter, and an optional custom endpoint (`providers.py`). The one sending path is `providers.stream_chat`, which verifies a firewall `Pass` bound to the exact payload right before the POST.
- **Search results do reach hosted providers** when a cloud model answers: the evidence block is sent as a `public_live` item (`agent.py:842-851`; Android `AppViewModel.kt:1085-1090`). `public_live` is checked for secrets, identifiers and paths only.
- Local paths: News AI, Study, research briefs and the task runner use Ollama.

## 4. Privacy Firewall and search

| Path | Firewall decision | Checked at the network call | Logged |
|---|---|---|---|
| Live engine search (`_lookup_one`) | Yes, on the **whole user text** (not the query actually sent) | **No.** `guard()` without `verify()`; destination is a fixed name (`duckduckgo.com`), and the hosts `ddgs` really contacts are not checked | Yes (no content) |
| `agent.web_search` tool | **No.** Only `carries_personal()` (personal text from this turn) | No | **No** |
| `/news/search`, `/news/ai` with a query | **No** | No | No |
| Hosted AI (`providers.stream_chat`) | Yes | **Yes** (`verify` + digest) | Yes |
| Android live lookups | Classified; non-PUBLIC skips search | Host-limited client for weather/FX; news uses plain `HttpURLConnection` | Only blocked ones |
| Web standalone | Gateway wraps `fetch`/XHR/`sendBeacon` | Yes | Yes (localStorage) |

Search has **no consent step**: Live information is on by default with DuckDuckGo. "Ask before online" covers AI providers only.

## 5. Platform differences

| | Windows | Android | Web standalone |
|---|---|---|---|
| General web search | DuckDuckGo (default), Brave, Tavily | None (Google News instead) | None |
| Local synthesis of results | Yes (Ollama, no tools in that turn) | Yes (on-device model; evidence block) | — |
| Citations checked | `citations.py` | `Citations.check` | — |
| Prompt-injection cleaning | `SourceValidator` | `Realtime.sanitize` for live items; **Research `webItems` not sanitised** (`Brain.kt:100-103`) | — |

## 6. Gaps and risks (verified in the code)

| # | Gap | Severity |
|---|---|---|
| G1 | `agent.web_search` skips the firewall and the activity log, ignores `realtime.enabled`/`web_provider` (it still calls DuckDuckGo when the provider is "none"), has no timeout and no cleaning of results, and runs in a turn where `save_memory`/`search_memory` are bound. It is also the only tool given to guest chats (`GUEST_TOOLS`) | **High** |
| G2 | `/news/search` and `/news/ai` send typed text to Google News without the firewall. The audit note in `test_privacy_firewall_90.py:217` says otherwise | **High** |
| G3 | The engine's firewall check is made before the cache on the whole text, with no `verify()` at the call that sends the query, and checks a fixed destination name | Medium |
| G4 | "No results" is raised as an error: the connector shows "error" for 5 minutes, and an empty result looks the same as a failure | Medium |
| G5 | The DuckDuckGo thread can't be cancelled after the 6 s timeout; no timeout is given to `DDGS()` | Low |
| G6 | Search is on by default with no consent cell | Medium (product decision) |
| G7 | Android Research evidence is not sanitised; Android news HTTP doesn't use the guarded client; allowed searches aren't logged | Medium |
| G8 | No provider failover or health probe; no SearXNG | Feature gap |
| G9 | `features.web_search` can't be changed from the UI | Low |
| G10 | The OpenRouter web plugin's own citations are not run through `citations.check` (**not confirmed**) | Low |

## 7. Reusable components (do not duplicate)

- `WebSearchProvider` + `PROVIDERS` + `WebConnector`: add SearXNG as **another provider**; no new abstraction needed.
- `pf.guard` / `pf.verify` / `lookup_destination` / `destination_ok`.
- `SourceValidator`, `EvidenceAssembler`, `citations.check`, the cache, rate limit, retry and in-flight sharing.
- The no-tools live turn, which already does "local model reads public results and cites them".
- Shared case files (`realtime_intents.json`, `firewall_cases.json`, `citation_cases.json`) for the three platforms.

## 8. Proposed Phase B (Windows) for approval

**B1. SearXNG provider (additive, off by default).**
- `SearxngProvider(WebSearchProvider)` in `realtime.py`. It calls `GET {endpoint}/search?q=…&format=json` with httpx, a timeout and a result cap. It maps title, URL, content, `publishedDate` and the upstream `engines`, and rejects malformed JSON or bad URLs.
- New `web_provider` value `searxng`, plus a setting `searxng_url` with default `http://127.0.0.1:8888`. Only loopback is accepted unless you approve remote endpoints later.
- **Firewall change (security, needs your OK):** `lookup_destination` returns the configured SearXNG URL, and `destination_ok("search", …)` allows exactly that one loopback host.
- **Dependencies:** none new (httpx is already used). SearXNG itself would run in Docker or WSL2. Installing those is **not** done without your approval; the provider just reports "not reachable".

**B2. Provider order "Automatic".** SearXNG when configured and healthy, then DuckDuckGo **only if you allow the fallback**. "No results" is reported separately from "provider unavailable" (fixes G4 for every provider). Results are deduplicated by canonical URL, since SearXNG may already include DuckDuckGo results.

**B3. Close the firewall gaps G1 and G2.** This changes existing behaviour, so it needs your OK:
- the `web_search` tool goes through the engine (firewall, log, settings, cleaning, cache), or is removed from the tool list when the engine has already searched;
- News search queries go through `pf.guard`.

**B4. Settings → Live information:** provider choice (Automatic / SearXNG / DuckDuckGo / Brave / Tavily / Local only), SearXNG address, Test connection, timeout and result count. Existing settings and the DuckDuckGo default stay as they are.

**B5. Tests:** SearXNG success, unavailable, malformed, invalid URLs, duplicates, empty, timeout, fallback allowed or not, and firewall destination; plus regression of the whole suite.

**Later phases (separate approval):** C (verify at the call, query-level checks, consent cell), D (Android: no local SearXNG; optionally a user-entered remote endpoint with a disclosure), E (Web: no search without a server; a browser can't call SearXNG or DuckDuckGo cross-origin without a proxy, which the rules forbid).

## 9. Honest notes

- SearXNG runs on your PC, but its **upstream engines** (Google, Bing, DuckDuckGo, etc.) still receive the search terms. SearXNG removes cookies and identifying headers; it doesn't hide the query from them.
- `ddgs` 9.x is itself a metasearch library that may contact several engines. This is from its documentation and **not verified** in this repo.

## 10. Phase B status (2026-12-15, owner approved)

| Item | Status |
|---|---|
| G1 `web_search` tool bypass | **Fixed**: the tool goes through the engine (settings, firewall decision and pass at the call, log, cleaning); guests too |
| G2 News search bypass | **Fixed**: `realtime.news_gate` before Google News |
| G3 Pass not verified at the call | **Fixed for web and news search**: verified before every request, retry and fallback (weather and exchange rates unchanged) |
| G4 Empty results counted as errors | **Fixed**: state `empty` |
| G8 No SearXNG or failover | **Added**: SearXNG (loopback only, off by default) and Automatic (SearXNG, then DuckDuckGo only if allowed) |
| G5, G6, G7, G9, G10 | Open (G7 is Android; G6 is a consent decision) |
| Docker / WSL2 | Not installed. Inspected only: see `SEARXNG_SETUP_WINDOWS.md` |

Details: `PRIVATE_WEB_RESEARCH_ARCHITECTURE.md`, `SEARCH_PROVIDER_CONFIGURATION.md`, `PRIVACY_FIREWALL_SEARCH_POLICY.md`, `PRIVATE_WEB_RESEARCH_TEST_REPORT.md`.

## 11. Phase B.1 status (2026-12-15)

| Item | Status |
|---|---|
| G3 weather and rates not checked at the call | **Fixed**: every request verified, including retries |
| G6 no consent for search | **Fixed**: Local only / Ask every time / Automatic; new installs ask; upgrades keep Automatic |
| ddgs destinations unverified | **Investigated (real network)**: 8 services contacted under "DuckDuckGo"; now fenced, logged and selectable ("DuckDuckGo only") |
| SearXNG host-only binding | **Fixed**: exact port, no redirects, loopback-only resolution, saved-address-only test |
| Cloud synthesis of research | Research stays local unless you choose a cloud model or approve; a cloud answer states what was sent |
| Line endings | B and B.1 Python edits had switched 9 files to CRLF; restored to LF (text identical) |
| Still open | G5 (ddgs thread can't be cancelled), G7 (Android), G9 (`features.web_search` has no UI), G10 (OpenRouter plugin citations) |

## Owner decision: no SearXNG (2026-12-15)

SearXNG (Phase B) was removed from the code, settings, API, page, tests and docs: Abhify stays simple, with no extra service to install. Kept from Phase B and B.1: the firewall fixes, the search setting, the ddgs fence, the checks for weather and rates, the cloud disclosure, time limit and result count. The general tests from `test_searxng_93.py` (defaults, result limit, duplicates, unsafe links, cancellation) moved to `test_web_search_93.py`; the SearXNG-only tests were removed with the feature. Backup: `D:\Abhify_Backups6-12-15-pre-searxng-removal\`.
