# Abhify.AI 9.7: Advanced AI Agent Workspace, implementation plan

**Status:** **APPROVED by the owner on 2026-12-22 ("approve as recommended")**: every decision D1–D9 as recommended in section 11. Work is on the local branch `dev/9.7.0` (from `38615c0`); each dev step is committed locally only with the owner's OK.
**Progress:** dev.1 `79b5a72`, dev.2 `8be4fbc`, dev.3 `7913d3a`, dev.4 part 1 `3f4e792` committed (2026-12-22). dev.4 part 2 done in source (not committed, not built): agents create to-dos, goals, events and notes after you approve the exact list (owner decisions: exact list first; the workflow yes is the permission), and chat offers a workflow. Not yet: flashcards and changing a saved item. Tests: backend 1530 / 0; Android 901 / 0, lint 0. Next: dev.5.
**Date:** 2026-12-22
**Roadmap:** "Master Development Roadmap, 9.5.0 → 10.0.0" (owner, 2026-12-16), Part 4 (Phase 9.7.x), Parts 9–10 (tests and releases).
**Also asked for by the owner (2026-12-22):** phone speed numbers and search by meaning, folded into this plan because agents depend on both.
**Scope:** 9.7 only. 9.8 (Learning & Career), 9.9 (Multimodal 2.0) and 10.0 (Personal AI OS) are not touched.

---

## 1. Baseline

| Item | State on 2026-12-22 |
|---|---|
| Baseline release | `release/Abhify.AI-9.6.0` (versionCode 9060099). **Validated by the owner on the phone and the computer on 2026-12-22.** |
| Packages (SHA-256) | Optimized APK `fcfe024b…37cb1`; debug APK `b063ea37…13f3`; installer `94379d42…3bf`; portable ZIP `8bcdeda2…c3f`; Web standalone |
| Signing | Development certificate (unchanged since 9.0.0); 10 Android permissions |
| Git | `dev/9.6.0`, commit `38615c0` (9.6.0 validated), clean working tree. Not pushed, not tagged. |
| Source backup | `D:\Abhify_Backups\source-9.6.0-validated-2026-12-22` (916 files, byte-identical to `38615c0`) |
| Schemas | Android ChatDb v17, Windows database v7 |
| Older releases | 9.3.0, 9.0.0 and all dev folders untouched |

9.7 work would happen on a new local branch `dev/9.7.0` made from `38615c0` (decision D1).

---

## 2. What exists today (audit)

The roadmap asks to evolve the existing AI tasks and agents, not to add a second system. A lot already exists, spread over separate pieces that don't know about each other.

### 2.1 Existing building blocks

| Piece | Android | Windows | Web |
|---|---|---|---|
| **AI Task Runner** (fixed templates: summary, study, quiz, news, custom) | `task/TaskRunner.kt`, `ui/TaskState.kt`, `ui/TaskScreens.kt`; `tasks.json` | `backend/task_runner.py`; `tasks.json`; `/tasks/*` routes | Desktop only (shows an error in standalone mode) |
| Task controls | Cancel, retry from a step, "interrupted, can be resumed" (9.6) | Cancel, retry from a step, interrupted marked failed | through the Windows routes |
| **Routines** (scheduled tasks, app open) | `task/Routines.kt` | `routines_service.py` | Desktop only |
| **Project agent** (typed tools: read / reversible / never; plan → preview → approve → apply → verify → undo; audit) | `agent/AgentTools.kt` (12 tools), `ui/AgentState.kt`, `agent_runs.json`; run state in memory only; **no history screen** | `insights.py` (`TOOLS`, `validate`, `plan/apply/undo`), `agent_runs.json`; `/agent/*` | Desktop only |
| **Abhi actions** (goal, habit, focus, calendar, memory, to-do; preview → "Do it" → log → undo within 7 days; multi-step plans) | `agent/ActionsCore.kt`, `OsCore.kt`, `actions.json` | `actions.py`, `actions_core.py`, `os_core.py` | `actions-core.js`, `os-core.js`, local store |
| Honest answers (flags "I did X" when no tool ran) | `OsCore.honestAnswer` | `os_core` | `os-core.js` |
| **Research notebooks** (pinned sources, `[S#]` citation check, brief written by the device AI) | `workspace/ResearchCore.kt` | `research.py`, `research_core.py` | `research-core.js` (in-browser AI) |
| **Chat agent with tools** (documents, memory, web search) | (chat pipeline) | `agent.py` (LangGraph ReAct, 12-step limit) | — |
| **Search by meaning** | **Exists:** bge-small embeddings (36 MB, download on request) for documents (BM25 + cosine) and `PersonalSemantic` (chats, memories, notes) | **Exists:** Chroma + Ollama embeddings over chats, memories, lessons, projects; keyword fallback | **None** (no embedding model in the browser) |
| **Speed measurement** | `ai/BenchStats.kt`, `SpeedStats`, `RouteStats`, `runBenchmark()` | `packaging/perf/` (9.6) | — |
| Privacy Firewall, consent, approval digests | `privacy/PrivacyFirewall.kt`, `ConsentPolicy` | `privacy_firewall.py`, `consent.py`, `realtime.tool_search`, `carries_personal` | `privacy-core.js` (fetch gateway), `consent.js` |

