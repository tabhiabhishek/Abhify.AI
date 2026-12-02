# Abhify.AI 7.3 architecture: privacy foundation, unified consent, memory review, local semantic search

**Status:** design. Only the 7.3.1 privacy fixes are implemented in this milestone. The consent core already in the working tree (7.3.0-dev.1) is described in §2 as built, awaiting review.

**Permanent requirements** (apply to every section; see the development rules):
- Independent platforms: no shared runtime, no automatic sync.
- Local-first: no external AI by default.
- Default-deny personal context, enforced in the service layer.
- Additive migrations with backups and rollback.
- No consequential action without confirmation.
- 7.2.1 stays recoverable (tag `v7.2.1`).

## 0. Technical assessment of the current implementation

| Area | Windows | Android | Web | Assessment |
|---|---|---|---|---|
| Model runtime | Ollama (local); `providers.py` online only via `agent.stream_cloud` | llama.cpp; `HybridAi` routes (online first if allowed, phone last) | WebLLM (WebGPU) | Sound. One online path on Windows; Android online is opt-in per mode, with consent dialogs for private material |
| Personal context assembly | `agent._prepare` (one place) | `AppViewModel.answer` (one large function) | `deviceChat` | Windows is clean. Android's assembly is a ~250-line function, the biggest maintainability and audit risk; extract a `ContextAssembler` in 7.3.2 |
| Consent | 7.3.0-dev.1 `consent.py`: 7 cells, read per request | `ConsentPolicy.kt`: 11 cells (4 online) | `consent.js`: 3 cells | Shared `consent_cases.json` (33 cases) passes on all three. Covers chat/study/tasks sources; not yet voice or semantic search |
| Memory | SQLite `memories`: content, category, source, pinned, timestamps; FTS5 | `memories` + V9/V13 columns: category, importance, confirmed, source, expires_at, last_used_at, use_count, reviewed_at; review queue | IndexedDB `memories` (content, category) | Android is closest to the target record. Windows and Web need additive fields |
| Documents/RAG | Chroma + Ollama embeddings; deletion moves to a 7-day Trash and removes chunks | `RagIndex` (BM25 + vectors, `chunk_vectors`), `EmbeddingModels` | none | Separate stacks; deletion consistent on Windows (tested). Android re-index on delete exists (`RagIndex`) |
| Search | `brain.search` keyword over conversations/memories/projects/tasks/knowledge/news | `UnifiedSearch` keyword (memories excluded when memory off) | none | Keyword only. Semantic search is new work |
| Audit log | `config/consent_audit.jsonl` (grants only) | `consent_audit_v1` | `abhify_consent_audit_v1` | Grants only. Memory access history is new work (§3) |
| Tests | 960 backend tests; privacy suites `test_privacy_721/731`, `test_consent_73` | 585 unit tests (`PrivacyHardening731Test`, `ConsentPolicyTest`, V721) | JS harnesses | Good regression net. Android UI behaviour is mostly checked by source assertions, so Compose UI tests remain a gap |

## 1. 7.3.1 privacy foundation (implemented in this milestone)

The fixes are listed in `ABHIFY_AI_PRIVACY_ACCESS_MATRIX.md` §5:
- **PRIV-A1:** no silent switch to an online speech recognizer.
- **PRIV-W1:** model-written web queries can't carry personal text, and are disclosed.
- **PRIV-A2:** the Career online consent.
- **PRIV-A3:** the project-chat disclosure.

**Invariants now tested:**
1. Windows has exactly one online call site.
2. Local grants never widen the online payload.
3. Unreadable consent never widens access.
4. Android online routes precede the phone route, so a phone failure can't silently go online.
5. Study is local-only on Windows and phone-only on Android.

## 2. Unified consent (7.3.2): the contract

**Built in 7.3.0-dev.1 (needs review):** the core and the Privacy Center.

**Added in 7.3.2 (implemented):**
- `providers.access.online` (Windows, Android): the master switch for online AI providers. On Android it is the former "Allow online AI" preference, now a view of the cell.
- `voice.recognition.online` (Android, PRIV-A4).
- `backup.cloud.online` (Android): encrypted Drive uploads.
- `extend()`: new cells join an existing store without touching earlier choices.
- `sensitive()` and provenance (`set_by`, `changed_at`, recent changes) for the permission review.

**Still to add (later milestones):**
- `search.semantic.local` (§4, 7.3.4).
- `memory.inference.local` (§3, 7.3.3).

**Explicitly not changed:** each platform keeps its own consent store. There is no cross-platform consent.

### 2.1 Permission model

`cell = module.source.destination`

| Part | Values |
|---|---|
| Modules | `assistant`, `study`, `tasks`, `search` (7.3.4), `memory` (7.3.3) |
| Sources | `memories`, `preferences` (name), `documents`, `records` (projects/to-dos/notes), `projects`, `chat_history`, `recognition` |
| Destinations | `local`, `online` |

Values are `true`, `false` or `null` (undecided = denied).

