# Abhify.AI: Roadmap after 8.2.0 (proposal only)

**Status: proposal. Nothing on this page is implemented.**
- Every milestone starts from the 8.2.0 baseline and follows `docs/ABHIFY_DEVELOPMENT_BASELINE.md`.
- Each milestone needs the owner's approval of its scope before work begins.
- It is released one version at a time, with its own release folder and report.

Several 8.3–8.5 items **extend features that already exist** (since 7.5–8.0: Today with Abhi, briefing, goals & habits, skills & jobs, research, Abhi overview). The plan is to deepen and connect them, not to rebuild them.

---

## 8.3: Personal Intelligence Hub

**User value.** One trustworthy daily picture:
- a daily briefing;
- goals and routines;
- contextual suggestions;
- weekly progress.

Each item says where it came from.

**Existing modules to extend.**

| Platform | Modules |
|---|---|
| Windows | `briefing`, `hub.py`, `hub_core`, `os_service`, `companion_ai` |
| Web | `hub-ui.js`, `os-ui.js` |
| Android | `HubCore`, `HubScreens`, `BrainScreens`, `CompanionState` |
| Shared | Overview and monthly review (8.0) |

**Architecture impact.** Additive:
- a weekly-progress section in the existing overview;
- a routines type next to habits, in the same stores (no schema change, JSON side files as in 7.5);
- suggestions keep using local records only.

**Platform notes.**
- **Android:** routines can use the existing WorkManager reminders (`POST_NOTIFICATIONS` is already granted).
- **Windows/Web:** in-app reminders only while open.

**Privacy.** Every source is gated by the existing consent cells. A new cell is needed if suggestions start using chats or memories, and it starts off.

**Dependencies.** None new.

**Risks.**
- Notification fatigue.
- Suggestions that feel intrusive.

Mitigation: everything is off by default, there are rate limits, and each suggestion can be dismissed.

**Tests.** Shared JSON cases for routines and weekly progress across all three platforms; consent-gating tests; reminder scheduling tests.

**Acceptance.**
- The briefing and weekly progress are built from the user's own records, with sources.
- Nothing appears without a consent cell.
- Every suggestion can be dismissed.

**Approval required.** Yes: scope, any new consent cell, and notification behaviour.

## 8.4: Learning and Career Intelligence

**User value.**
- Personal learning paths.
- Interview preparation.
- Skill-gap analysis against saved jobs.
- Project-based learning.
- Career progress over time.

**Existing modules to extend.**

| Platform | Modules |
|---|---|
| Windows | `study_core`, `study_plus`, `skills_core`, `career_intel` |
| Web | `career-ui.js` |
| Android | `StudyService`, `SkillsCore`, `CareerScreens` |
| Shared | Question Bank / MCQs |

**Architecture impact.** Additive:
- path templates built on the existing courses and SRS;
- gap analysis built on the existing skill mastery and job match;
- a career-progress timeline read from existing records.

**Platform notes.** Android Career and Study keep sharing the same screens (by design).

**Privacy.**
- A resume or job description sent online needs the existing sensitive-content consent.
- Analysis runs locally by default.

**Dependencies.** None new. Optionally a larger local model on capable hardware, offered only through the hardware advisor.

**Risks.** Weak advice from small models. Mitigation: clear quality notes and `fact_guard` on resume text.

**Tests.** Path generation and gap scoring cases (shared JSON); resume fact-guard regression.

**Acceptance.**
- Gaps are explained per skill, with the evidence used.
- No invented resume facts.

**Approval required.** Yes: scope and any online use.

## 8.5: Personal Knowledge Graph

**User value.**
- See how conversations, documents, memories, projects and lessons connect.
- Each link is explained ("linked because…").
- Fully under the user's control.

**Existing modules to extend.**
- Knowledge Center and semantic search (7.3.4).
- Unified search.
- Research notebooks.
- Project links.

**Architecture impact.** **Medium.**
- A local link index stored as a side store (Windows: a separate SQLite file; Android: a side file), not the main schema.
- Built from the existing embeddings when semantic search is on, keyword links otherwise.

**Platform notes.**
- **Android:** index size and battery limits (build only while charging, as lesson packs already do).
- **Web:** IndexedDB, with size limits.

**Privacy.** Local only. Links can be removed and the index can be deleted. Memories are excluded while memory is off.

**Dependencies.** None new (existing embeddings).

**Risks.**
- Index growth.
- Wrong links.

Mitigation: size caps; a "hide this link" control; the index can be rebuilt.

