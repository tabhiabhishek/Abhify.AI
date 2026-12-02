# Abhify.AI 8.0: command execution and instruction following

| Item | Value |
|---|---|
| Date | 2026-11-27 |
| Workspace | 8.0.0 (uncommitted) |
| Version | No version change |

## 1. Root cause (reproduced)

**Reproduction.** On Windows, with real llama3.2 and an isolated data folder, the message "Create a task called buy milk" was answered:

> Task created: **Buy Milk** · Description: Purchase milk from a nearby store · Status: Pending · Due Date: Not Set · Tags: Grocery, Errands

The answer was recorded with `tools_used: []`. **Nothing was created.**

**Why.** The chat agent has tools only for web search, knowledge search and memory. It has no task tool, and chat never runs Abhi actions by itself. A small local model asked to "do" something writes text that looks like a success. The app passed that text on unchanged. This breaks the rule "never say an action succeeded unless it did".

**Other paths checked:**

| Path | Finding |
|---|---|
| Phrase-based Abhi actions (7.8) and plans/suggestions (8.0) | They really run, and only after a preview, Do it and the permission checks. Results are verified by tests |
| Windows "switch the model to …" | Carried out by the app (`model_switch.py`), not the model |
| Android voice app actions (`AppActions`) | Deterministic, confirmed on screen |
| Context assembly | Earlier messages are included ("Used: ↺ N earlier messages"). Nothing was found being truncated unexpectedly |
| Errors | Tool and stream errors reach the UI (Retry is offered). None was found swallowed |

## 2. Fix: honest answers (all platforms)

**Shared rule** (`os_core.claims_action` / `honest_answer`, with the same JS and Kotlin ports, checked against shared cases):

- An answer that **claims an app action** and comes from a turn where **no tool ran** gets a note.
- A claim means: "Task created …", "I've scheduled …", "Reminder set …", "… has been added", and similar.
- The note reads:

  > Note from Abhify: nothing was actually created or changed. The AI only wrote text; no action ran. To let Abhi do this, turn on Abhi actions in the Privacy Center and ask with a phrase like "add event Dentist tomorrow at 9am" or "add goal …".
- The answer itself is kept, so nothing is hidden. The note is added once. If a tool really ran (for example `save_memory`), no note is added.

**Where the rule is applied:**

| Platform | Where |
|---|---|
| Windows | `agent._finish`, which covers normal and streamed answers and the saved history |
| Web app | `deviceChat` (on-device model) |
| Android | The final step of `answer()` in `AppViewModel`, wrapped so it can never crash an answer |

**Behaviour change.** Only answers that falsely claim an action get the note. It was explicitly required by the assignment ("must never tell the user an action succeeded unless it actually succeeded").

## 3. Command test suite

| Case | Expected | Result |
|---|---|---|
| "Create a task called buy milk" (chat, no tools) | Note shown; nothing created | ✓ Unit test (`test_honest_answer_cases_and_agent_finish`) and real UI with llama3.2 (`e2e_ui80`) |
| "2 + 2" | Answer unchanged | ✓ |
| A claim while a tool really ran | No note | ✓ Shared case |
| "add goal …" / "plan study for SQL by …" with actions allowed | Preview → Do it → created; Undo works | ✓ `test_os_80`, `test_intel_78`, E2E |
| AI-suggested action from a request | Validated proposal, never a memory, local model only | ✓ `test_os_80`, real llama3.2 in E2E |
| Model not installed | HTTP 400 with a plain message; nothing swapped | ✓ Reproduction #7 |
| Permission revoked between proposal and Do it | 403; nothing done | ✓ `test_intel_78` |
| Online default model for suggestions | Refused (local only) | ✓ `test_os_80` |
| 12 hand-checked claim and non-claim sentences | As listed in `os_cases.json` | ✓ Python = JS = Kotlin |

## 4. Observability (no telemetry)

What is recorded, locally only:
- Each answer records the model Ollama reports (`messages.model`) and its timing (`/system/performance`).
- The actions log records the action, status, time and the created item's id, never content.
- A diagnostics endpoint lists the models excluded from recommendations and why.

Nothing is sent anywhere, and no prompts are logged.

## 5. Not changed (would need approval)

- **Letting the chat model call app tools directly** (function calling for tasks, events and similar). This changes the architecture and the permission model, and many small local models don't support reliable tool calls. The safe path today is Abhi actions: phrases, plans and AI suggestions behind permissions, with preview, Do it and Undo.
- **Changing the default assistant name** from "Abhify" to "Abhi". This affects identity rules and wake phrases on all platforms.
