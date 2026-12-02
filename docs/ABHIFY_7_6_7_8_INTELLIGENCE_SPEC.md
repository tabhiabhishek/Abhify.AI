# Abhify.AI 7.6–7.8: Learning & Career, Knowledge & Research, Personal AI Agents

**Status:** implemented in 7.8.0-dev.1 (development build), after the owner approved the scope on 2026-11-27.

**Product line:** Abhi — Your Personal AI Assistant · Powered by Abhify.AI.

**Base:** 7.5.0-dev.1 (uncommitted).

**Rules applied:**
- Extend, never replace.
- The three platforms stay independent, with no sync.
- Local-first and default-deny privacy.
- No database schema change: all new data is in separate files.
- The 7.2.1 stable baseline is preserved.

## 1. Owner decisions (2026-11-27)

| ID | Question | Decision |
|---|---|---|
| D1 | What 7.6 adds to Windows and Web (Android already has resumes, saved jobs, job matching and an application tracker) | Saved jobs with an application stage, plus a skill-gap match that reuses the existing shared Study skill rules. Android's career screens are unchanged. |
| D2 | Where 7.7 research evidence may come from | Local only, on every platform. No web evidence. |
| D3 | How 7.8 proposals are made | Fixed phrase patterns on the user's own words. The AI model never proposes or runs an action. |
| D4 | Permission for 7.8 | A new Privacy Center permission, `actions.propose.local`, plus a switch per action type. All are off by default on every platform and every install, including after an upgrade. |

## 2. What already existed (inventory, 2026-11-27)

**Learning:**
- Study, with the same `/learn` feature set on all three platforms: courses, lessons, MCQs, flashcards, the interview plan, STAR stories, mock interviews and resume tailoring.
- Signals for skills were scattered:
  - Study readiness per skill;
  - module mastery;
  - Windows career-MCQ statistics;
  - the Android SkillGraph.

**Career:**
- Android has the full set: resumes, saved jobs, the match engine, resume quality and the application tracker.
- Windows has only career MCQs and resume tailoring.
- The Web app has none.

**Knowledge:**
- Windows has Knowledge documents (Chroma) and 7.3.4 semantic search over chats, memories, lessons, stories and projects.
- Android has the library (BM25 plus vectors), notes and semantic search over chats, memories and notes.
- The Web app has keyword search in the browser.
- No platform had a research workspace.

**Agents:**
- A plan → approve → apply → undo agent exists on Windows and Android, scoped to Projects ("Agent 2.0").
- Android voice actions confirm before a reversible action.
- The AI App Control design (7.3 architecture §5.2) was not implemented.

## 3. 7.6 Learning & Career Intelligence

| ID | Requirement | Where |
|---|---|---|
| LC-001 | **My skills**: one score (0–100) per skill, derived from what is already recorded: Study MCQ answers, career MCQ answers (Windows, Android), lessons done, flashcards learned, and missed questions waiting for review. Nothing new is stored, and building the view writes nothing. | All |
| LC-002 | Score weights: answers 60 (counted fully after 10 answers, as in Study readiness), lessons 30, flashcards 10. A part with no practice is left out and the others are re-weighted. Integer arithmetic, so results are identical on every platform. | All |
| LC-003 | Levels and focus: Needs work (below 40), Developing (40–69), Strong (70 and above). Evidence: low (under 5), medium (under 20), high. "Focus next" lists up to 3 skills that are not yet strong, preferring skills with enough evidence. | All |
| LC-004 | **Weekly learning report**: this week (Monday to today) beside last week. It counts active days, lessons finished, study minutes, practice answers and accuracy, built from dated study events already on record. | All |
| LC-005 | **Saved jobs** (Windows, Web): title, company, stage (saved, applied, interview, offer, rejected, withdrawn), applied date, next step and its date, the job description and notes. The view shows a pipeline count and overdue next steps. | W, Web |
| LC-006 | **Job match**: each skill the job asks for (`study_core.extract_skills`) is shown as "have" (you listed it, or it is Strong in My skills), "weak" (practised but not yet Strong) or "missing". The match percentage is the share of required skills you have. | W, Web |

## 4. 7.7 Knowledge & Research Intelligence

| ID | Requirement |
|---|---|
| KR-001 | **Research notebooks**: a title, a question, up to 30 pinned sources, notes, and one brief. |
| KR-002 | Sources come from the user's own material only, through the existing search on each platform. Each kind stays behind its own permission:<br>• Windows: semantic search plus Knowledge documents;<br>• Android: chats, memories, notes and library documents;<br>• Web: this browser's chats, memories, lessons and stories. |
| KR-003 | The brief is drafted by the **local** model from the pinned sources only:<br>• Windows uses local Ollama; a cloud chat-model choice falls back to the local default, as Study does;<br>• Android and Web use the on-device model.<br>The prompt text is identical on every platform (shared cases). |
| KR-004 | Citation check: every claim sentence (4 or more words) must cite a pinned source, as `[S1]` or `[S1, S2]`. Uncited claims are underlined (marked ⚠ on Android). Citations to sources that don't exist are listed, and so are unused sources. Nothing in the brief is rewritten. |
| KR-005 | Freshness is shown in words ("yesterday", "3 weeks ago"). A source without a date is shown as "date unknown"; dates are never guessed. |
| KR-006 | Removing a source marks the brief "stale", because the numbering changed. The brief is kept until it is drafted again. |

