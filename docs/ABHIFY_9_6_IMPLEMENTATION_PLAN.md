# Abhify.AI 9.6: Personal AI Intelligence & Reliability, implementation plan

**Status:** **APPROVED by the owner on 2026-12-21 ("approve as recommended")**: every decision D1–D7 as recommended in section 10.
- D1 done: 9.3.0 committed locally as `010da6f` on `dev/9.1.0` (no push, no tag); 9.6 work on the new local branch `dev/9.6.0`.
- Per D7, source work may start, but dev.1 is built only after 9.3.0 passes the owner's phone test.
**Date:** 2026-12-21
**Roadmap:** "Master Development Roadmap, 9.5.0 → 10.0.0" (owner, 2026-12-16), Part 3 (Phase 9.6.x) and Part 11 (initial steps 1–5).
**Scope:** 9.6 only. 9.7 (Agent Workspace), 9.8 (Learning & Career), 9.9 (Multimodal 2.0) and 10.0 (Personal AI OS) are not touched.

---

## 1. Baseline (roadmap steps 1–2)

The roadmap names **9.5.0** as the validated baseline. No 9.5.0 was ever built. On 2026-12-16 the owner chose the 9.2.x line as the baseline instead; that line was released as **9.3.0**.

| Item | State on 2026-12-21 |
|---|---|
| Baseline release | `release/Abhify.AI-9.3.0` (9.3.0, versionCode 9030099), built 2026-12-18. Checks pass; `verify_release.py`: 15,619 files, 0 problems |
| Baseline packages | Optimized APK `38a44ef2…6d75` (29,270,423 bytes); debug APK `973b67d9…dc95`; installer `f88b0914…0101`; portable ZIP `b9a52a81…`; Web standalone (63 files) |
| Signing | Development certificate `1d2d1fdb…` (same as 9.0.0); 10 Android permissions |
| Owner validation | **9.3.0 phone and laptop validation pending.** The last owner-validated builds are 9.2.0-dev.9 (phone + desktop) and 9.0.0 (release). |
| Git | Branch `dev/9.1.0`, last commit `98fd0c8` (9.0.0). **9.3.0 is not committed:** 137 changed or new files, by owner choice. |
| Source backup of 9.3.0 | **Made 2026-12-21:** `D:\Abhify_Backups\source-9.3.0-final-baseline-2026-12-21` (base commit, tar of all 137 changed/new files, full diff, SHA-256 list). Checked: every file unpacks byte-identical to the working tree. Nothing was overwritten. |
| Older baselines | `release/Abhify.AI-9.0.0` (validated) and the backup `D:\Abhify_Backups\2026-12-14-validated-9.0.0`; all dev releases and the two earlier 9.3.0 builds (`release/_superseded/`) are unchanged (checksums re-checked 2026-12-18) |

**Baseline risk:** 9.6 work would change the same files that hold the uncommitted 9.3.0 source. The new backup protects it. A local commit of 9.3.0 plus a separate `dev/9.6.0` branch would be cleaner, and that needs the owner's OK (decision D1).

---

## 2. Gap analysis (roadmap step 3)

Three read-only audits (Android; Windows backend and Web; reliability, performance and storage) mapped every 9.6 item to the existing code. The classes are those the roadmap asks for:
- **Keep:** already implemented, retain.
- **Improve:** partly implemented.
- **Add:** missing, to be added without replacing anything.
- **Defer:** risky or redundant.

### 2.1 Bugs found (fix first)
These are real defects in 9.3.0. Each was checked in the code.

| # | Platform | Defect | Evidence |
|---|---|---|---|
| B1 | Windows | **Expired memories still reach answers** through the model's `search_memory` tool. Only `memory_context` filters expired memories. | `backend/agent.py:179` → `memory_service.search_memories` (`:391-410`), which has no expiry check; compare `memory_service.py:425` |
| B2 | Android | **Hindi words are cut apart** by every keyword splitter: Devanagari vowel signs are Unicode marks, not letters (समझना → "समझन" + "ा" lost). Memories, documents, context and chat search match Hindi poorly. | `memory/MemoryKit.kt:29`, `intel/ContextResolver.kt:22`, `docs/Library.kt:47`, `workspace/ContextOrchestrator.kt:17`, `chat/SchemaV9.kt:57` (all `[\p{L}\p{N}]`) |
| B3 | Windows | The memory search and semantic-search keyword fallback only keep ASCII words, so Hindi questions find nothing by keyword. | `backend/memory_service.py:382`, `backend/semantic_search.py:29` |
| B4 | Android | "Remember that …" in chat skips the duplicate and contradiction checks that the Memory screen uses. | `ui/AppViewModel.kt:1006` vs `ui/V34State.kt:87` |
| B5 | Android | The daily briefing can show expired memories. Chat itself is not affected. | `ui/BrainState.kt:122` |
| B6 | Android | When a memory is deleted, a pending "knowledge update" suggestion still keeps its old text. | `memory/KnowledgeUpdates.kt` (`previous` in `knowledge_updates.json`) |
| B7 | Android | No database corruption handler. By default Android's SQLite **deletes a database file it finds corrupt**. | `chat/ChatDb.kt` (no `DatabaseErrorHandler`) |

