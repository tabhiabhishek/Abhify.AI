# Abhify.AI 9.7.0: release notes

**Built:** 2026-12-22, as a local release in `release/Abhify.AI-9.7.0` (not published).
**Version:** `9.7.0`, Android versionCode `9070099`.
**Previous release:** `9.6.0` (validated by the owner on the phone and the computer on 2026-12-22).

9.7.0 is the release of the approved 9.7 plan, the **Agent Workspace**. It was built in five steps (dev.1 to dev.5) on the branch `dev/9.7.0`. **Not yet validated on the phone or the computer.**

**Rules kept:**
- Android, Windows and Web stay independent apps; nothing syncs by itself. Each runs its own agents with its own model and data.
- **Agents ask first.** They plan first and run nothing until you press Start, and they ask before going online or saving anything.
- **Agents never** delete, change settings or privacy, send messages, upload personal data, spend money or run code. Such a step is refused and never offered for approval.
- **Reading your data:** agents read it only behind the same Privacy Center switches the rest of the app uses.
- **Going online:** only the Research agent goes online, with the exact public words you approved, after the AI Privacy Firewall checks them.

**Install details:**
- Same Android package (`ai.abhify.android`) and signing key. Installing over 9.6.0 keeps your chats, memories and settings; 9.6.0 can be installed back over 9.7.0.
- **No database change.** Workflows are kept in a new `workflows.json` file (in browser storage on the Web). A damaged file is kept aside, never overwritten.
- **Permissions:** unchanged from 9.6.0. No new dependencies and no downloads.

---

## All platforms

### Agents (new page: sidebar and launcher on the computer and Web; More → Agents, the launcher and Quick access on the phone)
- **Seven agents:**
  - Research, Learning, Career, Productivity, Knowledge and Coding;
  - Documents, on the computer and phone apps.

  Each one shows what it does, what it never does, and whether this device's model is big enough.
- **Make a plan:** the AI on your device plans the steps. If its plan doesn't pass the checks, the agent's usual steps are used, and it says so. **Nothing runs until you press Start.**
- **Running:**
  - pause after a step, resume, retry from a step, or cancel;
  - a workflow that was running when the app closed comes back paused.
- **Limits:**
  - at most 8 steps;
  - 5 minutes per step and 30 minutes per workflow, counting running time only;
  - an agent can ask one other agent for help, at most 3 times. The helper gets only that step's text.
- **Honest results:** a workflow with a failed step is never reported as completed, and a step with nothing to work on says what's missing.
- **The five views:**
  - **Active:** steps and results.
  - **Approvals:** everything waiting for your yes. On the phone, the project agent's waiting run is here too.
  - **History:** workflows together with AI tasks, project-agent runs (phone) and Abhi actions.
  - **Reports:** each report with what was sent online and its audit trail.

### Agents use your data, with your permission
- **What they read:** your agenda and focus time, goals and habits, study progress, My skills, memories, chats, notes and (on the computer and phone) documents.
- **Permission:** each source is behind its existing Privacy Center switch, checked on every read. If a switch is off, the step is skipped and says which switch it is.
- **Search by meaning:**
  - on the computer when the local model is running;
  - on the phone when its embedding model is already installed.
  - Otherwise the agents match words. Each result says which way it was found.

### Agents create things only after you approve the exact list
- When a step would add to-dos, goals, calendar events or notes, the agent drafts them first. You see the exact list ("Add 2 calendar events: …") and only those are created. If you say no, nothing is created.
- Goals, events and to-dos appear in Abhi actions → What Abhi did, each with **Undo**. Your yes on the list is the permission; Abhi actions' own switches aren't needed.
- To-dos are created on the phone only (the computer and Web have no general to-do list).
- Flashcards and changing a saved item aren't available yet.

### From the chat
- Saying "ask the research agent to …", "use an agent to …", "start a workflow to …" or "agent: …" offers **Plan it** or **Just answer**. Plan it shows the plan in Agents; nothing starts by itself.

## Android
- **Speed check** (Model Hub → In use): runs Benchmark, times a 5-step agent task and compares with your 9.6.0 numbers, when the model and settings match. The report stays on the phone; Copy result shares it by hand.
- AI tasks: the "send online?" question appears only when a step can really go online.
- The history keeps 200 tasks and says when it's full.
- A damaged task file is kept aside.

## Windows (and the Web app on the computer)
- Deleting an AI task needs a confirmation (as projects already did).
- The history keeps 200 tasks and says when it's full.
- A damaged task file is kept aside.

## Web app
- Agents run on the in-browser AI and keep everything in this browser. They never go online.
- Documents are on the computer and phone apps only.

## Performance
- **Windows** (this PC, llama3.2, 3 runs each, medians): no regressions. Chat prompts are the same size as in 9.6.0, and start-up, the context step and first token are the same or a little faster.
- **Phone:** to be measured by the owner with Speed check (the 9.7 limit: within 10 % of 9.6.0, and no rise in memory while the model is loaded).

See `ABHIFY_9_7_RELEASE_READINESS.md` for the checks and `CHANGELOG.md` for the details of each step.
