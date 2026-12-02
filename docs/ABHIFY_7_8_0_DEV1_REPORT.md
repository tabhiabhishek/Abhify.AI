# Abhify.AI 7.8.0-dev.1 report: Learning & Career, Knowledge & Research, Abhi actions

| | |
|---|---|
| **Build** | 7.8.0-dev.1 (development build). Android versionCode 7080001; SHELL_REV `ui78.0` |
| **Date** | 2026-11-27 |
| **Contains** | 7.6 Learning & Career Intelligence, 7.7 Knowledge & Research Intelligence, 7.8 Personal AI Agents, on top of 7.5.0-dev.1 |
| **Specification** | [ABHIFY_7_6_7_8_INTELLIGENCE_SPEC.md](ABHIFY_7_6_7_8_INTELLIGENCE_SPEC.md) |
| **Validation** | Automated, simulated and Windows Sandbox only. **No physical-device validation.** |
| **Git** | Nothing committed, tagged or pushed. |

## 1. Executive summary

The owner asked for 7.6, 7.7 and 7.8 in one go, followed by a final test and a build. All three phases are built on Windows, Web and Android.

- **Scope decisions.** The four scope decisions were asked first, and the owner chose the recommended option each time:
  - saved jobs with a skill match on Windows and Web;
  - research evidence from local sources only;
  - actions proposed only by phrase patterns;
  - a new permission plus a switch per action type, all off by default.
- **Additive only.** Every change adds to what exists. No database schema changed, no Android permission was added, there are no new network calls, and no existing feature, route, screen or test was removed.
- **Test results:**
  - backend: 1,129 passed, 0 failed, 3 skipped (the same 3 skips as before);
  - Android: 654 run, 0 failed, 4 skipped; lint 0 errors;
  - browser end-to-end: desktop and Web pass, with 0 JavaScript errors and 0 external requests;
  - Sandbox: upgrade from 7.2.1 passed 40/40; fresh install passed 33/33.
- **Packages:** `release/Abhify.AI-7.8.0-dev.1/`.

## 2. Implemented features

**7.6 My skills (all platforms).**
- **What it shows.** One score from 0 to 100 per skill, derived from practice already recorded:
  - Study answers;
  - career practice answers (Windows, Android);
  - lessons done;
  - flashcards learned;
  - missed questions waiting for review.
- **How it's scored.** Answers count 60% (fully after 10 answers, as in Study readiness), lessons 30% and flashcards 10%. A part with no practice is left out.
- **Levels.** Strong, Developing or Needs work, each with how much evidence it rests on. "Focus next" names up to 3 skills.
- **Read-only.** Nothing is stored, and building the view writes nothing.

**7.6 Weekly learning report (all platforms).**
- This week (Monday to today) beside last week: active days, lessons finished, study minutes, practice answers and accuracy.

**7.6 Saved jobs and job match (Windows, Web).**
- **Jobs.** A job description with its stage (saved, applied, interview, offer, rejected, withdrawn), applied date, next step and its date, and notes. The page shows a pipeline count and overdue next steps.
- **Match.** Each skill the job asks for is marked:
  - "have": you listed it, or it is Strong in My skills;
  - "weak": practised, but not yet Strong;
  - "missing": no practice recorded.

  It uses the same skill rules as the Study interview plan.
- **Android** keeps its existing Career screens unchanged.

**7.7 Research notebooks (all platforms).**
- **Notebook.** A question, up to 30 sources pinned from your own material, your notes, and a brief.
- **Brief.** The local model drafts it from the pinned sources only, and every claim must cite one, like `[S1]`.
  - Uncited claims and citations to sources that don't exist are shown. Nothing is rewritten.
  - Each source shows how old it is, in words.
  - Removing a source marks the brief as out of date.

**7.8 Abhi actions (all platforms).**
- **How it works.** When your own words match a fixed pattern, chat shows a preview card with "Do it" and "Not now" instead of sending the message to the AI.
- **Actions.**
  - Create a goal.
  - Add a habit.
  - Check off a habit.
  - Start a focus session.
  - Add a calendar event.
  - Save a dictated memory.
  - Add a to-do (Android only).
- **Permission.** Needs the new Privacy Center permission and that action type's switch. All are off by default.
- **Undo.** Every action can be undone for 7 days.
- **Activity log.** Records the action, status and time only, never content.

**Navigation (additive).**
- Windows/Web: sidebar Skills & jobs, Research and Abhi actions after Goals; Ctrl+K entries.
- Android: More → My skills, Research, Abhi actions, after Goals & habits.