**Tests.**
- Link-building cases.
- Removal and rebuild.
- Consent exclusion.
- Migration safety: the side store, with backups.

**Acceptance.**
- Every link shows its reason.
- The user can delete any link or the whole index.
- No change to the main databases.

**Approval required.** Yes. It touches storage (a side store) and needs an architecture review.

## 8.6: Intelligent Automation Hub

**User value.**
- Reusable agents and user-approved workflows.
- Scheduled routines.
- Tool integrations.
- A transparent history with undo.

**Existing modules to extend.**
- AI tasks (Task Runner): workflows and templates.
- Abhi actions: allowlist, preview, confirm, undo, activity log.
- Multi-step plans (8.0).

**Architecture impact.** **Medium.**
- A saved-workflow format on top of Task Runner templates.
- A scheduler using the existing timers (Windows) and WorkManager (Android).
- Every step goes through the actions allowlist.

**Platform notes.** Background limits on Android; Windows only while the app runs; Web only while the tab is open.

**Privacy.** Each workflow lists its data and tools. Scheduled runs never act without the existing permission cells. Every consequential step needs confirmation.

**Dependencies.** Tool integrations beyond local ones (email, calendars online, and so on) are **new external services** and need separate approval.

**Risks.**
- Runaway automation.
- Silent actions.

Mitigation: dry-run previews, a per-run log, undo, and a global off switch.

**Tests.** Workflow validation, scheduler, allowlist enforcement, undo, and "no action without confirmation" tests.

**Acceptance.**
- Every automated action is previewed or pre-approved, logged and undoable where possible.
- Nothing runs while the switch is off.

**Approval required.** Yes: scope, scheduling and every external integration.

## 8.7: Multimodal Personal Assistant

**User value.**
- Better voice.
- Image understanding.
- Audio transcription and understanding.
- Video understanding (short clips).

All on local models that fit the device.

**Existing modules to extend.**

| Area | Modules |
|---|---|
| Voice | Whisper (Windows), Vosk and the system recogniser (Android), TTS |
| Images | `vision.py` (Windows, optional Ollama model), ML Kit OCR (Android) |
| Hardware | The hardware advisor |

**Architecture impact.** Additive per modality, behind capability checks.

**Platform notes.**
- **Windows:** larger local models.
- **Android:** ML Kit and small models only.
- **Web:** WebGPU limits; probably voice only.

**Privacy.**
- Media stays on the device.
- No camera permission unless approved.
- Large model downloads only after an explicit confirmation.

**Dependencies.** **Large model downloads**, which need approval for each model. A new Android permission (camera or recording) needs approval.

**Risks.**
- Device performance and storage.
- Model licences.

Mitigation: the hardware advisor gates everything; licences are checked in the catalogue.

**Tests.** Capability gating, a "no download without confirmation" test, and media-stays-local capture tests.

**Acceptance.** Each modality works offline on supported hardware and is hidden or explained on unsupported hardware.

**Approval required.** Yes: models, downloads and permissions.

## 8.8: Adaptive Personal AI Platform

**User value.**
- Faster, steadier answers.
- The right model for each task and device.
- Visible reliability.

**Existing modules to extend.**
- The hardware advisor and model catalogue.
- `ModelSelector` (Android).
- Performance panels.
- RoutePolicy.
- The `agent.needs_tools` routing.

**Architecture impact.**
- Medium: a local routing policy (task type → model) and context budgeting.
- Local performance history kept on the device only.

**Platform notes.** Each platform keeps its own routing and stats (no sync).

**Privacy.** Performance data stays local; no telemetry.

**Dependencies.** None new.

**Risks.** Surprising model switches. Mitigation: routing is visible in the model chip, the user can override it, and Auto is opt-in per device.

**Tests.** Routing decision cases, context-budget tests, and benchmark harnesses (existing `bench*` scripts).

**Acceptance.**
- Routing choices are explained.
- No quality regression on the benchmark set.
- The user can always pin a model.

**Approval required.** Yes: any change to the default model or routing behaviour.

---

## Cross-cutting items (proposed, independent of the milestones)

- **Production signing:** Android release key and Windows Authenticode certificate. Owner decision; see `docs/SIGNING_GUIDE.md`.
- **CI on GitHub:** run the backend and Android tests on every push.
- **Default user name:** decide whether it stays "Abhi" or becomes something neutral.
- **Optional sidebar regroup on Web:** Abhi / Workspace / System groups. It changes navigation, so it needs approval and test updates.
