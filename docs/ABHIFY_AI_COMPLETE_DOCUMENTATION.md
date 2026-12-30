# Abhify.AI: complete documentation (release 7.2.1)

**Status of this document:** canonical. This is the authoritative technical and product description of the 7.2.1 release. It describes what the source code does today.

**How to read it:**
- Status labels are used throughout:
  - **Implemented**: in the code and tested.
  - **Partial**: in the code, incomplete or insufficiently tested.
  - **Hidden**: in the code, switched off in this build.
  - **Planned**: not in the code.
  - **Deprecated**: kept for compatibility.
- The roadmap (§31) is kept separate from implemented functionality.

**Sources:** the source tree at 7.2.1, plus the reports in `docs/`. Historical per-version reports were removed at the 7.2.1 consolidation (tracked ones remain in Git history); `docs/README.md` lists what is kept. No secrets are reproduced here.

---

## 1. Product overview and purpose

Abhify.AI is a **local-first, privacy-first personal AI workspace**. It is used for:
- learning and interview preparation;
- a personal knowledge base;
- AI-assisted productivity;
- news;
- voice conversation.

**It runs as three independent installations:**

| Installation | What it is |
|---|---|
| **Windows desktop** | A local FastAPI backend with a web UI in an app window, using Ollama models on the PC |
| **Android** | A native Kotlin/Compose app with on-device llama.cpp models |
| **Standalone Web** | A static web app, with AI running in the browser through WebGPU |

**Principles:**
- **Each installation is independent.** There is no shared runtime, no shared database and no automatic sync.
- **Local models are the default.** Online AI providers are optional, explicitly configured and off by default.
- **Personal data stays on the device** unless the user explicitly chooses otherwise.

---

## 2. Feature inventory (7.2.1)

| Area | Feature | Windows | Android | Web | Status |
|---|---|---|---|---|---|
| Assistant | Chat with local model, streaming, stop, regenerate, model choice per chat | ✓ | ✓ | chat only (no stream/stop/regenerate) | Implemented |
| Assistant | Live information (news, web, weather, FX) with citation checking | ✓ | ✓ | — | Implemented (weather/FX opt-in) |
| Assistant | Optional online providers (Gemini, Groq, OpenRouter, custom) | ✓ | ✓ (+ optional server) | — | Implemented, off by default |
| Assistant | Voice: speech-to-text, read-aloud, wake word | Whisper local, SAPI wake word (opt-in) | platform STT/TTS, Vosk wake (opt-in) | browser STT (consent) | Implemented |
| Memory | Personal memories ("remember that…"), memory switch, deletion | ✓ | ✓ (+ review queue) | ✓ (no viewer) | Implemented / Partial (Web) |
| Study | Courses (5 tracks + custom), preferences, layered lessons, tutor, unlimited MCQs, spaced repetition, dashboards, capstone | ✓ | ✓ | ✓ (on-device AI) | Implemented |
| Study | Interview plan from job description, STAR stories, mock interview, resume tailoring, progress report, model quality check, Mermaid diagrams (text on Android) | ✓ | ✓ | ✓ | Implemented |
| Study | Personal context per course (opt-in; respects memory switch) | ✓ | ✓ | ✓ (memories only) | Implemented |
| Study | Daily reminder, offline lesson packs, home-screen widget | — | ✓ (off by default) | — | Implemented |
| News | News Center: categories, search, reader, AI summary, saved list | ✓ | ✓ | cached/sample only | Implemented / Partial (Web) |
| Knowledge | Documents, folder watcher, local RAG, upload delete with Trash | ✓ | ✓ (OCR, hybrid search) | — | Implemented |
| Workspace | Projects, AI Task Runner, agent plan/apply/undo | ✓ | ✓ (+ to-dos with due dates) | — | Implemented |
| Career | MCQs from resume/topic, question bank, job match (Android) | ✓ | ✓ | legacy tabs | Implemented |
| System | Model setup and library, hardware advice, performance, diagnostics, backups, phone companion | ✓ | ✓ (setup wizard, model manager) | device model only | Implemented |
| Data | Encrypted Drive portability | code complete, **hidden** | engine only (tests) | engine only | Hidden (owner check pending) |
| Data | Study export/import | ✓ | ✓ | ✓ | Implemented |
| Brain | Unified consent, memory review on all platforms, unified search | — | partial | — | **Planned (7.3)** |

**Deprecated or legacy, kept for compatibility:**
- Windows `/news` (generators) and `brain.search`.
- Web Question Bank and MCQ tabs.
- Android old Learn screens and the "Resume Assistant (classic)".
- Android server sync (`sync/`): off by default; to be retired in 7.6 (decision D7).

---

## 3. Supported platforms

| Platform | Requirement |
|---|---|
| Windows desktop | Windows 10/11 64-bit; per-user install without admin rights; Ollama for AI (the setup wizard can install it); 8 GB RAM minimum (16 GB recommended); a GPU is optional |
| Android | Android 10+ (minSdk 29), arm64; 6–8 GB RAM recommended for the 1.5B model |
| Standalone Web | A browser with WebGPU (recent Chrome or Edge) for AI; static HTTPS hosting or localhost |

---

## 4. System architecture

```mermaid
flowchart TB
  subgraph WIN["Windows desktop: independent installation"]
    WL["launcher.pyw: tray, app window"] --> WUI["PWA UI (frontend/, desktop mode)"]
    WUI -->|"HTTP 127.0.0.1"| WB["FastAPI backend (backend/main.py)"]
    WB --> WSVC["Services: agent, memory, knowledge, study, news, projects, tasks, providers, realtime"]
    WSVC --> WDB[("%LOCALAPPDATA%/AbhifyAI: SQLite v7, Chroma, JSON stores, DPAPI secrets")]
    WSVC --> WAI["Ollama (local LLM + embeddings), Whisper STT"]
  end
  subgraph AND["Android: independent installation"]
    AUI["Compose UI + AppViewModel"] --> ASVC["Kotlin services: chat, memory, RAG, study, news, career, workspace"]
    ASVC --> ADB[("abhify.db v17, filesDir JSON, Keystore")]
    ASVC --> AAI["llama.cpp JNI (Qwen2.5 GGUF), bge-small, platform STT/TTS"]
  end
  subgraph WEB["Standalone Web: independent installation"]
    BUI["PWA UI (frontend/, web mode)"] --> BL["Local services: study-local.js, ondevice.js"]
    BL --> BDB[("localStorage, IndexedDB")]
    BL --> BAI["WebLLM on WebGPU"]
  end
  CP["Online AI providers: optional, explicitly configured, off by default"]
  WSVC -. "only with a chosen cloud model" .-> CP
  ASVC -. "only when online AI is enabled" .-> CP
  PH["Paired phone browser: optional companion"] -. "token, LAN opt-in" .-> WB
```

There is no arrow between the three installations. The phone companion is an optional, token-protected way for a phone browser to use **the desktop's** backend. It is not a sync mechanism.

---

## 5. Frontend architecture (Windows and Web)

**Files:**

| File | Purpose |
|---|---|
| `frontend/index.html` | Shell. `<meta name="abhify-platform" content="desktop|web">` selects the mode |
| `frontend/app.js` (~4,700 lines) | Navigation (Home, Assistant, Study, News, More), chat, voice, news, knowledge, projects, tasks, settings, companion, command palette (Ctrl+K) |
| `frontend/study-ui.js` | Study tab: Today, Courses, Interview plan, STAR, Mock interview, Resume, Discover, report |
| `frontend/study-core.js` | Shared Study rules (port of `backend/study_core.py`) |
| `frontend/study-local.js` | Study without a backend: answers the same `/learn/*` routes in the browser |
| `frontend/ondevice.js` | WebLLM engine, model catalog, on-device chats and memories (IndexedDB) |
| `frontend/vault.js`, `sync-core.js`, `datasync-ui.js` | Encrypted portability (hidden) |
| `frontend/sw.js` | Service worker: shell precache; API paths are never cached; one reload per update |
| `frontend/vendor/` | Vendored, hash-pinned WebLLM and Mermaid. There are no CDN calls |

**Mode switch:**
- In Web mode `apiCandidates()` returns nothing, so the app never contacts a backend.
- Study uses `study-local.js`.
- Chat uses `deviceChat()`.

---

## 6. Backend architecture (Windows)

- **Entry:** `desktop/launcher.pyw` starts uvicorn in-process (single instance via `run/backend.json`, port memory, tray), then opens an Edge/Chrome `--app` window.
- **API:** `backend/main.py` (~218 routes).
- **Security middleware:**
  - `companion_guard`: CSRF and cross-origin guard, DNS-rebinding Host check, paired-device allow-list.
  - `local_only` dependency on admin, system and personal-data routes.
  - Path redaction for remote callers.
  - Log redaction.

| Module | Role |
|---|---|
| `agent.py` | LangGraph ReAct agent, prompt building (`_prepare`), streaming, cloud path (`stream_cloud`, `cloud_history`) |
| `memory_service.py`, `database.py` | Conversations, messages, memories (FTS5), preferences; migrations v1–v7 |
| `knowledge.py`, `document_indexer.py`, `folder_watcher.py` | Chroma index, chunking, folder watcher, upload delete with Trash |
| `realtime.py`, `citations.py` | Live evidence (news, web, weather, FX, projects, tasks, system) and citation integrity |
| `providers.py`, `secure_store.py` | Online providers (keys in DPAPI) |
| `study.py`, `study_core.py`, `study_plus.py`, `study_sync.py` | Study (storage `data/study.json`), shared rules, dev.2 extras, Drive merge rules (not connected) |
| `news_center.py` | News Center |
| `projects.py`, `task_runner.py`, `insights.py`, `brain.py`, `intelligence.py` | Workspace, task runner, home dashboard, briefing, focus |
| `system_service.py`, `hardware_advisor.py`, `setup_manager.py`, `updates.py` | Models, hardware advice, setup, signed updates (unconfigured) |
| `transcribe.py`, `wakeword.py`, `identity.py`, `model_switch.py` | Voice and identity |
| `companion.py`, `membership.py` | Phone companion |
| `datasync_*`, `vault_crypto.py`, `sync_core.py`, `drive_client.py`, `google_oauth.py` | Encrypted Drive portability (hidden) |
| `local_file_service.py` | Data root, settings, backups |

---

## 7. Android architecture

- **App shell:** a single Activity (`ui/MainActivity.kt`) with a route enum and tabs: Home, Assistant, Study, News, More.
- **State:** state lives in `ui/AppViewModel.kt` (large) plus per-area state holders.
- **App-wide singletons:** `AppGraph.kt`.

| Area | Packages |
|---|---|
| Chat and AI | `llm/LlmEngine.kt` (JNI to `cpp/abhify_llm.cpp`), `ai/HybridAi.kt` (routing DEVICE/AUTO/ONLINE), `providers/`, `chat/PromptBuilder.kt`, `intel/` (Brain planner, Realtime, Citations) |
| Memory | `memory/MemoryKit.kt` (retrieval, sensitive check), `memory/MemoryReview.kt` (review queue) |
| Knowledge | `docs/` (Library BM25, RagIndex, Retrieval RRF, Embeddings), `ocr/` (ML Kit, consent) |
| Study | `learn/StudyCore.kt`, `StudyService.kt`, `StudyWork.kt` (reminder, packs), `StudyWidget.kt`; old Learn (`Srs.kt`, `Studio.kt`) |
| Others | `news/`, `career/`, `workspace/`, `task/`, `agent/`, `voice/`, `device/`, `model/`, `backup/`, `drive/`, `vault/` (engine only), `sync/` (legacy server sync, off) |

**Data:**
- `abhify.db` (ChatDb **v17**, additive migrations V3–V17).
- `filesDir`: `study.json`, `tasks.json`, `projects.json`, `career_mcq.json`, …
- Keystore aliases: session, provider keys, backup passphrase.
- `allowBackup=false`.

**Permissions (7.2.1):**
- INTERNET, ACCESS_NETWORK_STATE.
- FOREGROUND_SERVICE, FOREGROUND_SERVICE_DATA_SYNC.
- POST_NOTIFICATIONS: asked when needed.
- RECORD_AUDIO: asked on tap.
- Plus permissions added by libraries.
- `REQUEST_INSTALL_PACKAGES` was **removed** in 7.2.1.

---

## 8. Standalone Web architecture

| Concern | How it works |
|---|---|
| Runtime | No backend. All data is in this browser. AI is WebLLM on WebGPU after a **confirmed** download (size shown, storage checked) |
| Works | Chat, memories ("remember that…"), Study (complete, `study-local.js`), voice through browser speech recognition (consent notice), read-aloud, theme and layout |
| Desktop-only | Knowledge, Projects, Task Runner, live News, Discover, memory viewer. This is decision D10 |
| Data loss risk | Clearing site data removes everything; Study offers Export |

