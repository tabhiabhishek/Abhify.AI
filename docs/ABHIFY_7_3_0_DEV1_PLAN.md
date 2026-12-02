# Abhify.AI 7.3.0-dev.1: implementation plan (for approval)

**Status:** **approved 2026-11-26: Part B only** (CI deferred). D4: keep as today for existing installs, ask new installs. BR-018: Tasks use only their project's documents or files the user picks.
**Baseline:** 7.2.1 stable (tag `v7.2.1`).
**Version:** 7.3.0-dev.1 (Android versionCode 7030001).

## Goal

Two enhancements, in this order:
- **A:** automatic tests on GitHub.
- **B:** Personal AI Brain milestone **M1: unified consent**, which is roadmap items 1 and 2.

Out of scope for this build:
- M2 (memory review), M3 (unified search) and M4 (hardening). Each is a later dev build with its own approval.

## Part A: automatic tests on GitHub (continuous integration)

| Item | Detail |
|---|---|
| What | A GitHub Actions workflow, `.github/workflows/ci.yml`, that runs on every push and pull request to `main` |
| Jobs | 1. **Backend:** Python 3.11, `pip install -r backend/requirements.txt`, Node 22, then `pytest backend/tests -q`, using an isolated `ABHIFY_DATA_DIR` that contains `config/migrated_from_v1.json`. 2. **Android:** JDK 17, then `gradlew testDebugUnitTest lintDebug` |
| Cost | Free, because the repository is public. No paid services and no secrets are needed |
| Privacy | No keys, no telemetry and no user data. Tests never call Ollama or online providers; the live tests stay opt-in and are skipped |
| Visible result | A "tests passing" badge in the README |
| Risks | 1. The Android job may need the pinned llama.cpp download or the NDK. If it is too slow, it runs unit tests only and the native build stays local. 2. Some tests may assume Windows (paths, DPAPI). They get `skipif` markers on Linux, or the backend job runs on `windows-latest`. Each skip is listed in the report, and nothing is hidden |
| Effort | About 1 day, including fixing any test that fails only on CI |

## Part B: 7.3 M1, unified consent

**Today:** privacy choices are spread across separate switches:
- the global memory switch;
- per-project memory;
- Study's per-course personal context;
- Android's "send chat history online".

Each feature checks its own switch.

**After M1:**
- One **consent policy** decides what each module may use.
- One **Privacy Center** screen shows and changes all of it.

**Requirements:** BR-010 to BR-019 in `ABHIFY_7_3_PERSONAL_AI_BRAIN_SPEC.md`.

### B1. Consent model (shared by all three platforms)

`ConsentPolicy.allows(module, source, destination)` returns allow or deny. Anything not granted is denied.

| Dimension | Values |
|---|---|
| **module** | `assistant`, `study`, `tasks` |
| **source** | `memories`, `preferences`, `study_progress`, `projects`, `tasks`, `documents`, `older_chats` |
| **destination** | `local` (on this device), `online` (online AI provider) |

**Fixed rules** (no switch can change these):
- Memories, documents, local records, the user's name and local-model history are **never** sent to `online`. This is the 7.2.1 privacy guarantee, so `online` grants for these sources are not offered at all.
- Secrets are never used.

**Shared test file:** `backend/tests/data/consent_cases.json`. The same cases run on Windows (Python), Web (JavaScript) and Android (Kotlin), so the three behave identically. They are still separate code bases; nothing is shared at runtime.

### B2. Where it is enforced

| Platform | Files (current checks that move behind `ConsentPolicy`) |
|---|---|
| Windows | `backend/agent.py`, `memory_service.py`, `study_plus.py`, `main.py` (the prompt building paths), plus a new `backend/consent.py` |
| Web | `frontend/app.js` (web-mode prompt building), `study-local.js`, plus a new `frontend/consent.js` |
| Android | `chat/PromptBuilder.kt`, `learn/StudyService.kt`, `StudyAndroid.kt`, plus a new `brain/ConsentPolicy.kt` |

