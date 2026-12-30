# Abhify.AI 10.5–10.9: feature gap audit

Date: 2026-12-30. Audit only. No application source, database, setting, version number, release folder or Git state was
changed. Nothing was installed or downloaded. Tests ran only against temporary data folders. The real
`%LOCALAPPDATA%\AbhifyAI` folder had 17 files before and after the audit.

The goal is to build on what Abhify.AI already does, not to rebuild features that already work. Every claim below was
checked in the source. Where a claim rests on a test, the test file is named and was run during this audit, unless it
says "not run".

---

## Executive summary

- **The five phases are mostly built.** Estimated completeness: 10.5 Study about 85–90 %, 10.6 Memory about 85 %,
  10.7 Career about 80 %, 10.8 Multimodal about 80 % (of its intended scope), 10.9 Agents about 75–80 %. The older
  roadmap (`docs/ABHIFY_ROADMAP_10_X.md`, written against 10.2) was largely right about what exists. Its gaps are
  real but smaller than the release names suggest.
- **The most important findings are four privacy and data-integrity problems,** and none of them is a new feature:
  1. **P0:** On Windows, a memory or chat deleted while semantic search is off stays as plain text in the local
     vector store.
  2. **P1:** Ollama "cloud" or remote models would be treated as "on this computer" and would receive memories and
     documents. None is installed on this PC today, so nothing has leaked.
  3. **P1:** On Windows, "Ask about it in chat" for a transcript or OCR text pastes it into the message box. With a
     cloud model selected, it leaves as an ordinary message, not as private media.
  4. **P1:** Study → Discover on Windows goes online without the outbound check and log.
- **Confirmed bugs (11)** include:
  - Deleting a course leaves its missed questions in "Due today" (all three platforms).
  - A workflow step that asks for approval and then always refuses (all three platforms).
  - Personalised career MCQs fail with a cloud chat model selected (Windows).
  - Android's privacy text says memories go online when they never do.
- **Genuinely missing items worth building:**
  - Course from my own file or notes.
  - Adaptive quiz difficulty.
  - Activity timeline ("what did I work on last week").
  - Résumé check on Windows/Web.
  - Reasoning-only coding practice (no code is run).
  - Screenshot-to-task.
  - Reviewing and editing an agent plan before Start.
  - Scheduled agent workflows (through the existing routines).
- **Not recommended:** rebuilding tutors, spaced repetition, analytics, the graph, mock interviews, skill gap, approval,
  tool calling or retry. A drag-and-drop workflow canvas, user-defined agents, persistent agent memory and image
  generation are deferred or dropped.
- **Recommendation:** start with a small privacy and integrity block (H1–H5), then five focused releases. Each release
  is smaller than its name suggests. See section 12.

---

## 1. Architecture and release baseline

| Item | Value |
|---|---|
| Latest owner-validated release | **10.3.0-dev.1**, `release/Abhify.AI-10.3.0-dev.1`, validated on the PC and phone by the owner 2026-12-29. Not modified. |
| Latest built candidate | 10.4.0-dev.1, `release/Abhify.AI-10.4.0-dev.1`. All automated checks pass; **waiting for owner physical validation**. |
| Development source | `D:\Abhify.AI`, branch `dev/10.4.0`, HEAD `1f7644f` (10.1.0-dev.3). 10.2, 10.3 and 10.4 are uncommitted on top, by owner choice. Source snapshots are in `source-snapshots/`. |
| Relationship | 10.3.0-dev.1 = HEAD + the 10.2 and 10.3 work (snapshot `source-snapshots/Abhify.AI-10.3.*`). The working tree = 10.3 + the 10.4 UI/UX work. This audit reads the 10.4 working tree; no 10.5–10.9 feature differs between 10.3 and 10.4. |
| Windows | FastAPI backend (`backend/`, 105 modules, 370 routes in `main.py`) serving `frontend/`. Local models through Ollama (`127.0.0.1:11434`). Optional cloud chat providers only through `providers.stream_chat` → Privacy Firewall. |
| Web | A standalone copy of `frontend/` (51 JS files) with `PLATFORM==='web'`. No backend. Stores data in localStorage and IndexedDB. On-device WebLLM (text models only). No online LLM provider. |
| Android | Kotlin/Compose, `ai.abhify.android`, 282 source files, 149 unit-test files. On-device llama.cpp (text), ML Kit OCR, system speech. |
| Windows storage | SQLite `database.py`: 7 append-only migrations (events, conversations, messages, memories + FTS5, app_settings, documents, members, sync tables). About 40 JSON stores (`study.json`, `jobs.json`, `workflows.json`, `tasks.json`, `routines.json`, `graph_corrections.json`, …). Chroma vector store `abhify_personal_v1`. |
| Android storage | SQLite `chat/ChatDb.kt` schema **v17** (about 34 tables: memories, notes, flashcards, card_reviews, study_plans, interview_attempts, job_descriptions, resume_versions, workspaces, tasks, …), plus JSON files (`study.json`, …). |
| Shared rules | Pure rule cores with the same behaviour on all three platforms, checked by shared case files in `backend/tests/data/*_cases.json`: study, learning, course edit, graph/OS, memory, media, workflow, firewall, skills. |
| Platform independence | Preserved. No sync or shared backend (`study_sync.py` is dormant: "prepared, not connected"). Manual encrypted Drive backup is the only exception. |

---

## 2. Existing feature inventory (built: keep and do not rebuild)