## 3. Architecture changes

All of these are additions inside the approved scope. No existing component was redesigned.

- **Three shared pure cores.** Identical results in three languages, checked against shared case files generated with hand-checked asserts:

  | Area | Python | JavaScript | Kotlin | Cases |
  |---|---|---|---|---|
  | Skills and jobs | `skills_core.py` | `skills-core.js` | `learn/SkillsCore.kt` | `skills_cases.json` |
  | Research | `research_core.py` | `research-core.js` | `workspace/ResearchCore.kt` | `research_cases.json` |
  | Actions | `actions_core.py` | `actions-core.js` | `agent/ActionsCore.kt` | `actions_cases.json` |

- **Windows:** `career_intel.py`, `research.py` and `actions.py`, plus 24 routes under `/career/*` (new paths), `/research/*` and `/actions/*`.
- **Web and desktop:** `career-ui.js`, `research-ui.js` and `actions-ui.js`, each with a local store for the Web app.
- **Android:**
  - `workspace/ResearchStore.kt` and `agent/ActionsStore.kt`;
  - `ui/IntelScreens78.kt`;
  - `StudyService.skillInputs()` and `skillEvents()`, which are read-only.
- **Consent:** one new cell, `actions.propose.local` (Windows, Android, Web), always undecided at first. This extends the existing consent system the same way `search.semantic.local` did in 7.3.4.
- **Chat hook:** one early-return hook in each chat path:
  - desktop/Web `sendChat`, after the user message is shown;
  - Android `send`, before the identity answer.

  It does nothing unless the permission is granted.
- **Calendar events from actions:** they go through the existing `.ics` import, as a one-event calendar in floating local time. They are stored exactly like imported events.

## 4. Windows results

- Backend suite: 1,129 passed, 0 failed, 3 skipped.
- New tests in `test_intel_78.py` (10):
  - the shared cases, and that the case files are current;
  - My skills is derived and writes nothing;
  - the jobs API;
  - notebooks, where a cloud model choice falls back to the local default;
  - actions are off by default and need both the permission and the switch;
  - a revoke before "Do it" is refused;
  - the log holds no content, and undo works for all 6 actions;
  - the chat hook and Agent 2.0 are unchanged.
- **Real local model:** qwen2.5 on this PC drafted a two-source brief in 17 s. Every claim was cited, and the check passed.
- **Research search:** semantic search found a project in 3 s on the first call (embedding model warm-up) and 0.1 s afterwards.

## 5. Android results

- 654 tests run, 0 failures, 4 skipped (the same opt-in skips as before). Lint: 0 errors.
- **New tests:**
  - `SkillsCore76Test` (5), `ResearchCore77Test` (4) and `ActionsCore78Test` (2), against the shared cases;
  - `Intel78Test` (5): notebooks and corrupt files; actions off by default; both switches needed; a revoke before "Do it"; all 7 actions logged without content and undone; decline and fail paths; backups; additive wiring.
- **APK:** the same 10 permissions as 7.5, and the same development certificate.

## 6. Web results

- **JavaScript rule harnesses:** skills 32/32, research 28/28 and actions 52/52, in three time zones.
- **Web local-store harness:** 36/36 in two time zones, with no backend or network calls.
- **Browser end-to-end on the standalone Web build:**
  - My skills from this browser's Study data;
  - jobs with match and stage change;
  - search stays off until its permission is granted, then finds a lesson; pin and unpin;
  - actions: off, then the preview card, Do it, the goal created, Undo, and the goal removed.
- 0 JavaScript errors and 0 external requests.

## 7. Database changes

**None.** Windows SQLite stays v7, Android ChatDb v17, Web IndexedDB v1.

New separate files:

| Platform | Files |
|---|---|
| Windows | `data/jobs.json`, `data/notebooks.json`, `data/actions.json` |
| Web | `abhify.jobs.v1`, `abhify.notebooks.v1`, `abhify.actions.v1` |
| Android | `notebooks.json`, `actions.json` |

## 8. Migration and recovery results

- **Sandbox upgrade from 7.2.1: 40/40 passed** (installer `1ad537ca…`), installed in 40 s:
  - the memory was kept;
  - the consent upgrade left exactly `search.semantic.local` and `actions.propose.local` undecided;
  - the new step `intel_jobs_research_actions` passed: 2 required skills, 1 pin, actions off;
  - the backup contains `jobs.json`, `notebooks.json` and `actions.json`;
  - uninstall keeps the data, and a reinstall preserves memories.