**Fixed rules:** these are not grants; they are code invariants with tests.
- Windows and Web never send personal sources online.
- Study progress is never given to the Assistant.
- Tasks read only picked sources.
- A restore never enables online sending.

### 2.2 Service contract (identical in the three ports)

```
offered(platform) -> [cell]
migrate(platform, existing, legacy) -> grants          # first start only; mirrors the previous release
allows_in(grants, cell, memory_on, platform) -> bool   # deny by default
set_in(grants, cell, value, now, platform) -> (grants, event)   # error for cells not offered
parse(text) -> grants | null                           # null = unreadable -> deny everything
```

**Per platform:**
- **Store:** `ensure_initialized(existing)`, `load()`, `allows(cell)`, `set_grant`, `reset`, `undecided()`, `audit_log()`.
- **Windows API:** `GET/PUT /privacy/consent`, `POST /privacy/consent/reset?confirm=true`, `GET /privacy/consent/audit`. All local-only; a paired phone can't change them.

### 2.3 Data and migration

| Platform | Storage | Schema change | Migration | Rollback |
|---|---|---|---|---|
| Windows | `config/consent.json` + `consent_audit.jsonl` | none (SQLite v7) | at startup; existing install = setup completed or data present | 7.2.1 ignores the file |
| Android | preferences `consent_v1` + `consent_audit_v1`; legacy switches mirrored | none (ChatDb v17) | `AppGraph.init` after `PrivacyDefaults`; existing = onboarded | 7.2.1 reads the mirrored legacy switches |
| Web | localStorage `abhify_consent_v1` | none | first load; existing = any `abhify_` key before this start | 7.2.1 ignores the key |

### 2.4 UI flow

```mermaid
flowchart LR
  A["First 7.3 start"] --> B{"Existing install?"}
  B -- yes --> C["Grants = 7.2.1 behaviour"]
  B -- no --> D["Memories undecided"]
  D --> E["First answer: 'Should the Assistant use your memories?' → Choose"]
  E --> F["Privacy Center: Allow / Don't allow"]
  C --> G["Privacy Center: switches per module · source · destination"]
  F --> G
  G --> H["Change → audit event → applies to the next request"]
```

**7.3.2 additions:**
- **Review prompt:** "review what Abhify may use", at most monthly, with no notifications.
- **Voice online permission**, with a first-use dialog.
- **Per-permission "last used" time:** derived from the access history (§3.4).

## 3. Memory review (7.3.3): design and dependency assessment

### 3.1 Target record `abhify-memory-1` (additive)

| Field | Windows today | Android today | Web today | Plan |
|---|---|---|---|---|
| id, content, category, created/updated | ✓ | ✓ | partial | keep |
| source (where it came from) | `user`/`assistant` | `chat:<uid>`, `doc:<id>`, `manual` | — | add `source_ref` (Windows/Web) |
| purpose (why it is kept) | — | — | — | add `purpose` (free text, optional) |
| status `active`/`proposed`/`archived` | implicit active | `confirmed` | — | Windows/Web: add `status` (default `active`) |
| confidence, sensitivity | — | importance | — | add `sensitivity` (shared patterns, BR-025) |
| expires_at (retention) | — | ✓ | — | add (null = keep) |
| last_used_at, use_count | — | ✓ (V13) | — | add |
| history (edits) | — | — | — | new table `memory_history` (Windows), `memory_history` (Android V18), IndexedDB store (Web) |

**Compatibility:** every existing memory migrates as `status=active`, unchanged content, `source_ref` from `source`. Nothing is inferred and nothing is deleted.

**Migrations:**

| Platform | Change | Safety |
|---|---|---|
| Windows | schema v8 (additive `ALTER TABLE` + new table) | pre-migration backup (existing mechanism), rollback test (open v8 data with 7.2.1 = ignored columns) |
| Android | ChatDb v18 (additive) | v17 → v18 test on real SQLite (JVM `sqlite-jdbc`) |
| Web | IndexedDB version bump with an `upgradeneeded` copy | — |

### 3.2 Rules

- **Inferred memories** (Android suggestions today) are created as `proposed` and **never used until approved** (BR-021). Windows and Web don't infer at all unless `memory.inference.local` is granted.
- **No silent generation; no sync.** Memory stays local to the installation.

### 3.3 Weekly review: "What Abhify learned about me"

- **Cadence:** a card at most once in 7 days, with no notification by default.
- **Sections:** new proposals, conflicts, duplicates, expiring, stale (unused 90 days), sensitive.
- **Per item:** content, source and purpose, last used.
- **Actions:** approve, edit, delete, keep until (retention), recategorise, resolve conflict.
- **Delete:** removes the item from retrieval and indexes immediately (BR-024).

### 3.4 Access history

`memory_access` (local only): one row per answer that used a memory, holding the time, module, memory id and destination (`local`/`online`, Android). **No content is copied.** Retention is 90 days and user-clearable.

## 4. Local semantic search (7.3.4): design and dependency assessment

