# Abhify.AI 10.0: Personal AI OS, audit and implementation plan

**Status:** **APPROVED by the owner on 2026-12-28 ("approve as recommended": D1–D12), with D1 = a 9.9.1 data-safety release first.** 10.0 code starts on `dev/10.0.0` after 9.9.1.
**Date:** 2026-12-28
**Baseline:** 9.9.0, built 2026-12-28 in `release/Abhify.AI-9.9.0` and waiting for the owner's phone and computer check. 9.8.0 is the latest validated release.
**Asked for by the owner:** the master roadmap's Part 7, "Phase 10.0.0, Abhify Personal AI OS". Its goal: integrate the existing intelligence, knowledge, agents, learning, productivity and multimodal capabilities into one coherent personal AI workspace. The sections are:
- 7.1 unified workspace;
- 7.2 natural-language command center;
- 7.3 cross-module intelligence;
- 7.4 personalization;
- 7.5 plugin and integration architecture;
- 7.6 product quality;
- 7.7 acceptance criteria.

The roadmap also asks for `docs/ABHIFY_10_0_RELEASE_READINESS.md`, and says 10.0 may not be called production-ready before physical validation and release approval.

**Scope:** 10.0 integrates what exists. No new AI capability, no new Android permission, no new external account integration, no large download.

