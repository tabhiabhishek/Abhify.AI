# Abhify.AI 10.5–10.9: corrected roadmap

Date: 2026-12-30.
Baseline: 10.4.0-dev.2. This roadmap replaces section 12 of `ABHIFY_10_5_TO_10_9_FEATURE_GAP_AUDIT.md`. The owner
decisions are recorded in `ABHIFY_10_5_TO_10_9_DECISION_REVIEW.md`.

**Status: a plan only.** Nothing in 10.5–10.9 has been started. Each release follows the usual process:

1. a short plan;
2. owner approval;
3. a dev build;
4. Windows Sandbox, browser and emulator checks;
5. owner physical validation on the PC and the phone;
6. the final version.

## Rules for every release (unchanged)

- **Three independent apps.** Android, Windows and Web are separate. There is no sync, no shared backend and no shared
  database. Shared behaviour is shared rules plus shared case files, as today.
- **Local first.** Personal content (memories, chats, files, transcripts, images, résumés, code) is processed by a model
  on the device. It reaches an online model only through the AI Privacy Firewall, and only as the current question.
- **Nothing new without approval.** No new permissions, background services, telemetry, paid APIs, required online
  services or automatic cloud backup. Any new dependency, download or significant migration is raised for approval
  separately.
- **Every new local store goes into the encrypted backups** on its platform, and the backup inventory tests must cover
  it.

## Moved out of 10.5–10.9: already done in 10.4.0-dev.2

These were planned for 10.5–10.8 in the audit. They shipped in 10.4.0-dev.2 (owner Decision 1) and are not repeated.

