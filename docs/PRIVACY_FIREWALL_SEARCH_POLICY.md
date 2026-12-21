# Privacy Firewall: Search Policy (Windows, Phase B + B.1)

SearXNG is not used (owner decision, 2026-12-15); everything below applies to DuckDuckGo (ddgs), Brave, Tavily, Google News, Open-Meteo and Frankfurter.

## 1. Three layers before anything is looked up online

| Layer | What it decides | Where |
|---|---|---|
| **1. Your search setting** | Local only: nothing is looked up. **Ask every time** (default for new installations): each message shows where it would go and the exact words, and nothing is sent without your OK. Automatic: public questions are looked up without asking (an upgraded installation keeps this, its earlier behaviour) | `realtime.consent_allows`, enforced on the server (the page only asks) |
| **2. The firewall decision** | The whole question is classified. Private or uncertain stays on this computer, logged without text | `privacy_firewall.guard` in `realtime._lookup_one` |
| **3. The check at the network call** | A pass bound to the exact text and destination (host; for an address on this computer host **and port**) is verified right before **every** request: each retry, each fallback, each weather and exchange-rate request. A new destination gets its own decision and log entry | `realtime._verify_gate` |

These paths all go through the layers above:

| Path | Setting | Decision | At the call |
|---|---|---|---|
| Chat / streaming chat / voice live lookups (web, news, weather, rates) | Yes | Yes | Yes |
| The AI's `web_search` tool (owner and guest chats) | Yes | Yes | Yes |
| News tab search, News AI with typed words | Yes | Yes | Yes |
| The ddgs library's own requests to each search service | — | (the question's decision) | **Each request checked against the list of reviewed services and logged** |
| OpenRouter web plugin (charged, opt-in) | Yes (B.1) | Yes (the AI request) | Yes (AI adapter) |

Voice and guest devices can't show the "Ask every time" prompt, so with that setting they look nothing up online.

## 2. What may leave the computer

| May leave (public question, after layers 1–3) | Never leaves |
|---|---|
| The search words of the current message | Earlier chat messages, memories, documents, attachments |
| For weather: the place name; for rates: the currency codes | Your name, profile, project names, notes, tasks, knowledge records |
| | File paths, passwords, keys, card/account/ID numbers, e-mail addresses, phone numbers, street addresses |

Abhify never removes the private part of a question and sends the rest. The whole lookup stays local, and the answer says so.

## 3. "DuckDuckGo" means the ddgs library, and it asks several services

**Observed on this PC (2026-12-15, real network, neutral query "python programming language", ddgs 9.16.0):**

| Setting "Services DuckDuckGo search may ask" | Services actually contacted | Results |
|---|---|---|
| **All its services** (default, the behaviour before 9.3) | Wikipedia (en), Grokipedia, Google, Startpage, Yahoo, DuckDuckGo (html), Mojeek, Brave, in all 5 runs (3 direct, 2 through Abhify's fence; order varies) | 2–5 |
| **DuckDuckGo only** | html.duckduckgo.com only | **0**: DuckDuckGo answered HTTP 202 (a check for automated traffic) in all 3 tries |

So the word "DuckDuckGo" in earlier versions did **not** mean only DuckDuckGo. Since B.1:
- Settings and the "Ask every time" prompt name the services.
- Each request the library makes is checked against the reviewed list for the chosen setting, and logged (host and decision; never the words). An unlisted host is refused.
- If a future ddgs version can't be fenced, nothing is sent.
- A test fails if an installed ddgs version adds a text engine that hasn't been reviewed.

## 4. Cloud AI

- Research answers (that use web results) are written by the **local model**:
  - Auto routing never moves them to a cloud model without your OK, even with "Ask before sending online" off.
  - The online fallback never sends them online when the local model fails.
- If **you** choose a cloud model, your current question and the public results are sent to it. The answer then says so: "Sent to <provider>: your current question and the N public results found online … Nothing else from this computer was sent."

## 5. Logs

`%LOCALAPPDATA%\AbhifyAI\logs\privacy_activity.jsonl` keeps the time, purpose, destination, ALLOWED or BLOCKED, classification and reason codes. **Never** the question, the search words or the results. Tests and the real-network check confirm this.

## 6. Limits that remain

- The ddgs library fetches with its own HTTP engine (primp). The check covers every request it makes through its client; nothing below that level (e.g. its DNS) is inspected.
- The tests use mocked networks. The real-network observations above are separate, manual checks on one PC on one day; the services' behaviour can change.
- The web query is the engine's text for the question (`web_query`), which can include phrases like "search the web for"; that is unchanged from before.