**Progress:**
- 2026-12-28: the owner asked to start 10.0 while the other-session question is open. Work happens in a separate worktree (`D:\Abhify.AI-10.0`, branch `dev/10.0.0` from `34e6691`), so it can't mix with edits in the main folder. The backup fix (D1) is folded into dev.1.
- **Owner-approved addition (2026-12-28):** "10.0.0 study: custom courses, course editor, module tests, Course MCQs tab" (`5136a19`, built by the other session, fast-forwarded into dev/10.0.0 with the owner's OK).
- **dev.7 committed locally:** media sources in the privacy firewall (all three), Whisper and Ollama downloads through the outbound gate and log (Windows), the phone's Open button for "how do I", "Your review" on the phone's Home.
- **dev.6 committed locally:** one user guide made from the in-app guide; set_version.py and make_user_guide.py.
- **dev.5 committed locally:** the Personalization category (Windows/Web), high contrast (all three) and reduce animations (phone), real dialogs (Windows/Web), silent emoji icons for TalkBack, the Web backup file (D11), the model fallback chain (Windows).
- **dev.4 committed locally:** Integrations on all three platforms; the phone's live-information switch (D10); the Graph's Study and research sources behind "Your projects and to-dos" (D6); consent checks for phone project agents; updates and downloads through the firewall (D9); the Related panel (Windows) and every phone Graph item openable.
- **dev.3 committed locally:** the command center in chat on all three platforms (open and search at once; AI tasks, projects and study plans as proposals; "how do I" with an Open button on Windows and Web). Owner-approved addition coordinated with the other session: its Study feature (custom courses, course editor, module tests, Course MCQs) will rebase onto dev/10.0.0 after dev.3 and be handed to the owner to merge.
- **dev.2 committed locally:** Running now on all three platforms; the palette drawn from the page list, every launcher/sidebar/quick-access entry checked against it (drift fixed); Home's Review section; the Knowledge hub row. The phone's second search page stays until dev.3's search.
- **dev.1 committed locally:** full backups and the data inventory (Windows, phone), `destinations.json`, the intent rules with 38 shared cases, `connectors.json`, the content-free outbound gate for news (Windows), the tool log.

---

## 0. Found first: backups miss some data (fix before 10.0)
Three read-only audits (Android; Windows and Web; quality and governance) found that backups do not include some user data. Restoring from a backup would therefore not bring it back. Nothing is lost today.

| Platform | Not in the backup |
|---|---|
| Windows | `data/transcripts/` (new in 9.9; my 9.9.0 notes wrongly said it was included, now corrected); `workflows.json`, `agent_runs.json`, `reminders.json` (from 9.7 and earlier) |
| Android | Files: `study.json` (all Study courses), `routines.json`, `workflows.json`, `agent_runs.json`, `task_meta.json`, `task_reminders.json`, `knowledge_updates.json`. Tables: `card_reviews` (9.8 review history), `quiz_answers`, `interview_views`, `workspace_links`, `memory_dismissed` |
| Web | No backup or export at all; data lives only in this browser |

**Recommendation (D1): a small 9.9.1 data-safety release before any 10.0 work.** It does three things:
- **A data inventory per platform:** one list of every file and table the app writes, with a test that fails when a writer is not listed. It catches this class of bug for good.
- **Backups cover everything in the inventory**, except what can be rebuilt (search indexes, model speeds), which is listed as excluded on purpose.
- **Restore stays additive**, as today: it never overwrites, and a backup made by 9.9.1 restores on 9.9.1 and later. A test restores every listed item on each platform.

The Web export and import comes in 10.0 dev.5 (D11).

## 1. Audit summary (what exists, what is missing)
### 7.1 Unified workspace
- **Windows and Web: 8 navigation surfaces**, with the list of pages kept by hand in 6 places:
  - sidebar, launcher (26 items), the `LAUNCH` map, the command palette (about 35 entries), More (23), and Home shortcuts (16);
  - plus home chips and settings buttons;
  - 28 sheets in the page.
- **Phone: 4 hand-kept lists** (launcher, More with about 35 rows, QuickAccess, Home shortcuts). They already disagree: Research is 🔍 in one and 🔎 in another, Goals is 🚩 or ✅.
- **Many ways in:** Chat has 8 ways in; Tasks, Overview and Knowledge 7 each; Models 17 on the phone.
- **Overlapping dashboards:**
  - Home, Abhi overview, the weekly learning report and the Agents reports;
  - on the phone, three Knowledge surfaces (the Knowledge tab, Knowledge Center and Documents) and two search pages;
  - "Settings" means two different things on the phone;
  - the Knowledge Graph is buried inside Overview.

### 7.2 Command center
- Chat recognises fixed-phrase actions (goal, habit, focus, calendar, memory, to-do on the phone), multi-step plans (week, interview, study), agent workflow offers, model switching and "remember".
- All of these are proposal-first with a preview, except model switching and music and volume, which run at once.
- **Missing:**
  - "open the calendar" (navigation);
  - "find my documents about X" (search);
  - "start an AI task";
  - "create a project" or a study plan record.
- "How do I…" answers in prose without a link.
- Intent detection is split across 4 parsers on Windows and Web and 5 on the phone, with no shared registry or shared cases.

### 7.3 Cross-module intelligence
- The Knowledge Graph and research notebooks read the other modules, each behind its own permission.
- **Gaps:**
  - on Windows, the Graph's Study and research sources and the career report have no Privacy Center switch;
  - on the phone, the agents' project and document reads need a consent check verified;
  - transcripts and career are islands in the phone's Graph;
  - only 4 of 10 Graph item kinds can be opened on the phone;
  - there is no shared "related items" view on each page.

### 7.4 Personalization
- Answer style, persona, answer language, model choice, memory behaviour, Home shortcuts, text size and accent exist on all platforms. They are stored in different places: backend preferences, browser storage, phone preferences.
- **Missing:**
  - one Personalization page;
  - a high-contrast option, and reduce-motion inside the phone app;
  - the app's own interface in Hindi (English only today);
  - global learning preferences.

### 7.5 Integrations
- **Existing connections:**
  - online AI providers;
  - the Abhify server (phone);
  - Google Drive backup and sync;
  - news feeds, weather and currency;
  - model downloads and app updates;
  - the companion link to a paired phone.
- **Each has its own connect and disconnect screen.**
- **Not all outbound traffic passes the Privacy Firewall.** None of these carry your prompts or data, but they aren't logged as outgoing traffic:
  - RSS news feeds;
  - update checks and model downloads;
  - phone weather and currency, which are on by default with no Privacy Center switch.
- **Chat tool calls are not kept in a log.**
- **There is no connector registry, and no MCP or plugin system.**

### 7.6 Quality
- **Design tokens exist on both platforms**, but `styles.css` has grown in version layers (`.btn` and `.chip` defined twice) and has about 254 colour values outside tokens.
- **Accessibility:**
  - sheets don't move or trap keyboard focus (only 2 of 29 dialogs are marked modal);
  - there is no forced-colours or high-contrast support;
  - TalkBack reads emoji labels aloud;
  - only 39 of 70 phone tap targets have an action label.
- **Performance:**
  - `app.js` is 6,568 lines and loads at start;
  - some phone screens read the database on the main thread;
  - the phone Graph re-reads up to 150 chats each time.
- **Agents:** each one can be cancelled where it runs, but there is no single "running now" view of agents, AI tasks, model pulls, indexing and phone background jobs.
- **Model routing:** a failure offers the last good model, but there is no retry chain and no shared test cases for the routing decision itself.
- **Documentation:**
  - `docs/README.md` and the complete documentation title (still "7.2.1") are stale;
  - the only up-to-date user guide is the in-app guide.
- **Release tooling:**
  - versions are set by hand in 6+ places;
  - there is no single driver for all checks, and no test that a backup made on one version restores on the next for the phone and the Web.

## 2. Design
### 2.1 One workspace (7.1)
- **A destination registry per platform:** one table of pages (id, label, icon, group, platform, what it needs). The sidebar, launcher, palette, More, Home shortcuts and QuickAccess are all drawn from it, so labels and icons can't drift. A shared registry file (`destinations.json`, the same on all three platforms, like `agents.json`) is pinned by tests.
- **Fewer dashboards (D3):**
  - **Home** stays the one daily dashboard. Abhi overview becomes Home's "Review" section, and the weekly learning report moves into Progress.
  - **Knowledge** becomes one hub with sections Documents, Notes and saved items, Transcripts, Research, and Connections (the Graph).
  - The phone's Knowledge tab, Knowledge Center and Documents tab merge into that hub. The two phone search pages become one.
  - **Every existing page keeps working.** Old entry points lead to the new place, and nothing is removed without a replacement.
- **Running now:** one list of everything working in the background, each with Cancel:
  - agents and AI tasks;
  - routines;
  - model downloads and indexing;
  - Windows setup and updates;
  - phone background jobs.

### 2.2 Command center (7.2)
- **One intent registry with shared cases on all three platforms**, like the consent and media rules:
  - **open** a page ("open my calendar", "show transcripts");
  - **search** ("find documents about RAG", "where did I note…");
  - **start an AI task**;
  - **create a project or a study plan**;
  - plus the existing actions, plans, workflow offers and model switching.
- **Execution:**
  - read-only intents (open, search) run at once and say what they did;
  - anything that creates or changes something stays proposal-first, with a preview and Undo where it exists;
  - online steps still ask first.
- **"How do I…"** answers with a button that opens the page.
- **Matching:**
  - fixed rules first;
  - the local model only for requests that start like a command, behind the existing "Abhi's AI may suggest actions" switch;
  - nothing is sent online to decide an intent.

### 2.3 Cross-module intelligence (7.3)
- **A Related panel** on documents, projects, courses, transcripts and goals: the same links the Graph finds, behind the same switches, opening the item.
- **Missing switches added:**
  - the Graph's Study and research sources on Windows;
  - a check that phone agents read only with the same switches;
  - transcripts and career joining the phone Graph;
  - every Graph item kind openable.
- Everything stays on each device; nothing new is shared between platforms.

### 2.4 Personalization (7.4)
- **One Personalization page:** Abhi's name and personality, answer style and language, model preference, Home layout, learning preferences, memory behaviour, accessibility.
- **Accessibility:** high contrast, and reduce motion inside the app. Nothing is inferred about you: every setting is one you choose.
- **The app's interface in Hindi is a separate decision (D7)** because of its size.

### 2.5 Integrations (7.5)
- **A connector registry:** one description per existing connection, giving:
  - the hosts it may reach (feeding the firewall allowlist);
  - its Privacy Center switches;
  - the data it reads and writes;
  - its risk;
  - its platforms;
  - how to disconnect.
- **An Integrations page:** status, last use, Disconnect, and an activity log without content. The log covers the firewall log, workflow audits, consent changes and **chat tool calls** (logged from 10.0 on).
- **One outbound gate per platform (D9):** every request passes the Privacy Firewall transport with its purpose: news, updates, downloads, weather, AI and Drive. Anything not on a purpose is refused.
- **Phone weather and currency get a Privacy Center switch (D10).** Existing installs keep their current choice, and new installs ask.
- **No new third-party connectors and no MCP or plugin loading in 10.0 (D8).** The registry is the safe base for them later, each with its own approval.

### 2.6 Quality (7.6)
- **Design:**
  - one token source for colours and spacing, with the duplicated `.btn` and `.chip` layers merged;
  - colour values moved into tokens where they repeat;
  - no visual redesign.
- **Accessibility:**
  - sheets as real dialogs (focus moves in, is trapped, and returns on close);
  - forced-colours and high-contrast CSS;
  - TalkBack labels without emoji;
  - an action label on every phone tap target.
- **Performance:**
  - split `app.js` into modules loaded when needed;
  - move the phone's main-thread database reads off the main thread;
  - cache the phone Graph's sources;
  - targets: no slower than 9.9.0 on Windows chat, Home opening in under 300 ms on the phone (measured on the phone only).
- **Reliability:** a model-routing fallback chain (the last good local model, then ask), with shared cases for the routing decision.
- **Backup and migration:** the 9.9.1 inventory, plus restore tests from 9.8.0 and 9.9.x backups on every platform.
- **Release tooling:**
  - a version-bump script;
  - one driver for all checks (tests, screens, APKs, Sandbox, Web checks, checksums);
  - a cross-platform regression list.
- **Documentation:** one current user guide built from the in-app guide; `docs/README.md` and the complete documentation brought up to date.

### 2.7 Acceptance (7.7)
The roadmap's criteria, each with a check in `ABHIFY_10_0_RELEASE_READINESS.md`:
- **No data loss:** an upgrade from 9.8.0 and 9.9.x on each platform; backup and restore of every inventory item.
- **Platforms independent:** each checked offline, with no shared runtime.
- **Firewall enforced:** the outbound gate tests, plus a Sandbox egress capture.
- **Approvals respected:** intent cases for proposal-first.
- **Agents inspectable and cancellable:** the Running now tests.
- **Model routing reliable:** routing cases.
- **Multimodal hardware-aware:** 9.9 fit rules.
- **All release tests pass.**
- **Physical validation:** your phone and computer check before final approval.

## 3. Steps
**Prerequisite: 9.9.1, data safety (D1):** the inventory, full backups and restore tests on Windows and the phone.

| Step | What it builds |
|---|---|
| **10.0.0-dev.1, foundations** | The destination registry and `destinations.json`; the intent registry with shared cases; the outbound gate with purposes; the connector registry; the tool-call log. |
| **10.0.0-dev.2, one workspace** | All navigation drawn from the registry; Home with Review; the Knowledge hub; one phone search; Running now. |
| **10.0.0-dev.3, command center** | The open, search, AI task, project and study plan intents; "how do I" with buttons; chat says what it did. |
| **10.0.0-dev.4, connected modules and integrations** | The Related panel; the missing switches; the Graph gaps; the Integrations page with disconnect and activity log; the phone live-info switch. |
| **10.0.0-dev.5, personalization and quality** | The Personalization page; high contrast and reduce motion; dialog focus; TalkBack labels; the `app.js` split; phone main-thread fixes; Web backup export and import; the model fallback chain. |
| **10.0.0-dev.6, release** | Design token clean-up; the user guide and docs; the version script and one check driver; upgrade and restore tests from 9.8.0 and 9.9.x; then the 10.0.0 build, readiness document, and your physical validation. |

Each step is committed locally once its checks pass (your standing OK). No push, tag or publish.

## 4. Privacy and data
- **No new Android permission, no new external account, no large download.**
- **No database schema change is planned.** If one turns out to be needed (for example a tool-call log table), it will be additive and I'll ask first.
- **New Privacy Center switches start undecided or off,** except where an existing behaviour is kept for existing installs (D10).
- **Nothing new leaves the device:** intents, related items, logs and personalization all stay local.

## 5. Decisions for the owner
| # | Decision | Recommendation | Alternative |
|---|---|---|---|
| D1 | Backup gaps | **9.9.1 data-safety release first** (inventory, full backups, restore tests) | Fold it into 10.0 dev.1 |
| D2 | Branch | `dev/10.0.0` from 9.9.1 after your 9.9.x validation | Start now from 9.9.0 |
| D3 | Dashboards | **Merge:** Home + Overview (Review), one Knowledge hub, one phone search; old entry points lead to the new place | Keep every page, only draw navigation from the registry |
| D4 | Command center execution | Read-only intents (open, search) **run at once**; everything else stays proposal-first | Everything proposal-first, even opening a page |
| D5 | Intent matching | Fixed rules first; the local model only behind "Abhi's AI may suggest actions" | Rules only |
| D6 | Graph sources without a switch (Windows Study and research, career report) | **Put them behind the existing switches** (Study: the Study cells; research: "Your projects and to-dos"), keeping today's behaviour for existing installs | Leave as is (your own derived data) |
| D7 | App interface in Hindi | **Not in 10.0** (every screen on three platforms; a separate release) | Include it in 10.0 |
| D8 | Plugins / MCP | **Registry and Integrations page for existing connections only;** no third-party plugin loading in 10.0 | Add a first MCP connector |
| D9 | Outbound gate | **Every outbound request through the firewall transport with a purpose** (news, updates, downloads included) | Only the AI and search paths, as today |
| D10 | Phone weather and currency | **New switch; existing installs keep their current choice,** new installs ask | Keep as is (on by default, no switch) |
| D11 | Web backup | **Export and import an encrypted backup file** in the Web app | No Web backup |
| D12 | Name and readiness | 10.0.0; not "production-ready" until physical validation and your approval (the roadmap's rule) | — |

## 6. Risks
- **Navigation changes are visible.** The dashboard merge (D3) changes where you find things. Mitigation: old entry points lead to the new place, What's new explains it, and nothing is removed without a replacement.
- **The outbound gate (D9) could block a download or update if a purpose is missing.** Mitigation: the shared firewall cases, and a Sandbox egress capture.
- **The `app.js` split touches the biggest file.** Mitigation: done last in dev.5, behind the full Web checks.
- **Size:** 10.0 is the largest release so far, six dev steps. Each step ends with all checks and a local commit, so it can stop at any step with a working app.