- **Sandbox fresh install: 33/33 passed**, installed in 26 s. A new install asks about `assistant.memories.local`, `providers.access.online`, `search.semantic.local` and `actions.propose.local`. The new 7.6–7.8 step and the backup step passed.
- **Damaged files:** a damaged `jobs.json`, `notebooks.json` or `actions.json` is kept aside as `*.corrupt-<ts>.json` and the feature starts empty. This is tested on Windows and Android.

## 9. Privacy and security findings

- No new network calls, no online AI, no new Android permissions. A scan of the six new frontend files found no external URLs.
- **Research search** reuses the existing permissions: `search.semantic.local`, plus the memories, documents and records cells for each kind. Briefs are local only.
- **Abhi actions:**
  - Nothing is proposed without `actions.propose.local` and the type's switch, and both are checked again on "Do it".
  - The log stores no content; a test checks that the titles and texts never appear in the file.
  - "Remember that …" is never an action.
  - The AI model never proposes or runs an action.
- **Risk register:** R-28 to R-31 added (misread phrase, revoke before "Do it", unsupported brief claims, skill scores read as a judgement).

## 10. Test counts

| Suite | Result |
|---|---|
| Backend (pytest) | 1,129 passed, 0 failed, 3 skipped |
| Android JVM tests | 654 run, 0 failed, 4 skipped |
| Android lint | 0 errors |
| JS rule harnesses | skills 32, research 28, actions 52 (×3 time zones), all passed |
| Web local stores | 36/36 (×2 time zones) |
| Browser E2E (desktop + Web) | All checks passed; 0 JS errors; 0 external requests; 0 unlabelled controls; no overflow at 390 px |
| Sandbox upgrade from 7.2.1 | 40/40 |
| Sandbox fresh install | 33/33 |

## 11. Failed or skipped tests

- **Skips:** the 3 backend and 4 Android skips are the same opt-in skips as in every 7.x build.
- **Fixed during this cycle:**
  - The API-docs guard needed the bare `/actions` prefix in the documentation; it was added.
  - An Android icon test required every menu glyph to have a vector icon. The Research and Abhi actions rows now reuse existing icons (🔍, ✨); no new drawables were added.
  - My own job-match test expected Python to be "have" with no lessons done. The real score is 67 ("Developing") because lessons count 30%. The test was corrected; the code is right.
  - One run of the packaging test failed only because it read the staging folder while the installer build was still writing it. It passes alone (19/19) and in the final full run.
- **Updated expectations, never weakened:**
  - The consent "undecided" lists (backend, JS, Android, Sandbox script) now include the new cell.
  - The two Android tests that pin the exact route list now pin the new exact list.

## 12. Performance benchmarks

Very large inputs; median of 5. These were measured while the other test runs were active, so they are upper bounds. Python and JS gave identical output in every row.

| Operation | Python | JS |
|---|---|---|
| My skills (133 taxonomy skills + 300 career topics) | 345 ms | 45 ms |
| Weekly report (20,000 events) | 3.7 ms | 0.7 ms |
| Job match (20,000-character description) | 412 ms | 74 ms |
| Citation check (150 sentences) | 0.7 ms | 0.3 ms |
| 1,000 phrases parsed | 9.5 ms | 6.1 ms |

## 13. Accessibility results

- Every control in the three new sheets has a label: 0 unlabelled, on desktop and Web.
- Progress bars carry a value and a label. Match chips include screen-reader text (have, still developing, missing).
- No overflow at 390 px, in dark mode (desktop) and light mode (Web).
- Android: switches, Remove, Pin and Undo buttons have content descriptions, and progress bars announce "N out of 100".

## 14. Physical-device validation

**Not performed.** No phone or second PC was available to me. Checklist:

| # | Device | Check |
|---|---|---|
| J1 | Laptop | Install over 7.5.0-dev.1 or 7.2.1. Data is kept. The sidebar shows Skills & jobs, Research and Abhi actions after Goals. |
| J2 | Laptop | Skills & jobs → My skills lists skills from your real Study and career practice. "This week" matches what you did. |
| J3 | Laptop | Save a real job description. The skill match looks right. Change the stage and set a next-step date. |
| J4 | Laptop | Research: turn on search in the Privacy Center, pin 2–3 sources, draft a brief with your local model. Check the citations against the sources. |
| J5 | Laptop | Abhi actions: with everything off, "add goal X" goes to the AI as before. Turn on the permission and the goal switch: "add goal X" shows a preview. Do it, then Undo. |
| J6 | Laptop | Create a backup. It contains `jobs.json`, `notebooks.json` and `actions.json`. |
| J7 | Phone | Install the APK over 7.5.0-dev.1 (same certificate). Data is kept. More shows My skills, Research and Abhi actions. |
| J8 | Phone | My skills and This week show your Study and career practice. |
| J9 | Phone | Research: pin a note, a document passage and a memory; draft with the on-device model. |
| J10 | Phone | Abhi actions: allow, then "add to-do buy milk due tomorrow" → Do it → the to-do is in the project; Undo removes it. TalkBack reads the switches. |
| J11 | Browser (Web app) | Skills, jobs, notebooks and actions work offline after one load. |
| J12 | All | The 7.5 checks H1–H11 and the 7.4 checks are still pending. |