## 5. 7.8 Personal AI Agents ("Abhi actions")

| ID | Requirement |
|---|---|
| AG-001 | **Allowlist:** create a goal, add a daily habit, check off a habit for today, start a focus session, add a calendar event, save a dictated memory, and add a to-do (Android only). |
| AG-002 | **Proposals:** fixed phrase patterns applied to the user's own words in chat. Examples: "add goal … by 2027-03-01", "start focus 25 min on …", "add event … tomorrow at 9:30am for 45 min", "save memory: …". "Remember that …" keeps its existing behaviour and is never an action. |
| AG-003 | **Permission:** nothing is proposed unless both `actions.propose.local` and that action type's switch are on. Both are checked again when the user presses "Do it". |
| AG-004 | **Preview and confirmation:** the chat shows a preview card ("Do it" or "Not now") instead of sending the message to the AI. Nothing happens without explicit approval; on Windows the API requires `approved=true`. |
| AG-005 | **Execution:** each action runs through the feature's own code (goals and habits, the calendar's `.ics` import, Focus, to-dos, memories), so the result is exactly what doing it by hand creates. |
| AG-006 | **Activity log:** action name, status (done, declined, undone, failed), time, and the id of the created item. It never stores titles, text or parameters. It keeps the last 500 entries, and the user can clear it. |
| AG-007 | **Undo:** reverses a done action for 7 days:<br>• deletes the created goal, habit, event, to-do or memory;<br>• removes the check-in;<br>• cancels the focus session if it is still running. |
| AG-008 | The existing project agent (Agent 2.0) and Android voice actions are unchanged. |

## 6. Storage (additive, no schema change)

| Data | Windows | Web | Android |
|---|---|---|---|
| Saved jobs | `data/jobs.json` | `abhify.jobs.v1` | (Android's existing career tables, unchanged) |
| Research notebooks | `data/notebooks.json` | `abhify.notebooks.v1` | `filesDir/notebooks.json` |
| Abhi actions: switches and log | `data/actions.json` | `abhify.actions.v1` | `filesDir/actions.json` |

- Writes are atomic.
- A damaged file is renamed `*.corrupt-<ts>.json` and never deleted.
- The new files join the Windows backup (`BACKUP_INCLUDE`) and Android `AppFiles.NAMES`.

## 7. Privacy assessment

- No new network calls, no online AI, no new Android permissions.
- My skills and the weekly report only read existing records.
- Research search reuses the existing permission cells: `search.semantic.local`, `assistant.memories.local`, `assistant.documents.local` and `assistant.records.local`. Briefs are local only.
- `actions.propose.local` is always undecided, and therefore off, on new and upgraded installs. Each action type also needs its own switch.
- The activity log never holds content.
- Risk register additions:
  - **R-28:** a phrase misread as an action. Mitigation: preview, explicit "Do it", undo.
  - **R-29:** a revoke between proposal and confirmation. Mitigation: the permission and switch are re-checked on "Do it".
  - **R-30:** a brief may still contain claims the sources don't support. Mitigation: the citation check and visible warnings, and the text is never presented as verified.
  - **R-31:** skill scores read as a judgement. Mitigation: the evidence level is shown, and the scores come only from practice.

## 8. Shared rules and tests

**Pure cores** (identical results in Python, JavaScript and Kotlin, checked against shared case files):

| Area | Python | JavaScript | Kotlin | Cases |
|---|---|---|---|---|
| Skills and jobs | `skills_core.py` | `skills-core.js` | `learn/SkillsCore.kt` | `skills_cases.json` |
| Research | `research_core.py` | `research-core.js` | `workspace/ResearchCore.kt` | `research_cases.json` |
| Actions | `actions_core.py` | `actions-core.js` | `agent/ActionsCore.kt` | `actions_cases.json` |

Each case file is generated by its `make_*_cases.py` script, with hand-checked facts asserted first.

**Tests:**
- Backend:
  - `test_intel_78.py`: shared cases, the case files are current, derived and read-only skills, jobs, notebooks with a local-only brief, actions off by default, log without content, undo;
  - `test_intel_js_78.py`: Web rules in three time zones, Web local stores in two, additive wiring, no external URLs;
  - consent tests updated for the new undecided cell.
- Android:
  - `SkillsCore76Test`, `ResearchCore77Test`, `ActionsCore78Test`;
  - `Intel78Test`: stores, off by default, revoke before "Do it", log without content, undo, backups, additive wiring.
- Sandbox: the consent steps expect the new undecided cell.
