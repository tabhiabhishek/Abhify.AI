# Abhify.AI 8.0: feature audit (7.0 → 8.0)

| Item | Value |
|---|---|
| Date | 2026-11-27 |
| Workspace | 8.0.0 (uncommitted) on `release/7.0.0` @ `f833603` |
| Git tags | `v1.0.0`, `v7.2.1` |
| Release folders | 7.2.1, 7.3.0-dev.1, 7.3.2-dev.1, 7.4.0-dev.1, 7.5.0-dev.1 (+ build1 superseded), 7.8.0-dev.1, 8.0.0 |

**Sources:** CHANGELOG.md (the entries for each version), the release reports, and the code itself.

**Evidence:**
- (a) the full backend suite: 1,154 passed, 0 failed, 3 skipped;
- (b) Android JVM tests: 669 run, 0 failed, 4 skipped; lint 0 errors;
- (c) a smoke call of every GET route without parameters: 79 respond, 0 server errors; 2 are Drive routes that answer 428 by design;
- (d) a headless page sweep on desktop and Web: every tab, sidebar or launcher destination and Home shortcut opens with 0 JS errors;
- (e) E2E flows (`e2e80.py`, `e2e_ui80.py`), including real local models.

**Physical devices.** 7.2.1 was validated on a real laptop and phone by the owner (owner-reported). Everything after 7.2.1 still **needs physical validation**.

**Status key:**

| Mark | Meaning |
|---|---|
| ✓ | Fully implemented and working |
| ⚙ | Implemented, needs improvement |
| ◐ | Partial |
| 🔒 | Blocked by a known limitation |
| 📱 | Needs physical-device validation |
| 🛠 | Was broken, fixed in this pass |

**Platforms:** W = Windows, A = Android, Web = Web app.

## Core assistant

| Feature | Version | Current implementation | UI accessible | Tested | Status | Required action |
|---|---|---|---|---|---|---|
| Chat (local Ollama) | 1.0 / 7.0 | `/chat`, `/chat/stream`, `agent.py` | W, Web (via backend) | a, e (real models) | ✓ 📱 | — |
| On-device chat (Web) | 2.0-dev.7 | `ondevice.js` WebLLM | Web | Unit / harness | ✓ 📱 | Real phone browser |
| Android chat (llama.cpp / providers) | 3.x–7.x | `HybridAi`, `LlmEngine` | A | b | ✓ 📱 | Phone |
| Conversation history, search, delete, export | 2.0 / 7.2.1 | `/conversations*`, Android History | W, A | a, b | ✓ | — |
| Per-chat model picker, Model Library | 7.0 | `pickChatModel`, `PUT /models/conversation/{id}`, `/models` | W | a, e (llama3.2 ↔ qwen2.5 verified by Ollama tags) | ✓ | — |
| Typed "switch the model to …" | 7.0 | `model_switch.py` | W | a, reproduction | ✓ | — |
| Android model picker and routing | 4.5 / 7.3.2 | `ModelChoices`, `RoutePolicy` | A | b | 🛠 | Auto ignored the selected provider and the Auto chip was unnamed: **fixed** (model-switching report) |
| Streaming, Stop, Regenerate, Retry, Continue | 6.1 / 3.0 | app.js, `Continuation` | W, A | a, b | ✓ | — |
| Citation integrity, unverified links | 7.0.1 | `citations.py`, `Citations` | W, A | a, b (shared cases) | ✓ | — |
| Cloud providers (own keys) | 7.1 | `providers.py`, Android `Providers` | W, A | a, b (mocked; no real keys) | ✓ 🔒 | Real keys untested |
| Honest answers (no false "done") | **8.0 pass** | `os_core.honest_answer` ×3 | all | a, b, e (real llama3.2) | 🛠 | Was a false success claim: **fixed** |
| Assistant identity / name | 7.1-dev.2 | `identity.py` + shared cases | all | a, b | ✓ | Default "Abhify" → "Abhi" proposed (needs approval) |

## Personal intelligence and privacy

