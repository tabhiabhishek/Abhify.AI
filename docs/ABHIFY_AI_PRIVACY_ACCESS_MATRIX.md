# Abhify.AI privacy access matrix (7.3 audit, 2026-11-26)

**Scope:** every path by which personal context reaches a model or leaves the device.

**Covered:**
- Features: Chat, Study, Tasks, Memory, Documents/Knowledge, local runtime, online providers.
- Platforms: Windows, Android, Web.

**Audited code:**
- The working tree: the 7.2.1 code plus the uncommitted 7.3.0-dev.1 consent layer (`consent.py`, `consent.js`, `ConsentPolicy.kt`).
- The 7.3.1 fixes below.

**Starting commit:** `f833603` on `release/7.0.0`. Tag `v7.2.1` = `dd8d754`; the commits between them change docs only.

**Legend:**
- **Enforced at** is the service-layer check. The screens only display it.
- **L** is the local model (Ollama on Windows, llama.cpp on Android, WebLLM on Web).
- **O** is an online provider.
- **Ext** is an external non-AI service (DuckDuckGo, news feeds, Open-Meteo, Frankfurter).

## 1. Data categories

| ID | Category |
|---|---|
| D1 | Saved memories (goals, preferences, facts) |
| D2 | User identity: name |
| D3 | Private projects: name, instructions, status, notes, to-dos |
| D4 | Conversations: earlier messages, local-model answers |
| D5 | Private documents and Knowledge (uploads, library, saved items) |
| D6 | Study context: ticked memories/projects, progress, weak topics |
| D7 | Task context: picked document/project/text |
| D8 | Career data: resume, job descriptions |
| D9 | Voice audio |
| D10 | Device status (not personal; listed for completeness) |

## 2. Windows (backend is the enforcement point)

| Feature | Data | Destination | Permission | Enforced at |
|---|---|---|---|---|
| Chat (local) | D1 | L | `assistant.memories.local` + memory switch + project memory | `agent._prepare`, `search_memory` tool |
| Chat (local) | D2 | L | `assistant.preferences.local` | `agent._prepare` |
| Chat (local) | D5 | L | `assistant.documents.local` | `document_context`, `forced_document_context`, `knowledge_base_search`, project branch of `_prepare` |
| Chat (local) | D3 projects/tasks records | L | `assistant.records.local` | `agent._live` (local categories removed) |
| Chat (local) | D4 this chat's history | L | — (the chat itself) | `_prepare` window |
| Chat (local) | model-written web query | Ext (DuckDuckGo) | **fixed: must not repeat D1/D2/D3/D5 from this turn (7.3.1)** | `agent.web_search` + `carries_personal`; sent queries disclosed |
| Chat (local) | user's own question | Ext (news/web/weather/FX) | Live sources settings | `realtime.lookup` (question text only) |
| Chat (online) | question; earlier answers from online models; public evidence | O | the user picks an online model **and** `providers.access.online` (7.3.2) | `agent.run_agent` / `stream_agent` (refuse), `providers.route` (Auto router stays local), `agent.stream_cloud` (the only `providers.stream_chat` caller) |
| Chat (online) | D1, D2, D3, D4 local answers, D5 | O | **never (fixed rule)** | `stream_cloud`, `cloud_history`, `local_records_reply` |
| Project chat (online) | — | O | refused | `run_agent` / `stream_agent` / `main._chat_model` |
| Study | D6 ticked memories / projects | L only | `study.memories.local` / `study.projects.local` + memory switch + per-course ticks | `study_plus.brain_context` |
| Study | D6 progress, weak topics | never to the Assistant | fixed rule | Study store separate; no Assistant read path |
| Tasks | D7 | L only | `tasks.documents.local`; only the picked source | `task_runner.load_source` |
| Career, News AI, MCQ | D8 (Career) | L only | — | `get_llm` (Ollama only) |
| Paired phone (companion) | owner data via token | — | `/privacy/*` local-only; guests get no owner data | `local_only`, `run_guest` |
| Voice | D9 | L (faster-whisper) | — | `transcribe.py` |

## 3. Android (ViewModel and services are the enforcement point)