### 10.5 Study and learning
- Course catalogue: 20 tracks and 373 lessons. `study_tracks.json` is byte-identical on all three platforms.
- AI-outlined courses (checked: 3–8 modules, 2–6 lessons), typed courses, edit and delete.
- On-demand AI lessons, cached, with a quality check and one retry. Android adds optional background lesson packs.
- Lesson and exercise completion, progress, 70 % module tests with the best score kept.
- SM-2-style spaced repetition and a unified "Due today" queue (flashcards and missed questions).
- Course MCQs (reusing `career_mcq.generate`), weak-module practice, practice interviews.
- A per-lesson AI tutor. Android adds a topic tutor in Studio.
- Course schedule by minutes a day, interview plan by job description and date. Android adds Studio plans with a
  target date.
- Analytics: weak topics, readiness, streak, a 12-week calendar, retention. Android also exports a PDF report.
- Offline: study AI is forced local on all three platforms.
- Whole-Study JSON export/import (keeps a copy before import). Study is included in the encrypted full backups
  (Windows, Android, Web).
- Rule-based recommendations: next lesson, weak areas, job gap → module.

### 10.6 Knowledge graph and memory
- Knowledge graph with recorded, suggested and user-added links, date filters and corrections (Windows, Web, Android).
- Memory creation only on explicit request ("remember that…"), with sensitive, duplicate and contradiction checks.
  Android also suggests memories from a chat for you to approve.
- Edit, pin, retention, delete. Weekly review, contradiction and near-duplicate checks, correction offers, per-memory
  history without content.
- Local retrieval:
  - Windows: FTS5 BM25 and Chroma semantic search.
  - Android: on-device vectors with a 0.25 score floor.
  - Personal context: Home topics and earlier chats, opt-in, with a time cap.
- "Used:" labels under answers.
- **Memory never goes online** (verified, section 14): Windows sends only the current message; Android uses the
  generic prompt; the Web has no online LLM.

### 10.7 Career
- Job description check and skill gap (one rule set: `skills_core` / `learning_core`, with shared cases).
- Mock interview with evidence-checked feedback.
- Learning path, weekly report, job/application tracker (6 stages), career MCQs.
- Android Résumé Assistant: parse, quality score, section rewrite, versions, DOCX/PDF export, grounded AI output.
- Résumé bullet tailoring with a fact guard (Windows and Web).

### 10.8 Multimodal
- Windows local image Q&A (4 pinned Ollama vision models, 1.7–3.4 GB, gated download).
- OCR: Windows OCR including scanned PDFs; Android ML Kit Latin and Devanagari.
- Office and PDF attachments in chat (24 h lifetime, cloud models refused).
- Audio/video transcription: faster-whisper on Windows; Android 13+ on-device.
- Video scene detection with optional captions.
- Text-to-speech: Piper on Windows, system TTS on Android, browser TTS on Web.
- Transcript library, "Chart this", search over media-derived text, model-fit advice.
- Every model download goes through the outbound gate and log.

### 10.9 Agent workspace
- Seven fixed specialist agents (6 on Web).
- AI planning with a checked plan and a template fallback.
- Gated step executor, per-step approval with the exact words or items shown, delegation limits.
- Pause/resume/retry/cancel, resume after restart, damaged-file quarantine.
- History, reports, audit trail, "Running now".
- Routines for AI tasks.
- "Never" steps refused at plan and run time: delete data, settings, privacy, messages, uploads, money, run code.

---

## 3. Status matrix (all five phases)

Status key: **W** working · **I** implemented but incomplete · **F** implemented but needs fixing · **P** partially
implemented · **PL** planned, not implemented · **N** not implemented.

### 10.5 Study and learning
| Feature | Status | Windows | Web | Android | Backend/API |
|---|---|---|---|---|---|
| Course management | F (delete leaves orphans) | ✓ | ✓ | ✓ | `/learn/courses*` |
| Course imports (own PDF/screenshot/notes → course) | P | paste list, JSON import | same | same + Studio plan from Library docs | `/learn/import` only |
| Course outlines | W | ✓ | ✓ | ✓ | validate/clean outline |
| Lesson management | W | ✓ | ✓ | ✓ + lesson packs | `/learn/lesson` |
| Completion and progress | W | ✓ | ✓ | ✓ | `/learn/lesson/done` |
| Spaced repetition | W | ✓ | ✓ | ✓ (+ second scheduler for Studio decks) | learning_core |
| Due Today queue | F (orphan items) | ✓ | ✓ | ✓ (Studio decks counted, reviewed elsewhere) | `/learn/review/today` |
| Flashcards | W | ✓ | ✓ | ✓ (two systems) | `/learn/cards*` |
| Quizzes/MCQs/module tests | I (no adaptive difficulty) | ✓ | ✓ | ✓ | `/learn/mcq*`, `/test` |
| AI tutor | W | ✓ | ✓ | ✓ + topic tutor | `/learn/courses/:id/tutor` |
| Study plans (by time) | W | ✓ (no "finish by date") | ✓ (same) | ✓ | `/learn/plan*` |
| Learning analytics | W | ✓ | ✓ | ✓ + PDF | `/learn/progress` |
| Offline learning | W | local Ollama | on-device | on-device | `_study_model` |
| Course export/import | I (plain JSON, whole Study only) | ✓ | ✓ | ✓ | `/learn/export|import` |
| Learning recommendations | W (rule-based) | ✓ | ✓ | ✓ | learning_core |
| Source attribution | I | outline note, "AI-generated" | same | same | the lesson's `model` is saved as null |
| Discover (online courses) | F | no outbound check/log | tab shown but can't work | works | `/discover` |