---

## 9. Personal AI Brain: architecture and implementation status

**Target design:** `docs/PERSONAL_AI_BRAIN_STRATEGIC_ARCHITECTURE.md`. It covers:
- intent, context resolver, consent policy, memory, retrieval, planner, model router, tool registry, approval, history.

**Implemented in 7.2.1 (pieces of that design):**
- Intent and focus detection (`intelligence.py`, `intel/Brain.kt`).
- Live-evidence resolver (`realtime`).
- Memory retrieval with switches.
- Project-scoped context.
- Study per-course opt-in context with "Used:" labels.
- Agent tool typing: READ / REVERSIBLE / SENSITIVE refused.
- Cloud-prompt filtering: since 7.2.1, local records, memories, documents, the user name and local-model history are never sent online.

**Added in 7.3.0-dev.1 (M1, in testing):**
- Unified consent: one `ConsentPolicy` per platform (`backend/consent.py`, `frontend/consent.js`, `brain/ConsentPolicy.kt`), checked in the service layer before any personal data is retrieved. It is deny by default and read on every request, so a revoke applies to the next answer.
- The Privacy Center screen on all three platforms, with a grant/revoke audit log that never records content.
- "Used:" labels under Assistant answers list exactly which items were used.

**Not implemented (planned for 7.3 M2–M4):**
- Memory review on Windows and Web.
- Unified local search.

```mermaid
sequenceDiagram
  participant U as User
  participant UI as Screen
  participant A as agent._prepare / AppViewModel.answer
  participant M as Memory (switch + project scope)
  participant K as Knowledge (project-scoped in project chats)
  participant R as Realtime (external-only for cloud)
  participant L as Model (local default; cloud only if chosen)
  U->>UI: message
  UI->>A: text + model + project
  A->>M: memories (only if memory on and project allows)
  A->>K: documents (when asked or in project)
  A->>R: live evidence if needed
  A->>L: prompt
  L-->>UI: answer + sources + context labels
```

---

## 10. Local AI models: installation, selection, execution

| Platform | Runtime | Models | Installation | Selection |
|---|---|---|---|---|
| Windows | **Ollama** (local HTTP) | Profiles in `system_service.py`: Minimal `qwen2.5:1.5b`, Balanced `qwen2.5` (7B), Quality `qwen2.5:14b`; embeddings `nomic-embed-text`. Catalog with registry digests: `backend/model_catalog.json` | Setup wizard and Model Library. Downloads need **confirmation** (size shown). The Ollama installer is Authenticode-checked | `hardware_advisor` recommends by RAM/VRAM. The user picks a default and can pick per chat; it is never silently swapped. `LLM_MODEL` / `EMBED_MODEL` env overrides |
| Android | **llama.cpp** (JNI, CPU; Vulkan only per validated model) | `assets/model_catalog.json`: Qwen2.5 1.5B and 0.5B Instruct Q4_K_M (pinned revision and SHA-256); embeddings bge-small (optional) | Setup wizard and Models screen. Resumable download, SHA-256 verified, then a real self-test answer before activation | `ModelSelector` (RAM/storage margins), `GpuPolicy` per model, `ai_mode` DEVICE/AUTO/ONLINE |
| Web | **WebLLM** (WebGPU) | Qwen2.5 1.5B, Llama 3.2 1B (`ondevice.js` MODELS) | Confirm dialog, storage check, persistent storage request | Chosen by device capability |

**Model quality check** (Study): 3 fixed probes per model, giving good, weak or poor. It never blocks a model.

---

## 11. Chat and assistant

- **Prompt building:**
  - system prompt + identity + preferences;
  - memories, when the memory switch is on;
  - document excerpts, on document intent or in project mode;
  - project brief;
  - live evidence.
- **Tools** (local models only, intent-gated): `knowledge_base_search`, `search_memory`, `save_memory` (explicit request only), `web_search`.
- **Turns with live evidence** run with no tools.
- **Citations** are checked after generation. An invalid source is removed; an unsupported claim is marked.
- **Cloud models** are sent only:
  - the question;
  - previous exchanges that a cloud model answered;
  - external live evidence (news, web, weather, FX).
- **A question that needs local records** is answered by the app itself, and the provider is not called.
- **Voice:**
  - Desktop: Whisper speech-to-text and browser read-aloud.
  - Microphone level handling (7.2.1): faint speech is transcribed. Only true silence produces "No sound reached Abhify.AI…", with the mute key and Windows privacy hints.
  - Wake word: opt-in, and paused after each update.

---

## 12. Study and learning

**Spec:** `docs/specs/ABHIFY_STUDY_V1.md`.

**Shared rules and checks:**
- One set of rules exists in three implementations: `study_core.py`, `study-core.js` and `StudyCore.kt`.
- They are checked against `backend/tests/data/study_cases.json`, regenerated with `python backend/tests/make_study_cases.py`.

**Storage:**
- One JSON file: `data/study.json` (Windows), `filesDir/study.json` (Android), localStorage `abhify.study.v1` (Web).
- Schema 1. Writes are atomic, with a `.bak` copy. An unreadable file is kept aside as `study.corrupt-*.json`, and a newer schema is refused.

**AI:** local only; on Windows a cloud choice falls back to the local default.

**Personal context:** opt-in per course, using only the ticked items. It is empty whenever the global memory switch is off (7.2.1); the ticked items are kept.

---

## 13. News

`news_center.py` / `news/NewsCenter.kt`:
- RSS catalog (`news_sources.json`), Google News search, reader with summary.
- The AI summary uses no tools, no memory and no history.
- Content is fenced as untrusted data.
- The Web build shows cached or sample stories only.

---

## 14. Knowledge Center and documents

**Windows:**
- Uploads (`/knowledge/upload`: pdf, txt, md) and a watched folder (txt, md, py, pdf; secrets and VCS folders skipped).
- Chroma collection `knowledge_base` with `nomic-embed-text`; chunks of 1,000 characters with 150 overlap.
- Changing the embedding model requires a rebuild; the old index is kept until the new one is validated.
- **Delete (7.2.1):** `DELETE /knowledge/documents/{name}?confirm=true` (this computer only). It removes the chunks, the record and project references, and moves the original to `data/documents/trash/<date>/`. Trash is purged after 7 days.
- Documents are **shared knowledge** by design. Project chats are additionally limited to their own documents (owner decision, 2026-11-25).

**Android:**
- `library_docs`, `doc_chunks` (+ FTS4), `chunk_vectors`.
- Hybrid BM25 + cosine with RRF.
- OCR with consent.
- Online use of document text only with per-session consent.

---

## 15. Local RAG and semantic search

```mermaid
flowchart LR
  Q[Question] --> I{Document intent or project chat?}
  I -- no --> A[Answer without documents]
  I -- yes --> S[Similarity search: Chroma k=4 / Android hybrid BM25 + vectors + RRF]
  S --> F{Project chat?}
  F -- yes --> P[Keep only this project's documents]
  F -- no --> G[All indexed documents]
  P --> C[Excerpts fenced as reference data] --> M[Model]
  G --> C
  M --> R[Answer + document sources]
```

**Unified search across chats, lessons and stories:**

| Platform | State |
|---|---|
| Windows `/search` | Names and metadata only (Partial) |
| Android UnifiedSearch | SQL LIKE across 10 types (Partial) |
| Unified semantic search | Planned (7.3) |

---

## 16. Memory and privacy controls

```mermaid
stateDiagram-v2
  [*] --> Saved: user says "remember…" (or approves a suggestion on Android)
  Saved --> Used: memory switch on AND (no project, or project allows memory)
  Saved --> Edited: user edits
  Saved --> [*]: user deletes (removed from retrieval)
  Used --> NotUsed: memory switch off / project memory off / Study course opt-out
```

| Control | Windows | Android | Web |
|---|---|---|---|
| Memory on/off | `memory_enabled` | `memories_enabled` | — |
| Chat history saving and retention | `save_history`, `history_retention_days` | — | — |
| Project memory | `use_memory` (also enforced in the memory tools, 7.2.1) | `useMemory` | — |
| Online | Memories, documents, local records and user name never sent; only cloud-answered history | `online_ai_allowed` (off), `online_ai_memories` (off), `online_history` (off for new installs since 7.2.1), `knowledge_online` (off) | none |

Android also has a memory review queue (conflict, duplicate, expiring, stale) and approval of suggestions.

### 16.1 Privacy Center: unified consent (7.3.0-dev.1)

One policy decides what each module may use, and where. Its rules are shared: `backend/tests/data/consent_cases.json` is passed by the Python, JavaScript and Kotlin ports.

| Permission (module · source · where) | Windows | Android | Web |
|---|---|---|---|
| Assistant · saved memories · on device | ✓ | ✓ | ✓ |
| Assistant · your name · on device | ✓ | ✓ | ✓ |
| Assistant · documents (Knowledge, project documents) · on device | ✓ | ✓ | — |
| Assistant · projects, to-dos, notes · on device | ✓ | ✓ | — |
| Study · memories ticked for a course | ✓ | ✓ | ✓ |
| Study · projects ticked for a course | ✓ | ✓ | — |
| Tasks · documents picked for the task | ✓ | ✓ | — |
| Online AI · memories / your name / document excerpts / earlier chat messages | never | ✓ (the 7.2.1 switches, migrated) | never |

**Rules:**
- **Deny by default.** An undecided, missing, unknown or unavailable permission is denied. If the stored choices can't be read, nothing personal is used, chat still answers, and the app says why; Reset restores safe defaults.
- **Read on every request.** A revoke applies to the next answer, with no restart.
- **The memory switch still wins** for memories and Study. Per-project memory and per-course ticks still apply.
- **Never used:** Study progress is never given to the Assistant, and Tasks never read documents the user didn't pick.

**Migration** (first start of 7.3; it changes nothing for an existing install):
- An existing install keeps its 7.2.1 behaviour. On Android, the online permissions take the current values of "Share memories with online AI", "Knowledge online" and "Send chat history online", and the name online stays as it was.
- A new install is asked once whether the Assistant may use memories; nothing is used until the user answers. On a new Android install, nothing personal is sent online.

**Storage:**

| Platform | Choices | Audit log | Backups |
|---|---|---|---|
| Windows | `config/consent.json` | `config/consent_audit.jsonl` | Included (the whole `config` folder) |
| Android | preference `consent_v1` | `consent_audit_v1` | Included; a restore can never turn an online permission on |
| Web | localStorage `abhify_consent_v1` | `abhify_consent_audit_v1` | — |

The audit log records time, grant/revoke and the permission, never content.

**Changing choices:** a paired phone can't change consent; `/privacy/*` is local-only on Windows.

---

## 17. Projects and tasks

**Windows:**
- Projects (`data/projects.json`; references to documents; recorded status).
- AI Task Runner (`data/tasks.json`; templates summary, study, quiz, news, custom).
- Agent plan/apply/undo: SENSITIVE actions are refused, REVERSIBLE ones need approval.
- There are **no to-dos with due dates** on Windows; these are planned for 7.4.

**Android:**
- Workspaces, notes and **to-dos with due dates**, with reminders.
- Projects and the Task Runner, unified search, agent tools.

---

## 18. Career and interview preparation

| Platform | What it has |
|---|---|
| Windows / Web | Career MCQs (document, topic, mixed), Study interview plan, STAR coaching, mock interview, resume tailoring (fact guard: no added numbers or skills) |
| Android | Also a full Career tab: resumes, job descriptions, match engine, interview practice, PDF/DOCX export. Resume text goes online only with consent |

---

## 19. Settings and system management

| Area | Windows | Android |
|---|---|---|
| Models and setup | Setup wizard, Model Library | Setup wizard, Models screen |
| System | Providers, Performance, System & data (diagnostics, backups, data location, updates) | Providers, storage, memory review |
| Phone access | Phone companion (off by default; pairing tokens; LAN opt-in) | — |
| Personalisation | Voice settings, wake word, assistant name and voice personalisation | Same |
| Backup | Desktop backups | Backup (optional AES-GCM), Drive (BackupPolicy: no plaintext automatic uploads) |

---

## 20. Platform independence and data locations

