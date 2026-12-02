# Abhify.AI 7.5: Personal Intelligence Hub specification

**Status:** proposal awaiting owner approval. No code is written until the open decisions (section 9) are answered.

**Product line:** Abhi — Your Personal AI Assistant · Powered by Abhify.AI.
**Base:** 7.4.0-dev.1 (uncommitted at the time of writing). **Target build:** 7.5.0-dev.1.
**Rules applied:** extend, never replace; the three platforms stay independent with no sync; local-first; default-deny privacy; additive migrations only; the 7.2.1 stable baseline is preserved.

## 1. What already exists (inventory, 2026-11-27)

| Area | Windows (desktop) | Web (standalone) | Android |
|---|---|---|---|
| Home | `#tab-home` (default tab), `renderHome()` in `app.js`: Today plan, Projects, Briefing card, Suggestions, MCQ streak, news | Same layout, but Plan, Projects and Briefing show "Not available offline" | `HomeTab()` (default): TodayCard with a Briefing button, WeeklyMemoryCard, Suggestions, spaces, projects |
| Briefing | `GET /briefing?kind=now\|morning\|evening\|weekly`: built from records (projects, AI tasks, MCQ, news), no LLM, not stored, no consent check | Not available (only the News "AI briefing") | `intel/Briefing.kt`: built from records (planner, to-dos, SkillGraph, flashcards, AI tasks, news), no LLM; optional daily "ready" notification (`BriefingWorker`) |
| Goals | Memory category "goal"; Study course target | Memory category "goal"; Study course target | Memory categories "Learning goals"/"Career goals"; SQLite `study_plans.goal` |
| Habits | None (activity, MCQ and Study streaks only) | None (quiz and Study streaks) | None (quiz and Study streaks, Study widget) |
| Not yet in any briefing | Calendar, Focus, memories, Study progress | — | Calendar, Focus, memories |

## 2. Goals of 7.5

1. **Home → Hub:** add a "Today with Abhi" section at the top of the existing Home on all three platforms. It shows the agenda (calendar events today), focus minutes, goals in progress and today's habits. All existing Home cards remain, in the same order, below it.
2. **Briefing v2:** extend the existing record-based briefings with new sources (calendar, Focus, goals, habits, Study progress). The Web app gets its first briefing, built from localStorage only.
3. **Goals:** a new, lightweight goal entity with optional milestones, a target date, progress, and read-only links to existing items. Links work the same way as the 7.4 Focus links: Study courses, project to-dos, Windows next actions.
4. **Habits:** a new habit entity with a daily or weekly schedule, check-ins, streaks and a 7/30-day completion rate.

Out of scope: any cloud sync, any online AI, reminders or notifications beyond the existing Android briefing notification, and anything in 7.6–8.0.

## 3. Requirements

### 3.1 Hub (Today with Abhi)

| ID | Requirement | Acceptance |
|---|---|---|
| HUB-001 | Today section on Home with four cards: Agenda (today's events, sorted with the 7.4 `sortKey`), Focus (today and this week from `focus_core.stats`), Goals (up to 3 nearest target dates with progress), Habits (today's due habits with one-tap check-in) | E2E on desktop and Web; Compose test on Android |
| HUB-002 | Cards with no data show one line linking to the feature ("Import a calendar", "Add a goal"); no empty boxes | E2E |
| HUB-003 | Existing Home cards are unchanged in content and order | Existing Home tests pass unmodified |
| HUB-004 | The heading uses the product identity: "Today with Abhi" | Text test |

### 3.2 Briefing v2

| ID | Requirement | Acceptance |
|---|---|---|
| BRF-001 | Existing kinds (now/morning/evening/weekly; Android MORNING/EVENING/WEEKLY/ON_DEMAND) keep every existing section; new sections are appended: Agenda, Focus, Goals, Habits, Study progress | Existing briefing tests pass unmodified; new tests per section |
| BRF-002 | Shared cross-language cases `briefing_v2_cases.json` (Python, JS, Kotlin) so the three platforms produce the same new sections from the same inputs | Case runners on all 3 |
| BRF-003 | Web briefing: a new Briefing card on Web Home built entirely from localStorage/IndexedDB; never calls the backend or the network | E2E with 0 external requests |
| BRF-004 | Memory-derived lines only appear if `assistant.memories.local` is granted (decision D2) | Consent test |
| BRF-005 | Optional local-model narration (decision D3); if added it is off by default, uses only the local engine, and the record-based briefing is always shown first | Test: off by default, no request when off |

### 3.3 Goals