| Audit item | What 10.4.0-dev.2 did |
|---|---|
| H1 (P0) | Deleted memories and chats are removed from semantic search on disk, whatever the consent setting, and the old index is purged. |
| H2 | Ollama cloud models and an Ollama on another computer are treated as online and go through the firewall. Study, Career MCQs, indexing and image questions refuse them. |
| H3 | Transcript and image text is never sent to an online model. The app explains why and asks first. |
| H4 | Study Discover goes through the outbound check and is logged, with no private content in the log. |
| H5 | Android privacy wording now says what is really sent. The switch itself is kept (retiring it needs approval, audit #3). |
| B1 | Deleting a course removes its Due today questions and interviews, on all three platforms. |
| C3 | Career MCQs with an online model choice use the model on the PC. |
| M2 (part) | The Web app adds only the relevant memories to an answer (not the last 20). Web personal search works in Hindi and other scripts. |
| A2 (part) | `update_item` was removed from the Knowledge agent (audit #6). |
| V2 (part) | Android's HEIC/GIF message is corrected. |
| S3 (part) | Android's Study note now says Study is in backups. |

## Do not rebuild (built and working)

These features are built and working. Later releases only connect new work to them:

- the tutor;
- spaced repetition (SRS) and the Due today queue;
- the knowledge graph;
- memory review;
- mock interviews;
- skill-gap analysis;
- OCR, vision and transcription;
- agent approvals and retries.

## 10.5.0: Study from your own material

| ID | Feature | Platforms | Notes |
|---|---|---|---|
| S1 | **Course from your own files and notes** | Windows, Android; Web for text, Markdown and PDF | The user picks a file or a note. The model on the device writes a course outline from it, using the existing outline validator. The course is labelled as built from the user's material. The source text stays on the device. |
| X1 | Windows Knowledge accepts DOCX, XLSX and PPTX | Windows | Reuses the `chat_files` extractors (needed by S1). |
| S2 | **Adaptive quiz difficulty** | all 3 | One shared rule plus a case file: two right answers in a row step the difficulty up, two misses step it down. `career_mcq` already accepts a difficulty. |
| S3 | Rest of the Study clean-up | all 3 | Keep the last 3 `before-import` copies; documentation. |

**Not in 10.5:** a new tutor, SRS, analytics or plans (they exist); Study sync (against the no-sync rule).

## 10.6.0: Activity timeline and memory quality

| ID | Feature | Platforms | Notes |
|---|---|---|---|
| M1 | **Activity timeline** | all 3 | One local list by day, built from items that already carry dates (the graph's item builders): chats, notes, lessons, tasks, documents. Answered on the device only. |
| M1b | **Weekly work summary** ("what did I work on last week?") | all 3 | Built from the timeline by the model on the device. Never sent online. |
| M2 | Memory relevance | all 3 | The Web part shipped in 10.4.0-dev.2. 10.6 adds a shared case file so the three platforms choose memories the same way, plus a score floor for Windows semantic results. |
| M3 | Related panel on Web and Android; clickable references | Web, Android | |
| M4 | Notebook consent in the graph; a note on what a delete doesn't remove | all 3 | |

**Not in 10.6:** entity extraction (deferred).

## 10.7.0: Career

| ID | Feature | Platforms | Notes |
|---|---|---|---|
| C1 | **Résumé analysis** | Windows, Web | Android's rule-based check is the spec. Results are not stored, and the résumé is never sent online. |
| C2 | **Code review without running code** (owner Decision 3) | all 3 | Details below. |
| C4 | **Light career profile**: target role and level | all 3 | Stored locally and included in backups. Study, Career MCQs and the skill-gap view read it. |
| — | Android parity | Android | The learning path uses saved jobs; career goals in one view. |

Code review (C2) works like this:

- A shipped problem bank per track gives each problem's statement, examples, edge cases and target complexity.
- The model on the device reviews the user's code against a fixed rubric and quotes the code. The existing evidence
  check verifies the feedback.
- Any "trace this example" answer is labelled "AI estimate, not executed".
- Windows also runs a syntax-only check. Code is never executed anywhere, and Pyodide stays declined.

**Not in 10.7:** the portfolio tracker (audit #5). It is recommended for after 10.9, and only if approved.

## 10.8.0: Multimodal follow-ups

| ID | Feature | Platforms | Notes |
|---|---|---|---|
| V1 | **Screenshot to task** | Windows, Android | Uses the existing OCR. Abhi shows the proposed task and the user confirms it (the existing actions preview). No new dependency. |
| V3 | **Questions about a video** | Windows | Asks about an existing transcript. It builds on 10.4.0-dev.2's media rule: transcript text stays on the PC. |
| V2 | Cached GPU probe | Windows | |

**Not without separate approval:** Web OCR, Web or Android vision, image generation, image-embedding search. Each
needs a large download or a new dependency.

## 10.9.0: Agent workspace

| ID | Feature | Platforms | Notes |
|---|---|---|---|
| A1 | **Edit a plan before Start** | all 3 | The user can reorder, remove or change steps. The existing `check_plan` checks the plan again, and the approval gates are unchanged. |
| A4 | Save as "my workflow" | all 3 | Needed by A3. |
| A3 | **Schedule saved workflows through routines** | Windows, Android | Runs only while the app is open. Online steps still ask each time, and approvals wait for the user. No new background service. |
| A2 | Platform-filtered planner | all 3 | |
| A5 | Agent workspace section in the guides | all 3 | |

**Not in 10.9:** a drag-and-drop canvas, user-defined agents, persistent agent memory. No rebuild of approvals,
tool calling or retries.

## Order and dependencies

The releases run in order: 10.5, 10.6, 10.7, 10.8, 10.9.

```
X1 (Knowledge DOCX/XLSX/PPTX) ─► S1 course from your files ─► 10.5
graph item builders (exist) ─► M1 timeline ─► M1b weekly summary ─► 10.6
skills taxonomy (exists) ─► C1 résumé, C2 code review, C4 profile ─► 10.7
OCR + actions preview (exist) ─► V1 screenshot to task; media rule (10.4.0-dev.2) ─► V3 video questions ─► 10.8
check_plan (exists) ─► A1 plan edit ─► A4 my workflows ─► A3 scheduled workflows ─► 10.9
```

**New dependencies, permissions, downloads or SQL migrations: none are needed.** C4 and A4 add small local JSON
stores, and each must go into the encrypted backups.

## Decisions still open

| Decision | Recommendation | Approval needed for |
|---|---|---|
| Audit #3 | Retire the Android "share memories online" switch. | Removing the switch. |
| Audit #5 | Portfolio tracker after 10.9. | Building it. |
| Audit #7 | Android Learn-tab consolidation as a separate UI release. | Scheduling it. |

Audit #8 is closed with no change: `study_sync.py` stays disconnected.