### 2.2 Unified personal context (roadmap 3.1)

| Feature | Android | Windows | Web | Plan |
|---|---|---|---|---|
| Chat history in the prompt | Keep (8 messages; stopped/failed answers left out) | Keep (12 messages + up to 5 earlier questions) | Keep (8 messages) | Improve: overall budget (below) |
| Memories in the prompt | Keep (keyword + importance + recency + use count, max 6) | Improve (FTS5/BM25; no recency or use ranking) | Improve (last 20, not ranked) | Improve: ranking on Windows/Web; Hindi (B2/B3) |
| Documents (RAG) | Keep (BM25; hybrid with bge-small if installed) | Improve (Chroma top 4, only when a regex fires; no score threshold) | none (no documents in Web) | Improve: threshold and dedup on Windows |
| Projects, to-dos, notes | Improve (only in Research/Planning or "my …" questions) | Improve (regex-triggered) | none | Improve: one shared "about me" trigger |
| Goals, today's agenda, habits, study progress | **Add** (used on Home only) | **Add** (Home only) | Add (Home only) | Add as context when the question is about them |
| Previous chats | **Add** (search screen only) | **Add** (search only) | Add (search only) | Add: relevant snippets from other chats, local only, labelled |
| Saved summary of a long chat | **Add** (`summarizeChat` saves it, but it's never used) | Add (none) | Add (none) | Add: use the saved summary as context |
| Semantic (meaning) search in chat | Improve (index exists, Search screen only) | Improve (Chroma index exists, not used in chat) | none | Improve: use it in chat when the embedding model is already installed; no new download |
| Knowledge Graph as context | Defer | Defer | Defer | **Defer:** the graph is built from shared words and is noisy as context; it stays a browsing tool |
| Overall prompt budget | Improve (per-part character budgets) | Improve (`num_ctx` hint only) | Improve | Add one budget across all parts, trimmed by priority |
| Source attribution | Keep (S#, 📝, 🧭, 🌐, memories used) | Keep | Keep | Improve: show *why* a memory was used (computed on Android, then discarded) |
| Ranking by reliability | Improve (freshness labels only) | Improve (live data only) | — | Improve: rank by relevance × recency × reliability (user-confirmed > assistant-inferred > old) |

### 2.3 Memory management (roadmap 3.2)

| Feature | Android | Windows | Web | Plan |
|---|---|---|---|---|
| Duplicates | Keep (similarity groups + merge) | Improve (exact match only) | **Add** (none) | Bring Android's similarity check to Windows and Web |
| Outdated / stale | Keep (expired, expiring, stale after 180 days at importance 1) | Keep (90 days unused) | Keep | Improve: one rule, never-used memories suggested for review |
| Contradictions | Improve (7 sentence patterns) | **Add** (none) | **Add** | Add the same pattern set on Windows/Web; more patterns (Hindi/Hinglish) |
| Source and dates shown | Keep | Keep (no link to the chat it came from) | Keep | Improve: link to the source chat where known |
| "Why it's useful" | Improve (computed, not shown) | Add | Add | Show it in the memory list and in "memories used" |
| Edit / keep / delete | Keep | Keep | Keep | none |
| Retention preferences | Improve (per memory only) | Keep | Keep | Add an optional global "review unused after N days". It only **suggests**; nothing is deleted. |
| Deleted memory never comes back | Keep (except B6) | Keep (except B1, for expired) | Keep | Fix B1/B6; add tests |
| Changes only with approval | Keep | Keep | Keep | Rule kept: nothing is changed or deleted without the user |

### 2.4 Home dashboard (roadmap 3.3)

| Feature | Android | Windows / Web | Plan |
|---|---|---|---|
| Real-data cards (Today, focus, goals, habits, Continue, Suggestions, Spaces, news) | Keep | Keep | none |
| Hide / reorder | Improve (only 2 cards can be hidden) | Keep (hide, reorder, sections, reset) | Bring Windows-level customisation to Android |
| Upcoming (next 7 days) | Improve (today only) | Keep (agenda) | Add a 7-day view from the app's own events (no phone calendar access, no new permission) |
| Learning progress on Home | Improve (Study tile only) | Keep (Quiz card) | Add a small progress line from real study records |
| Recently updated knowledge | Add (count only) | Add | Add a short "recently changed" list (memories, notes, documents) |

Rule kept: no invented priorities or activities, and no new notifications.

### 2.5 Conversation (roadmap 3.4)

| Feature | Android | Windows | Web | Plan |
|---|---|---|---|---|
| Long chats | Improve (earlier questions only) | Improve | Improve | Saved summary + earlier key points as context |
| Previous-chat retrieval | Add | Add | Add | See 2.2 |
| Follow-ups | Improve (English only: "aur?", "kyon?" missed) | Improve (regex) | Improve | Add Hindi/Hinglish follow-up words |
| "No, I meant …" corrections | Improve (via the Knowledge Center, approval needed) | **Add** | Add | Detect a correction, answer using it at once, and *offer* to update a memory |
| Hindi/Hinglish replies | Improve (language rule only in the Friend persona) | Improve | Improve | Add "reply in the user's language" to the default persona (decision D3) |
| Honest action claims | Keep | Keep | Keep | none |

### 2.6 Reliability (roadmap 3.5)

| Item | State | Plan |
|---|---|---|
| Crash-on-load detection | Keep (Android `LoadGuard`); none on Windows | Windows: record a model that failed to load and say so on the next start |
| Fallback to the last working model | Improve (suggests another model, keeps the previous one only during setup) | Record the "last model that loaded"; on failure **offer** it with one tap (decision D4) |
| Memory pressure | Keep (Android `onTrimMemory`, `HeavyGate`) | Improve: the phone model's load respects the pressure flag |
| Idle unload | Keep in background (3 min); not in foreground | Add an optional idle unload while the app is open but unused |
| Downloads | Keep (resume with Range; leftovers shown) | none |
| Long tasks | Improve (phone AI tasks are lost if Android kills the app; Windows marks interrupted tasks) | Phone: save the task state and show "interrupted, run again?" (decision D5, may need a DB table) |
| Database consistency | Improve (transactions, migration backups on Windows; no runtime checks) | Add a quick integrity check at start (read-only report). Android: a corruption handler that **keeps a copy** instead of deleting (fixes B7). |
| Search index consistency | Keep (hash-keyed vectors, reconcile on search) | none |
| Offline errors | Keep | none |
| Very large functions (ART risk) | Improve (`answer()` split in 9.3.0; body ~290 lines) | New context work goes in separate files, not in `answer()`. Add a build check: fail if any method in the debug APK exceeds 30,000 code units (9.3.0 max: 14,486). |

### 2.7 Performance (roadmap 3.6)

| Metric | State | Plan |
|---|---|---|
| First-token time, tokens/s | Keep (recorded per answer, both platforms) | none |
| Model load time, peak RAM, thermal, battery temperature | Keep (Android Benchmark, on demand) | none |
| App start time | **Add** (not measured anywhere) | Measure cold start to "ready" on Android and Windows |
| Context retrieval / search time | **Add** (not measured) | Time each retrieval step, local log only |
| Long-conversation behaviour | Improve (benchmark recall check only) | Measure first-token time at 10/50/100 messages |
| Stored baselines / regression check | **Add** (none) | Save 9.3.0 numbers first, then compare every 9.6 build (`build/perf/`) |

Rule kept: no performance claim without a before/after measurement.

### 2.8 Storage (roadmap 3.7)

| Item | Android | Windows | Web | Plan |
|---|---|---|---|---|
| Per-category breakdown | Keep (13 categories incl. models, cache, index, logs, database parts) | **Add** (only a total) | Improve (model + chats) | Windows: a Storage page like Android's |
| Projects counted separately | Improve (inside "saved files") | — | — | Add a Projects line |
| Safe cleanups, asked first | Keep | Improve (fragments) | Keep | Windows: cache, old indexes, logs, chat-file leftovers, each with preview + confirm |
| Backups | Keep (outside the app; explained) | Improve (pre-migration/pre-restore backups never pruned) | — | **Show** them with their size; delete only one by one, confirmed. Nothing automatic. |

---

## 3. What will change (roadmap step 4)

Proposed in five small development builds, each tested and reported. Every step only adds or fixes; nothing is removed or renamed.

### 9.6.0-dev.1: correctness and safety
- **B1** Windows: `search_memory` leaves out expired memories (same rule as `memory_context`).
- **B2/B3** Hindi-safe word splitting: one shared rule `[\p{L}\p{M}\p{N}]` (letters + marks + digits) in the five Android places, and Unicode words in the two Windows places. Check whether the Windows FTS5 tokenizer keeps Devanagari marks; if not, add a fallback match.
- **B4** "Remember that …" runs the same duplicate/contradiction checks as the Memory screen. A possible duplicate is shown, not saved twice.
- **B5/B6** Expired memories leave the briefing; deleting a memory clears its pending suggestion.
- **B7** Android: a corruption handler that copies the damaged database aside (`abhify.db.corrupt-<date>`) and tells the user, instead of Android's default delete. Quick integrity check at start (read-only).
- Build check for oversized methods (30,000 code units).
- Hindi/Hinglish follow-up words.

### 9.6.0-dev.2: unified personal context
- **One context step per platform.** It reuses the existing pieces, so no new knowledge database is created:
  - Android: a new `chat/PersonalContext.kt`, called from `answer()` in one line, so `answer()` doesn't grow.
  - Windows: `backend/personal_context.py`, called from `_prepare`.
  - Web: `frontend/personal-context.js`.
- **Sources it can add** (each only when relevant):
  - memories;
  - documents;
  - projects, to-dos and notes;
  - goals, today/7-day agenda, habits and study progress;
  - snippets from **other chats** (keyword, plus meaning when the embedding model is already installed);
  - the saved summary of this chat.
- **Ranking:** relevance × recency × reliability. One budget for the whole prompt, trimmed by priority: this chat > memories > documents > other chats.
- **Attribution:** every added item is listed under the answer, as today ("Used: 2 memories, 1 earlier chat …"), including *why* a memory was used.
- **Local only:** nothing from this step is ever added to an online prompt. Cloud help and online answers keep sending only the current message, and tests prove it.
- **Switch:** a setting "Use my earlier chats as context" (decision D2).

### 9.6.0-dev.3: memory intelligence and Home
- Windows and Web get the duplicate, contradiction and "never used" checks that Android has. Android gets more contradiction patterns (Hindi/Hinglish).
- "Why it's useful" shown in the memory list.
- An optional "review unused memories after N days" setting. It suggests only.
- In-chat corrections ("no, I meant …"): the answer uses the correction at once, and Abhi *offers* to update the memory.
- Android Home:
  - hide or reorder every card, like Windows;
  - a 7-day agenda from the app's own events;
  - a learning progress line;
  - a short "recently changed" list.

### 9.6.0-dev.4: reliability
- "Last model that loaded" record and a one-tap fallback offer (Android and Windows).
- Windows: remembers a model that failed to load.
- Phone model load respects the memory-pressure flag; optional idle unload while the app is open.
- Phone AI tasks: saved state, and "interrupted, run again?" after the app was killed (decision D5).
- Windows: integrity check at start, read-only report.

### 9.6.0-dev.5: performance and storage
- Measure the 9.3.0 baseline first, then the same numbers for each 9.6 build:
  - start time;
  - first-token time at 10/50/100 messages;
  - retrieval time;
  - peak memory.
- Saved in `build/perf/`, with a comparison script.
- Windows Storage page: per-category sizes, safe cleanups with preview + confirm, backups listed with sizes (deleted only one by one, confirmed).
- Android: a separate Projects line.

Then **9.6.0** (release candidate, then final), `docs/ABHIFY_9_6_RELEASE_READINESS.md`, and a stop before 9.7.

---

## 4. Platform notes
- **Android:**
  - Kotlin.
  - Context work stays outside `answer()`.
  - No new permission. The phone calendar is not read (no `READ_CALENDAR`); the agenda uses the app's own events.
- **Windows:**
  - Python backend.
  - All new retrieval runs inside `_prepare`'s local path, never in `stream_cloud`.
  - Ollama is unchanged.
- **Web:** the standalone build keeps its own browser storage and WebLLM. It gets the memory checks, Hindi-safe matching and other-chat retrieval (keyword only, since there is no embedding model in the browser).
- **Independence:** each platform uses only its own data. No sync, no shared backend.

## 5. Data model changes
- **Android database:** none planned in dev.1–dev.3 (schema stays v17). The corruption copy is a file operation.
  - dev.4 may need one *added* table for saved phone tasks (schema v18, additive, no change to existing tables). **This is a database change and needs the owner's approval (D5).**
  - Settings and the "last good model" go into preferences.
- **Windows database:** none (schema stays v7). Memory review flags go into the existing `data/memory/meta.json`.
- **Web:** existing IndexedDB stores; new review flags in the memory records (additive).
- **Upgrades:** every change is additive. Old data is read as before, and no data is deleted or rewritten.

## 6. Privacy impact
- More personal context is used, **locally only**. Every online path still sends only the current message, after the Privacy Firewall check. New tests assert that the context step's output never appears in an online prompt (Android `ChatPromptAssembler`, Windows `stream_cloud`, Web gateway).
- Past-chat context has its own switch (D2) and follows the existing memory/document consents.
- No new permissions, services, dependencies or downloads. The meaning search runs only if the embedding model is already installed.
- Nothing is deleted or changed automatically. Memory changes, cleanups and backup removal all ask first.

## 7. Performance impact
- **Retrieval adds time before the first token.** The target is at most +150 ms on the phone for typical data, measured against the 9.3.0 baseline in dev.5. Each source has a time cap: a slow source is skipped and logged, not waited for.
- **One prompt budget** keeps the prompt from growing with more context, so first-token time must not rise.
- **If a measurement shows a regression,** the source responsible is turned off by default and reported.

## 8. Testing
- **Existing suites must stay green:**
  - backend: 1381 passed;
  - Android: 833 unit tests, lint 0 errors, 5 screen tests;
  - Windows Sandbox: fresh install and upgrade;
  - Web: update and layout checks;
  - APK check: permissions and certificate.
- **New tests, at least:**
  - deleted *and* expired memories never come back through any retrieval path (chat, tool, briefing, semantic);
  - Hindi/Hinglish retrieval: Devanagari and romanized words match;
  - context ranking and budget trimming;
  - personal context never reaches an online prompt (all three platforms);
  - duplicate, contradiction and correction detection: same cases on all three platforms, like the existing shared firewall cases;
  - corruption handling: a damaged test database is copied aside, never deleted;
  - method-size check in the release checks;
  - performance comparison against the stored 9.3.0 numbers.
- **Test kinds are labelled separately:** automated, emulator, Windows Sandbox, browser and physical-device tests. Only the owner's phone/laptop tests count as physical validation.
- **Real data folder** is checked unchanged after every step, as today.

## 9. Rollback
- Each dev build is a new release folder. 9.3.0 and all earlier folders stay untouched, and any earlier APK installs back over a 9.6 dev build (same package and key, same database schema in dev.1–dev.3).
- New context sources and memory checks are behind settings and can be turned off without reinstalling.
- If dev.4 adds the v18 task table: it's additive. An older build would refuse to open the newer schema (that guard already exists), so going back after dev.4 means restoring a backup made before the update. **The release notes for that build will say so.**
- Source rollback: the 9.3.0 backup above, or the local commit if D1 is approved.

---

## 10. Decisions for the owner
| # | Decision | Recommendation |
|---|---|---|
| D1 | Commit 9.3.0 locally (no push) and do 9.6 on a new local branch `dev/9.6.0`? | **Yes**: the roadmap asks for separate branches; until now everything is uncommitted on `dev/9.1.0` |
| D2 | Use relevant **earlier chats** as context by default? | **On**, local only, always shown under the answer, with a switch to turn it off |
| D3 | Default persona: "reply in the language the user wrote in" (Hindi, Hinglish, English)? | **Yes** (today only the Friend persona does it) |
| D4 | Model failure: *offer* the last working model with one tap, or switch automatically? | **Offer** (no automatic switch, as today) |
| D5 | Save phone AI tasks so they survive the app being killed? Needs one new database table (schema v18, additive). | **Yes, in dev.4**, or leave out of 9.6 if you prefer no schema change |
| D6 | Version name: **9.6.0** (matches the roadmap, skips 9.4/9.5) or **9.4.0**? | **9.6.0**, so the roadmap and the releases use the same names |
| D7 | Start building dev.1 before your phone test of 9.3.0? | Approve the plan now; **build dev.1 only after 9.3.0 passes on your phone** |

Nothing in this plan starts until the owner approves it, with any changes.