**How decisions are made:**
- **Read on every request (BR-012):** revoking a grant affects the very next answer, with no restart.
- **Failure handling (BR-016):** if the consent file is unreadable, everything is treated as denied. The chat still answers and shows a banner explaining why.
- **Isolation:**
  - Study progress never reaches the Assistant unless granted (BR-017).
  - Tasks receive only the documents of their own project or the user's explicit selection (BR-018).

### B3. Migration: nothing changes for existing users (BR-013, decision D4)

On first start of 7.3.0-dev.1, grants are created from the current settings:

| Today | Becomes |
|---|---|
| Memory switch on | `assistant` + `memories` + `local` = allowed (as today) |
| Memory switch off | Everything denied (as today) |
| Project memory off | A per-project override stays (as today) |
| Study course "personal context" ticked items | `study` + those sources + `local` for that course |
| Android "send chat history online" | Kept exactly as the user set it |

**New installs:** setup asks once. The default is **off** until the user chooses.

**Upgrade test:**
- Capture the prompts on 7.2.1 data.
- Upgrade, then capture the same questions again.
- The context used must be **identical**.

### B4. Privacy Center screen (BR-010)

- **Location:** Settings → Privacy Center, on all three platforms.
- **Layout:** a simple table of modules × sources. Each switch says in plain words what it allows, where the data stays, and how to turn it off.
- **The `online` column** shows the fixed "never sent" rows as locked, with an explanation.

### B5. "Used:" labels and audit (BR-014, BR-015)

- **Labels:** Assistant and Tasks answers that used personal context show **"Used: 2 memories, Project X"**, the way Study already does.
- **Audit log:** a new local audit log (`audit.jsonl` on Windows and Web storage, a table on Android) records only grant and revoke events, with time, module and source. It **never** records content.

### B6. Data and schemas

| Platform | Change |
|---|---|
| Windows | New `config/consent.json`. SQLite stays at **v7**, with no table change |
| Android | New preferences file. ChatDb stays at **v17** |
| Web | New localStorage key `abhify_consent_v1` |
| All | Backup and restore include consent (BR-019). Old backups restore through the migration rules above |

**Rollback:** reinstalling 7.2.1 ignores the new file, and behaviour returns to the 7.2.1 switches. Tested in the Sandbox.

## Verification plan

| Check | How |
|---|---|
| Unit and shared cases | `consent_cases.json` on Python, JavaScript and Kotlin |
| No leaks | Prompt captures with planted markers (the same method as the 7.2.1 F1 test): denied sources never appear; Study weak topics never reach the Assistant; Tasks see only selected documents; nothing personal goes online |
| Revoke without restart | Grant, then the answer uses the item. Revoke, then the next answer does not |
| Upgrade | 7.2.1 data, then identical context. Windows Sandbox upgrade from 7.2.1, plus a fresh install |
| Failure | A corrupt consent file: the chat still works and shows the banner |
| Full regression | Backend, JS harnesses, Android unit and lint, browser E2E, Web smoke. CI must be green |
| Owner checks | Short laptop and phone checklist: Privacy Center, labels, revoke |

## Deliverables

- `release/Abhify.AI-7.3.0-dev.1/` (installer, portable, APK, Web).
- A report and checksums.
- After your approval: a GitHub update, following the agreed publish flow (Web live and the Web zip public; Windows and Android private).

## Estimate

| Part | Effort |
|---|---|
| A. CI | About 1 day |
| B. M1 | 4–6 days of work across the three platforms, plus testing |

Your phone and laptop checks are not included.

## Decisions needed

1. Approve **Part A** (CI) and **Part B** (M1) for 7.3.0-dev.1.
2. **D4, the Assistant's use of memories:** keep it ON for existing installs (as today) and ask during setup for new installs (recommended).
3. **Task document isolation (BR-018):** Tasks may use only their project's documents or files the user picks (recommended), or all documents (as today).