| Feature | Version | Current implementation | UI accessible | Tested | Status | Required action |
|---|---|---|---|---|---|---|
| Privacy Center (unified consent) | 7.3.0 / 7.3.2 | `consent.py` / `consent.js` / `ConsentPolicy` (+ `actions.*` cells) | all | a, b, Sandbox | ✓ 📱 | — |
| Memory create, review, edit, delete, retention, history | 7.3.3 | `memory_review.py`, Web viewer, `MemoryReview` | all | a, b | ✓ 📱 | — |
| Personal context in answers (consent-gated) | 7.2.1 / 7.3 | `ChatPromptAssembler` (byte-identical fixtures) | all | a, b | ✓ | — |
| Privacy hardening (PRIV-A1–A4, W1, X2) | 7.3.1 / 7.3.2 | — | — | a, b | ✓ | — |

## Knowledge

| Feature | Version | Current implementation | UI accessible | Tested | Status | Required action |
|---|---|---|---|---|---|---|
| Document upload, indexing, Q&A with sources | 2.0 / 3.x | `document_indexer.py`, Android `Library` / `RagIndex` | W (Knowledge sheet), A (Documents) | a, b | 🛠 ✓ | The desktop sidebar **Knowledge** button was dead since 7.4.0-dev.1 (launcher entry commented out): **fixed** + regression test. The Home "Knowledge" card and Ctrl+K kept working |
| Delete document (trash 7 days) | 7.2.1 | `DELETE /knowledge/documents/{name}` | W | a | ✓ | — |
| Local semantic search | 7.3.4 | `semantic_search.py` (consent `search.semantic.local`) | all | a, b | ✓ 📱 | Web/Android match words, not meaning (known) |
| OCR (scanned PDFs, images) | 3.1 | ML Kit `ocr/` (asks first) | A | b (androidTest not run) | ✓ 📱 | Phone |
| Research notebooks (cited briefs) | 7.7 | `research.py`, `research-ui.js`, `ResearchStore` | all | a, b, e | ✓ 📱 | — |

## Study and career

| Feature | Version | Current implementation | UI accessible | Tested | Status | Required action |
|---|---|---|---|---|---|---|
| Study (courses, lessons, MCQs, SRS cards, interview plan, STAR) | 7.2.0-dev.1 | `study.py`, `study-ui.js` / `study-local.js`, `StudyService` | all | a, b (shared `study_cases`) | ✓ 📱 | — |
| Mock interview, resume tailoring, progress report, quality check, Mermaid | 7.2.0-dev.2 | `study_plus.py` | all (Mermaid W/Web) | a, b | ✓ | — |
| Question Bank, MCQs (career) | 1.0–6.x | tabs interview/mcq; Android Career | all | a, b, d | ✓ | — |
| My skills + weekly report | 7.6 | `skills_core` ×3 | all | a, b, e | ✓ 📱 | — |
| Saved jobs + match | 7.6 | `career_intel.py`, `career-ui.js` | W, Web (Android has its own Career screens) | a, e | ✓ | — |

## Productivity

| Feature | Version | Current implementation | UI accessible | Tested | Status | Required action |
|---|---|---|---|---|---|---|
| AI Task Runner (W) / to-dos and projects (A) | 5.x | `task_runner.py`, `projects.py`; Android Studio DB | W, A | a, b, d | ✓ | — |
| Calendar (.ics import) | 7.4 | `productivity.py`, `ics_core` ×3 | all | a, b, e | ✓ 📱 | — |
| Focus Mode | 7.4 | `focus_core` ×3 | all | a, b, e | ✓ 📱 | — |
| Goals, habits, Today with Abhi, briefing | 7.5 | `hub_core` ×3 | all | a, b, e | ✓ 📱 | — |
| Habit reminders | 8.0 | `os_core.due_reminders`, `HabitReminders` (A) | all | a, b, e | ✓ 📱 | Android notification timing on a phone |
| Monthly review + Abhi overview | 8.0 | `os_service.py`, `os-ui.js`, `OverviewScreen` | all | a, b, e | ✓ 📱 | — |

## Agents and actions