| Feature | Data | Destination | Permission | Enforced at |
|---|---|---|---|---|
| Chat | D1 | L | `assistant.memories.local` (includes memory switch) + project `useMemory` | `AppViewModel.answer` → `ChatPromptAssembler` (7.3.2) |
| Chat (any online) | everything online | O | `providers.access.online` (= "Allow online AI", 7.3.2 consent cell) | `RoutePolicy` via `g.onlineAllowed` |
| Chat (online, final check) | D1–D5 | O | `ChatPromptAssembler.validateOnline` refuses to send a prompt containing denied material (the phone answers instead) | `AppViewModel.answer` |
| Chat | D1 | O | `assistant.memories.online` (7.2.1 "share memories online", off by default) | `onlinePrompt` |
| Chat | D2 | L / O | `assistant.preferences.local` / `.online` | `buildNamed` calls |
| Chat | D5 library, Knowledge, project documents | L | `assistant.documents.local` | `docIds`, `knowledge` |
| Chat | D5 | O | `assistant.documents.online` + **consent each question/chat** | `docsConsented`, `send()` consent dialog |
| Chat | D3 records (context finder, mentioned project, live records) | L | `assistant.records.local` | `mentioned`, `personal`, `liveNeeds` |
| Project chat | D3 instructions, notes, to-dos, documents | O | consent dialog before sending (**text fixed 7.3.1**: names the instructions) | `send()` |
| Chat | D4 earlier messages | O | `assistant.chat_history.online` | `companionOnline`, `onlinePrompt` history |
| Chat | evidence | O | public only; local records "used on the phone only" | `evidenceCtx(online = true)` |
| AI tools (summaries, Studio, Resume, Career, Tasks) | D4, D5, D7, D8 | O | **consent dialog when the first route is online** (online routes always come before the phone, so there's no silent fallback) | `aiTask` |
| Career "suggest learning projects" | D8 (skills from the resume, job title) | O | **fixed 7.3.1: now asks** (was sent without asking) | `CareerState.suggestProjects` |
| Study | D6 | L only (phone model) | `study.*` + ticks | `StudyService.brainContext`, `StudyState.deviceAi` |
| Tasks | D7 | L / O (asks) | `tasks.documents.local` + `aiTask` consent | `TaskState.loadSource`, `callModel` |
| Voice | D9 | on-device recogniser; Android's standard recogniser may send audio to its provider (named where Android tells) | `voice.recognition.online` (7.3.2): undecided = asked before first use; refused or unreadable = stop; never a silent fallback | `Voice.listen` (every recogniser), `VoiceErrors.startDecision` / `failureDecision` |
| Backup to Google Drive | encrypted backup file | Ext (Google Drive) | `backup.cloud.online` (7.3.2) + known account + encryption; the disclosure names every destination, what is sent and the operation | `Disclosure.backup`, `DriveState.enqueue` (the only queue entry), `DriveUploadWorker` (a revoke stops queued uploads) |
| Backup restore | consent | — | online permissions can't be turned on by a restore | `ConsentStore.restoreFrom` |

## 4. Web (browser is the enforcement point; no server)

| Feature | Data | Destination | Permission | Enforced at |
|---|---|---|---|---|
| Chat | D1 / D2 | L (WebLLM) | `assistant.memories.local` / `.preferences.local` | `app.js deviceChat` |
| Study | D6 ticked memories | L | `study.memories.local` | `study-local.js brainContext` |
| Anything | any | O | no online providers in the Web app | — |
| Voice | D9 | the browser maker's speech service | one-time notice and agreement (`abhify_sr_consent`) | `app.js` voice |

## 5. Confirmed privacy defects (prioritised) and status

| ID | Severity | Platform | Defect | Status |
|---|---|---|---|---|
| **PRIV-A1** | High | Android | After an on-device recognizer failure, voice **silently** switched to Android's standard recognizer, which may send audio to Google, while the screen still said "recognized on this phone (no internet)". A silent fallback and a false disclosure | **Fixed 7.3.1.** Refuses with a clear message unless the user turns on the new opt-in; the label follows reality. Tests: `PrivacyHardening731Test` |
| **PRIV-W1** | Medium | Windows | A **model-written** `web_search` query (local chat with tools) could repeat memories, the name, document or project text to DuckDuckGo, with no disclosure of the query | **Fixed 7.3.1.** Refused when it repeats this turn's personal text; every sent query shown under the answer ("Searched the web for: …"). Tests: `test_privacy_731.py` |
| **PRIV-A2** | Medium | Android | Career "Suggest learning projects" sent resume-derived skills and the job title online **without asking** (`sensitive = null`) | **Fixed 7.3.1.** Asks first, like the other resume features |
| **PRIV-A3** | Low | Android | The project-chat online consent didn't mention that the project's **instructions** are sent | **Fixed 7.3.1.** Text names them |
| **PRIV-A4** | Medium | Android | On phones **without** an on-device recognizer, Android's standard recognizer (possibly online) was used without a one-time notice | **Fixed 7.3.2.** Consent cell `voice.recognition.online`: asked before first use (provider named), independent switch, a revoke applies to the next request, unreadable = stop. Tests: `Consent732Test` |
| **PRIV-X2** | Low | Android | The online consent named only the first provider; with fallback providers on, a failure continues to the next one | **Fixed 7.3.2.** Every provider is named in the order tried (`Disclosure.onlineProviders`). The backup reading of X2 is covered too: Drive uploads disclose every destination and block unknown accounts |
| **PRIV-X3** | Info | All | The user's own custom instructions are sent with online prompts on Android (disclosed on the Privacy screen) | By design. Review in the 7.3.2 consent UI |

**No defect found in:**
- the Windows cloud path (7.2.1 F1/F1b filtering held: fake-provider payloads clean with every local permission granted);
- Windows Study, Tasks, Career, News (local runtime only);
- Android Study (phone model only);
- the Web (no online path);
- consent revocation (applies to the next request);
- unreadable consent (denies; never widens).

## 6. Verification

- **Windows `test_privacy_731.py` (10 tests):**
  - a fake online provider records the request bodies;
  - planted markers for memory, name, project instructions, project status and document;
  - every local permission granted, and no marker in any online payload;
  - project questions make 0 provider calls;
  - a corrupt consent file never widens access;
  - the web-search refusal sends nothing to the (faked) DuckDuckGo;
  - sent queries are disclosed;
  - `providers.stream_chat` has a single caller.
- **Android `PrivacyHardening731Test` (6 tests):**
  - the voice fallback decision table and its wiring;
  - the Career consent;
  - the project-chat disclosure;
  - route order (online before phone);
  - Study is phone-only.
- **Existing:** `test_privacy_721.py`, `test_consent_73.py`, the consent JS harness and `ConsentPolicyTest` still pass.
- **Full suites (2026-11-26, final code):**
  - backend 960 passed, 0 failed, 3 expected skips;
  - Android 585 tests, 0 failures, 4 skipped;
  - lint 0 errors.
- **Packages and devices:** packages were not rebuilt in this milestone; the fixes are in the source tree. Nothing here is a physical-device result.

## 7.4.0-dev.1 additions (7.3.3 memory, 7.3.4 semantic search, 7.4 calendar and Focus)

| Feature | Platform | Data | Destination | Permission | Enforced at |
|---|---|---|---|---|---|
| Memory details and weekly review | all | D1 (memory metadata: purpose, retention, last used) | L | (viewing your own memories needs no permission) | Windows `memory_service` side file `data/memory/meta.json`, history `events.jsonl` (actions only, no content); Web localStorage `abhify_memory_events`; Android prefs `memory_weekly_closed_at` |
| Assistant saves a memory | Windows | D1 | L | explicit "remember…" request in the user's own turn | `agent.save_memory` + `memory_review.is_remember_request` |
| Expired memory | all | D1 | — | never used in answers; kept until deleted | `memory_context` / `deviceChat` filter / Android `!it.expired()` |
| Semantic search | Windows | D1, D5, chats, lessons, stories, projects | L (Chroma `abhify_personal_v1`, Ollama embeddings) | **`search.semantic.local`** (new, null until opted in) + each source's own cell | `semantic_search._allowed`, items re-checked at query time |
| Semantic search | Android | chats, memories, notes | L (`semantic_index.json`, on-device embedder) | **`search.semantic.local`** + `assistant.memories.local` / records cell | `V40State.searchByMeaning` |
| Semantic search | Web | chats, memories, Study lessons/stories | L (in the browser) | **`search.semantic.local`** | `localPersonalSearch` |
| Calendar | all | imported events | L (`data/calendar.json`, Android `calendar.json`, Web `abhify.calendar.v1`) | none (the user picks the file) | never sent; backups only |
| Focus | all | sessions, labels, read-only task titles | L (`data/focus.json`, Android `focus.json`, Web `abhify.focus.v1`) | none | never sent; linked items are never changed |

None of the new features calls an online service. All new Windows routes are `local_only`, so a paired phone can't use them.

## 7.5.0-dev.1 additions (Personal Intelligence Hub)

| Feature | Platform | Data | Destination | Permission | Enforced at |
|---|---|---|---|---|---|
| Goals | all | titles, why, target dates, milestones, read-only link labels | L (`data/goals.json`, Android `goals.json`, Web `abhify.goals.v1`) | none (your own records) | never sent; linked items are never changed; in backups (Windows/Android) |
| Habits | all | titles, schedules, check-in dates | L (`data/habits.json`, Android `habits.json`, Web `abhify.habits.v1`) | none (your own records) | never sent or logged; in backups (Windows/Android) |
| Today with Abhi (Home) | all | today's events, focus totals, goal titles/progress, habit titles | screen only | none | built read-only from the files above (`hub.today_summary`, `hub-ui.js`, `TodayWithAbhiCard`) |
| Briefing: new sections | all | the same records + unfinished Study courses | screen only (Android also spoken on request, as before) | none | `hub_core.sections` / `hub-core.js` / `HubCore.sections` |
| Briefing: "From your memories" | all | goal-category memories (Windows `goal`, Android "Learning/Career goals", Web `goal`) | screen only | **`assistant.memories.local`** (read on every request) | `hub._goal_memories`, `hub-ui.js local.memories`, `hubInputs` |
| Goal from a memory | all | one memory's text copied into a new goal | L | none (the user picks the memory; the memory is unchanged) | `hub.goal_from_memory`, `HubStore.goalFromMemory` |

## 7.8.0-dev.1 additions (7.6 Learning & Career, 7.7 Research, 7.8 Abhi actions)

| Feature | Reads | Writes | Permission | Leaves the device |
|---|---|---|---|---|
| My skills, weekly report | Study records, career practice answers | Nothing | None (your own records, shown only to you) | Never |
| Saved jobs and match (Windows, Web) | Jobs file, My skills | Jobs file | None | Never |
| Research search | Chats, lessons, stories; memories, documents, notes | Nothing | `search.semantic.local`, plus `assistant.memories.local`, `assistant.documents.local` and `assistant.records.local` per kind | Never |
| Research brief | Pinned sources and notes | Notebooks file | Local model only (cloud choice falls back to local) | Never |
| Abhi actions | Your chat words (pattern match only), habits list | Goals, habits, calendar, focus, to-dos (Android), memories; actions file | `actions.propose.local` + the action type's switch (all off by default) | Never |

The actions activity log stores no content: only the action, status, time and the created item's id.

## 8.0.0 additions (7.9 Multimodal, 8.0 Personal AI OS)

| Feature | Reads | Writes | Permission | Leaves the device |
|---|---|---|---|---|
| Ask about an image (Windows) | The image you pick and your question | Nothing (the image isn't stored) | None (you start it); an image model only after you press Download | Never: it goes only to Ollama on this computer, never to an online provider |
| Text from an image (Android) | The image you pick | Only what you choose: a note, a research source or a chat attachment | The existing text-recognition permission (asks first) | Never: ML Kit on the phone (its usage statistics are disclosed in setup, as before) |
| Voice-first mode | Your speech (the existing voice engines) | Chat messages, as for any voice question | The existing voice consent (the browser's online speech still needs its one-time consent) | As before for each voice engine; nothing new |
| Multi-step plans | Your chat words (pattern match only) | Goals, habits, calendar events; actions file | `actions.propose.local` + each step's action type switch | Never |
| AI-suggested actions | Your chat words (request-like messages only), sent to the local model | The same as an action, after Do it | **`actions.suggest.local`** + `actions.propose.local` + the switch | Never: local Ollama, the loaded on-device model or the phone's model; an online default model is refused |
| Abhi overview, monthly review | Today, goals, habits, focus, Study and career practice, research list, actions log | Nothing | None (your own records, shown only to you) | Never |
| Habit reminders | Habits with a reminder time | Today's reminded keys (no content) | Android: the existing notification permission | Never |

## 10.0 additions

| Feature | Reads | Writes | Permission | Leaves the device |
|---|---|---|---|---|
| Outbound gate for content-free requests (Windows, dev.1) | The address of a news feed or an article you open | `logs/egress_activity.jsonl`: time, purpose, host, decision (no addresses, no text) | None (no user content is sent) | Only the request for a public feed or page, to an allowed host |
| Integrations (all three, dev.4) | The connection list and the firewall's logs | Nothing (turning off uses each feature's own setting) | None | Never |
| Weather and exchange rates (phone, dev.4) | The place and currencies you set | Nothing new | **`live.info.online`** (existing phones keep their setting; new phones are asked) | The place or currencies only, to Open-Meteo / Frankfurter |
| Tool log (Windows, dev.1) | The names of the tools an answer used | `logs/tool_calls.jsonl`: time, tool names, online or not | None | Never |
| Backups (Windows, phone, dev.1) | Every file and table in the data inventory | A backup file you create | As before | Only if you choose an encrypted Drive backup, as before |

## 9.9 additions (Multimodal 2.0)

| Feature | Reads | Writes | Permission | Leaves the device |
|---|---|---|---|---|
| Read text in images (Windows) | The image you pick, paste or drop; scanned pages of PDFs you upload to Knowledge, attach in Chat or keep in a watched folder | Nothing by itself; what you save (Knowledge, a notebook note) and the indexed text of a Knowledge upload | **`media.ocr.local`** (undecided until you choose) | Never: Windows' own text recognition on this computer; no download |
| Hindi text in images (Android) | The image or scanned page, as before | As before | The existing text-recognition permission; the script is a setting (English by default) | Never: ML Kit's Devanagari model in the app |
| Take a photo (Android) | The photo the phone's camera app saves into Abhify's cache | Nothing (the photo is deleted after reading) | None: the phone's camera app takes it; Abhify has no camera permission | Never |
| Share to Abhify (Android) | The image, PDF or text another app shares | A chat attachment or the chat box (not sent) | None to receive a share; text recognition asks first, as for any image | Never |
| Transcripts (all three) | A transcription result, or a .srt / .vtt / .txt / .md file you choose | Text and times only, never audio: `data/transcripts/*.json` (Windows), Library documents of kind "Transcript" (Android), this browser's storage (Web) | **`media.transcripts.local`** (undecided until you choose) | Never |
| Transcribe a recording on the phone (Android 13+, when supported) | The audio or video file you pick (decoded into the app's cache, then deleted) | Nothing until you press Save | The existing microphone permission (the recognizer requires it; nothing is recorded); only the **on-device** recognizer is used | Never: the standard recognizer, which may go online, is never used for files |
| Search my transcripts (all three) | Your saved transcripts (Windows: also research notebooks and the Knowledge Graph) | Windows: the local search index gains transcript windows (derived data, removed when the switch is off) | **`search.transcripts.local`** + local search (undecided until you choose) | Never |
| Search text read from images (Windows) | Readings saved to Knowledge from Ask about an image | Nothing new (Knowledge's own index) | **`search.image_text.local`** + local search + Your documents | Never |
| Search video scenes (Windows) | Scene descriptions saved with a video transcript | The local search index gains scene items | **`search.video_scenes.local`** + local search | Never |
| Video scenes (Windows, off by default) | The video's keyframes, in memory | Scene times (and one-line descriptions if asked) in the transcript you save | None beyond keeping transcripts; you tick it per video | Never: PyAV and the local image model |

The new Windows routes (`/os/*`, `/vision/*`, `/actions/plan`, `/actions/suggest`) are `local_only`, so a paired phone can't use them.
