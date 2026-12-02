# Abhify.AI 7.3 enhancement program and future roadmap

## Starting point

| Item | Value |
|---|---|
| Date | 2026-11-26 |
| Branch | `release/7.0.0` |
| Starting commit (HEAD) | `f833603` |
| Stable tag | `v7.2.1` → `dd8d754` |
| Commits after the tag | `2826bdf`, `0ddf540`, `bd429f4`, `f833603`: README, docs and images only (no application code) |
| Uncommitted | the 7.3.0-dev.1 consent work and the 7.3.1 privacy fixes |
| Published | 7.2.1 on GitHub (public source + Web demo); Windows and Android packages private |

**Recovering the baseline:** `git checkout v7.2.1` gives the stable code. The release packages are in `release/Abhify.AI-7.2.1/`, and all 15,535 files verify against their checksums.

**Rules for every milestone (owner's permanent rules):**
- independent platforms;
- local-first AI;
- privacy by design;
- no automatic sync (Drive blocked);
- additive migrations;
- no destructive changes;
- hardware-aware models;
- human approval for consequential actions;
- incremental releases;
- 7.2.1 preserved.

## Program

| Version | Milestone | Content | Gate to start | State |
|---|---|---|---|---|
| **7.3.1** | Privacy hardening | Audit (access matrix), fixes PRIV-A1/A2/A3/W1, regression tests, fake-provider payload checks | — | **Done in this milestone** (automated). Owner review |
| 7.3.2 | Unified consent completion | Extended the 7.3.0-dev.1 Privacy Center: `voice.recognition.online` (A4), `backup.cloud.online` and Drive disclosure, `providers.access.online`, multi-provider disclosure (X2), `ChatPromptAssembler` (byte-identical), permission review with provenance | owner approved 2026-11-26 | **Done (automated)**. Owner review and physical checks pending; see `ABHIFY_7_3_2_REPORT.md` |
| 7.3.3 | Memory review | `abhify-memory-1` record (additive), weekly review, edit/delete/retention, source and purpose, access history, Web memory viewer | 7.3.2 acceptance | Designed (architecture §3) |
| 7.3.4 | Local semantic search | Conversations, documents, lessons, stories, knowledge; local embeddings; permission-aware; deletion-consistent | 7.3.3 acceptance | Designed (architecture §4) |
| 7.3 final | Hardening and rc | Full regression, Sandbox, physical validation, release notes | all 7.3.x accepted | — |

## Additional workstreams (scoped; separate approval each)

| Workstream | Scope | Kind | Plan |
|---|---|---|---|
| **7.4 Productivity** | `.ics` import with preview, duplicate detection, edit/delete; Focus Mode (Pomodoro + custom), task-linked sessions, offline history | Implementation (later) | architecture §5.1, `ABHIFY_7_4_PRODUCTIVITY_SPEC.md` |
| **AI App Control** | Proposals, risk levels, permissions, confirmation, audit, rollback | **Design documents only** | architecture §5.2 |
| **Platform reliability** | Owner-controlled signing preparation; opt-in local crash reports (no upload, no telemetry); accessibility register; model benchmarks | Docs now; implementation later | `ABHIFY_AI_SIGNING_PREPARATION.md`, `ABHIFY_AI_ACCESSIBILITY_REGISTER.md`, `ABHIFY_AI_MODEL_BENCHMARK_PLAN.md` |
| **Voice: Piper TTS** | Evaluation: local inference, licences, storage, platform compatibility, benchmarks; opt-in; no cloud | Evaluation | architecture §5.4 |
| **Local plugins** | Allow-listed, minimum permissions, explicit enablement, input validation, audit, sandbox; no shell/filesystem/network free access | Design | architecture §5.5 |
| **Google Drive** | — | **BLOCKED** until the `drive.file` check passes and the owner approves | — |

## Future roadmap (not started in this milestone)

| Version | Theme | Direction (to be specified before any work) |
|---|---|---|
| **7.5 Learning Intelligence** | A study coach that adapts | Mastery model per skill (spaced repetition plus quiz evidence); adaptive lesson depth; weekly learning report; offline lesson packs on all platforms; the accessibility audit and fixes as a release gate |
| **7.6 Research and Knowledge Intelligence** | Trustworthy research on your own material | Built on 7.3.4 semantic search: multi-document synthesis with citations, contradiction detection, source freshness; local research notebooks; optional public web evidence with disclosed queries (as in PRIV-W1) |
| **7.7 Specialised AI Agents** | Narrow helpers that ask before acting | Interview coach, writing assistant, project planner; built on the AI App Control design (proposal → preview → confirm → audit → undo) and local plugins; no consequential action without confirmation |
| **8.0 Multimodal and voice-first** | Talk, show and listen | Offline speech in and out (Whisper-class STT, Piper TTS); image understanding with a local vision model where hardware allows; a voice-first conversation mode; benchmark-driven model choice per device |

## Recommended next implementation milestone

**After 7.3.2:** the owner's review and physical checks (P1–P8 plus the 7.3.2 checks in `ABHIFY_7_3_2_REPORT.md`), then **7.3.3 memory review**, which starts only after approval.

## Status update (2026-11-26, 7.4.0-dev.1)

- **Implemented in 7.4.0-dev.1 on all three platforms** (automated, simulated and Sandbox validation only; physical checks pending):
  - 7.3.3 personal memory management;
  - 7.3.4 local semantic search;
  - 7.4 Calendar (`.ics`) and Focus Mode.
- **Future roadmap per the Abhi master vision** ("Abhi — Personal AI Assistant, powered by Abhify.AI"). This replaces the order in the table above. Each step starts only after the owner approves it, one at a time:

| Version | Theme |
|---|---|
| 7.5 | Intelligence Hub |
| 7.6 | Learning & Career |
| 7.7 | Knowledge & Research (built on 7.3.4 semantic search) |
| 7.8 | Agents (proposal → preview → confirm → audit → undo) |
| 7.9 | Multimodal |
| 8.0 | Personal AI OS |

## Status update (2026-11-27, 7.5.0-dev.1)

- **7.5 Personal Intelligence Hub was implemented in 7.5.0-dev.1** on all three platforms, after the owner approved it. Validation so far is automated, simulated and Sandbox only; physical checks are still pending. Specification: [ABHIFY_7_5_INTELLIGENCE_HUB_SPEC.md](ABHIFY_7_5_INTELLIGENCE_HUB_SPEC.md). Owner decisions D1–D5:
  - Today with Abhi at the top of Home;
  - goal memories in the briefing, gated by consent;
  - local-model narration deferred;
  - habits without reminders;
  - no commit before 7.5.
- **The older "7.5 Quality and trust" proposal** ([ABHIFY_7_5_QUALITY_AND_TRUST_SPEC.md](ABHIFY_7_5_QUALITY_AND_TRUST_SPEC.md): signing preparation, crash reports, accessibility audit) is kept on file. It is not scheduled in the master-vision order and needs its own approval.
- **Next per the master vision:** 7.6 Learning & Career Intelligence. It starts only after the owner approves.

## Status update (2026-11-27, 7.8.0-dev.1)

- **7.6 Learning & Career, 7.7 Knowledge & Research and 7.8 Personal AI Agents** were implemented together in 7.8.0-dev.1, after the owner asked for all three. Specification and decisions: [ABHIFY_7_6_7_8_INTELLIGENCE_SPEC.md](ABHIFY_7_6_7_8_INTELLIGENCE_SPEC.md).
  - My skills and the weekly report.
  - Saved jobs with a skill match (Windows, Web).
  - Research notebooks with cited local briefs.
  - Abhi actions: phrase patterns, preview, confirm, activity log, undo. Off until the user allows them.
- **Validation so far** is automated, simulated and Sandbox only. Physical checks are pending.
- **Next per the master vision:** 7.9 Multimodal. It starts only after the owner approves.

## Status update (2026-11-27, 8.0.0)

- **7.9 Multimodal and 8.0 Personal AI OS were implemented together in 8.0.0**, after the owner asked for both and for a final build. Specification and decisions: [ABHIFY_7_9_8_0_PERSONAL_AI_OS_SPEC.md](ABHIFY_7_9_8_0_PERSONAL_AI_OS_SPEC.md). Report: [ABHIFY_8_0_0_FINAL_REPORT.md](ABHIFY_8_0_0_FINAL_REPORT.md). New features:
  - Ask about an image (Windows, optional local image model);
  - text from an image (Android);
  - voice-first mode;
  - multi-step plans;
  - AI-suggested actions (local model, own permission, off by default);
  - Abhi overview with a monthly review;
  - habit reminders.
- **Version name:** the owner chose `8.0.0`. Validation so far is automated, simulated and Sandbox only. The APK is development-signed and the installer is not signed. Physical checks are pending.
- **Next (each needs owner approval):**
  1. the physical checklist;
  2. local commits;
  3. owner-controlled signing;
  4. follow-ups: Abhi reading goals and jobs in chat, a camera option, Piper voice, local plugins.