| Feature | Version | Current implementation | UI accessible | Tested | Status | Required action |
|---|---|---|---|---|---|---|
| Project agent (plan, apply, undo) | 5.x | `/agent/*`, `insights.py` | W | a | ✓ | — |
| Abhi actions (phrases, preview, log, undo) | 7.8 | `actions_core` ×3 | all | a, b, e | ✓ 📱 | — |
| Multi-step plans | 8.0 | `os_core.plan` | all | a, b, e | ✓ 📱 | — |
| AI-suggested actions (local model) | 8.0 | `os_core.from_model` | all | a, b, e (real llama3.2: correct event in 3.1–22.7 s) | ✓ 📱 | Web needs the model loaded |
| Android voice app actions | 5.4 | `AppActions` | A | b | ✓ 📱 | — |
| Direct model tool-calling for tasks | — | Not implemented (by design) | — | — | Not present | Proposal only (architecture change) |

## Voice and multimodal

| Feature | Version | Current implementation | UI accessible | Tested | Status | Required action |
|---|---|---|---|---|---|---|
| Local Whisper (W), browser speech recognition (Web), Android speech recognizer + TTS | 7.1 | `transcribe.py`, app.js voice, `Voice.kt` | all | a, b | ✓ 📱 | Real microphones |
| Hands-free conversation, voice-first mode | 7.1 / 8.0 | `voice.first`, `VoiceState.firstMode` | all | a, b, e | ✓ 📱 | — |
| Wake phrase (W SAPI; A Vosk optional) | 7.1-dev.2 / rc.2 | `wakeword.py`, Vosk | W, A | a, b | ✓ 📱 | — |
| Ask about an image (local vision model) | 7.9 | `vision.py`, `vision-ui.js` | W | a (stand-in Ollama) | ◐ 🔒 | No image model downloaded (needs approval) |
| Text from an image | 7.9 | `ImageTextScreen` | A | b (wiring) | ✓ 📱 | Phone |

## News, settings, data

| Feature | Version | Current implementation | UI accessible | Tested | Status | Required action |
|---|---|---|---|---|---|---|
| News Center (categories, search, languages, reader, briefing, save, share) | 5.x–7.0 | `news_center.py`, Android `NewsCenter` | all | a, b, d (live headlines loaded in E2E) | ✓ | — |
| Real-time info (weather, FX, web evidence) | 6.2 | `realtime.py`, `Realtime.kt` | W, A | a, b | ✓ | — |
| Backup / restore (local) | 2.0 / 7.x | `local_file_service`, Android `Backup` | W, A | a, b, Sandbox | ✓ | — |
| Google Drive encrypted sync / backup | 7.2.0-dev.1 | `datasync_*`, `drive_client` | Hidden | a | 🔒 | Blocked until the `drive.file` check passes + owner approval |
| Hardware-aware model setup | 7.0.2 | `hardware_advisor` | W, A, Web | a, b | ✓ | Recommendation card added (8.0 pass) |
| Model recommendation on Home | **8.0 pass** | `/setup/recommendation`, `ModelSelector.upgrade`, web chooser | all | a, b, harness | ✓ 📱 | — |
| Membership / pairing (Mode B) | 2.0-dev.6 | `membership.py`, `companion.py` | W | a | ✓ | Legacy server sync hidden (7.2.1 decision) |
| Updates check, installer update mode | 7.1 | `updates.py`, NSIS | W | a, Sandbox | ✓ | — |

## Summary

- **Missing from 8.0:** none of the features listed in the changelogs.
- **Broken, now fixed (3):**
  1. The desktop sidebar Knowledge entry (dead since 7.4.0-dev.1).
  2. False "action done" answers.
  3. Android Auto routing and labels.
- **Inaccessible:** none besides #1. Google Drive is hidden on purpose (blocked).
- **Needs physical validation:** everything after 7.2.1 (the checklists in the 7.4–8.0 reports).
- **Duplicates or inconsistencies:**
  - Android Career keeps its own job screens; Windows/Web have saved jobs (an owner decision in 7.6).
  - The Android bottom bar differs from the desktop (native pattern).
  - Both are documented, not changed.
