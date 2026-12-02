# Abhify.AI 8.0.0: complete feature verification (stabilization cycle)

| Item | Value |
|---|---|
| Date | 2026-12-01 |
| Workspace | 8.0.0 (uncommitted), `release/7.0.0` @ `f833603`, 203 changed paths at the start (all preserved) |
| Version | No version change |
| Builds | No new builds |

## Evidence sources

| Code | Source | Result |
|---|---|---|
| **F** | Functional verification `scratchpad/verify80.py`: the desktop app (isolated data, real local Ollama models llama3.2 + qwen2.5 + nomic-embed-text) and the standalone Web app, driven through the UI and API, each result confirmed by reading the data back | **Desktop 42/42 PASS, Web 11/12** (see "Web offline" below) |
| **T** | Automated suites | Backend pytest **1,156 passed / 0 failed / 3 skipped** (includes every JS harness); Android JVM **669 / 0 / 4**; Android lint **0 errors** |
| **R** | GET route smoke (79 routes) | 0 server errors |
| **V** | Viewport sweep (23 pages × 6 widths × 2 themes = 276) | 0 overflow, 0 clipped elements, 0 JS errors |
| **E** | E2E from this cycle and the previous one (`e2e80.py`, `e2e_ui80.py`) | Plans, AI suggestions with a real model, model switching through the UI, voice-first, reminders |
| **P** | Physical devices | **None in this cycle.** 7.2.1 was owner-validated |

## Status key

| Status | Meaning |
|---|---|
| PASS | Verified working |
| PARTIAL | Works with limitations |
| FAIL | Broken |
| REGRESSION | Worked before, broken now |
| INACCESSIBLE | Implemented but not reachable in the UI |
| NOT VERIFIED | Not enough evidence |
| BLOCKED | Needs a device, permission, external service or approval |

Statuses shown as "**A → PASS**" were broken at the start of this cycle and fixed in it.

## Core assistant

| Feature | Ver. | Platforms | Evidence | Status |
|---|---|---|---|---|
| Chat, streamed answer, model tag from Ollama | 1.0 / 7.0 | W | F: "llama3.2:latest · 35.4 tok/s" | PASS |
| Message actions (Copy, Listen, Regenerate, Summarize…) | 6.1 | W, Web | F | PASS |
| Conversation history: saved, listed, opened, deleted | 2.0 | W | F (list 1 → delete → 0) | PASS |
| Per-chat model picker, switching | 7.0 | W | E: llama3.2 → qwen2.5 → llama3.2 tags correct; T | PASS |
| Typed "switch the model to …" | 7.0 | W | T + earlier reproduction | PASS |
| Missing model gives a clear error, no silent swap | 7.0 | W | Earlier reproduction (HTTP 400) + T | PASS |
| Android model routing (Device / Online / Auto) | 4.5–8.0 | A | T (`ModelSwitch80Test`) | PASS (JVM) · BLOCKED on a device |
| Auto mode honours the selected provider | 8.0 fix | A | T | PASS (JVM) |
| Online providers with consent | 7.1 / 7.3.2 | W, A | T (mocked; no real keys) | PARTIAL: real keys never tested |
| Identity: "what is your name?" answered by the app | 7.1 | all | F | PASS |
| Markdown: nested lists, tables, code, long answers | 6.1 / 8.0 | W, Web | V + E (bubble fits at 360–430 px) | PASS |
| Honest note on false "done" claims | 8.0 | all | T + E (real llama3.2) | PASS |
| On-device chat (Web) | 2.0-dev.7 | Web | T (harness) | NOT VERIFIED (no WebGPU model download in tests) |
| Android chat (llama.cpp) | 3.x | A | T | BLOCKED (device) |

## Memory and personal intelligence