## 15. Package paths

`release/Abhify.AI-7.8.0-dev.1/`:

| Path | Contents |
|---|---|
| `android/Abhify.AI-7.8.0-dev.1-debug.apk` | Android APK |
| `windows/installer/Abhify.AI-7.8.0-dev.1-Setup.exe` | Installer, plus `INSTALL.html` and `RELEASE_NOTES.md` |
| `windows/portable/Abhify.AI-7.8.0-dev.1-Portable.zip` | Portable zip, plus the unpacked folder |
| `web/standalone/` | Web app, 53 files |
| `manifests/release-manifest.json` | Release manifest |
| `docs/` | Documentation |

Each part has its own `SHA256SUMS.txt`.

## 16. File sizes and SHA-256

| Artifact | Bytes | SHA-256 |
|---|---|---|
| APK (7.8.0-dev.1 / 7080001) | 84,611,574 | `8371100fedfa60e2272851a391955a044a6ddfe94aeb52eb93e5cd681c010d52` |
| Windows installer | 128,522,189 | `1ad537ca717e77109bfa0f2e3b5a0095e00d97381eefc20905c5e89651530296` |
| Portable zip (15,517 files) | see `windows/SHA256SUMS.txt` | `ed4bea7e8003bcb67d3b0e19ac0627b3ce0f1f71f9735822b1311503a13ddce0` |

The installer was built with plain `build.py`, from `requirements.lock`. Its staging contains `av` 18.1.1. It was not built from the development environment.

## 17. Signing status

- **APK:** development (debug) certificate `1d2d1fdb…6246f`, the same as every 7.x build, so it upgrades in place. Verified with `apksigner`. Not production-signed.
- **Installer:** not Authenticode-signed.

## 18. Known issues

- **Skill names.** My skills groups career practice by the taxonomy skills its topic names. A topic that names none appears under its own name, so free-text topics may show as separate "skills".
- **Dates in the weekly report.** Study quiz answers have no stored date, so they count as active days but not as dated answers in the weekly report.
- **Research search quality differs by platform.**
  - Web search matches words only, because the browser has no embedding model.
  - Android search matches words over chats, memories, notes and documents.
  - Windows uses semantic search when the embedding model is available.
- **Brief quality** depends on the local model. Citations are checked, but whether a claim is really true is not.
- **Proposal timing.** A proposal expires after 15 minutes. Windows keeps pending proposals in memory only, so they are lost on restart; the activity log is kept.
- **Calendar actions** create events in floating local time, which is the same as manual entry in the device's time zone.
- **No "hide details" switch** for Home yet. This is carried over from 7.5 (R-26).

## 19. Deferred features

- Habit reminders, from 7.5.
- Abhi reading goals, habits, jobs or notebooks in chat.
- Web evidence in research (the owner chose local only).
- Local-AI suggestions for actions (the owner chose phrases only).
- Porting Android's resume quality and match engine to Windows and Web.
- 7.9 Multimodal and 8.0. Each needs its own approval.

## 20. Stable-baseline protection

- 7.2.1 is untouched. The Sandbox upgrade test installs the real 7.2.1 installer first.
- All earlier release folders are kept: 7.3.2, 7.4, 7.5 and 7.5-build1-SUPERSEDED.
- No data, model, backup, keystore or release was deleted or overwritten.

## 21. Git state

- Branch `release/7.0.0` @ `f833603`. The 7.3.x–7.8 work is uncommitted.
- Nothing was committed, tagged, pushed or published.

## 22. Recommended next steps

1. Run the physical checklist J1–J12, together with the pending 7.5 and 7.4 checks.
2. Approve local commits of 7.3.x–7.8 in reviewable groups. Pushing would be a separate approval.
3. Decide on the follow-ups in §19.
4. Approve scoping 7.9 Multimodal.