### 10.6 Knowledge graph and memory
| Feature | Status | Windows | Web | Android | Backend/API |
|---|---|---|---|---|---|
| Knowledge graph | W | ✓ | ✓ | ✓ | `/graph*` |
| Entity/relationship extraction | N | word overlap + recorded links | same | same | — |
| Memory creation | W | ✓ | ✓ | ✓ + suggestions you approve | `POST /memory` |
| Memory review/correction | W | ✓ | ✓ | ✓ + KnowledgeUpdates | `/memory/review*` |
| Memory relevance | I | FTS5 | **none (last 20)** | MemoryKit.relevant | `search_memories` |
| Contextual retrieval | F | Chroma, no score floor | ASCII-only words (no Hindi) | ✓ (floor 0.25) | `/search/semantic*` |
| Related content | P | panel on project/transcript | panel disabled in code | only inside the graph | `/graph/connections` |
| Conversation references | I | plain-text "Used:" labels | same | same | `_used_labels` |
| Timeline / "what did I work on" | P (timeline N) | weekly counts, Continue working | same | same | `os_core.weekly` |
| Memory privacy (local gating) | W | ✓ | ✓ | ✓ | consent |
| Memory not sent online | W (Android text wrong) | ✓ | no online LLM | payload ✓, text ✗ | firewall |
| Local persistence | W | SQLite + meta | IndexedDB | SQLite | — |
| Deletion and correction | F | vectors left when search off | hard delete | content blanked | `DELETE /memory` |

### 10.7 Career
| Feature | Status | Windows | Web | Android | Backend/API |
|---|---|---|---|---|---|
| Career profile | P | declared skills only | same | résumé + "Career goals" memories | `PUT /career/declared` |
| Résumé analysis | I | tailoring + skills only | same | full assistant | `/learn/resume/tailor` |
| Job description analysis | W | ✓ | ✓ | ✓ (3 engines) | `/career/check` |
| Skill-gap analysis | W | ✓ | ✓ | ✓ | skills_core |
| Mock interview coach | W | ✓ | ✓ | ✓ (2 systems) | `/learn/mock*` |
| Interview feedback | W | ✓ | ✓ | ✓ | study_plus.mock_answer |
| Coding practice | N | — | — | — | — |
| Career learning roadmap | W | ✓ | ✓ | ✓ (ignores saved jobs) | `/career/path` |
| Portfolio tracking | N | capstones only | same | same | — |
| Career goals | I | Hub goals | same | Hub goals + a separate memory category | `/goals*` |
| Progress analytics | W | ✓ | ✓ | ✓ | `/career/weekly` |
| Job-prep recommendations | W | ✓ | ✓ | ✓ | `/learn/plan`, gaps |
| Job tracker (extra) | W | ✓ | ✓ | ✓ | `/career/jobs*` |
| Career MCQs (extra) | F | fails with a cloud model | personalised modes can't work | ✓ | `/career/mcq*` |

### 10.8 Multimodal
| Feature | Status | Windows | Web | Android | Offline? |
|---|---|---|---|---|---|
| Image understanding | W (Windows only) | Ollama vision | not offered (says why) | no | yes, after a 1.7–3.4 GB model |
| OCR | W | Windows OCR | no | ML Kit | yes, no download |
| Document processing | W | chat: PDF/DOCX/XLSX/PPTX; Knowledge: PDF/TXT/MD only | partial | ✓ | yes |
| PDF (text + scanned) | W | ✓ | text layer only | ✓ | yes |
| Audio transcription | W | faster-whisper | imports .srt/.vtt only | Android 13+ | yes (Win after 145–1530 MB) |
| Live speech recognition | W | Whisper local | browser SR (online, consented) | on-device preferred | Win/Android yes; Web no |
| Text-to-speech | W | Piper or browser | browser | system | yes for local voices |
| Video understanding | I | scenes + captions; no "ask about the video" | no | no | yes |
| Screenshot understanding | P | paste → OCR/VQA | no | share → OCR | yes |
| Screenshot-to-task | N | — | — | — | — |
| Multimodal search | W (text-derived) | transcripts, scenes, image text | transcripts | transcripts | yes |
| Image generation | N | — | — | — | — |
| Model compatibility | W | model_fit, vision.pick | WebLLM fit | ModelSelector | — |
| Attachments | W | ✓ | partial | ✓ | yes |
| Media in privacy firewall | F (Windows) | media types defined but never used in the chat path | n/a | ✓ (attachment provenance) | — |

### 10.9 Agent workspace
| Feature | Status | Windows | Web | Android | Backend/API |
|---|---|---|---|---|---|
| Agent creation/management | P | fixed directory (7) | 6 | 7 | `GET /agents` (read-only) |
| Tool/function calling | W | ✓ | ✓ | ✓ | `/workflows/*`, `/actions/*`, `/agent/*` |
| Agent planning | W | ✓ | ✓ | ✓ | `POST /workflows` |
| Task execution | W | ✓ | ✓ (no AI tasks) | ✓ | `/workflows`, `/tasks` |
| Human approval | F (`update_item`) | ✓ | ✓ | ✓ | `/approve/{step}` |
| Retry and recovery | W | ✓ | ✓ | ✓ | `/retry`, `/resume` |
| Workflow history | W | ✓ | ✓ | ✓ | `GET /workflows` |
| Agent memory | N (deliberately stateless) | consented reads only | same | same | — |
| Specialised agents | W | 7 | 6 | 7 | `agents.json` |
| Scheduled workflows | P (AI tasks only) | routines while open | none | routines in foreground | `/routines*` |
| Visual workflow builder | N | request form only | same | same | no update endpoint |
| Agent evaluation | N | `eval_local` = retrieval, no UI | — | — | `/eval/retrieval` (unused) |
| Error reporting | W | ✓ | ✓ | ✓ | `/running` |
| Security boundaries | W (see H2) | ✓ | ✓ | ✓ | firewall, gate |

---

## 4. Platform-by-platform summary

