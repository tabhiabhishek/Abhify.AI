# Search Provider Configuration (Windows)

Where: **Settings → Live information** in the Windows app (not shown in the Web app). Changes are saved at once and stay on this computer. SearXNG is not used (owner decision, 2026-12-15).

| Setting | Choices | Default | What leaves the computer |
|---|---|---|---|
| Look up current information | on / off | on | Off = no web, news, weather or rate lookups |
| **Online search** | Ask every time · Automatic · Local only | **Ask every time** on a new installation; an upgraded installation keeps Automatic | Ask: nothing until you press OK on the prompt; Local only: nothing |
| General web search | DuckDuckGo · Brave Search (needs `BRAVE_API_KEY`) · Tavily (needs `TAVILY_API_KEY`) · Off | **DuckDuckGo** | The search words of a public question |
| **Services DuckDuckGo search may ask** (shown for DuckDuckGo) | All its services · DuckDuckGo only | All (as before) | All: Wikipedia, Grokipedia, Google, Startpage, Yahoo, DuckDuckGo, Mojeek, Brave. DuckDuckGo only: DuckDuckGo |
| Search time limit | Default (6 s), 4, 10, 15 s | Default | — |
| Web results to read | 3, 5, 8, 10 | 5 | — |

## How it behaves

- **Ask every time:** before a chat answer, a prompt lists each lookup (web, news, weather, rates), where it goes and the exact words or values. Cancel answers on this computer. News tab searches ask too; Cancel searches only stories already saved.
- **Local only:** nothing is looked up online, including the AI's own search tool, News tab search, weather and rates.
- **No results** is shown as "found no results" (not an error) and is not repeated elsewhere. A provider that fails gets one retry, then the reason is shown.
- **DuckDuckGo only:** on this PC (2026-12-15) DuckDuckGo answered automated searches with HTTP 202 and no results.

## Turning online search off

- Everything: Online search → **Local only**, or switch off "Look up current information".
- Web search only: General web search → Off.

## Troubleshooting

| Message | Fix |
|---|---|
| "… found no results for this question." | Rephrase, or try "All its services" |
| "… didn't answer within N s." | Raise the time limit, or try again |
| "Online search asks first … it wasn't confirmed" | Ask from Chat (the prompt appears there), or choose Automatic |
| "Kept on this computer: …" | The Privacy Firewall found private details; ask in general terms |