| Feature | Ver. | Platforms | Evidence | Status |
|---|---|---|---|---|
| Memory create / edit / keep-days / purpose | 7.3.3 | W | F | PASS |
| Memory page | 7.3.3 | W | F (renders the edited memory) | PASS |
| Weekly review | 7.3.3 | W, A, Web | F (`/memory/review`: due, learned, expiring, duplicates…) + T | PASS |
| Source / purpose history | 7.3.3 | W | F (`/memory/{id}/history`) | PASS |
| Delete; a deleted memory is excluded from search | 7.3.3 / 7.3.4 | W | F (list 0; semantic results without it) | PASS |
| Memory in the browser store | 7.3.3 | Web | F (add → list → delete) | PASS |
| Local semantic search: off until permitted, finds by meaning | 7.3.4 | W | F ("preferred colour" finds "teal green") | PASS |
| Semantic search: memories only with `assistant.memories.local` | 7.3.4 | W | F (without that permission memories aren't searched, by design) | PASS |
| Universal search | 5.x | W | F | PASS |
| Consent-aware memory in answers | 7.3 | all | T (byte-identical prompt fixtures) | PASS |

## Study and learning

| Feature | Ver. | Platforms | Evidence | Status |
|---|---|---|---|---|
| Tracks and courses (create from a track) | 7.2.0 | W | F (5 tracks; course `c-aiml`) | PASS |
| Study sections (Today, Courses, Interview plan, STAR, Mock interview, Resume, Discover) | 7.2.0 | W, Web | F + V | PASS |
| Lessons, MCQs, SRS cards, tutor (model-written) | 7.2.0 | all | T (shared `study_cases`, local-model mocks) | PASS (T); no real lesson generated in F, to keep the run bounded |
| Study in the browser | 7.2.0 | Web | F (tracks load) + T | PASS |
| Question Bank, MCQs | 1.0–6.x | all | V + T | PASS |
| My skills, weekly report, saved jobs | 7.6 | W, Web (A: skills) | T + E | PASS |

## Productivity

| Feature | Ver. | Platforms | Evidence | Status |
|---|---|---|---|---|
| Calendar: .ics preview, import, edit, page | 7.4 | W | F | PASS |
| Calendar in the browser | 7.4 | Web | F | PASS |
| Focus: start / pause / resume / cancel, history | 7.4 | W | F | PASS |
| Goals and habits, check-in | 7.5 | W, Web | F | PASS |
| Habit reminders | 8.0 | W, Web (A notifications) | T + E | PASS · Android timing BLOCKED (device) |
| Projects + overview; AI Task Runner templates | 5.x | W | F | PASS |
| Today with Abhi, monthly review, Abhi overview | 7.5 / 8.0 | all | T + E | PASS |

## News and knowledge

| Feature | Ver. | Platforms | Evidence | Status |
|---|---|---|---|---|
| News Center (online) | 5.x | W, A | F (categories load), V | PASS |
| Knowledge: upload, indexed, delete (to trash) | 2.0 / 7.2.1 | W | F | PASS |
| Knowledge page from the desktop sidebar | 2.0 | W | F + regression test | **REGRESSION → PASS** (dead since 7.4.0-dev.1; fixed last cycle) |
| Research notebooks | 7.7 | all | T + E | PASS |
| OCR (images, scanned PDFs), text from an image | 3.1 / 7.9 | A | T | BLOCKED (device) |
| Ask about an image (local vision model) | 7.9 | W | T (stand-in Ollama) | BLOCKED: no image model downloaded (needs approval) |

## Agents, tools and automation

| Feature | Ver. | Platforms | Evidence | Status |
|---|---|---|---|---|
| Abhi actions (phrases, preview, Do it, log, undo) | 7.8 | all | T + E | PASS |
| Multi-step plans | 8.0 | all | T + E | PASS |
| AI-suggested actions (local model) | 8.0 | all | T + E (real llama3.2) | PASS (W) · Web needs the loaded model · A BLOCKED (device) |
| Permission denial stops execution | 7.8 | all | T | PASS |
| Project agent (plan, apply, undo) | 5.x | W | T | PASS |
| Direct model tool-calling for app tasks | — | — | Not implemented (by design) | n/a: proposal only |

## Privacy, settings, data

| Feature | Ver. | Platforms | Evidence | Status |
|---|---|---|---|---|
| Privacy Center (cells, undecided list, audit, page) | 7.3 | W, Web | F (11 cells, 3 undecided) | PASS |
| Preferences persist | 2.0 | W | F | PASS |
| Backup create + list | 2.0 | W | F | PASS |
| Voice status / engines | 7.1 | all | F + T | PASS · real microphones BLOCKED (device) |
| Model Library lists installed models | 7.0 | W | F | PASS |
| Home model recommendation | 8.0 | all | T (this PC: none, correctly) | PASS |
| Google Drive sync / backup | 7.2.0 | — | Hidden by design | BLOCKED (owner decision; `drive.file` check) |

## Navigation, routing, offline

| Feature | Ver. | Platforms | Evidence | Status |
|---|---|---|---|---|
| Deep links `/study`, `/assistant`, `#news` (and reload) | 6.1 | W, Web | F | PASS |
| All tabs, sidebar destinations, Home shortcuts open | 7.0–8.0 | W, Web | E + V | PASS |
| **Phones reach every page from More** | 7.4–8.0 | W/Web at phone width | Code + new test | **INACCESSIBLE → PASS** (fixed in this cycle) |
| **Web offline: service worker installs** | 2.0-dev.7 | Web | Dedicated checks (below) + new test | **FAIL → PASS** (fixed in this cycle) |
| Web app has no backend dependency; no other hosts contacted | 2.0-dev.7 | Web | F (`web_other_hosts = []`) | PASS |

### Web offline

**Dedicated service-worker checks** (`scratchpad/sw_check.py`, served over localhost):

| Build | Result |
|---|---|
| The 8.0.0 release Web build | **"redundant"** (install failed: `mock-data.js` 404) |
| The fixed workspace build | **"activated"** |
| Fixed build with a required file removed | "redundant" (the failure still shows) |
| The verification's own folder | "activated" |

**In the full verification flow,** the browser session still reported "redundant" even with the fixed `sw.js`. This shows only in that harness session; the same folder activates in the standalone checker. It is recorded as **NOT VERIFIED in that flow**, PASS in the dedicated checks.

## Platform independence

| Platform | Finding | Evidence |
|---|---|---|
| **Web** | Ran with no backend; contacted no host but its own | `web_other_hosts = []` |
| **Windows** | Backend binds to 127.0.0.1; new routes are `local_only` (paired phones get 403) | Earlier Sandbox `remote_token_cannot_read_system` + T |
| **Android** | Own stores in `filesDir`; no PC needed. The server connection is optional legacy code | Code review + T |

- No automatic sync anywhere; Google Drive stays blocked.
- **Model settings are separate per platform:**

  | Platform | Where the model choice lives |
  |---|---|
  | Windows | Backend preferences and the database |
  | Web | Browser storage |
  | Android | App preferences |

## Summary

| | Count / items |
|---|---|
| Features or feature groups checked | 70+ (every changelog feature 7.0–8.0, plus navigation and offline) |
| **Fixed in this cycle** | (1) Web offline service-worker install; (2) phone access to the 7.4–8.0 pages via More; (3) navigation label legibility |
| **Fixed in the previous cycle** (re-verified now) | Knowledge sidebar entry; false "done" claims; Android Auto routing and label; chat clipping on phones; nested lists |
| **BLOCKED** | Android device behaviour (no emulator image, no phone); real online-provider keys; image model download; Google Drive |
| **NOT VERIFIED** | On-device Web chat (would download a model); the service worker inside the full verification browser flow |