| Platform | Strong | Weak or missing |
|---|---|---|
| **Windows** | The most complete. Vision, Piper, video scenes and semantic search are Windows-only. | H1 vector leftovers, H2 Ollama cloud models, H3 media text provenance, H4 Discover egress. No résumé check. Knowledge upload takes only PDF/TXT/MD. No timeline. |
| **Web** | Study, career check, graph, memory review and workflows run fully in the browser. | Memory relevance (last 20), Hindi personal search, Related panel disabled, Discover and personalised-MCQ tabs that can't work. No OCR, vision or transcription by design (D8). No routines or AI tasks. |
| **Android** | Résumé Assistant, ML Kit OCR, suggested memories, lesson packs, PDF report, attachment provenance. | Online-privacy text says memories are sent (they aren't). Overlapping engines (3 job-match engines, 2 mock systems, 2 flashcard schedulers, 9-section Learn tab). Learning path ignores saved jobs. HEIC/GIF images get a false "OCR isn't available yet". |
| **Backend/API** | 370 routes. Atomic JSON saves, quarantine of corrupt files, append-only migrations. | `/eval/retrieval` has no caller. No plan-update endpoint. `brain.discover` has no egress hook. |

---

## 5. Source-code references (key evidence)

| Finding | Where |
|---|---|
| Course delete keeps reviews and mocks | `backend/study.py:188-196`, `frontend/study-local.js:195-201`, `android/.../learn/StudyService.kt:287-292` |
| Discover without the egress hook | `backend/brain.py:93-105` (compare `news_center.py:254`, `updates.py:167`, `setup_manager.py:219`) |
| Android "not backed up" text | `android/.../ui/StudyScreens.kt:302` vs `backup/Backup.kt:128` |
| Vector purge skipped when search is off | `backend/memory_service.py:384-395` (`_forget_in_search`) |
| Ollama models not checked for cloud/remote | `backend/system_service.py:341-365` (`chat_models`), `providers.is_cloud` (`providers.py:595`) only knows the `@` prefix |
| Media text pasted into chat | `frontend/media-ui.js:196`, `frontend/vision-ui.js:207`, `frontend/app.js:4805`. The firewall types `transcript/image/audio` (`privacy_firewall.py:155-157`) are never used in `agent.py:949-952` |
| Web memory relevance | `frontend/app.js:1511` (`.slice(-20)`) |
| Web Hindi search | `frontend/app.js:5375` (`/[a-z0-9]{2,}/g`) |
| Semantic search score floor | `backend/semantic_search.py` `search` (negative relevance seen in test warnings); Android `PersonalSemantic.kt` `minScore = 0.25` |
| Android online-memory disclosure | `ui/HomeScreens.kt:447`, `ui/AppViewModel.kt:1413` and `:1789`, `brain/ConsentPolicy.kt:55`; unused prompt with memories `AppViewModel.kt:1835-1836` |
| Career MCQ cloud model | `backend/main.py:1046-1055` (compare `_study_model` at `:1078`) |
| `update_item` approve-then-refuse | `backend/agents.json:57,155`, `backend/workflow_runner.py:344`, `WorkflowEngine.kt:246`, `workflow-engine.js:138` |
| Planner offers step types the platform can't run | `workflow_core.py:291` / `:390`, `workflow-core.js:175`, `WorkflowCore.kt:216` |
| Coding runner previously declined | `CHANGELOG.md:1690` ("The Pyodide code runner was not approved") |

---

## 6. Test evidence

All runs used `PYTHONDONTWRITEBYTECODE=1`, `-p no:cacheprovider` and pytest temp folders. Android unit tests were
**not** re-run during this audit, because a gradle build could interfere with the release folder. The evidence is the
10.4.0-dev.1 release run: 1,017 tests, 0 failures, saved in `build/release-checks/10.4.0-dev.1/unit_results`. Phase test
files were read.

| Phase | Backend/JS test files run | Result |
|---|---|---|
| 10.5 | test_study, study_courses_dev3, study_plus, learning_98, course_edit_99, progress_98, review_98, review_dates_102, privacy_721, web_backup_100/101, career_milestone, interview_98, voice_103_parked | **110 passed** |
| 10.6 | test_memory, memory_733, memory_96, memory_checks_96, memory_js_733, graph_92, personal_context_96, semantic_734 + 12 privacy/consent/isolation/egress files | **143 + 207 passed** (12 Chroma "relevance score" warnings) |
| 10.7 | career_milestone, interview_98, jobcheck_98, progress_98, review_98, learning_98, intel_78, intel_js_78, study_plus, brain | **63 passed** |
| 10.8 | vision_99, ocr_99 (real Windows OCR ran), media_87/99, media_ui_99, media_privacy_100, search_media_99, transcripts_99, chart_99, chat_files_811, agent_documents, indexer, voice_71/711/89/103_parked/bench_103, wake_vosk_811, semantic_734, hardware_advisor, mic_8111, ondevice | **241 passed, 1 failed (test isolation leak, see B-T1)** |
| Full suite | `tests/` | **1,846 passed, 3 skipped, 0 failed** (in full order the leak doesn't show) |
| 10.9 | workflow_97, workflow_engine_web_97, workflow_runner_97, workspace_ui_97, task_runner, running_100, agent_documents, task_router_91, hybrid_router_90, egress_100, reliability_96, assist_103, assist_ui_103, intel_78, intel_js_78, os_80, os_js_80, desktop_56 | **179 passed** |

Reproduction probes (scratchpad only, temp data dirs):
- **Course delete:** "reviews after delete: 1", "due today after delete: 1".
- **Memory vectors:** `LEFT_AFTER_DELETE ['memory:1']` and `LEFT_AFTER_REVOKE ['memory:1']`.
- **`update_item`:** plan OK, approval asked, then "isn't available on this computer yet".
- **Career MCQ:** `resolve_chat_model("@groq:…")` raises "not installed in Ollama".
- **Ollama:** this PC runs Ollama 0.40.26 (supports cloud models). `/api/tags` today lists only `llama3.2`, `qwen2.5` and
  `nomic-embed-text`, all local.

**Missing tests** (to be added with the fixes):
- the store after a delete or revoke (not just search results);
- the Windows chat path with media text and a cloud model;
- course delete removing reviews and mocks (3 platforms);
- `/career/mcq` with a cloud model;
- `update_item` end to end;
- the planner's step list per platform;
- rejecting Ollama cloud models;
- the Android learning path with saved jobs.

---

## 7. Incomplete functionality

| Phase | Item | What exists | What is missing |
|---|---|---|---|
| 10.5 | Course import | paste list, whole-Study JSON | an outline made from the user's own document, screenshot or notes |
| 10.5 | Quizzes | MCQs, module tests, weak-module practice | difficulty chosen from past accuracy (always "medium" today) |
| 10.5 | Export | whole-Study plain JSON (Study is in the encrypted full backups) | single-course or encrypted export; `before-import` copies never pruned (fills the Web's localStorage quota) |
| 10.5 | Attribution | "AI-generated" | which model wrote a lesson (saved as null on Windows) |
| 10.6 | Relevance (Web) | — | ranking (all of the last 20 memories are added) |
| 10.6 | Related content | Windows panel | Web panel (disabled with no technical reason), Android panels |
| 10.6 | References | text labels | clicking through to the cited chat or memory |
| 10.6 | Timeline | weekly counts, Continue working | a chronological feed and the "last week" question in chat |
| 10.7 | Résumé (Windows/Web) | tailoring | parse, quality score, missing sections |
| 10.7 | Profile | declared skills | target role and level |
| 10.7 | Goals (Android) | two separate stores | one view |
| 10.8 | Video | scenes + captions | "ask about this video" as one attachment |
| 10.8 | Screenshots | OCR/VQA | turning them into tasks |
| 10.9 | Scheduling | routines for AI tasks | routines that start a saved workflow |
| 10.9 | Workflow building | request form | editing a plan before Start, saving it as "my workflow" |

---

## 8. Confirmed bugs

| ID | Severity | Platforms | Bug | Evidence |
|---|---|---|---|---|
| H1 | **P0** | Windows (Android minor) | A memory or chat deleted while semantic search is off stays in plain text in the Chroma store until search is turned on and a search runs. Revoking the permission purges nothing either. (The code comment says this is deliberate: the store isn't opened while search is off. But "delete" should mean the text is gone.) | `memory_service.py:384-395`; probe |
| H2 | **P1** (P0 if such a model is ever used) | Windows | Ollama cloud-offloaded models (`*-cloud`, `remote_host`) and a non-loopback `OLLAMA_BASE_URL` would be treated as local and receive memories, documents and personal context outside the firewall. Not active on this PC today. | `system_service.py:341+`, `providers.py:595`; Ollama 0.40.26 |
| H3 | **P1** | Windows | Transcript and OCR text pasted into chat goes out as `user_message` to a selected cloud model, checked only by the pattern classifier. This breaks the 9.9 rule "every outbound AI request carrying … a transcript or image text is blocked". Android attaches the text instead and blocks it. Mitigation today: the text is visible and the user presses Send. | `media-ui.js:196`, `vision-ui.js:207`, `agent.py:949-952` |
| H4 | **P1** | Windows | Study → Discover goes online without `pf.egress_hook`: no outbound check or log entry. | `brain.py:93-105` |
| B1 | **P1** | all 3 | Deleting a course leaves its missed questions in "Due today" and its practice interviews in Progress. | `study.py:188-196` + JS/Kotlin copies; probe |
| B2 | **P1** | Android | The online-privacy text ("+ relevant memories", the consent dialog, "Used: Memory" labels under cloud answers, the consent label) says memories are sent online. Since 9.0 they never are. The "share memories online" switch is dead. | `HomeScreens.kt:447`, `AppViewModel.kt:1413,1789`, `ConsentPolicy.kt:55` |
| B3 | P2 | all 3 | The workflow step `update_item` asks for approval, then always refuses. | `workflow_runner.py:344`; probe |
| B4 | P2 | Windows | Personalised career MCQs return HTTP 400 when the chat model is a cloud model (no local fallback; nothing leaks). | `main.py:1046-1055` |
| B5 | P2 | Web | Personal search ignores Hindi/Devanagari words. | `app.js:5375` |
| B6 | P2 | Windows | Semantic search has no minimum relevance: unrelated items are returned. | `semantic_search.py` |
| B7 | P2 | Web | Memory relevance: the last 20 memories are added to every answer. | `app.js:1511` |
| B8 | P2 | Android | Study screen says "not backed up" although Study is in backups. | `StudyScreens.kt:302` |
| B9 | P2 | Android | HEIC/GIF images get "Reading text from images (OCR) isn't available yet". | `Documents.kt:48`, `DocumentReader.kt:18` |
| B10 | P2 | Windows | Each `vision.ask` (and up to 40 video captions) runs `nvidia-smi` on the event loop, uncached. | `system_service.py:66-71` |
| B11 | P3 | Web | The Discover tab and the personalised MCQ modes are shown but can never work without the desktop backend. | `index.html:395,297-299` |
| B12 | P3 | all 3 | The planner offers step types this platform can't run (e.g. `create_task` on Windows/Web). They are skipped at run time. | `workflow_core.py:291` |
| B-T1 | P2 (tests only) | backend | `test_media_privacy_100` leaves `transcribe._download` in the "error" state, so `test_voice_71` fails when run after it in a subset. The product is unaffected. | `test_media_privacy_100.py:23-32` |

---

## 9. Duplicate and overlapping functionality

| Overlap | Where | Recommendation |
|---|---|---|
| Two flashcard systems with two schedulers | Android: Study cards (`learning_core`) + Studio decks (`Srs.kt`, SQLite) | Keep both stores. Either bring the decks into the one "Due today" review or say clearly why they are separate (owner decision, P3). |
| Two mock-interview systems | Android: Study mock + Career "Practise answers" | One practice-progress view; no data migration (P3). |
| Three job-match engines; two skill lists | Android: `Resume.match` (about 120 hard-coded skills), `MatchEngine`, `SkillsCore.jobMatch` | Keep. Show one result. Long term, feed `Resume.parse` from the shared taxonomy (P3). |
| Two skill-score models | Windows `/skills` (5.5) vs `/career/skills` (7.6); Android `SkillGraph` vs `SkillsCore` | Present one "My skills" (P3, UI-only). |
| Three résumé rewriters | Android: Study tailor, section improve, improved draft | Leave as they are; document the difference. |
| Career goals in two stores | Android: Hub goals + "Career goals" memory category | Show Hub career goals on the Career dashboard (P3). |
| Five step/action runners | `task_runner`, `workflow_runner`, `actions`/`os_core.plan`, `insights` agent, chat ReAct tools | **Do not merge.** They already share the model lock and Abhi actions, and "Running now"/History merge them. Extend routines to start a workflow instead of adding a scheduler. |
| Several approval styles | workflow approve, actions apply (15 min), insights apply, task confirm, assist/voice confirm, Android PendingRun | Leave them: each fits its context and is tested. |
| Four retrieval methods, four stop-word lists | FTS5, Chroma, LIKE scans, graph word overlap | Keep them apart (permissions differ). Optionally share the `textwords` tokenizer. |
| Document extraction twice on Windows | `chat_files.py` (DOCX/XLSX/PPTX) vs Knowledge upload (PDF/TXT/MD) | Reuse the chat_files extractors in Knowledge (needed for "course from my file"). |
| Two Android graph item builders | `connectionItems()` vs `graphItems()` in `V40State.kt` | Merge when touching the graph (P3). |
| `agents.json` ×3, `study_tracks.json` ×3, `interview_bank.json` ×3, `skills_taxonomy.json` ×3 | backend/frontend/Android assets | Intended (platform independence); byte-identical, checked by tests. Keep. |
| `study_sync.py` | dormant, "prepared, not connected" | Keep dormant (no-sync rule) or delete with owner approval. |
| `memory_saver.py` | frees RAM/models, not personal memory | Misleading name only; document it, don't rename. |
| Implicit Python dependencies | `av`, `numpy`, `onnxruntime` come in through faster-whisper | Pinned in `requirements.lock`; optionally list them in `requirements.txt` (hygiene). |

**Outdated or misleading docs:**
- `docs/ABHIFY_ROADMAP_10_X.md:48`: "form-based today". There is no step-level form.
- The app guides (`frontend/app-guide.md:24`, Android asset `:24`, `docs/ABHIFY_USER_GUIDE.md:22`) say online providers
  get memories "if you allow it". Since 9.0 they never do.
- `app.js:2939`: the cloud-model confirmation says "its recent history … is sent". Only the current message is sent.
- `docs/ABHIFY_AI_COMPLETE_DOCUMENTATION.md:201,1094`: says Web's only protection is Study export (the Web backup has
  existed since 10.0).
- `docs/ABHIFY_AI_COMPLETE_DOCUMENTATION.md:431` and `CareerState.kt:166`: say résumé text goes online with consent. It
  never does.
- The `study.tutor` docstring says no context is added; the opt-in course context is added.
- The in-app guide and user guide have no Agent Workspace section.
- `transcribe.py:56`: Hinglish is "not yet measured".

---

## 10. Missing functionality (genuinely not built)

| Phase | Item | Notes |
|---|---|---|
| 10.5 | Course outline from the user's own file, screenshot or notes | the main Study gap |
| 10.5 | Adaptive MCQ difficulty | `career_mcq` already accepts `difficulty` |
| 10.6 | Activity timeline + "what did I work on last week" | items already carry dates (graph builders) |
| 10.6 | Entity/relationship extraction | needs a local model and a review UI; defer |
| 10.7 | Coding practice | the code runner was declined in 7.2; reasoning-only design below |
| 10.7 | Portfolio tracker | new store, which would need to be added to backups on 3 platforms |
| 10.7 | Résumé check on Windows/Web | port Android's rules as the spec |
| 10.8 | Screenshot-to-task | reuse OCR + Abhi actions preview/confirm |
| 10.8 | Image generation; Web OCR/vision; Android vision; image-embedding search | each needs a large download or a new dependency: owner approval |
| 10.9 | Plan review/edit before Start; save as "my workflow" | `check_plan` already validates any plan |
| 10.9 | Agent evaluation | `eval_local` measures retrieval, not agents |
| 10.9 | Visual drag-and-drop builder; user-defined agents; agent memory | not recommended now |

---

## 11. Priority assessment

| ID | Item | Value | Size | Perf | Privacy risk | Offline | Platforms | Regression risk | Priority |
|---|---|---|---|---|---|---|---|---|---|
| H1 | Purge vectors on delete/revoke regardless of consent; test the store | High | S | none | reduces | yes | Win (+Android index) | Low | **P0** |
| H2 | Treat Ollama cloud/remote models and non-loopback base URLs as online | High | S–M | none | closes a gap | yes | Win | Med (model picker) | **P1** |
| H3 | Media text keeps its transcript/image provenance in the Windows chat path (attach it as Android does) | High | S–M | none | closes a gap | yes | Win | Low–Med | **P1** |
| H4 | Discover through `pf.egress` with a "learning" purpose | Med | S | none | reduces | n/a | Win | Low | **P1** |
| H5 | Android online-privacy text + retire or relabel the dead switch + remove the unused prompt; fix the guide texts | High (trust) | S | none | reduces | yes | Android + guides | Low | **P1** |
| B1 | Course delete removes reviews and mocks + one-time orphan cleanup | High | S | none | reduces | yes | all 3 | Low | **P1** |
| S1 | Course from my file or notes (local only, labelled) | High | M | one model call | low | yes | Win, Android; Web text/PDF | Low | **P1** |
| M1 | Activity timeline + "what did I work on" answered locally | High | M | small | local only | yes | all 3 | Low–Med | **P1** |
| C1 | Résumé check on Windows/Web (rule-based, not stored) | High | M | low | low | yes | Win, Web | Low | **P1** |
| C2 | Coding practice, reasoning-only (no execution) | High | M | 1 model call | low | yes | all 3 | Low | **P1** |
| A1 | Plan review/edit before Start | High | M | none | low (same gate) | yes | all 3 | Low–Med | **P1** |
| S2 | Adaptive MCQ difficulty (shared rule + cases) | Med–High | S–M | none | none | yes | all 3 | Low | P2 |
| X1 | Knowledge accepts DOCX/XLSX/PPTX on Windows (reuse chat_files) | Med | S | none | none | yes | Win | Low | P2 |
| M2 | Web memory relevance + Hindi search; Windows score floor | Med | S | positive | none | yes | Web, Win | Low | P2 |
| M3 | Related panel on Web and Android; clickable references | Med | S–M | small | none | yes | Web, Android, all | Low | P2 |
| M4 | Notebook consent parity in the graph; say what a delete doesn't remove | Low–Med | S | none | reduces | yes | Android, Web, all | Low | P2 |
| C3 | Career MCQ local fallback (B4) | Med | S | none | none | yes | Win | Low | P2 |
| C4 | Light career profile (target role, level) | Med | S | none | low | yes | all 3 | Low | P2 |
| C5 | Portfolio tracker | Med | M | low | medium (store must enter backups) | yes | all 3 | Low–Med | P2 (owner decision) |
| V1 | Screenshot-to-task | Med–High | M | none | low | yes | Win, Android | Low | P2 |
| V2 | HEIC/GIF message, cached GPU probe, test isolation fix | Med | S | positive | none | yes | Android, Win, tests | Low | P2 |
| V3 | "Ask about this video"; image in the Windows chat thread (on H3) | Med | S–M | model load | blocked online via H3 | yes | Win | Med | P2 |
| A2 | `update_item` fix + platform-filtered planner | Med | S | none | low | yes | all 3 | Low | P2 |
| A3 | Scheduled workflows through routines (while open; approvals wait) | Med | M | model-lock contention | low–med | yes | Win, Android | Med | P2 |
| A4 | Save as "my workflow" | Med | M | small | low | yes | all 3 | Low | P2 |
| A5 | Agent Workspace section in the guides | Med | S | none | none | yes | all 3 | none | P2 |
| S3 | Prune `before-import` copies (keep 3); Android backup text; docs | Med | S | none | positive | yes | all 3 | Low | P2 |
| P3 items | encrypted or single-course export; "finish by date"; lesson model name; Android decks in Due today; Web Discover/MCQ tabs; Android learning path with jobs; goals view; Web MCQ via on-device; tracks cache; secure_delete; agent self-check; Web routines; Hinglish measurement | Low–Med | S each | — | — | yes | — | Low | P3 |
| Deferred | entity extraction; suggest memories on Windows/Web; Web OCR (Tesseract.js, 10–20 MB); Web vision (2–4 GB); image generation (multi-GB); CLIP search; Android vision; drag-and-drop canvas; user-defined agents | Low–Med | M–L | heavy | varies | — | — | Med–High | P3 / owner approval |
| Dropped | persistent agent memory; Study sync | — | — | — | raises it | — | — | — | not recommended |

---

## 12. Corrected 10.5–10.9 roadmap

Each release contains only verified bugs, incomplete features, genuinely missing features and meaningful extensions.
Features already built stay in the inventory (section 2) and are removed from the backlog.

### 10.5.0: Privacy and integrity first, then Study (small)
- **Part A: privacy and integrity block.** These items don't depend on any feature, so they go first: H1 (P0), H2,
  H3, H4, H5, plus the B-T1 test fix.
  - *Alternative:* ship this block as 10.4.0-dev.2 while 10.4 is still waiting for physical validation. That is the
    owner's choice; see the decisions below.
- **Part B: Study.**
  - B1: course delete cleanup.
  - S1: course from my file or notes. Depends on X1, which reuses the chat_files extractors in Knowledge, so X1 moves
    here from 10.8.
  - S2: adaptive difficulty.
  - S3: prune copies, fix texts and docs.
- Not in 10.5: a new tutor, SRS, analytics or plans (they exist); Study sync (against the no-sync rule).

### 10.6.0: Memory, timeline and retrieval quality (small)
- M1: activity timeline + "what did I work on last week", local only, on all three platforms with shared cases.
- M2: Web memory relevance, Hindi in Web search, Windows semantic score floor.
- M3: Related panel on Web and Android; clickable references.
- M4: notebook consent parity; "what delete doesn't remove" text.
- Not in 10.6: entity extraction, moved to the deferred backlog.

### 10.7.0: Career (small)
- C1: résumé check on Windows/Web.
- C2: reasoning-only coding practice.
- C3: career MCQ fallback.
- C4: light profile.
- Android parity fixes: the learning path uses saved jobs; career goals in one view.
- Web MCQ tab fix; tracks cache; docs.
- C5: portfolio tracker, **only if the owner wants it now**. Otherwise it moves to 10.9 or later.
- Coding practice design, with no execution anywhere:
  - a shipped JSON problem bank per track: statement, examples, edge cases, complexity target;
  - the local model reviews the user's code against a fixed rubric, quoting the user's code. The check reuses the
    `check_feedback` evidence check;
  - "trace this example" answers are labelled "AI estimate, not executed";
  - a syntax-only `ast.parse` check on Windows Python;
  - results count as skill evidence; nothing goes online. Pyodide stays declined unless the owner approves it
    separately.

### 10.8.0: Multimodal follow-ups (small)
- V1: screenshot-to-task, on Windows and Android, through the Abhi actions preview/confirm. No new dependency.
- V2: HEIC/GIF message, cached GPU probe.
- V3: "Ask about this video" and image in the Windows chat thread. Both are built on H3's provenance work.
- Not in 10.8 without separate owner approval: Web OCR, Web vision, Android vision, image generation, image-embedding
  search. Each needs a large download or a new dependency. None is required to call the phase complete.

### 10.9.0: Agent workspace (small)
- A2: `update_item` fix and platform-filtered planner.
- A1: plan review/edit before Start, re-checked by the existing `check_plan`.
- A4: save as "my workflow".
- A3: routines can start a saved workflow (while the app is open; online steps still ask each time; approvals wait).
- A5: guide section. Optional: a local agent self-check (counts only).
- Not in 10.9: a drag-and-drop canvas, user-defined agents, persistent agent memory. Also no rebuild of the approval,
  tool-calling or retry systems.

---

## 13. Dependencies and recommended implementation order

```
H1 ─┐
H2 ─┼─► (all later releases rely on the privacy and integrity block)
H3 ─┼─► V3 (video/image in chat)  ─► 10.8
H4 ─┤
H5 ─┘
X1 (Knowledge DOCX/XLSX/PPTX) ─► S1 (course from my file) ─► 10.5
graph item builders (exist) ─► M1 timeline ─► 10.6 ─► (agents may later read the timeline through a consented step, 10.9+)
skills taxonomy (exists) ─► C1 résumé check, C2 coding practice, C4 profile ─► 10.7
OCR + Abhi actions (exist) ─► V1 screenshot-to-task ─► 10.8
check_plan (exists) ─► A1 plan edit ─► A4 my workflows ─► A3 scheduled workflows ─► 10.9
```

Order: H1 → H2 → H3 → H4 → H5 → 10.5 Study → 10.6 → 10.7 → 10.8 → 10.9. Each step follows the owner's usual process: a
plan, owner approval, a dev build, owner physical validation, then the final version.

**New dependencies, permissions, downloads or migrations: none are needed** for the recommended scope. Every
recommended item reuses existing libraries, models and stores. The portfolio tracker (C5) adds a new local JSON store
on each platform (no SQL migration); it must be added to the encrypted backups. Any deferred item that needs a
download or a new library will be raised for approval separately.

---

## 14. Risks and privacy considerations

**Memory and online providers (verified).**
- **Windows:** every provider call goes through `providers.stream_chat` → `pf.verify`. The only caller is
  `agent.stream_cloud`, which sends the system prompt, public live data and the current message. It never calls
  memory, documents or personal context, and it sends no history. Tests: `test_privacy_721`, `test_privacy_firewall_90`,
  `test_search_firewall_93`, `test_egress_100`.
- **Android:** the online prompt is the generic prompt + public live + question, checked by `PrivacyFirewall` and
  `ChatPromptAssembler.validateOnline`. Continuing an answer never goes online. AI tasks are labelled "document" and
  stay on the phone.
- **Web:** no online LLM exists.

**Remaining risks:**
- H2 Ollama cloud/remote models: the one path that could send memory out silently.
- H3 media text pasted into a cloud chat.
- H1 deleted text kept on disk.

**Other privacy notes:**
- Android ML Kit OCR keeps images and text on the phone, but the SDK sends usage metrics to Google (noted in
  `AndroidOcr.kt`).
- Web speech recognition is online (browser vendor) and asks for consent first.
- The Web text-to-speech default can fall back to an online voice when no local voice exists (`app.js:1756`). Worth a
  P3 check.

**Regression risks:**
- H2 changes the model picker, so test it with the owner's installed models.
- H3 touches the chat send path.
- A3 shares the model lock with chat and tasks.

All of these need the full backend suite, the Android unit/screen tests, the Sandbox install/upgrade and owner
physical validation, as in every release.

**Data integrity:**
- The B1 cleanup and the H1 purge both delete derived data. Both run only for items the user already deleted.
- A one-time orphan cleanup should keep a safety copy first (the existing 10.1 safety-copy mechanism).

**Platform independence:** every recommendation keeps the three apps separate (no sync, no shared backend). Shared
behaviour is only shared rules plus case files, as today.

---

## Owner decisions needed before implementation

1. **Where the privacy and integrity block (H1–H5) goes:** at the start of 10.5.0 (recommended), or as 10.4.0-dev.2
   before 10.4 is validated.
2. **Ollama cloud/remote models:** treat them as online, through the firewall (recommended), or hide them from the
   model list entirely.
3. **Android "share memories online" switch:** retire it (recommended; it changes nothing today) or relabel it.
4. **Coding practice:** reasoning-only review with no code execution (recommended), or reconsider the Pyodide runner
   that was declined in 7.2.
5. **Portfolio tracker:** in 10.7, or later.
6. **`update_item`:** remove it from the Knowledge agent (recommended, smaller), or implement it with an exact-change
   approval.
7. **Android Learn-tab overlaps** (Quiz/MCQs/Questions/Cards/Plans vs Study): a later UI consolidation, not part of
   10.5.
8. **`study_sync.py`:** keep dormant (recommended) or delete.

No implementation will start until the owner approves this corrected roadmap.