| ID | Requirement | Acceptance |
|---|---|---|
| GOL-001 | Fields: id, title (≤120 chars), why (optional), target_date (optional), milestones [{id, title, done}], links [{kind, ref, label}], status (active/done/archived), created/updated | Schema tests on 3 platforms |
| GOL-002 | Progress = done milestones ÷ milestones; with no milestones, manual 0–100 % | Shared cases |
| GOL-003 | Links are read-only references; a deleted target shows "(removed)" and never breaks the goal | Test |
| GOL-004 | "Promote a goal memory" action: creates a goal from an existing memory of category goal; the memory itself is untouched | Test that the memory is unchanged |
| GOL-005 | Archive and delete; delete asks for confirmation | E2E |

### 3.4 Habits

| ID | Requirement | Acceptance |
|---|---|---|
| HAB-001 | Fields: id, title, schedule (daily, or chosen weekdays, or N times per week), check-ins (local dates), archived | Schema tests |
| HAB-002 | Current streak, best streak, 7-day and 30-day completion, computed in a shared core (`habit_core.py` / `habit-core.js` / `HabitCore.kt`) with shared cases, including the time-zone change and the DST edges | Shared cases on all 3 |
| HAB-003 | One check-in per habit per day; undo today's check-in; past check-ins can be edited for the last 7 days | Test |
| HAB-004 | No guilt mechanics: a missed day shows neutrally; no notifications in 7.5 | Review |

## 4. Storage and migration (additive only)

Separate files, no SQLite schema change, following the owner's 7.3.3 decision (d):

| Platform | Goals | Habits |
|---|---|---|
| Windows | `data/goals.json` | `data/habits.json` |
| Web | localStorage `abhify.goals.v1` | localStorage `abhify.habits.v1` |
| Android | `filesDir/goals.json` | `filesDir/habits.json` |

- Missing files mean empty lists. Writes are atomic: temp file + replace on desktop, `AtomicFile` on Android.
- Corrupt files are renamed to `*.corrupt-<ts>` and never deleted.
- The new files join the backup sets: Windows backup, Android `AppFiles.NAMES`, and the Web export.
- Restore from 7.4 backups (which don't have them) yields empty lists.
- Upgrade from 7.2.1 and 7.4.0-dev.1 is tested in Sandbox.

## 5. Privacy assessment

- All data stays on the device; no new network calls on any platform; no new Android permissions.
- Goals and habits are personal records. In 7.5 the Assistant chat does not read them, so no consent cell applies and none was added. If a later release lets Abhi read them, it will use `assistant.records.local`, the same rule as projects and to-dos.
- Briefing reading memories respects `assistant.memories.local` (BRF-004).
- Data protections, as built: goals and habits are in the Windows and Android backups and are never written to logs. They can be deleted one at a time. Like the 7.4 calendar and Focus files, they are not part of a separate "delete everything" flow.
- Risk register additions: R-25 (habits as health-adjacent data; stays local, excluded from logs), R-26 (Home shows titles on a shared screen; a "hide details" switch is a possible follow-up and was **not** built in 7.5), R-27 (time-zone and clock changes).

## 6. Accessibility

- Every control has a label.
- Check-in buttons announce state ("Read, done today").
- Progress shows as text, not colour alone.
- No overflow at 390 px; Android TalkBack descriptions on cards.

## 7. Tests and gates

- New suites on all three platforms:
  - backend: `test_goals_75.py`, `test_habits_75.py`, `test_briefing_75.py`;
  - JavaScript harnesses;
  - Android: `Hub75Test.kt`.
- Shared case files run on all three.
- Gates:
  - all existing suites green with no test weakened;
  - E2E on desktop and Web;
  - Sandbox upgrade from 7.2.1 and fresh install;
  - benchmarks: briefing build time with 2,000 calendar events, 50 goals and 30 habits × 365 days of check-ins.
- Physical-device validation stays the owner's.

## 8. Deliverables

- 7.5.0-dev.1 Windows installer and portable zip, Web bundle, and debug APK (development certificate).
- CHANGELOG, README, documentation section, and a final report in the 22-section format.

## 9. Owner decisions (2026-11-27)

| ID | Question | Decision |
|---|---|---|
| D1 | Where the Hub goes | A "Today with Abhi" section at the top of the existing Home. No new tab. |
| D2 | Memory lines in the briefing | Yes, gated by `assistant.memories.local` (BRF-004). |
| D3 | Local-model narration | Deferred. BRF-005 is not part of 7.5. |
| D4 | Habit scope | Check-ins and streaks only. No reminders. This is the recommended default; it was not asked separately. |
| D5 | Commit first | No. 7.5 is built on the uncommitted 7.4.0-dev.1 tree. |