| Platform | Data location | Program location |
|---|---|---|
| Windows | `%LOCALAPPDATA%\AbhifyAI\`:<br>`data/abhify.db`<br>`data/chroma/`<br>`data/documents/uploads/`<br>`data/documents/trash/`<br>`data/*.json` (projects, tasks, career_mcq, study, agent_runs)<br>`data/backups/`<br>`config/settings.json`<br>`secrets/` (DPAPI)<br>`cache/news/`<br>`run/backend.json`<br>Override: `ABHIFY_DATA_DIR` | `%LOCALAPPDATA%\Programs\Abhify.AI\` (`runtime\`, `app\`) |
| Android | App-private storage:<br>`databases/abhify.db`<br>`files/*.json`<br>`no_backup/models/`, `vosk/` | — |
| Web | This browser's localStorage and IndexedDB for this site; the WebLLM model cache | — |

**Ollama models** (Windows) are stored by Ollama itself, typically in `%USERPROFILE%\.ollama`. They are never touched by Abhify install, upgrade or uninstall.

---

## 21. Database architecture

### Windows SQLite migrations

Append-only, backed up before migrating, rolled back on failure:

| Version | Adds |
|---|---|
| v1 | events |
| v2 | conversations, messages, memories (+ FTS5), app_settings, documents |
| v3 | FTS5 stemming |
| v4 | documents rebuilt (path_key, retries, embed_model) |
| v5 | members, invitations |
| v6 | model per conversation and message |
| v7 | sync_map, sync_meta, sync_stash |

### JSON stores

`projects.json`, `tasks.json`, `career_mcq.json`, `study.json` (schema 1), `agent_runs.json`.

### Android ChatDb

**v17**, additive SchemaV3–V17. It covers:
- conversations and messages (FTS4);
- memories (category, importance, confirmed, source, expires_at, use stats);
- library_docs, doc_chunks, chunk_vectors;
- workspaces, notes, tasks;
- career tables;
- Drive tables;
- saved_prompts.

### Integrity tool

`backend/tools/integrity_report.py` is read-only. It records row counts and SHA-256 per table and JSON store, plus the Chroma logical content.

---

## 22. API architecture (Windows backend)

**Base and access:**
- Base URL: `http://127.0.0.1:<port>` (port remembered; default 8000).
- **This computer only** routes use `local_only`.
- Other routes are reachable from paired phones only if they are on the companion allow-list (`companion.py`).
- OpenAPI docs: `/docs` (this computer only).

The complete route list below is generated from the running app's route table at 7.2.1:

Total: 213 method+path entries in 35 groups.

#### `/agent`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/agent/tools` | this computer only | The agent's typed tool registry (READ / REVERSIBLE / SENSITIVE) and its workflows. |
| POST | `/agent/plan` | this computer only | Read-only planning: sections with sources and proposals with ids. Nothing is changed. |
| POST | `/agent/apply` | this computer only | Applies only the approved REVERSIBLE proposals of a plan (link a document, add a next action) and verifies eac |
| POST | `/agent/undo` | this computer only | Reverts exactly what that run applied. |

#### `/agents`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/agents` | this computer only | 9.7: the Agent Workspace catalogue (agents.json) for this computer: what each agent does and never does, its steps and their risk, whether the current model is big enough. Read-only. |

#### `/backup`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/backup` | this computer only |  |
| POST | `/backup` | this computer only |  |
| DELETE | `/backup/{name}` | this computer only | 9.6: deletes ONE backup by exact name, with `confirm=true` |
| GET | `/storage` | this computer only | 9.6: sizes per category, backups with sizes, previews of the two safe cleanups |
| POST | `/storage/clean/{kind}` | this computer only | 9.6: `logs` (rotated app logs) or `temp` (leftover temporary files), with `confirm=true`; never the privacy log, a pending restore or recent chat files |
| GET | `/backup/export` | this computer only |  |
| POST | `/backup/restore/preview` | this computer only | 10.1: opens and checks a backup file (passphrase for `.abz`) and shows what it holds; returns a one-use token, nothing changes |
| POST | `/backup/restore/preview-local` | this computer only | 10.1: the same check for a backup already in this PC's backups folder, by its listed name only (e.g. a safety copy, which opens with this Windows account and no passphrase) |
| POST | `/backup/restore` | this computer only |  |

#### `/recovery-kit`

10.4.0-dev.3 (owner-approved): the Personal Recovery Kit. The Recovery Key or passphrase is only ever sent in a request
body to this computer, never echoed back, never logged; responses are `Cache-Control: no-store`.

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/recovery-kit/status` | this computer only | The last kit made on this PC (date, folder, size, verified time) and the remembered Key ID (an identifier, never the key) |
| POST | `/recovery-kit/browse` | this computer only | The drives (removable first) or the folders inside one path; no files are listed. Says whether a kit may be written there (never into the app's data, the app's folder, Windows or Program Files) |
| POST | `/recovery-kit/new-key` | this computer only | A new Recovery Key (160 random bits from the operating system), shown once; not stored |
| POST | `/recovery-kit/create` | this computer only | Makes a new kit folder in the chosen folder: encrypted backup (without the search index and phone pairings), manifest, guide and integrity report; read back and fully decrypted before success |
| POST | `/recovery-kit/info` | this computer only | What a kit is, from its plain files only (no key, nothing decrypted) |
| POST | `/recovery-kit/verify` | this computer only | File hashes against the manifest; with the key, also the full decryption, the sealed-manifest match and the database check |
| POST | `/recovery-kit/preview` | this computer only | Validates, unlocks and shows what a kit holds (counts only after the key opened it); returns a one-use token, nothing changes |
| POST | `/recovery-kit/cancel` | this computer only | Deletes the decrypted preview copy at once |
| POST | `/recovery-kit/restore` | this computer only | With `confirm=true`: stages the previewed kit through the existing restore (encrypted safety copy first, applied at the next start) |
| POST | `/recovery-kit/guide` | this computer only | The Recovery Guide again, made from the kit's plain manifest (never a secret) |

#### `/briefing`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/briefing` | this computer only | Next build: the personal briefing from local records only (projects, failed AI tasks, MCQ practice, last saved |

#### `/career`

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/career/mcq` | this computer only | One validated batch of personalised MCQs (resume/document, topic or both). Ask again for more: nothing repeats |
| POST | `/career/mcq/answer` | this computer only |  |
| GET | `/career/mcq/stats` | this computer only |  |

#### `/chat`

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/chat` | this computer; paired phones only if allow-listed |  |
| POST | `/chat/stream` | this computer; paired phones only if allow-listed | The same chat as /chat, streamed as newline-delimited JSON: {"type":"token","text"} … then {"type":"done", …}. |
| POST | `/chat/files` | this computer only | 8.11: attach a PDF, DOCX, TXT, MD, CSV, XLSX or PPTX to a chat (multipart `file`, optional `thread_id`). Read on this computer, kept 24 hours; the chat request lists the ids in `files`. Never sent online. |
| GET | `/chat/files` | this computer only | 8.11: the files attached to a conversation (`?thread_id=`). |
| DELETE | `/chat/files/{file_id}` | this computer only | 8.11: removes an attached file. |
| POST | `/chat/warm` | this computer; paired phones only if allow-listed | Called when the microphone starts: loads the chat model that will answer (the chosen one, never another) and,  |

#### `/companion`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/companion` | this computer; paired phones only if allow-listed |  |
| POST | `/companion/redeem` | this computer; paired phones only if allow-listed | A phone turns a single-use invitation into its own device credential (returned once). |
| POST | `/companion/register` | this computer; paired phones only if allow-listed | Public mode only: register this device as a restricted member. |
| GET | `/companion/admin` | this computer only | Everything the owner's membership screen shows. No secrets, no hashes. |
| GET | `/companion/invitations` | this computer only |  |
| POST | `/companion/invitations` | this computer only |  |
| POST | `/companion/invitations/{inv_id}/revoke` | this computer only |  |
| GET | `/companion/members` | this computer only |  |
| POST | `/companion/members/{member_id}/revoke` | this computer only |  |
| POST | `/companion/registration-mode` | this computer only |  |
| POST | `/companion/lan-access` | this computer only | Listen on all network interfaces (plain Wi-Fi HTTP) after the next restart. Off by default: |
| POST | `/companion/enable` | this computer only |  |
| POST | `/companion/pair` | this computer only | 10.1: a one-time pairing code (15 minutes, single use) for one of the owner's devices |
| POST | `/companion/certificate/renew` | this computer only | 10.1: a new certificate for HTTPS on the local network (after a restart) |
| POST | `/companion/token/renew` | the paired device itself | 10.1: swaps the device's key for a new one when it is over 7 days old; the old one works 5 more minutes |
| POST | `/companion/disable` | this computer only |  |

#### `/conversations`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/conversations` | this computer; paired phones only if allow-listed |  |
| GET | `/conversations/{conversation_id}` | this computer; paired phones only if allow-listed |  |
| DELETE | `/conversations/{conversation_id}` | this computer; paired phones only if allow-listed |  |
| DELETE | `/conversations` | this computer; paired phones only if allow-listed |  |

#### `/datasync`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/datasync/status` | this computer only |  |
| PUT | `/datasync/oauth-client` | this computer only |  |
| POST | `/datasync/connect` | this computer only |  |
| POST | `/datasync/connect/finish` | this computer only |  |
| POST | `/datasync/disconnect` | this computer only |  |
| POST | `/datasync/interop-check` | this computer only |  |
| GET | `/datasync/vault` | this computer only |  |
| POST | `/datasync/vault/create` | this computer only |  |
| POST | `/datasync/vault/confirm` | this computer only |  |
| POST | `/datasync/vault/join` | this computer only |  |
| PUT | `/datasync/kinds` | this computer only |  |
| POST | `/datasync/preview` | this computer only |  |
| POST | `/datasync/apply` | this computer only |  |
| GET | `/datasync/conflicts` | this computer only |  |
| POST | `/datasync/conflicts/{cid}` | this computer only |  |
| GET | `/datasync/deleted` | this computer only |  |
| POST | `/datasync/deleted/{tid}/restore` | this computer only |  |
| GET | `/datasync/history` | this computer only |  |
| GET | `/datasync/devices` | this computer only |  |
| POST | `/datasync/devices/{dev}/revoke` | this computer only |  |
| POST | `/datasync/identity/reset` | this computer only |  |
| GET | `/datasync/backups` | this computer only |  |
| GET | `/datasync/backups/drive` | this computer only |  |
| POST | `/datasync/backups` | this computer only |  |
| GET | `/datasync/backups/{name}` | this computer only |  |
| POST | `/datasync/backups/drive/{file_id}/fetch` | this computer only |  |
| POST | `/datasync/restore/preview` | this computer only |  |
| POST | `/datasync/restore/apply` | this computer only |  |

#### `/discover`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/discover` | this computer only | Next build: Study → Discover (live MIT OCW, OpenStax, Wikibooks + provider search links; cost only as the sour |

#### `/eval`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/eval/retrieval` | this computer only | 5.6: local AI-quality check on a built-in synthetic set (no user data): precision@k of search and related docu |

#### `/generate-mcq`

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/generate-mcq` | this computer; paired phones only if allow-listed |  |

#### `/generate-question`

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/generate-question` | this computer; paired phones only if allow-listed |  |

#### `/health`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/health` | this computer; paired phones only if allow-listed |  |

#### `/identity`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/identity` | this computer only | 7.1.0-dev.2: the assistant's name on this computer, the default, suggestions and the wake phrases it implies. |

#### `/knowledge`

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/knowledge/upload` | this computer; paired phones only if allow-listed |  |
| GET | `/knowledge/upload/jobs` | | 8.13: uploads indexed in the background (`POST /knowledge/upload?background=true`) with their progress (done/total/percent) and a plain error |
| GET | `/knowledge/upload/jobs/{jid}` | | 8.13: one background upload: state indexing/done/error, progress, chunks |
| GET | `/knowledge` | this computer; paired phones only if allow-listed |  |
| GET | `/knowledge/status` | this computer; paired phones only if allow-listed |  |
| DELETE | `/knowledge/documents/{name}` | this computer only | 7.2.1: delete a document added through the app: removed from search and answers now, the file kept in Trash fo |
| GET | `/knowledge/files` | this computer; paired phones only if allow-listed |  |
| PUT | `/knowledge/folder` | this computer only |  |
| POST | `/knowledge/watcher/start` | this computer only |  |
| POST | `/knowledge/watcher/stop` | this computer only |  |
| POST | `/knowledge/watcher/pause` | this computer only |  |
| POST | `/knowledge/watcher/resume` | this computer only |  |
| POST | `/knowledge/rescan` | this computer only |  |
| POST | `/knowledge/retry` | this computer only |  |
| POST | `/knowledge/rebuild` | this computer only |  |
| POST | `/knowledge/rebuild/cleanup` | this computer only |  |

#### `/learn`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/learn/tracks` | this computer only |  |
| GET | `/learn/state` | this computer only | Everything the Study tab shows: courses with progress, the plan, readiness, today's items, streak, due reviews |
| GET | `/learn/courses/{cid}` | this computer only |  |
| POST | `/learn/courses` | this computer only |  |
| DELETE | `/learn/courses/{cid}` | this computer only |  |
| POST | `/learn/courses/own` | this computer only | Custom tab: a course with the modules and lessons the user typed (no AI). |
| POST | `/learn/courses/notes` | this computer only | 10.5: a course outline from the user's own notes (`notes`, `name`), by a local model only; only the outline is saved. |
| POST | `/learn/notes/extract` | this computer only | 10.5: the text of a PDF, Word, PowerPoint, Excel or text file for "Course from my notes" (read here, nothing kept). |
| PUT | `/learn/courses/{cid}/outline` | this computer only | Custom tab: save an edited outline of a custom course (ready-made courses are refused). |
| POST | `/learn/courses/{cid}/test` | this computer only | MCQs: save a finished module test (10 questions; 70% passes; the best score is kept). |
| POST | `/learn/lesson` | this computer only |  |
| POST | `/learn/lesson/done` | this computer only |  |
| POST | `/learn/mcq` | this computer only | One more batch for a course (the Study tab asks again as the list scrolls to the end). |
| POST | `/learn/mcq/answer` | this computer only |  |
| PUT | `/learn/courses/{cid}/prefs` | this computer only | Goal and level for this course. Changing them later keeps all progress; the overview is rebuilt. |
| GET | `/learn/prefs/options` | this computer only |  |
| POST | `/learn/courses/{cid}/overview` | this computer only |  |
| GET | `/learn/courses/{cid}/dashboard` | this computer only |  |
| POST | `/learn/courses/{cid}/time` | this computer only |  |
| POST | `/learn/courses/{cid}/exercise` | this computer only |  |
| POST | `/learn/courses/{cid}/cards` | this computer only |  |
| GET | `/learn/cards` | this computer only |  |
| POST | `/learn/cards/{card_id}` | this computer only | 9.8: `grade` again / hard / good / easy (or the older `remembered`) |
| POST | `/learn/courses/{cid}/capstone` | this computer only |  |
| POST | `/learn/courses/{cid}/capstone/step` | this computer only |  |
| POST | `/learn/courses/{cid}/tutor` | this computer only |  |
| GET | `/learn/copies` | this computer only | 10.5: the safety copies kept by Study imports (count, size, older than the newest 3). |
| POST | `/learn/copies/remove` | this computer only | 10.5: removes the copies older than the newest 3, only when the user asks. |
| GET | `/learn/export` | this computer only | Your Study data as one JSON file (courses, progress, lessons, cards, plan, stories). Saved where you choose. |
| POST | `/learn/import` | this computer only |  |
| GET | `/learn/brain/sources` | this computer only | What can be shared with a course (goal memories, other memories, projects). Nothing is shared until chosen. |
| PUT | `/learn/courses/{cid}/brain` | this computer only |  |
| GET | `/learn/quality` | this computer only |  |
| POST | `/learn/quality` | this computer only |  |
| POST | `/learn/resume/tailor` | this computer only | Rewrites the most relevant resume bullets for a job, keeping only facts already in the resume. Nothing is stor |
| POST | `/learn/mock` | this computer only | 9.8: with `course_id` (and optionally `module_id`), a practice interview on that course from written questions with answer outlines |
| GET | `/learn/mock` | this computer only | 9.8: `?course_id=` lists only that course's interviews |
| GET | `/learn/mock/{sid}` | this computer only |  |
| POST | `/learn/mock/{sid}/answer` | this computer only |  |
| POST | `/learn/mock/{sid}/finish` | this computer only |  |
| DELETE | `/learn/mock/{sid}` | this computer only |  |
| GET | `/learn/review` | this computer only |  |
| GET | `/learn/review/today` | this computer only | 9.8: one Due today queue (at most 50 a day), the 30-day forecast and review statistics |
| GET | `/learn/progress` | this computer only | 9.8: the Learning progress page (courses, reviews, practice interviews, skills, 12-week calendar) |
| PUT | `/learn/review/reminder` | this computer only | 9.8: the review reminder (off by default) |
| POST | `/learn/plan` | this computer only |  |
| DELETE | `/learn/plan` | this computer only |  |
| POST | `/learn/plan/item` | this computer only |  |
| GET | `/learn/stories` | this computer only |  |
| POST | `/learn/stories` | this computer only |  |
| DELETE | `/learn/stories/{sid}` | this computer only |  |
| POST | `/learn/stories/{sid}/coach` | this computer only |  |

#### `/memory`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/memory` | this computer; paired phones only if allow-listed |  |
| GET | `/memory/review` | this computer; paired phones only if allow-listed | 7.3.3 weekly "What Abhi learned about me" (new, expiring, expired, unused, duplicates) |
| POST | `/memory/review/done` | this computer; paired phones only if allow-listed | Close the weekly review (it reappears after 7 days only if there is something new) |
| POST | `/memory/review/keep` | this computer; paired phones only if allow-listed | 9.6: "Keep both" / "Keep it" for a review finding (contradiction, near-duplicate, never used): not suggested again; no memory changes |
| GET | `/memory/{memory_id}/history` | this computer; paired phones only if allow-listed | Created / edited / used / deleted events for one memory (no content) |
| POST | `/memory` | this computer; paired phones only if allow-listed |  |
| PATCH | `/memory/{memory_id}` | this computer; paired phones only if allow-listed |  |
| DELETE | `/memory/{memory_id}` | this computer; paired phones only if allow-listed |  |
| DELETE | `/memory` | this computer; paired phones only if allow-listed |  |

#### `/models`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/models` | this computer only | Chat models installed in Ollama and the default for new chats (for the chat's model picker); 7.1: plus the sel |
| PUT | `/models/default` | this computer only |  |
| PUT | `/models/conversation/{conversation_id}` | this computer only | 7.0: this conversation's model (the chat's model picker). Checked against Ollama; a failure keeps the previous |
| GET | `/models/advice` | this computer only | 10.3: the best installed model for each kind of work (conversation, reasoning, coding, documents, summaries, research, Hindi & Hinglish, translation), with reasons, plus the catalog model that would suit it best if it isn't installed and fits this computer. Advice only: nothing switches or downloads. |
| DELETE | `/models/{name:path}` | this computer only | 7.0 Model Library: removes an installed Ollama model. Needs confirm=true; the default chat model and the |

#### `/news`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/news` | this computer; paired phones only if allow-listed |  |
| GET | `/news/categories` | this computer; paired phones only if allow-listed |  |
| GET | `/news/article/{article_id}` | this computer; paired phones only if allow-listed | In-app reading of one story: its own text (when the publisher's page is readable) and a summary of exactly tha |
| GET | `/news/feed` | this computer; paired phones only if allow-listed |  |
| GET | `/news/search` | this computer; paired phones only if allow-listed |  |
| PUT | `/news/prefs` | this computer only |  |
| POST | `/news/ai` | this computer; paired phones only if allow-listed | Briefing / summary / explanation on the local model, from the stories already retrieved (no tools, history or  |

#### `/ping`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/ping` | this computer; paired phones only if allow-listed | Instant liveness + identity check (no Ollama or network probes). Used by the desktop launcher. |

#### `/plan`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/plan` | this computer only | 5.5: today's plan from projects' recorded issues and next actions (no invented deadlines). |

#### `/preferences`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/preferences` | this computer; paired phones only if allow-listed |  |
| PUT | `/preferences` | this computer; paired phones only if allow-listed |  |

#### `/privacy`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/privacy/consent` | this computer only | 7.3 Privacy Center: what each module may use (unified consent) |
| PUT | `/privacy/consent` | this computer only | Grant or revoke one permission; applies to the next answer; written to the audit log |
| POST | `/privacy/consent/reset` | this computer only | Replace unreadable privacy choices with safe defaults (`?confirm=true`) |
| GET | `/privacy/consent/audit` | this computer only | Grant/revoke events (time, action, permission; never content) |

#### `/calendar`

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/calendar/preview` | this computer only | 7.4: what an .ics file contains (events, duplicates, problems); nothing is saved |
| POST | `/calendar/import` | this computer only | Import the chosen events (re-parsed on the computer; duplicates skipped) |
| GET | `/calendar/events` | this computer only | Imported events with their next occurrences |
| PATCH | `/calendar/events/{event_id}` | this computer only | Edit title, description, location, start, end |
| DELETE | `/calendar/events/{event_id}` | this computer only | Delete one imported event |

#### `/focus`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/focus` | this computer only | 7.4 Focus Mode: current session (settled after a restart), next step, settings, daily/weekly statistics, history |
| POST | `/focus/start` | this computer only | Start a focus session or break (custom minutes, label, optional task link) |
| POST | `/focus/{action}` | this computer only | pause, resume or cancel the current session |
| PUT | `/focus/settings` | this computer only | Pomodoro lengths and how often a long break comes |
| GET | `/focus/tasks` | this computer only | Tasks a session can be linked to (projects' next actions, AI tasks; read-only) |

#### `/search/semantic`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/search/semantic/status` | this computer only | 7.3.4: whether local semantic search is allowed, which sources, how many items are indexed, the embedding model |
| GET | `/search/semantic` | this computer only | Search by meaning over chats, memories, Study lessons, STAR stories, project notes and Knowledge documents (permission-aware; keyword fallback when the embedding model is unavailable) |
| POST | `/search/semantic/reindex` | this computer only | Rebuild the local index from your data (derived data only) |

#### `/progress`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/progress/{user_id}` | this computer; paired phones only if allow-listed |  |
| POST | `/progress` | this computer; paired phones only if allow-listed |  |

#### `/projects`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/projects` | this computer only |  |
| POST | `/projects` | this computer only |  |
| GET | `/projects/{pid}` | this computer only |  |
| PATCH | `/projects/{pid}` | this computer only |  |
| POST | `/projects/{pid}/archive` | this computer only |  |
| DELETE | `/projects/{pid}` | this computer only | Removes the project record only; documents, knowledge, chats and task history are kept. Needs confirm=true. |
| POST | `/projects/{pid}/documents` | this computer only |  |
| DELETE | `/projects/{pid}/documents` | this computer only | Removes the association only; the document stays in your knowledge index. |
| GET | `/projects/{pid}/export` | this computer only |  |
| GET | `/projects/{pid}/overview` | this computer only | 5.6: read-only Status overview (recorded status and its age, milestones, blockers, decisions, next actions, |

#### `/providers`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/providers` | this computer only | Cloud providers: state, masked key, models, router and the privacy rules. Keys are never returned. |
| PUT | `/providers/custom/endpoint` | this computer only | A custom OpenAI-compatible endpoint (https, or a server on this computer); tested before it is saved. |
| PUT | `/providers/router` | this computer only |  |
| PUT | `/providers/{pid}/key` | this computer only | Tests the key with the provider (its model list: free) and saves it, encrypted, only if it works. |
| POST | `/providers/{pid}/test` | this computer only |  |
| PUT | `/providers/{pid}` | this computer only |  |
| DELETE | `/providers/{pid}` | this computer only | Deletes the provider's key and settings. |

#### `/realtime`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/realtime/status` | this computer only | Each live connector's state (ready / off / needs_key / offline / error) and why, and the settings. Never a key |
| PUT | `/realtime/settings` | this computer only | 9.3: also `web_timeout` (0 = default), `web_results`; 9.3 B.1: `search_consent` (local_only / ask / auto), `ddgs_backend` (auto / duckduckgo) |
| POST | `/search/check` | this computer only | 9.3 B.1: what a chat message WOULD look up online (services and exact words), the search setting (local_only / ask / auto) and whether the firewall keeps it local; looks nothing up |
| POST | `/realtime/lookup` | this computer only | What a chat question would retrieve (resolve + connectors), without calling the model: {needed, state, sources |

#### `/search`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/search` | this computer only | Next build: one local search (conversations, memories only when memory is on, projects, AI tasks, knowledge fi |

#### `/setup`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/setup/profiles` | this computer only |  |
| POST | `/setup/profile` | this computer only |  |
| POST | `/setup/models/pull` | this computer only |  |
| GET | `/setup/models/pull` | this computer only |  |
| POST | `/setup/models/pull/cancel` | this computer only | 7.0 Model Library: stops a running download (Ollama keeps the partial download, so Download resumes it). |
| POST | `/setup/test` | this computer only |  |
| GET | `/setup/advice` | this computer only | 7.0.2: this computer's hardware (each fact labelled verified / estimate / unavailable) and the recommended loc |
| POST | `/setup/use-model` | this computer only | 7.0.2: the user chose this (installed) model: run a REAL local inference first; only if it answers does it bec |
| GET | `/setup/plan` | this computer only | What automatic setup would install on this device (sizes, disk, internet). Downloads nothing. |
| POST | `/setup/auto` | this computer only | Start (or resume / retry) automatic setup after the user confirmed the plan. |
| GET | `/setup/auto` | this computer only |  |
| POST | `/setup/auto/pause` | this computer only |  |
| POST | `/setup/auto/cancel` | this computer only |  |
| POST | `/setup/complete` | this computer only |  |

#### `/skills`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/skills` | this computer only | 5.5: skill levels from MCQ answers (none below min_answers), trend from the last 10 answers. |

#### `/suggestions`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/suggestions` | this computer only | 5.2 Home: "continue working" and suggestions from your projects and AI tasks (records only, computed on reques |

#### `/system`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/system/performance` | this computer only | One real sample: CPU, RAM, NVIDIA GPU/VRAM, models loaded in Ollama, speed of the last answer. |
| GET | `/system/diagnostics` | this computer only | 10.2: hardware facts (GPU list, data-folder size) are read in a worker thread and kept for 60 s; `hardware_age_s` and `hardware_cached` say how old they are; `?fresh=1` measures again. |
| GET | `/system/perf-center` | this computer only | 10.2: numbers for the Performance Center: server start-up time, server memory, data-folder size and free space, GPUs, and how old the hardware facts are. Sizes only, no file names; nothing leaves the PC. |
| GET | `/system/integrity` | this computer only | 9.6: start-up integrity report (database quick check, readable settings/consent/memory files, data folders). Read-only: never repairs; `?refresh=true` checks again |
| GET | `/models/health` | this computer only | 9.6 (D4): the last model that answered here and models that failed to load (names and times only) |
| POST | `/system/data-location` | this computer only |  |
| GET | `/system/update-check` | this computer only |  |
| POST | `/system/presence` | this computer only | 8.13: an Abhify.AI window is open, visible, hidden or closed. While one is visible the chat model is kept ready; when none is left the models this app loaded are released (Ollama keep_alive 0, Whisper unloaded) |
| GET | `/privacy/firewall` | this computer only | 9.0: AI Privacy Firewall: always on, rules, approved destinations and the recent decisions (time, destination, decision, classification, reason codes; never text, keys or identifiers) |
| POST | `/privacy/firewall/selftest` | this computer only | 9.0: runs the synthetic privacy cases on this computer (fabricated data only; no network) |
| POST | `/router/check` | this computer only | 9.0: would Auto routing send this message online? Target, reason, privacy decision and today's usage, so the page can ask first; sends nothing |
| GET | `/models/discover` | this computer only | 9.0 Model Hub: read-only search of Hugging Face public GGUF models (community, not verified by Abhify); the search words pass the AI Privacy Firewall; downloads nothing |
| GET | `/models/discover/files` | this computer only | 9.0 Model Hub: a repository's GGUF files with size, SHA-256 and a fit estimate for this computer (Ollama name `hf.co/<repo>:<quant>`) |
| POST | `/system/shutdown` | this computer only |  |

#### `/tasks`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/tasks/templates` | this computer only |  |
| GET | `/tasks/sources` | this computer only |  |
| GET | `/tasks` | this computer only |  |
| POST | `/tasks` | this computer only |  |
| GET | `/tasks/{task_id}` | this computer only |  |
| POST | `/tasks/{task_id}/run` | this computer only |  |
| POST | `/tasks/{task_id}/retry/{step_id}` | this computer only |  |
| POST | `/tasks/{task_id}/cancel` | this computer only |  |
| DELETE | `/tasks/{task_id}` | this computer only | Deletes a task from the history; requires confirm=true (9.7). |
| POST | `/tasks/{task_id}/save` | this computer only | Saves one finished result to Knowledge. Requires confirm=true (an explicit choice); never personal memory. |

#### `/transcribe`

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/transcribe` | this computer; paired phones only if allow-listed |  |

#### `/updates`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/updates` | this computer only |  |
| POST | `/updates/check` | this computer only |  |
| POST | `/updates/download` | this computer only |  |
| POST | `/updates/cancel` | this computer only |  |
| POST | `/updates/install` | this computer only |  |
| POST | `/updates/models/check` | this computer only |  |
| POST | `/updates/models/apply` | this computer only |  |
| POST | `/updates/models/remove-backup` | this computer only |  |

#### `/voice`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/voice/status` | this computer; paired phones only if allow-listed | 7.1: the local speech engine: library present, model installed (checked offline), download size and progress. |
| GET | `/voice/vocab` | this computer only | 10.3: your personal vocabulary (words and phrases with optional "sounds like" spellings and a language). Kept on this computer and in backups; never synced or sent anywhere. |
| POST | `/voice/vocab` | this computer only | 10.3: add a word (checked: no common words as sound-alikes, no duplicates, up to 200 words). |
| PUT | `/voice/vocab/{eid}` | this computer only | 10.3: change a word. |
| DELETE | `/voice/vocab/{eid}` | this computer only | 10.3: delete a word from your vocabulary. |
| GET | `/voice/bench/clips` | this computer only | 10.3: the fixed benchmark sentences and the benchmark clips recorded on this computer (counts per language). |
| POST | `/voice/bench/clips` | this computer only | 10.3: save one benchmark clip (audio + the exact reference + pseudonymous speaker code) in `data/voice-bench/clips`; never uploaded, synced or backed up. |
| DELETE | `/voice/bench/clips/{cid}` | this computer only | 10.3: delete one recorded benchmark clip. |
| POST | `/voice/model/download` | this computer only | 7.1: downloads the local speech model ONLY when the user confirmed it (the size is shown first). Runs in the b |
| PUT | `/voice/model` | this computer only | 8.13: chooses the speech model (base, small, medium). Nothing is downloaded here; a missing model downloads only after Download is pressed |
| GET | `/voice/wake` | this computer only | Wake-phrase settings and engine state. The open page calls this about once a second with visible=1: the engine |
| PUT | `/voice/wake` | this computer only | Turning the wake phrase on needs confirm=true (the page explains microphone use first). Off by default; after  |
| POST | `/voice/wake/pause` | this computer only | Stop listening now (until Resume or the next app start); the setting stays on. |
| POST | `/voice/wake/resume` | this computer only | The page finished the interaction that a detection started: listen for the wake phrase again. |
| POST | `/voice/wake/test` | this computer only | "Test my wake phrase": listens for a few seconds and says whether the phrase was recognised. Nothing is kept. |
| GET | `/voice/wake/vosk` | this computer only | 8.11: the Vosk wake word engine: installed, download progress, file sizes and sources. |
| POST | `/voice/wake/vosk/download` | this computer only | 8.11: downloads the Vosk engine (pypi.org, 14 MB) and the small English model (alphacephei.com, 41 MB) only with confirm=true; each file's SHA-256 is checked before unpacking. |
| DELETE | `/voice/wake/vosk` | this computer only | 8.11: removes the Vosk engine and model (switches the wake word back to the Windows recognizer, off). |
| GET | `/voice/wake/vosk/check` | this computer only | 8.11: which wake phrases the Vosk model can hear, and the sound-alike spelling it listens for (Abhi → "abby"). |
| WS | `/voice/wake/stream` | this computer only, same origin | 8.11: the visible page streams 16 kHz microphone audio while the Vosk wake word listens; recognised in memory and dropped. `?test=true` for "Test my wake phrase". |
| POST | `/voice` | this computer; paired phones only if allow-listed |  |

---

#### `/workflows`

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/workflows` | this computer only | 9.7: agent workflows on this computer (newest first), with `limit` and `full`. |
| POST | `/workflows` | this computer only | Plans a workflow (the local AI's plan if it passes the checks, else the agent's template). Nothing runs until start. |
| GET | `/workflows/{wid}` | this computer only | One workflow: steps, approvals waiting, report, what was sent online, audit trail. |
| POST | `/workflows/{wid}/start` | this computer only | Starts a planned workflow (or retries a failed one from its last finished step). |
| POST | `/workflows/{wid}/pause` | this computer only | Pauses after the current step. |
| POST | `/workflows/{wid}/resume` | this computer only | Resumes a paused workflow from its last finished step. |
| POST | `/workflows/{wid}/retry/{step_id}` | this computer only | Runs that step and every later one again; approvals are asked again. |
| POST | `/workflows/{wid}/approve/{step_id}` | this computer only | Your answer (`approved`: true/false) to the step that is waiting; no means the step is skipped. |
| POST | `/workflows/{wid}/cancel` | this computer only | Cancels the workflow. |
| DELETE | `/workflows/{wid}` | this computer only | Deletes it from the history; requires confirm=true, never while running. |

**The Agents page (9.7 dev.3)** uses these routes on Windows. It opens from the sidebar and the launcher (Windows/Web), and from More, the launcher or Quick access (Android). It has five views:
- **Agents:** the directory and "Make a plan".
- **Active:** steps, Start, Pause, Resume, Retry and Cancel.
- **Approvals:** each step waiting for your yes, with the exact action and words. On Android, the project agent's waiting run too.
- **History:** finished workflows plus AI tasks, project-agent runs (Android) and Abhi actions, read from their own stores.
- **Reports:** each report with what was sent online and the audit trail.

The Web app runs the same page on `workflow-engine.js` in the browser.

## 23. Security, consent and privacy safeguards

- **Network exposure:**
  - Binds to 127.0.0.1 by default.
  - LAN only with companion LAN access (confirmed).
  - CORS has an explicit origin list.
  - Cross-site requests are rejected.
  - Loopback Host check (DNS rebinding).
- **Secrets:**
  - Windows: DPAPI. Android: Keystore. Never in backups or logs (log redaction).
- **Confirmation required** for: downloads, deletions, rebuilds, LAN, public registration, wake word, cloud provider first use, and restore.
- **Online AI:**
  - Off by default, with per-provider consent.
  - Charged models only with explicit allowance.
  - No fallback between providers.
  - Cloud prompts filtered (§11), verified with a request-capture test.
- **Untrusted content** (documents, news, web pages, task sources) is fenced and treated as data. Tool use is disabled when live evidence is present.
- **Study and memory:** memories are only created on explicit request or approval. Study personal context is opt-in per course and respects the memory switch.
- **Android:** `allowBackup=false`. Drive automatic uploads are never plaintext. No unused permissions (7.2.1).
- **Threat model:** `docs/ABHIFY_SECURITY_THREAT_MODEL.md`.

---

## 24. Offline functionality

Everything below works without internet once the required models are downloaded:
- local chat and voice: Whisper on Windows; platform speech recognition on Android may need its offline language pack;
- memories, Study (lessons need the model), knowledge search, projects and tasks;
- backups and settings.

Live news, web, weather and FX, and online providers, need a network. The app reports this honestly rather than inventing answers.

---

## 25. Installation and upgrade

### Windows

```mermaid
flowchart LR
  A[Run Abhify.AI-<ver>-Setup.exe] --> B{Existing install?}
  B -- no --> C[Choose folder: per-user, no admin] --> D[Copy program files]
  B -- yes --> E[Update mode: stop app gracefully] --> F[Back up user data: pre-upgrade zip]
  F --> G[Stop any Abhify python still running from the install folder]
  G --> H{Old program files removable?}
  H -- yes --> D
  H -- no after retries --> I[Ask: close Abhify and Retry, or stop without changes]
  D --> J[Shortcuts, uninstall entry] --> K[Start Abhify]
```

- **Fresh install:** run the installer, accept the defaults, and the setup wizard opens. It checks the hardware, installs Ollama if needed (confirmed) and downloads the recommended model (confirmed).
- **Upgrade:** run the new installer over the old one. User data in `%LOCALAPPDATA%\AbhifyAI` is never touched, and is backed up first to `data\backups\abhify-backup-pre-upgrade-*` (since 10.1 an encrypted `.abz` for the Windows account; see `docs/ABHIFY_RECOVERY_PROCEDURE.md`).
- **7.2.1 fix:** the installer now stops stray Abhify processes and never installs over locked files.
- **Portable:** unzip `Abhify.AI-<ver>-Portable.zip`, then run `Start Abhify.AI.vbs` (and `Stop Abhify.AI.vbs` to stop). It uses the same data folder as the installed app.
- **Uninstall:** removes the program. It asks whether to also delete personal data (default **No**; a silent uninstall always keeps it). Ollama models and knowledge-folder files are never deleted.

**Troubleshooting:**

| Problem | What to do |
|---|---|
| "Error opening file for writing" (pre-7.2.1 installers) | End every `pythonw.exe` from `…\Programs\Abhify.AI\runtime\`, then rerun the installer |
| No AI answers | Check Models & setup → Ollama running? Is a model installed? |
| Microphone message | Settings → Voice → Test microphone shows the level and the likely cause |

### Android

- **Install:** sideload `Abhify.AI-<ver>-debug.apk`. It is development-signed (§30).
- **Upgrade:** install over the existing app, which uses the same certificate. **Do not uninstall** and do not clear data. Data and preferences are kept.
- **First run:** the setup wizard checks the device, downloads a model (confirmed, verified, self-tested), and offers OCR and Drive options.

### Web

Serve the release folder's `web/standalone/` (the `frontend/` folder with `<meta name="abhify-platform" content="web">`, made by the release script) over HTTPS (or `python -m http.server` for localhost). The first chat asks before downloading the model.

---

## 26. Backup and recovery

| Platform | Backup | Recovery |
|---|---|---|
| Windows | System & data → Backup: zip of config, database, Chroma, documents and JSON stores (no secrets). Automatic pre-upgrade backup. Restore is staged and applied at the next start, after an encrypted safety copy of the previous data (10.1; cancelled if that copy fails) | Corrupt `study.json` is kept aside and recovered from `.bak`. Database migrations roll back on failure |
| Android | Backup screen: categories, optional AES-256-GCM passphrase, scheduled to a chosen folder (encrypted). Study export separately | Restore is additive |
| Web | Study → Today → Export/Import | Clearing site data deletes everything, so export regularly |
| All | Encrypted Drive portability: **hidden**, waiting for the drive.file check | — |

---

## 27. Configuration and environment

**Windows `config/settings.json`** covers:
- models, features, knowledge folder, companion;
- updates (`manifest_url` unset), providers, realtime, news, wake word, desktop port.

**Environment variables:**

| Variable | Effect |
|---|---|
| `ABHIFY_DATA_DIR` | Use another data folder (tests use isolated temp folders) |
| `LLM_MODEL`, `EMBED_MODEL` | Override the configured models |
| `ABHIFY_PORT` | Preferred port |
| `ABHIFY_LIVE_OLLAMA=1` | Opt-in live tests |

**Development:**

| Platform | Setup |
|---|---|
| Backend | Python 3.11 venv (`backend/.venv`), `pip install -r backend/requirements.txt`, then `python -m uvicorn main:app` in `backend/` |
| Node.js | v22 LTS for the JS test harnesses only. Portable: `D:\AndroidDev\node-v22.23.5-win-x64` |
| Android | JDK 17 (`JAVA_HOME=D:\AndroidDev\jdk17`), `GRADLE_USER_HOME=D:\AndroidDev\gradle-home`; never set `ANDROID_USER_HOME`. Run `gradlew --offline testDebugUnitTest lintDebug assembleDebug` |
| Windows package | `python packaging/windows/build.py` writes `dist/windows/<ver>/` (NSIS) |

---

## 28. Testing strategy and results

**Strategy:** Shared case files keep Windows, Web and Android rules identical.

**Final 7.2.1 results** are in `docs/ABHIFY_7_2_1_FINAL_RELEASE_REPORT.md`:
- backend (including JS harnesses), Android unit tests and lint;
- browser E2E with local llama3.2, privacy request captures and the microphone matrix;
- Web smoke, Sandbox install and upgrade (with a stray process), data integrity and checksums.

**Physical-device validation:** owner checklists W1–W14 and A1–A8 **passed** (owner-reported, 2026-11-26). The checklists are in `release/Abhify.AI-7.2.1/docs/`.

---

## 29. Known limitations

1. **Not production-signed:** the Android APK is development-signed, and the Windows installer and portable are not Authenticode-signed.
2. **Web standalone limits:** no Knowledge, Projects or live News; memory has no viewer.
3. **Encrypted Drive portability is hidden.**
4. **Windows/Web memory review and unified semantic search are not implemented** (7.3 M2–M3). Unified consent is in 7.3.0-dev.1 (in testing).
5. **Windows has no to-dos with due dates** (7.4).
6. **Large single files:** `main.py` and `AppViewModel.kt`. There are no Compose UI tests, and some web tests are static string checks.
7. **Legacy duplicates remain:** news paths, MCQ generators, old Android Learn screens.
8. **Signing tools:** `signtool` likely missing on the build PC (Windows SDK removed 2026-11-24).

---

## 30. Release information

**Version:** 7.2.1 (Android versionCode 7020199). Packages and SHA-256 are in `release/Abhify.AI-7.2.1/SHA256SUMS.txt` and the final report.

**Signing:**

| Package | Signing |
|---|---|
| Android | Development certificate SHA-256 `1d2d1fdb0b2dc934ca9a9e722fa6c03d9f039f408b0c68b0a4ff3fa22fe6246f` |
| Windows | Not signed |

**Production signing steps for the owner:** `release/Abhify.AI-7.2.1/SIGNING_GUIDE.md`.

---

## 31. Roadmap (not implemented)

Each milestone gets its own specification, tests, version and release notes.

| Version | Theme | Specification |
|---|---|---|
| next | Recommended enhancements (CI, code health, UI tests): `docs/ABHIFY_ROADMAP.md` | `docs/ABHIFY_ROADMAP.md` |
| 7.3 | Personal AI Brain: unified consent (M1), memory schema and review (M2), unified local search (M3), hardening (M4) | `docs/ABHIFY_7_3_PERSONAL_AI_BRAIN_SPEC.md` |
| 7.4 | App Control L1 (docs only), ICS calendar planning, Focus Mode, desktop to-dos | `docs/ABHIFY_7_4_PRODUCTIVITY_SPEC.md` |
| 7.5 | Production signing (owner keys), opt-in desktop crash reports, accessibility audit, model benchmarks | `docs/ABHIFY_7_5_QUALITY_AND_TRUST_SPEC.md` |
| 7.6 | Encrypted Drive portability (after the owner's drive.file check), Piper offline voice, local plugins | `docs/ABHIFY_7_6_SYNC_SPEECH_PLUGINS_SPEC.md` |

**Feature freeze:** 7.2.1 is a protected baseline. New work happens only in separate milestones.

## 32. 7.4.0-dev.1: memory management, semantic search, calendar and Focus (development build)

Everything below is additive. No database schema changed (Windows SQLite v7, Android ChatDb v17, Web IndexedDB v1); new data lives in separate files. Nothing here calls an online service.

### 32.1 Personal memory management (7.3.3)
- **What.** Each memory shows when it was added and last used, its purpose and its retention period. You can edit it, set a purpose, choose a retention period (30/90/365 days or forever) and view its history (actions only, never content).
- **Weekly card.** "What Abhi learned about you this week" shows new, expiring, expired, unused (90 days) and duplicate memories, with a Done button. It appears on the memory page on all platforms and on the Android Home tab.
- **Rules.** Expired memories are kept until you delete them but are never used in answers. On Windows the Assistant saves a memory only when your own message explicitly asks it to remember.
- **Where.**
  - Windows: `backend/memory_review.py` and the `memory_service` side file `data/memory/meta.json` + `events.jsonl`; API `GET /memory/review`, `POST /memory/review/done`, `GET /memory/{id}/history`, `PATCH /memory/{id}` (`purpose`, `keep_days`).
  - Web: `frontend/memory-core.js` + `ondevice.js` (IndexedDB unchanged).
  - Android: `memory/MemoryReview.kt` (`weekly`), `V34State`, `WeeklyMemoryCard`.
- **Tests.** Shared cases in `backend/tests/data/memory_review_cases.json` (Python, JS, Kotlin): `test_memory_733.py`, `test_memory_js_733.py`, `MemoryWeekly733Test`.

### 32.2 Local semantic search (7.3.4)
- **What.** Ctrl+K on Windows/Web and Search on Android add a "By meaning" section next to the unchanged keyword results.
- **Consent.** A new Privacy Center cell, `search.semantic.local`, which is off (undecided) until you turn it on, also after an upgrade. Each source is still checked against its own cell.
- **How.**
  - Windows: Chroma collection `abhify_personal_v1` with the existing Ollama embeddings. Only changed items are re-embedded (fingerprint of model + text). A damaged index is rebuilt, and deletions are removed at once. If embeddings fail, it falls back to keyword search with a note. API `GET /search/semantic`, `GET /search/semantic/status`, `POST /search/semantic/reindex`.
  - Android: `workspace/PersonalSemantic.kt`, a JSON vector file built with the on-device embedder.
  - Web: an on-device local search over IndexedDB chats/memories and Study data.
- **Tests.** `test_semantic_734.py`, `PersonalSemantic734Test`, consent cases (61).

### 32.3 Calendar (7.4)
- **What.** Import an `.ics` file. A preview lists each event, with already-imported ones unticked and greyed. Only the ticked events are imported (re-parsed from the same text; duplicates skipped). You can edit the title, location and description, or delete an event.
- **Rules.**
  - RFC 5545 line unfolding and escaping; all-day, UTC, floating and TZID times.
  - TZIDs are resolved from the file's VTIMEZONE; a missing one is flagged.
  - DTEND or DURATION are both read.
  - RRULE DAILY/WEEKLY(BYDAY)/MONTHLY/YEARLY with INTERVAL, COUNT and UNTIL; invalid month days are skipped.
  - Changed occurrences (RECURRENCE-ID) and events without a start are reported, not guessed. The limit is 5000 events per file and 5 MB.
  - Duplicate key: `uid:<UID>`, otherwise title|start|end.
- **Where.**
  - Windows: `backend/ics_core.py`, `backend/productivity.py` (`data/calendar.json`), API `/calendar…`.
  - Web: `frontend/ics-core.js` + `productivity-ui.js` (localStorage `abhify.calendar.v1`).
  - Android: `productivity/IcsCore.kt`, `ProductivityStore.kt` (`calendar.json`), `ui/ProductivityScreens.kt`.
- **Navigation.** Windows/Web: sidebar Workspace → Calendar (after Tasks) and Ctrl+K "Calendar (import .ics)". Android: More → Workspace → Calendar.

### 32.4 Focus Mode (7.4)
- **What.**
  - Focus, short break and long break sessions (default 25/5/15 minutes, a long break every 4 focus sessions; all adjustable), or any length from 1 to 240 minutes.
  - Pause, resume and cancel; a suggested next session.
  - Today and last-7-days minutes, plus history.
- **Restarts.** A session is stored as timestamps, so it keeps time while the app is closed and completes at its real end time.
- **Task link (read-only).** Android: project to-dos. Windows: projects' next actions and AI tasks. Web: Study courses. Free text everywhere. Linked items are never changed.
- **Where.**
  - Windows: `backend/focus_core.py`, `productivity.py` (`data/focus.json`), API `/focus…`.
  - Web: `frontend/focus-core.js` (`abhify.focus.v1`).
  - Android: `productivity/FocusCore.kt`, `ProductivityStore.kt` (`focus.json`).
- **Tests.**
  - Shared cases `ics_cases.json` (generated by `make_ics_cases.py` from hand-checked facts) and `focus_cases.json`, used by `test_productivity_74.py`, `test_productivity_js_74.py` (in three time zones) and `ProductivityCore74Test`;
  - store/wiring: `Productivity74Test`, Web local store harness;
  - browser E2E on desktop and Web.

### 32.5 Backups
Windows `BACKUP_INCLUDE` and Android `AppFiles.NAMES` now include `calendar.json` and `focus.json`. Restore writes only the files the device doesn't already have (unchanged behaviour). The Web app keeps its data in the browser (the existing Data & Sync screen).

## 33. 7.5.0-dev.1: Personal Intelligence Hub (development build)

Everything below is additive. No database schema changed (Windows SQLite v7, Android ChatDb v17, Web IndexedDB v1). Goals and habits live in separate files. Nothing here calls an online service. Specification: [ABHIFY_7_5_INTELLIGENCE_HUB_SPEC.md](../ABHIFY_UPDATE_HISTORY.md).

### 33.1 Today with Abhi (Home)
- **Placement.** A section between the Ask box and the existing Home cards on Windows, Web and Android. It has four cards:
  - Agenda: today's imported events in local time;
  - Focus: today and last 7 days;
  - Goals: the three nearest by target date, with progress;
  - Habits: the habits due or done today, each with a check-in button that announces "done today" or "not done today".
- **Empty cards.** A card with nothing to show links to the feature (Import a calendar, Start a focus session, Add a goal or habit).
- **Existing cards.** Every existing Home card is kept, unchanged and in the same order.
- **No writes.** Building the section writes nothing.

### 33.2 Goals
- **Fields.**
  - Title (up to 120 characters), "why" (optional) and target date (optional, YYYY-MM-DD).
  - Milestones (up to 50).
  - Read-only links (up to 10): Windows has Study courses, projects' next actions and AI tasks; Android has project to-dos; the Web app has Study courses. Free text works everywhere.
  - Status: active, done or archived.
- **Progress.** Milestones done ÷ milestones, rounded half up. A goal without milestones uses a manual 0–100 %.
- **From a memory.** Creates a goal from a goal memory. The memory is not changed.
- **API (Windows).**
  - `GET /goals`, `POST /goals`, `PATCH /goals/{goal_id}`, `DELETE /goals/{goal_id}`;
  - `POST /goals/from-memory/{memory_id}` (route `/goals/from-memory`);
  - `GET /hub/links` (link targets);
  - `GET /hub/today` (the Home section).

### 33.3 Habits
- **Schedules.** Every day, chosen weekdays (0 = Monday), or N times per ISO week.
- **Check-ins.** Check-ins are local dates, at most one per day. Today and the previous 7 days can be checked or unchecked; the future never can.
- **Statistics.**
  - Current and best streak (in days, or in weeks for weekly habits).
  - 7- and 30-day completion for daily and weekday habits.
  - "This week N of M" for weekly habits.
  - A due day that isn't checked yet never breaks a streak, and days before the habit was created don't count.
- **No reminders, no guilt messages.**
- **API (Windows).** `GET /habits`, `POST /habits`, `PATCH /habits/{habit_id}`, `POST /habits/{habit_id}/check` (body `{day}`, default today), `DELETE /habits/{habit_id}`. Every call takes an optional `offset` (the device's UTC offset in minutes); the default is this computer's offset.

### 33.4 Briefing
- **Existing briefings.** They keep every section in order (Windows `now/morning/evening/weekly`, Android MORNING/EVENING/WEEKLY/ON_DEMAND). New sections are appended when they have content: Today's agenda, Focus, Goals, Habits, Study (unfinished courses, most recently active first) and From your memories.
- **Memories.** Goal memories appear only when `assistant.memories.local` is granted. The permission is read on every request.
- **Skipping (Android).** Each new line can be skipped like any other briefing line.
- **Windows API.** `GET /briefing` takes an optional `offset`.
- **Web app.** It gets its first briefing, built only from this browser's records, and never calls a backend or the network. The desktop "Not available offline" message is unchanged.

### 33.5 Where, storage and backups
- **Shared rules.**
  - The rules live in `backend/hub_core.py`, `frontend/hub-core.js` and `android/.../hub/HubCore.kt`.
  - Shared cases are in `backend/tests/data/hub_cases.json`, generated by `make_hub_cases.py` with hand-checked facts asserted first.
- **Windows.**
  - `backend/hub.py`, with `data/goals.json` and `data/habits.json` (atomic writes; a damaged file is kept aside as `*.corrupt-<ts>.json`).
  - Both files are in `BACKUP_INCLUDE`.
- **Web.** `frontend/hub-ui.js`, with localStorage `abhify.goals.v1` and `abhify.habits.v1`.
- **Android.**
  - `hub/HubStore.kt`, with `goals.json` and `habits.json` in app files. Both are in `AppFiles.NAMES`.
  - `ui/HubScreens.kt` (TodayWithAbhiCard, GoalsScreen); `StudyService.hubCourses()`.
- **Navigation.**
  - Windows/Web: sidebar → Goals (after Focus), and Ctrl+K "Goals & habits" / "Habits (check in)".
  - Android: More → "Goals & habits" (after Focus).
- **Tests.**
  - `test_hub_75.py`, `test_hub_js_75.py` (Web rules in three time zones, Web local store);
  - `HubCore75Test`, `Hub75Test`;
  - browser E2E on desktop and Web.

## 34. 7.8.0-dev.1: Learning & Career, Knowledge & Research, Abhi actions (development build)

Everything below is additive. No database schema changed (Windows SQLite v7, Android ChatDb v17, Web IndexedDB v1). The new data lives in separate files, and nothing here calls an online service. Specification: [ABHIFY_7_6_7_8_INTELLIGENCE_SPEC.md](../ABHIFY_UPDATE_HISTORY.md).

### 34.1 My skills and the weekly learning report (7.6, all platforms)
- **Source.** Derived on request from records that already exist: Study MCQ answers per skill, career MCQ answers (their topic counts for every taxonomy skill it names), lessons done per skill, flashcards learned (done or remembered twice) and missed questions waiting. Nothing is written.
- **Score.**
  - Answers count 60 (full after 10), lessons 30 and flashcards 10. Parts without practice are left out and the others are re-weighted.
  - Integers only, rounded half up.
  - Levels: Needs work (under 40), Developing (40–69), Strong (70+). Evidence: low, medium or high.
- **Weekly report.** This week (Monday to today) next to last week: active days, lessons finished, study minutes, practice answers and accuracy.
- **API (Windows).** `GET /career/skills`, `GET /career/weekly` (optional `offset`).

### 34.2 Saved jobs and the job match (7.6, Windows and Web)
- **Fields.**
  - Title, company and stage (saved, applied, interview, offer, rejected, withdrawn).
  - Applied date, next step and next-step date.
  - The description (up to 20,000 characters) and notes.
- **Pipeline.** Counts per stage, active applications, overdue next steps, and next steps in the coming 7 days.
- **Match.** Skills found by `study_core.extract_skills` are marked:
  - "have": listed by you, or Strong in My skills;
  - "weak": practised, but not yet Strong;
  - "missing": no practice recorded.

  The match percentage is the share of required skills you have.
- **API (Windows).**
  - `GET /career/jobs`, `POST /career/jobs`;
  - `PATCH /career/jobs/{job_id}`, `DELETE /career/jobs/{job_id}`;
  - `GET /career/jobs/{job_id}/match` (9.8: also `gaps`, each linked to the course module that teaches it);
  - `POST /career/check` (9.8: "what do I still need for this job?", a pasted job description, optional résumé text used for this check only);
  - `PUT /career/declared` (the skills you list).
- **Android.** The existing Career screens (resumes, jobs, match, tracker) are unchanged.

### 34.3 Research notebooks (7.7, all platforms)
- **Notebook.** A title, a question, up to 30 pinned sources (kind, reference, title, excerpt, date if known), notes, and one brief.
- **Sources.** Found with the existing search, each kind behind its own permission:
  - Windows: semantic search plus Knowledge documents;
  - Android: chats, memories, notes and library documents;
  - Web: this browser's chats, memories, lessons and STAR stories.
- **Brief.**
  - Drafted by the local model (Windows Ollama; on-device on Android and Web) from the pinned sources only, using the same prompt text on every platform.
  - Every claim sentence must cite a source (`[S1]`, `[S1, S2]`). Uncited claims, invalid citations and unused sources are shown; the text is never rewritten.
  - Removing a source marks the brief as stale.
- **API (Windows).**
  - `GET /research/notebooks`, `POST /research/notebooks`;
  - `GET`, `PATCH` and `DELETE /research/notebooks/{nb_id}`;
  - `POST /research/notebooks/{nb_id}/pins`, `DELETE /research/notebooks/{nb_id}/pins/{index}`;
  - `POST /research/notebooks/{nb_id}/draft`;
  - `GET /research/search`.

### 34.4 Abhi actions (7.8, all platforms)
- **Allowlist.**
  - Create a goal, add a daily habit, check off a habit for today.
  - Start a focus session, add a calendar event.
  - Save a dictated memory ("save memory: …").
  - Add a to-do (Android only).
- **Proposals.** Fixed phrase patterns on your own words in chat. The AI model never proposes or runs an action. "Remember that …" keeps its existing behaviour.
- **Permission.** The Privacy Center permission `actions.propose.local` (always undecided at first, so off) *and* the action type's own switch (off by default). Both are checked again on "Do it".
- **Confirmation.** A preview card with Do it / Not now. On Windows the API needs `approved=true`. A proposal expires after 15 minutes.
- **Activity log.** Action, status (done, declined, undone, failed), time and the created item's id, without any content. The last 500 entries are kept, and you can clear the list. Undo works for 7 days.
- **API (Windows)**, all under `/actions`:
  - `GET /actions/settings`, `PUT /actions/settings`;
  - `POST /actions/propose`;
  - `POST /actions/{pid}/apply`, `POST /actions/{pid}/decline`;
  - `GET /actions/log`, `DELETE /actions/log`;
  - `POST /actions/log/{entry_id}/undo`.

### 34.5 Where, storage, backups and tests
- **Shared rules.**
  - `skills_core`, `research_core` and `actions_core`, each in Python, JavaScript and Kotlin.
  - Cases: `skills_cases.json`, `research_cases.json` and `actions_cases.json`.
- **Storage.**
  - Windows: `data/jobs.json`, `data/notebooks.json`, `data/actions.json` (in `BACKUP_INCLUDE`).
  - Web: `abhify.jobs.v1`, `abhify.notebooks.v1`, `abhify.actions.v1`.
  - Android: `notebooks.json`, `actions.json` (in `AppFiles.NAMES`).
- **Navigation.**
  - Windows/Web: sidebar Skills & jobs, Research and Abhi actions after Goals; Ctrl+K entries.
  - Android: More → My skills, Research, Abhi actions after Goals & habits.
- **Tests.**
  - `test_intel_78.py` and `test_intel_js_78.py`;
  - `SkillsCore76Test`, `ResearchCore77Test`, `ActionsCore78Test` and `Intel78Test`;
  - the Sandbox consent steps.

## 35. 8.0.0: Multimodal (7.9) and Personal AI OS (8.0)

The owner asked for 7.9 and 8.0 together and named the build **8.0.0**.

| Item | Value |
|---|---|
| Android | versionCode 8000099 |
| Web/desktop shell | SHELL_REV `ui80.0`, cache `abhify-v8.0.0` |
| Databases | Unchanged (Windows SQLite v7, Android ChatDb v17, Web IndexedDB v1) |
| Specification | `docs/ABHIFY_7_9_8_0_PERSONAL_AI_OS_SPEC.md` |
| Report | `docs/ABHIFY_8_0_0_FINAL_REPORT.md` |
| APK signing | Development certificate (the same as every 7.x build) |
| Windows installer | Not signed |
| Physical validation | Pending |

**Shared rules.** `backend/os_core.py`, `frontend/os-core.js` and Android `agent/OsCore.kt` follow the same rules. They are checked against `backend/tests/data/os_cases.json`, which `make_os_cases.py` generates with hand-checked assertions. The rules cover:
- voice-first stop phrases;
- which messages may be checked for an AI suggestion, the suggestion prompt and the strict validation of the model's reply;
- multi-step plans;
- the monthly review;
- habit reminder times and which reminders are due.

**7.9 Ask about an image (Windows app).**
- `backend/vision.py` sends the image to a local Ollama image model.
- It checks the image by content (JPEG, PNG or WebP), allows up to 8 MB and stores nothing.
- No model is installed by default. The panel (`frontend/vision-ui.js`) lists `moondream:1.8b`, `granite3.2-vision:2b`, `qwen2.5vl:3b` and `gemma3:4b`, with their registry sizes and digests. They download through the existing `/setup/models/pull` with confirm=true.
- The Web app says it isn't available there.

**7.9 Text from an image (Android).**
- The "Text from an image" screen reads a picked image with the existing `DocumentReader` and ML Kit text recognition. Recognition asks first through the existing OCR dialog.
- You can correct the text, ask about it in chat (as an attachment), save it as a note, add it to a research notebook (a "note" source) or copy it.
- No camera permission.

**8.0 Voice-first mode.**
- Windows/Web: `startVoiceFirst()` turns on the existing hands-free conversation for the session (`voice.first`), and a banner shows how to end it. Saying "stop", "goodbye" or "that's all" ends it, so do two silent turns in a row and the End button.
- Android: `VoiceState.startFirst()` keeps listening after each answer even when auto-listen is off. The stop phrases end it.
- On every platform, when a proposed action appears instead of an answer, Abhi says so and waits for a tap.

**8.0 Plans and AI suggestions.** Both are part of Abhi actions.
- Plans:
  - `os_core.plan` recognises "plan my week", "prepare for interview as <role> on <date>" and "plan study for <topic> by <date>".
  - Each allowed step is registered as an ordinary pending proposal, so it is approved, logged and undone on its own.
- Suggestions (`os_core.from_model`):
  - They need the new permission `actions.suggest.local` on top of `actions.propose.local` and the action type's own switch.
  - Only messages that start like a request and match no fixed phrase or plan are checked, and only by the local model.
  - The reply is validated strictly: a switched-on type, a title from the user's own words, real dates and times. Memories are never suggested.
- When the permissions are off, nothing reaches the model.

**8.0 Abhi overview, monthly review and habit reminders.**
- The overview (`frontend/os-ui.js`, Android `OverviewScreen`) is read-only. It shows Today, the monthly review (last 30 days vs the 30 before), goals, skills, research and actions.
- Habits gain an optional `remind` time ("HH:MM").
- Android reminders: `hub/HabitReminders.kt` runs a 15-minute WorkManager check while any habit has a reminder. It posts one notification per due habit and day, using the existing notification permission.
- Windows/Web reminders: shown in the app while it is open, through `/os/reminders/check` or the browser's local store.

**API (Windows):**
- `POST /actions/plan`, `POST /actions/suggest`;
- `GET /os/overview`, `GET /os/monthly`, `POST /os/reminders/check` (all under `/os`);
- `GET /vision/status`, `POST /vision/ask` (all under `/vision`). 9.9: `/vision/status` also returns each model's `fit` (fits / comfortable / gpu or cpu / reason, from `media_core.model_fit`), `recommended` and `device`; `/vision/ask` without a model picks the installed one by the question (`vision.pick`).
- 9.9: `GET /ocr/status` (Windows text recognition: available, languages, Hindi, the `media.ocr.local` permission) and `POST /ocr/image` (`{image, language}`: the text in one image, read by Windows; 403 without the permission; nothing stored). Scanned PDF pages in Knowledge uploads and Chat attachments are read the same way when the permission is on (cited as "page N, OCR").
- 10.0 dev.4: `GET /integrations` (every outside connection: state, last use, what leaves the computer, its Privacy Center switches and the existing route that turns it off) and `GET /integrations/activity` (optional `limit`; outbound decisions, content-free requests, tools used and Privacy Center changes; no text, addresses or keys).
- 10.0 dev.2: `GET /running`: everything working in the background (AI tasks, agent workflows, Knowledge indexing, model downloads, setup, an update download), each with its cancel route and the page it belongs to (read-only).
- 9.9 dev.5: `POST /media/chart` (multipart file: .csv, .tsv, .txt or .xlsx up to 10 MB) returns `{name, sheet, rows}`: the table rows for "Chart this" (Excel: the first sheet); the page draws the chart on this device; nothing is stored.
- 9.9 dev.3: Transcripts, text and times only, never audio, behind the `media.transcripts.local` permission (403 without it): `GET /transcripts` (`{allowed, items}`), `POST /transcripts` (save a transcription: `{name, segments, language, duration, scenes}`), `POST /transcripts/import` (an .srt, .vtt, .txt or .md file, up to 5 MB), `GET /transcripts/{id}` (with sections), `GET /transcripts/{id}/search?q=` (matches with times), `GET /transcripts/{id}/export?fmt=srt|vtt|md`, `PUT /transcripts/{id}` (rename) and `DELETE /transcripts/{id}?confirm=true`. `POST /media/transcribe` also takes `scenes` and `describe` (videos: scene times from keyframes, and optionally one line per scene from the local image model; off by default).

**Storage (additive):**
- Habits: optional `remind` field.
- Windows: `data/reminders.json` (today's reminder keys only).
- Web: `abhify.reminders.v1`.
- Android: preferences `habit_reminders`.

Nothing is removed, and no database changes.

**Tests:**
- `test_os_80.py` and `test_os_js_80.py`;
- the JS harnesses `os_harness.js` and `os_local_harness.js`;
- Android `OsCore80Test` and `Intel80Test`.

## 36. 8.0 UI/UX and reliability pass (same 8.0.0 workspace, no new version)

Reports: `docs/ABHIFY_8_0_*.md` (UI/UX audit, feature audit, design system, cross-platform plan, model-switching and
command-execution bug reports, model compatibility, performance, regression, final implementation report).

- **Honest answers (all platforms).** When a chat answer claims an app action (for example "Task created: …" or "I've
  scheduled …") and no tool ran, a note says nothing was created and how to use Abhi actions. Shared rule
  `os_core.honest_answer` / `honestAnswer` / `OsCore.honestAnswer`, applied in `agent._finish` (Windows), `deviceChat`
  (Web) and the answer's final step in `AppViewModel` (Android).
- **Android model routing.** Auto now tries the provider selected in the picker or in AI Providers first (as the picker
  says), the Auto chip names who answers first ("Auto · Groq"), and changing a provider's model refreshes the chip.
- **Model recommendation on Home (Part 9).** `GET /setup/recommendation` (Windows; read-only): a better catalog model that
  is compatible and comfortable on this computer, not installed, and a higher tier than the current default, or null, with
  the excluded models and reasons. The Web app checks the browser's own report; Android uses `ModelSelector.upgrade`.
  Dismiss and Remind me later are remembered per device. Installing always asks first and never changes the current model.
- **UI fixes.** Chat answers no longer get clipped on phones (code and tables scroll inside their box); nested Markdown
  lists; Home shortcuts and the identity line; a compact Workspace sidebar on desktops; the sidebar's Knowledge entry works
  again (its launcher entry had been commented out since 7.4.0-dev.1).

## 37. 8.0 stabilization cycle (same 8.0.0 workspace, no new version)

Reports: `docs/ABHIFY_8_0_COMPLETE_FEATURE_VERIFICATION.md`, `ABHIFY_8_0_CROSS_PLATFORM_UI_UX_AUDIT.md`,
`ABHIFY_8_0_BUG_FIX_AND_REGRESSION_REPORT.md`, `ABHIFY_8_0_MODEL_AND_TOOL_RELIABILITY_REPORT.md`,
`ABHIFY_8_0_FINAL_STABILIZATION_REPORT.md`.

- **Web offline fixed:** the service worker caches each shell file on its own; `mock-data.js` (left out of the standalone Web
  package) is optional, any other missing file still fails the install. Before, the one 404 made every install fail.
- **Phones reach every page:** More now has "Plan & track" (overview, Calendar, Focus, Goals & habits, Skills & jobs,
  Research) and "Abhi" (Abhi actions, Voice-first mode, Ask about an image on Windows).
- Navigation labels are at least 11 px.

## 38. 8.1–8.2: the Abhify logo look and the UI audit (8.2.0 = stable baseline)

Reports: `docs/ABHIFY_8_1_0_FINAL_REPORT.md`, `ABHIFY_8_1_1_FINAL_REPORT.md`, `ABHIFY_8_2_0_FINAL_REPORT.md`,
`ABHIFY_8_2_0_STABLE_BASELINE.md`, `ABHIFY_8_2_0_STABLE_RELEASE_COMPLETION_REPORT.md`.

- **8.1.0, look:** the design tokens keep their names (`--violet`, `--cyan`, `Brand.Synapse`, `Brand.Cyan`) and carry the
  logo palette: navy, logo blue `#2F6BFF`, logo green `#7ED957`. Light mode uses the deepened `#2456E0` / `#3E9B1F`,
  because the logo green is only 1.8:1 on white. The orb is a particle halo (three dotted rings) around a navy disc with
  the logo's A (blue left leg, green right leg) and a travelling swoosh. The Web/Windows background is a slow aurora with
  a faint field of data points. All of it is still with reduce motion.
- **8.1.1:**
  - Android Home has a calm hero card and a compact Today with Abhi.
  - Answer actions are one row plus a ⋯ sheet.
  - A typed "change the model" is answered by the app on all platforms: `ModelSwitchIntent` (Android), `model_switch`
    kind `pick` (Windows) and `isModelPick` (Web). It opens the model picker.
- **8.2.0, audit fixes:**
  - **One name per thing:** Chat, AI tasks, Knowledge, AI models, Memory, Projects. "Personal memory" stays only as
    the backup category inside backup files.
  - **Web Home:** one shortcut row, and you can pin any page (`abhify_home_shortcuts`). Customize hides sections
    (`.user-hidden`).
  - **Android Home:** 8 space tiles, and shortcuts you can pin (pref `home_shortcuts`).
  - **Launcher:** lists every page once.
  - **Web:** the sidebar "Tools" and chat "Agent" buttons are gone.
  - **Android:** Knowledge has Saved, Projects and Documents sections; Talk has a "Keep listening" switch.
  - **Search:** recent items come first.
  - **Tour:** three cards, shown once (`abhify_tour_v1` on Web, pref `tour_v1_done` on Android).
- **8.2.0 is the stable baseline** (owner physical validation, 2026-12-02, tag `v8.2.0`). The rules for future work are in
  `docs/ABHIFY_DEVELOPMENT_BASELINE.md`, and the proposed next milestones in `docs/ABHIFY_POST_8_2_0_ROADMAP.md`.

## 39. 8.3–8.8: personal intelligence, connections, routines, transcripts, adaptive AI (8.8.0)

One cumulative build on top of 8.2.1. Every feature is additive; nothing was removed, hidden or renamed. Shared rules have one Python
reference with hand-checked cases (`backend/tests/data/*.json`), and the JS and Kotlin versions are tested against the same cases.

- **8.3 Weekly progress and today's top 3** (all platforms). Rules: `os_core.weekly` / `clean_priorities` (`os-core.js`, `OsCore.kt`).
  Storage: Windows `data/priorities.json` (in backups), Web `abhify.priorities.v1`, Android pref `priorities_v1`.
- **8.4 Learning path** (all platforms). Rule: `skills_core.learning_path` (`skills-core.js`, `SkillsCore.kt`): job needs first, then
  weak skills, at most 6 steps, each with a reason.
- **8.5 Connections** (all platforms). Rule: `os_core.relate` (`os-core.js`, `OsCore.kt`): two items link when they share at least two
  distinctive words (in at least two items, in no more than 30% of them); the reason names up to three. Windows `graph_service.py` reads
  chats, memories (only while memory is on), lessons, stories, projects, research notebooks and documents; read-only, nothing stored.
- **8.6 Routines** (Windows, Android). Rule: `os_core.clean_schedule` / `routine_slot` / `due_routines` (`os-core.js`, `OsCore.kt`).
  Windows `routines_service.py` (`data/routines.json`, in backups), checked once a minute by the open app; Android `task/Routines.kt` +
  `TaskState` (`routines.json`), checked once a minute only in the foreground. Each run is an ordinary AI task.
- **8.7 Transcripts** (Windows). `transcribe.transcribe_media` with the local Whisper model; the uploaded file is copied to
  `cache/media/` for the transcription and removed afterwards. `transcribe.use_hint`: a short, unsure clip is re-run in the language
  of earlier voice turns (never when a language was chosen).
- **8.8 Adaptive AI.** Rules: `adaptive_core.py` (`speed_update`, `context_for`, `adaptive_pick`); Android `ai/SpeedStats.kt` (speed).
  Windows `adaptive_service.py`: `data/model_speed.json` (numbers only); preferences `adaptive_model` and `adaptive_context`, both
  off by default. Android: speed by model in preferences (`model_speed_v1`), shown on AI models.

**API (Windows, this computer only):**
- `GET /os/weekly`; `GET /hub/priorities`, `PUT /hub/priorities`;
- `GET /career/path`;
- `GET /graph/connections` (optional `focus`, `limit`);
- 9.2 knowledge graph: `GET /graph` (optional `q`, `kinds` comma-separated, `since`, `until` in ms, `focus`, `limit`), `GET /graph/items`, `POST /graph/corrections` (`op`: confirm, unconfirm, hide, unhide, add, remove, import_hidden; `a`, `b`, `note`, `keys`);
- `GET /routines`, `POST /routines`, `PUT /routines/{rid}`, `DELETE /routines/{rid}`, `POST /routines/check`, `POST /routines/{rid}/run`;
- `POST /media/transcribe` (multipart file, optional `language`); `POST /transcribe` accepts an optional `hint`;
- `GET /models/speed`, `DELETE /models/speed`.

## 40. 8.9: Abhi, your companion (natural voice, Friend mode, app guide, online fallback)

- **Natural voice (Windows):** `natural_voice.py`. Piper neural text-to-speech on the computer, **downloaded on request only** (owner decision):
  - the engine is a GPL-3.0 wheel from PyPI, extracted to `<data>/voices/piper-1.3.0`;
  - the voices come from Hugging Face rhasspy/piper-voices: Hindi female/male (CC BY-NC-SA), English female alba (CC BY), English male ryan (CC BY-NC-SA);
  - every file is checked against a pinned SHA-256 before use;
  - the app chooses the voice by the text's script (Devanagari → Hindi) and the chosen gender, with fallbacks; at most two voices are kept in memory;
  - the Web reader uses it through a speaker with the browser's speak/cancel shape, so pause, resume, skip and speed are unchanged; any failure falls back to the browser voice.
- **Friend mode:** preference `persona` (`assistant` | `friend`) on Windows and `PromptBuilder.Personality.FRIEND` on Android, with the same text (a test compares them).
- **App guide:** `frontend/app-guide.md` (copied to the Android assets; a test keeps them identical).
  - The rule is in `app_guide.py`, `app-guide.js` and `intel/AppGuide.kt`, with shared cases in `guide_cases.json`.
  - A question about the app gets the 1–2 best-matching sections.
  - Windows adds a read-only line of live settings for local models only.
- **Online fallback (off by default):** Windows preference `online_fallback` (`agent.fallback_cloud`).
  - It applies only when the local model fails before any text was shown, never for project chats, and needs the Privacy Center switch and a connected provider. The cloud path never sends memories or documents.
  - Android: "Online backup for On this phone" (`RouteInputs.onlineBackup`) tries the selected provider after the phone model.
- **Other:**
  - Android repaints a streaming answer at most every 60 ms.
  - A companion check-in on Home ("How are you feeling today?") starts a chat; it can be hidden for the day.

**API (Windows, this computer only):** `GET /voice/natural`, `POST /voice/natural/download/{vid}` (under `/voice/natural/download`), `DELETE /voice/natural/{vid}`, `POST /voice/natural/speak` (WAV), `POST /voice/natural/import` (8.11.1: a file downloaded in the browser; used only if its SHA-256 matches a published file).
