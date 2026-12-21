# Private Web Research: Architecture (Windows)

Status (2026-12-15): Windows only; Android and Web unchanged and independent. Nothing built, released or committed.
**Owner decision (2026-12-15): no SearXNG.** Abhify stays simple and reliable, with no extra service to install or run. The SearXNG option added in Phase B was removed again; a backup is in `D:\Abhify_Backups\2026-12-15-pre-searxng-removal\`.

## Data flow

```
your question
  │
  ├─ realtime.resolve()             does it need current public information? (news / web / weather / rates)
  │     no  → local model answers; nothing leaves this computer
  │     yes ↓
  ├─ search setting                  Local only → nothing online · Ask every time → the page shows where and what first
  │                                  (server-enforced) · Automatic → public questions without asking
  ├─ Privacy Firewall guard()        whole question classified; private / uncertain → stays local (logged, no text)
  │     ↓ a pass bound to the exact text and destination
  ├─ cache · rate limit · time limit · one retry
  ├─ connector (one provider per category)
  │     web:     DuckDuckGo search via the ddgs library (default) | Brave | Tavily | Off
  │              each ddgs request checked against the reviewed services and logged
  │     news:    Google News RSS · weather: Open-Meteo · rates: Frankfurter
  │     before EVERY request (each attempt): verify the pass for that host and text  ← at the network call
  ├─ results: malformed rows skipped, unsafe links dropped, duplicates removed, at most N
  ├─ SourceValidator: HTML, control characters, fake [W#] markers, instruction-like sentences removed
  ├─ EvidenceAssembler: "<<<SOURCES (untrusted data…)" with [W#] ids and dates
  └─ the answering model reads the sources WITHOUT tools and cites them; citations.check removes invented links
        local Ollama model by default; research never moves to a cloud model by itself;
        a cloud model YOU chose: the answer states what was sent
```

The AI's own `web_search` tool (owner and guest chats) and the News tab search go through the same setting and firewall path.

## Pieces (where in the code)

| Piece | Where |
|---|---|
| Search setting (new install "ask", upgrade keeps "auto") | `realtime.ensure_consent_initialized`, `consent_allows`, `CONSENT`; `main.py` sets it per message |
| Pre-search check (looks nothing up) | `realtime.plan_check`, `POST /search/check` |
| Firewall decision + pass at the call | `privacy_firewall.guard/verify`, `realtime._verify_gate` (web, news, weather, rates) |
| ddgs fence + "services" setting | `realtime._ddgs_text`, `_fence_ddgs`; `privacy_firewall.DDGS_HOSTS` |
| Local addresses bound to host and port | `privacy_firewall._dest` |
| Research stays local | `main._research_turn`, `agent._research_turn` |
| Cloud disclosure | `agent.stream_cloud` → `cloud_disclosure`, shown under the answer |

## Defaults

- Web search: **DuckDuckGo** (ddgs, all its services). Results: 5. Time limit: default (6 s).
- Search setting: **Ask every time** on a new installation; an upgraded installation keeps Automatic.
- Nothing extra is installed or started.

## Platform independence

- Android and Web standalone: unchanged, no dependency on Windows.
- No shared backend, proxy or sync.
