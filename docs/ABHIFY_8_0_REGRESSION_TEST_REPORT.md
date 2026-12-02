# Abhify.AI 8.0: regression test report (UI/UX and reliability pass)

| Item | Value |
|---|---|
| Date | 2026-11-27 |
| Workspace | 8.0.0 (unchanged version) |
| Builds | None created: tests, lint and headless browsers only |

## 1. Results

| Suite | Kind | Result |
|---|---|---|
| Backend pytest (includes every JS harness via Node) | Unit + integration | **1,154 passed, 0 failed, 3 skipped** (the long-standing opt-in skips) |
| Android JVM tests | Unit | **669 run, 0 failed, 4 skipped** (opt-in) |
| Android lint | Static | **0 errors** |
| Shared 8.0 rules (Python = JS = Kotlin), incl. 12 honest-answer cases | Unit | 90 JS checks; Python and Kotlin equal |
| Web local engines (`os_local_harness.js`) | Unit | 33/33 × 3 time zones |
| GET route smoke (79 routes) | Integration | 0 server errors; Drive routes 428 (blocked by design) |
| Page sweep, desktop + Web (`e2e_ui80.py`) | Headless browser | All tabs, launcher destinations and Home shortcuts open; 0 JS errors; 0 unlabelled Home controls |
| Model switching through the real UI (llama3.2 → qwen2.5 → llama3.2) | Headless browser, real Ollama | Answer tags from Ollama: llama3.2 · 151 tok/s, qwen2.5 · 25.6 tok/s, llama3.2 · 142.2 tok/s ✓ |
| False action claim through the real UI (llama3.2) | Headless browser, real Ollama | Honest note shown ✓ |
| Phone-width chat (390 px) | Headless browser | The answer bubble fits; nested list rendered ✓ |
| 8.0 feature E2E (`e2e80.py`, earlier today) | Headless browser | Passed: plans, AI suggestion (real model), reminders, voice-first, image panel, overflow |
| Screenshots 1440/390 × dark/light, 13 pages | Visual | No horizontal overflow |
| Release artifacts (82 files) | Preservation | Byte-identical before and after |

## 2. Tests added in this pass

| Platform | Tests |
|---|---|
| Backend | `test_honest_answer_cases_and_agent_finish`, `test_model_recommendation_only_for_verified_comfortable_upgrades`, `test_recommendation_route_is_local_only_and_read_only`, `test_every_sidebar_destination_has_a_live_launcher_entry` (fails on the 8.0.0 release build, passes now) |
| JS | Honest-answer cases in `os_harness.js`; 5 recommendation-visibility checks in `os_local_harness.js` |
| Android | `ModelSwitch80Test` (5), `OsCore80Test.honestAnswers` |

## 3. Expectations updated (intended behaviour changes, never weakened)

- `ModelPickerTest`: the Auto chip now names who answers first ("Auto · Qwen2.5 1.5B Instruct"). A case for "nothing ready → Auto" was added.
- `test_os_js_80.test_web_local_engines`: 28 → 33 checks.
- Documentation guard: `/setup/recommendation` was added to the complete documentation §36.

## 4. Fixed during the pass

| What | Fix |
|---|---|
| Heading markup is pinned by `test_web_desktop_61` | Kept unchanged; only list rendering changed |
| A bash heredoc mangled `\n` in the case generator | Fixed with the Edit tool |
| My E2E selector for model tags was wrong (`.tag.model`) | Fixed in the script |

## 5. Automated versus physical

| Kind | Done |
|---|---|
| Unit, integration, headless-browser, real local-model tests on this PC | Yes |
| Windows Sandbox | Not re-run (no installer built; the assignment forbids new release builds). Last run: 8.0.0, 41/41 upgrade + 34/34 fresh |
| Android emulator | Not available (no system image) |
| Physical Windows laptop / Android phone | **Not performed** |