### 2.2 Gaps against the roadmap (Part 4)

| Roadmap item | Today | Classification |
|---|---|---|
| 4.1 Agent directory, profiles, capabilities | None. Only tool lists (`AgentTools`, `insights.TOOLS`, actions allowlist) | **Missing**: add |
| 4.1 Task history, active workflows, status, approvals, reports | Three stores with different models (`tasks.json`, `agent_runs.json`, `actions.json`); agent run history never shown on Android; approvals in three styles | **Partial**: unify the view, keep the stores |
| 4.2 Seven specialised agents | Only the project agent and the task templates do real work; Study/Career/Docs/Productivity use ~20 one-shot prompts | **Partial**: build on those features |
| 4.3 Natural-language task creation and decomposition | Fixed templates only; "custom" is one answer step | **Missing**: add (with strict checks) |
| 4.3 Dependencies, checkpoints, pause/resume | Steps strictly in order; no pause; checkpoints = step results only | **Missing / partial** |
| 4.3 Cancel, retry, history, summaries | Present for tasks | **Keep** |
| 4.4 Delegation with budgets, loop limits, timeouts, audit | None. No step timeouts anywhere | **Missing**: add |
| 4.5 Approval before risky actions, exact preview, cancel, recovery | Present for the project agent and actions; none for settings, messages, uploads (those tools don't exist) | **Keep + extend** |
| 4.6 Agents can't bypass the firewall | Tasks: input is always treated as private, so it always stays on the device (Android); Windows tasks use local models only | **Keep**; one central check for agents |

### 2.3 Problems found (fix first, dev.1)

| # | Platform | Problem | Effect |
|---|---|---|---|
| C1 | Android + Windows | A damaged or unreadable `tasks.json` loads as an empty list (`TaskStore.load` `getOrDefault(emptyList())`; `task_runner.load_all` returns `[]`), and the **next save overwrites it** | All task history lost silently. `RoutineStore` already quarantines bad files; tasks don't |
| C2 | Android | `aiTask` asks "Send … online?" for a task, but the Privacy Firewall then always keeps task input on the phone | The privacy outcome is safe, but the question promises something that never happens. Choosing "Online" changes nothing |
| C3 | Android + Windows | Task history keeps the latest 50 and drops the oldest **silently** | Old results disappear without notice |
| C4 | Windows | `DELETE /tasks/{id}` has no `confirm` flag (the UI confirms; the API doesn't, unlike projects and backups) | Inconsistent with the other delete routes |
| C5 | Android | Project-agent runs live only in memory | A run waiting for approval is lost if the app closes |

### 2.4 Risks

- **Large files.** `AppViewModel.kt` is 2,705 lines and `app.js` is 6,507. New work goes into new files (`agent/Workflow*.kt`, `ui/WorkspaceState.kt`, `backend/workflow_*.py`, `frontend/workspace-*.js`), following the `TaskState`/`AgentState` pattern.
- **One AI call at a time.** Android `aiTask` is single-slot, and Windows `task_runner` has one global lock. Agents and delegation run **one step at a time** in 9.7. That is simpler and safe on small hardware, and the plan doesn't need parallelism.
- **Small phone models.** On-device context is about 2,400 characters with 1,024 output tokens. Plans written by the AI must be short and are always checked against a fixed list of step types (see 3.3). The rule-based templates remain the fallback.
- **Privacy is enforced per path.** Nothing forces new code through the firewall. 9.7 adds one gate (`AgentGate`) that every agent step goes through, with tests that fail if a step reaches the network any other way.

---

## 3. Design

### 3.1 One workflow model, three independent engines
A small shared **workflow core**, with the same rules on every platform and pinned by shared test cases (as for memory checks in 9.6):
- `backend/workflow_core.py`
- `frontend/workflow-core.js`
- `android/.../agent/WorkflowCore.kt`
- shared cases: `backend/tests/data/workflow_cases.json`

The core is pure logic and does no input or output. It covers:
- **States:**
  - workflow: `draft → planned → waiting_approval → running ⇄ paused → completed | failed | cancelled`
  - step: `pending → running → done | failed | skipped | cancelled`
- **Plan check:**
  - only step types from the agent's profile, at most 8 steps;
  - dependencies only on earlier steps, so there are no cycles;
  - arguments checked by type and length;
  - anything else is rejected and the rule-based template is used instead.
- **Budgets:** steps, delegations, a time limit per step and a time limit per workflow (defaults in D4).
- **Delegation rules:** depth, loop detection and narrowed context (3.4).
- **Risk level of each step** (3.5), deciding whether approval is needed.
- **Resume point:** the first step that isn't done.

Each platform runs workflows **with its own data, models and files**. Nothing is shared at run time and nothing syncs.

The existing Task Runner becomes **one way of running steps** inside the engine. The Tasks screen, templates, routines and their files keep working unchanged.

### 3.2 Agent profiles (the directory)
One read-only catalogue `agents.json`, kept as three identical copies like `study_tracks.json`:
- `backend/agents.json`
- the Android asset `agents.json`
- `frontend/agents.json`

Each profile has:
- id, name, purpose;
- **allowed step types and tools**;
- inputs and outputs;
- online use (`never` or `ask_each_time`);
- model requirement (minimum size or context length; agents that need more than the installed model are shown as "needs a larger model");
- limits;
- which platforms it runs on.

| Agent | What it really does (tools it uses) | Online | Builds on |
|---|---|---|---|
| **Research** | Plans questions → (optional) public web search → reads and compares → cited report with the `[S#]` check | `ask_each_time`, search words only, after the firewall | research notebooks, `realtime`/Realtime, `research_core` |
| **Documents** | Finds the right documents → extracts → summarises and compares → answers with page or sheet references | never | document index (BM25 + embeddings), task templates |
| **Learning** | Builds a study plan from a Study course or a goal → lessons → quiz → flashcards (saved after approval) | never | Study tracks (incl. the GenAI course), quiz template, flashcards |
| **Career** | Compares a pasted job description with your skills → gap list → study plan (delegates to Learning) → interview questions | never | Career intel, skills taxonomy, MCQ |
| **Productivity** | Plans a day or week from goals, agenda and habits → proposes actions (each approved) | never | Abhi actions, `OsCore.plan`, agenda |
| **Knowledge** | Finds related or duplicate notes and memories → proposes merges and links (never merges by itself) | never | memory checks (9.6), semantic search, project agent tools |
| **Coding** | Explains, reviews and writes code from a file you attach or paste; writes a report or patch **as text**. **No code is run** and no files are changed in 9.7 | never | documents, project agent read tools |

Profiles that are just a different prompt don't count (roadmap 4.2). Each agent above has its own step types and tools, and is tested on them.

### 3.3 From a sentence to a plan
Example request: "Research local AI models for my laptop, compare them and prepare a report."

1. **Pick the agent.** Rules first (as `TaskRouter` does), then the AI only if the rules can't tell. You can always change the agent.
2. **Make a plan.** The AI writes a short plan as JSON. The core checks it (3.1). If the plan is invalid or the model is small, the rule-based template for that agent is used.
3. **Show the plan before anything runs:**
   - the steps;
   - the tools each step uses;
   - **what may go online, with the exact words** (Research only);
   - what will need your approval.
4. **Start.** Nothing runs until you press Start. Each consequential step asks again when it is reached, with the exact action.
5. **Run with checkpoints.** After every step the state is saved. Pause, Resume, Cancel and "Retry from this step" are available. A step that runs over its time limit fails cleanly.
6. **Get a report.** The report shows which sources were used and what failed or was skipped. It is never "completed" if a step failed (`honestAnswer` rule). **Saving the report** (to Knowledge, a project or a file) **asks first.**

### 3.4 Agents handing work to each other
- **How:** a plan step of type `delegate` names another agent and a **narrowed input**: only the text that step produced, never the whole chat, memories or documents.
- **Limits:**
  - depth 1 (a delegated agent cannot delegate);
  - at most 3 delegations per workflow;
  - the same agent and input twice is stopped as a loop;
  - the delegated run uses up the parent's budgets.
- **Permissions:** the delegated agent keeps its own **stricter** profile, so it can never gain tools or online use through delegation.
- **Records:** every delegation is written to the workflow's audit trail and shown in the report.

### 3.5 Risk levels and approval
| Level | Examples | Rule |
|---|---|---|
| `read` | search documents, read a project, read memories (with the existing consent) | runs |
| `draft` | write text inside the workflow (report, plan, code as text) | runs |
| `online` | public web search (Research) | asks each time, shows the exact words; the firewall must allow it |
| `reversible` | create a goal, task, note, calendar event, flashcards; save a report | asks with the exact action; undo where the platform already has it |
| `consequential` | overwrite a saved item, change a project | asks with a before/after preview |
| `not available` | delete data, change settings or privacy, send messages or e-mail, upload personal data, spend money, run code | **no such tool exists for agents in 9.7** (decision D3) |

**One approvals inbox** in the workspace lists everything waiting, whether from workflows, the project agent or actions. The existing approval styles stay where they are and simply also appear there.

### 3.6 The Workspace screen (all three platforms)
A new **Agents** entry:
- Android: a Home tile and a Settings-free route.
- Windows/Web: a sidebar item.

It has:
- **Agents:** the directory. Each profile shows what the agent can do, what it never does, and whether this device's model is big enough.
- **Active:** running and paused workflows with step progress, Pause, Resume and Cancel.
- **Approvals:** the inbox (3.5).
- **History:** past workflows **plus** past tasks, project-agent runs and actions, read from their existing stores and shown together. The Android project-agent history, stored but never shown so far, appears here.
- **Reports:** finished reports, each with its sources and audit trail.

On Web standalone the workspace runs on the in-browser AI with browser storage. Agents that need Windows-only data (projects, document index) are shown as "on the computer app only".

### 3.7 Search by meaning (owner request)
Search by meaning already exists on Android and Windows. The gap is that **9.6's personal context and the agents still use word matching.** 9.7:
- uses the existing embedding search for earlier-chat and memory context, and for the Documents, Knowledge and Research agents, **when the embedding model is already installed or Ollama is running**;
- otherwise keeps today's word matching;
- **does not download anything by itself**;
- Web: stays on word matching (no embedding model in the browser; adding one would be a large download needing approval).

### 3.8 Phone speed numbers (owner request)
- An in-app **Speed check** reusing `runBenchmark`/`BenchStats`, under Settings → Model.
- It measures cold start, model load, first word, words per second, a 5-step workflow's total time and memory.
- It saves a small report you can share by hand (nothing is sent anywhere).
- **Before numbers:** 9.6.0 already has the **Benchmark** button (Model settings), which measures model load, first word and words per second. Run it on your phone now (same model, phone charged, other apps closed) and send me the numbers.
- **Before numbers received (owner, 2026-12-22, 9.6.0 Benchmark, physical phone):**

  | | 9.6.0 on the owner's phone |
  |---|---|
  | Phone | Xiaomi 22041216I, MediaTek MT6895Z (Dimensity 8100), Android 14, 8 cores (NEON, dot-product, FP16) |
  | Model | qwen2.5-1.5b-instruct-q4_k_m, context 2048, 4 threads, CPU, llama.cpp v0.7.0 |
  | Model load (cold) | 4.0 s |
  | First token (35-token prompt) | 890 ms first run; 445 / 411 ms warm |
  | Generation | 19.2 tok/s first run; 26.9 / 27.3 tok/s warm (stable) |
  | Memory | peak 2,506 MB; 2,214 MB while loaded; about 1,147 MB given back after unloading |
  | Heat | battery 34.8 → 35.9 °C, thermal status normal |
  | Checks | Hindi (Devanagari) answer passed; long-context passed |

  9.7's limit for the phone: model load, first token and tokens/s within 10 % of these, and no rise in memory while loaded, for the same model and test.
- **After numbers:** run the new Speed check on 9.7.0 on **your phone**. Those are the only phone timings the release notes will quote.
- Emulator numbers are labelled as emulator numbers.

---

## 4. What will change, step by step

### 9.7.0-dev.1: fixes and the shared core
- C1: tasks files are quarantined (kept as `tasks.json.damaged-<time>`) instead of being overwritten (Android, Windows).
- C2: the task consent question appears only when the step can really go online. Otherwise there is no question, and a "stays on this phone" note is shown.
- C3: history limit raised from 50 to 200 tasks, and you are told before the oldest is dropped (decision D5).
- C4: `DELETE /tasks/{id}` gets `confirm=true`, like projects (the UI already asks).
- C5: Android project-agent runs waiting for approval are saved and come back after a restart.
- Add `workflow_core` (Python, JS, Kotlin), `agents.json`, `workflow_cases.json` and the tests. No UI yet.

### 9.7.0-dev.2: the workflow engine
- Engines:
  - Android `agent/WorkflowRunner.kt` + `ui/WorkspaceState.kt`;
  - Windows `backend/workflow_runner.py` + `/workflows/*` routes;
  - Web `frontend/workspace-core.js`.
- Behaviour: plans, checkpoints, pause/resume, cancel, retry, time limits, budgets.
- Storage: `workflows.json` (schema field, atomic writes, quarantine on damage); Web `abhify.workflows.v1`.
- **AgentGate:** the single place every step goes through (risk level, consent, firewall, approval).

### 9.7.0-dev.3: the Workspace screens
- Agents, Active, Approvals, History, Reports on all three platforms; the unified history view; Android project-agent history.

### 9.7.0-dev.4: the seven agents and delegation
- Research, Documents, Learning, Career, Productivity, Knowledge and Coding as in 3.2.
- Delegation as in 3.4.
- "Natural-language request → agent → plan" from the chat: "ask Abhi to research…" offers to open it as a workflow; it never starts by itself.

### 9.7.0-dev.5: search by meaning, speed, release
- Embedding search in personal context and agents (3.7).
- Phone Speed check (3.8).
- Windows perf comparison (9.6.0 vs 9.7.0) with `packaging/perf`.
- Then 9.7.0: release folder `release/Abhify.AI-9.7.0`, `docs/ABHIFY_9_7_RELEASE_READINESS.md`, release notes. Stop before 9.8.

---

## 5. Platform notes
- **Android:**
  - workflows run while the app is open (as tasks and routines do today) and resume from the last checkpoint after the app closes (decision D2);
  - no new permission, foreground service type or dependency;
  - new code goes in new files, and `AppViewModel` only gains the entry points.
- **Windows:**
  - one step at a time behind the existing model lock;
  - local Ollama models;
  - online only for Research web search, through `realtime.tool_search` and `carries_personal`;
  - new route prefixes `/workflows` and `/agents` (added to the service worker's `API_PATHS` as test_pwa requires).
- **Web standalone:**
  - in-browser AI only;
  - no online agent steps, since the fetch gateway blocks them (fail closed);
  - new files added to `sw.js` `SHELL`; `CACHE_VERSION` and `SHELL_REV` bumped.

## 6. Data model changes
- **No database schema change** (Android v17, Windows v7), as in 9.6 (decision D2).
- New files, all additive:
  - `workflows.json` (Android files folder, Windows data folder);
  - the Web key `abhify.workflows.v1`;
  - the read-only `agents.json` catalogue.
- Existing `tasks.json`, `agent_runs.json`, `actions.json`, `routines.json` and `notebooks.json` keep their formats. The only change is that a damaged tasks file is now kept aside (C1). 9.6.0 can still read every file 9.7.0 writes, so going back to 9.6.0 works.

## 7. Privacy impact
- Agents get **no new access**. Each data source still needs its existing consent: documents, memories, projects, semantic search.
- Online use is limited to the **Research agent's public web search**. It asks every time, shows the exact words, and goes through the existing firewall and `carries_personal` checks. No agent sends personal data, documents or memories to an online AI.
- A delegated agent gets only the narrowed input (3.4).
- Tests:
  - every agent step goes through `AgentGate`;
  - no agent tool can reach the network except the guarded search;
  - Web standalone makes no external requests;
  - no tools exist for delete, settings, messages, uploads, payments or running code.

## 8. Performance impact
- The workflow core is pure logic and costs microseconds.
- Workflows add no work to ordinary chat.
- Embedding search adds one embedding call when the model is present. Expected ~20–60 ms on Windows; to be measured on the phone with the Speed check.
- Limits as in 9.6: +150 ms on the chat context step and on first token.

## 9. Testing
- **Shared cases** (Python, Node, Kotlin): plan checks, state changes, budgets, delegation and loops, risk levels, resume point.
- **Each agent:** a scripted model (no real AI) proves the steps, tools and refusals.
- **Firewall and honesty:** online attempts by non-Research agents are refused; Research shows the exact words; "completed" is never shown when a step failed.
- **Recovery:** kill mid-step → resume from the checkpoint; damaged `workflows.json` or `tasks.json` → quarantined, nothing overwritten.
- **Regression:** existing tasks, routines, project agent, actions and research still pass their tests unchanged.
- **Release checks:** as in 9.6 (run_checks, apk_check vs 9.6.0, Sandbox fresh and upgrade from 9.6.0, Web update and layout, verify_release, real data folder unchanged), plus perf.
- **Physical validation by the owner:** phone and laptop, including the Speed check on the phone.

## 10. Rollback
- Android: install 9.6.0 over 9.7.0 (same package, key, schema v17). `workflows.json` is ignored by 9.6.0.
- Windows: install 9.6.0 over 9.7.0 (schema v7); the data folder is kept.
- Web: serve the 9.6.0 `web/standalone` folder.
- Source: commit `38615c0` and the backup in `D:\Abhify_Backups\source-9.6.0-validated-2026-12-22`.

---

## 11. Decisions for the owner

| # | Question | Recommended |
|---|---|---|
| **D1** | Work on a new local branch `dev/9.7.0` from `38615c0`; commit each dev step locally only with your OK | **Yes** |
| **D2** | Where workflows are kept | **JSON files, no database change** (like 9.6). A database table (Android v18, Windows v8) would allow bigger searchable history but needs a migration; not needed now |
| **D3** | Agents can't delete, change settings, send messages, upload personal data, spend money or run code in 9.7 (no such tools exist), rather than adding them behind approval | **Yes**: safest; revisit in 10.0 |
| **D4** | Default limits: 8 steps per workflow, 3 delegations, depth 1, 5 minutes per step, 30 minutes per workflow | **As listed** (changeable per workflow) |
| **D5** | Task history: keep 200 and tell you before dropping the oldest (instead of 50, silently) | **Yes** |
| **D6** | Only the Research agent may go online (web search, asked each time); all other agents stay on the device | **Yes** |
| **D7** | Android workflows run while the app is open and resume after it closes, with no background service (that would need a new foreground-service type and permission) | **Yes** |
| **D8** | Coding agent: explain, review and write code as text only; no running code, no changing files | **Yes** |
| **D9** | Name it **9.7.0** with dev.1–dev.5, built only when you ask; your 9.6.0 Benchmark numbers from the phone are the "before" numbers | **Yes** |

**Stop here.** No source code will change until you approve this plan, either as recommended or with changes to any decision.