| Platform | Existing | Gap | Plan |
|---|---|---|---|
| Windows | Chroma + Ollama embeddings (documents); FTS5 (memories); keyword `brain.search` | conversations, lessons and STAR stories aren't embedded; no unified ranking | one local collection per source type in Chroma (`conv`, `study`, `stories`, `memories`); hybrid ranking (BM25 + vector, as Android does); permission filter **before** ranking |
| Android | `RagIndex` (BM25 + vectors) for documents; `UnifiedSearch` keyword | conversations/lessons not vector-indexed | extend `chunk_vectors` with a `kind` column (ChatDb v18 or v19); index lazily on charge or idle |
| Web | none | no embeddings | phase 2: an in-browser embedding model only if small enough (≤ 30 MB, opt-in download); otherwise keyword search over IndexedDB |

**Rules:**
- **Embeddings are always local.** Ollama `nomic-embed-text` on Windows; the phone embedder on Android.
- **Every hit carries its source reference:** kind, id and title.
- **Deletion:** a deleted item is removed from the index in the same transaction. A nightly consistency check re-indexes orphans.
- **Permissions:**
  - `search.semantic.local` gates indexing at all;
  - each source is also filtered by its own cell (memories need `assistant.memories.local`, and so on).
- **Never sent externally:** nothing is sent to an online provider or a search service.
- **Start condition:** begins only after the 7.3.2 consent and 7.3.3 memory acceptance criteria pass.

## 5. Scoped designs for later workstreams (no implementation now)

### 5.1 Productivity (7.4)

- **Calendar import:** local `.ics` parser (RFC 5545 subset: VEVENT, RRULE daily/weekly, EXDATE).
  - **Preview** before import, showing the count, the range and duplicates.
  - **Duplicate key:** UID, else (start, end, summary).
  - **Editing:** events are editable and deletable, stored per platform.
  - **No account and no network.**
- **Focus Mode:** Pomodoro 25/5 plus custom sessions, linked to a task or Study course, with offline session history.
  - Storage: SQLite on Windows, ChatDb table (additive) on Android, IndexedDB on Web.

### 5.2 AI App Control: design documents only

| Aspect | Design |
|---|---|
| Action proposal | `{action, target, params, risk, reason, preview}` |
| Risk levels | READ, REVERSIBLE (needs confirmation), SENSITIVE (refused) |
| Permission | per action type; default off |
| Confirmation | a preview of the exact change, then explicit "Do it" |
| Audit | every proposal and decision, without content |
| Rollback | reversible actions record their inverse; a failure leaves a clear state and a message |

**Not implemented.**

### 5.3 Platform reliability

See `ABHIFY_AI_SIGNING_PREPARATION.md`, `ABHIFY_AI_MODEL_BENCHMARK_PLAN.md` and `ABHIFY_AI_ACCESSIBILITY_REGISTER.md`.

**Crash reports:**
- **Opt-in and local only:** a file in the logs folder, redacted by the existing `log_redaction`; on Android, a local file.
- **Never sent automatically.** The user can view, export or delete them.

### 5.4 Voice: Piper offline text-to-speech (evaluation)

| Criterion | Plan |
|---|---|
| Runtime | Windows: the Piper binary (MIT) or the `piper-tts` Python package; Android: ONNX Runtime with Piper voices (adds a native library: measure APK size first); Web: experimental Piper-WASM |
| Licences | Piper engine MIT; each voice model has its own licence (check per voice; prefer CC0/CC-BY) |
| Storage | voices are 15–70 MB, an opt-in download, stored per platform; never bundled |
| Benchmarks | real-time factor, first-audio latency, RAM, on the owner's laptop and phone (`MODEL_BENCHMARK_PLAN`) |
| Default | the system voice stays the default; Piper is opt-in; no cloud TTS |

**Large downloads need owner approval.**

### 5.5 Local plugins

- **Manifest:** `{id, version, tools[{name, input_schema}], permissions[], author}`.
- **Allow-list:** the user enables each plugin explicitly; plugins run with minimum permissions.
- **Execution:**
  - every call is validated against the input schema;
  - the run is recorded in the audit history.
- **Isolation:**
  - Windows: a subprocess with a timeout, no shell, a filesystem limited to its own folder, network off unless declared;
  - Android: the same, inside the app sandbox, no exec;
  - Web: a Worker without network.
- **Never allowed:** unrestricted shell, filesystem or network.

### 5.6 Google Drive: BLOCKED

No implementation, no activation and no OAuth scope change until the `drive.file` permission check passes **and** the owner approves. Existing hidden code stays hidden.

## 6. Order and gates

```mermaid
flowchart LR
  P["7.3.1 privacy foundation (this milestone)"] --> R{"Owner review"}
  R --> C["7.3.2 consent completion (voice permission, review prompt, Android ContextAssembler)"]
  C --> M["7.3.3 memory review"]
  M --> S["7.3.4 local semantic search"]
  S --> H["7.3 final: hardening, rc, physical validation"]
```

Each step has its own acceptance IDs (`ABHIFY_AI_7_3_ACCEPTANCE_CRITERIA.md`), version, tests and release notes.
