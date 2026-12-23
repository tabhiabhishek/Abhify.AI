# Abhify.AI 9.8: Learning & Career, implementation plan

**Status:** **APPROVED by the owner on 2026-12-22 ("approve as recommended")**: every decision D1–D10 as recommended in section 11. **D1 changed by the owner ("begin 9.8", 2026-12-22):** 9.8 starts now, before 9.7.0 is validated. The 9.7.0 release changes were committed locally as `9ae0521` ("9.7.0 built, not yet validated"). The source backup is `D:\Abhify_Backups\source-9.7.0-built-2026-12-22` (944 files, identical to `9ae0521`). Work continues on the local branch `dev/9.8.0` from `9ae0521`. 9.7.0 stays "not yet validated" until the owner checks it. Each dev step is committed locally only with the owner's OK.
**Progress:** dev.1 committed locally (`fa4ea01`); dev.2 committed (`013292c`): four-button review, one capped Due today queue, statistics and the review reminder. dev.3 committed (`166e624`): course and module practice interview. dev.4 committed (`b31ecf4`): the job check (on Android it uses Career's existing saved job descriptions instead of a second list). dev.5 part 1 done in source (not committed, not built): the Learning progress page on all three platforms; remaining: Speed check, Windows perf comparison and the 9.8.0 build (needs the owner's OK). dev.1 was: the shared rules (review scheduler with migration, Due today queue, forecast, statistics, job-gap → module, dashboard series; 62 shared cases) and the Android Home learning-card fix.
**Date:** 2026-12-22
**Asked for by the owner (2026-12-22):**
- spaced-repetition review;
- a practice-interview mode for the GenAI course;
- a "what do I still need to learn for this job" check against a job description you paste;
- a progress dashboard.

**Scope:** 9.8 only. 9.9 (Multimodal 2.0) and 10.0 (Personal AI OS) come after it, each with its own audit and plan.

---

## 1. Baseline

| Item | State on 2026-12-22 |
|---|---|
| Latest release | `release/Abhify.AI-9.7.0` (versionCode 9070099), **built, all automated checks passed, not yet validated by the owner** |
| Last validated release | `release/Abhify.AI-9.6.0` (owner, 2026-12-22) |
| Git | `dev/9.7.0`, last commit `d887bec` (9.7.0-dev.5). The release edits (version, What's new, docs) are uncommitted until validation. |
| Schemas | Android ChatDb v17, Windows database v7 (unchanged since 9.6.0) |

**Recommendation (D1):** validate 9.7.0 first, commit it, then start 9.8 on a new local branch `dev/9.8.0` from that commit. Every release so far has been built on a validated one.

---

## 2. What exists today (audit, all three platforms)

A lot of 9.8 already exists in parts, but the parts don't connect.

### 2.1 Review (spaced repetition)
- **Study course flashcards and missed quiz questions** (all three platforms):
  - Scheduling uses a fixed ladder of 1, 3, 7, 14 and 30 days with two grades ("Not yet" / "I remembered"). A miss sends the card back to day 1. After 5 right answers the card is retired. There is no ease and no per-card statistics.
  - The rule is shared: `study_core.next_review`, `study-core.js nextReview` and `StudyCore.nextReview`, pinned by `study_cases.json`.
  - Cards are stored in `study.json` (Windows, Android) or in browser storage (Web).
  - There are daily and weekly revision buttons. A per-course schedule adds a revision day every 7th day.
- **Android Studio decks** (separate SQLite tables) already use a real SM-2 scheduler (`learn/Srs.kt`: Again/Hard/Good/Easy, ease 1.3–3.0). They have their own queue and count, and are invisible to Study.
- **Reminders:**
  - Android has a daily Study reminder, off by default. It counts Study items only, not the decks.
  - Windows and the Web have none for reviews.
- **No review statistics:** no retention, no reviews per day, no forecast.

### 2.2 Practice interviews
- **Mock interviews exist on all three platforms:**
  - Technical questions alternate with behavioural (STAR) ones.
  - The local model scores relevance, depth and structure (1–5), and quotes that aren't in your answer are removed.
  - There is a timer, and you can answer by voice.
  - The last 20 sessions are kept.
- **But a mock is never tied to a course.** Its questions come from an interview plan's gaps or from your weakest quiz skills. You can't say "interview me on the Generative & Agentic AI Engineer course (14 modules)" or on one module (for example `genai-apps`, with its system-design lesson).
- **Separate interview pieces:** Career interview practice (Android, with job-description topics), the Question Bank, Career quizzes (Windows only) and STAR stories with coaching.

### 2.3 "What do I still need for this job?"
- There are **two separate flows**:
  - **Study → Interview plan:** compares the job description with your **résumé text**, then makes a day plan. Each gap has a Study button that opens the **first** course whose module lists the skill, so a GenAI skill such as "RAG" can land in the general AI/ML course instead of the GenAI course.
  - **Skills & jobs (Windows, Web):** saved jobs matched against **My skills**, with a learning path of skill names only and one general "Open Study" button.
- **On Android**, the My skills job match (`SkillsCore.jobMatch`) exists but is **never called** from the app. The learning path is computed with no jobs, and there is no saved-jobs list.
- **On every platform:** no gap opens the right lesson.

### 2.4 Progress
- **Per-course dashboard:** progress, lessons, score, time, streak, items to revise, module mastery and history.
- **Elsewhere:** My skills (this week vs last), Study Today (readiness ring, streak), and the Abhi overview (last 30 days vs the 30 before).
- **No charts anywhere** (only progress bars and rings), no trend beyond 2 weeks, no review or mock-score history, and no single view across courses.
- **Bug (Android):** the Home "Learning progress" card never receives your Study course progress (`HomeLayout.learningLine` is called without `coursesStarted`/`lessonsDone`), so Study courses are missing from it.

### 2.5 Risks
- **Changing the review rule changes when existing cards come due.** Existing schedules must be kept exactly and change only as you review (migration).
- **Grading by the model on a 1.5B phone model is approximate.** It is shown as guidance, and every quote is checked against your answer, as today.
- **Charts** need no library: plain SVG on Windows/Web and Compose Canvas on Android. No new dependency.

---

## 3. Design

### 3.1 One review scheduler (shared, all platforms)
- **Grades:** four buttons (Again, Hard, Good, Easy) with an ease per card, the same rules as Android's `Srs` (ease 1.3–3.0, at most 180 days).
- **Shared rule:** moved into the shared Study core (Python, JS, Kotlin, pinned by new shared cases). The same rule covers missed quiz questions.
- **Migration (no data loss):** an existing card keeps its due day. On its next review it starts from an interval that matches its old step (for example step 3 → 7 days) and ease 2.5. The two-button answer stays possible: "Not yet" means Again, "I remembered" means Good.
- **One "Due today" queue** across all courses:
  - with a catch-up cap, so you aren't flooded after a break (owner can choose, D4);
  - on Android, also counting the Studio decks (they keep their own tables).
- **Review log:** day, grade, interval, kept in `study.json`, at most 5,000 entries. It feeds the statistics and the dashboard.
- **Reminders (off by default):**
  - Android: the existing daily Study reminder also counts the decks.
  - Windows: one desktop notice a day, using the existing reminder service.
  - Web: an in-app badge only.

### 3.2 Course practice interview (GenAI first)
- **Where:** each course gets **Practice interview**, either for the whole course or for one module.
- **Questions:**
  - from a written question set for the GenAI course (about 60 questions, by module, incl. system design and LLMOps) plus AI-written variants from that module's lessons;
  - behavioural questions from the course's competencies, as today.
- **Grading:** as today, by the device's model with checked quotes.
- **New:**
  - a model answer outline per written question, shown after you answer;
  - the history is kept per course and module.
- **Voice answers:** as today (the computer transcribes on itself; the phone uses its recognizer setting; the Web asks first).

### 3.3 "What do I still need for this job?" (one check)
- **The check:** paste a job description; the skills are extracted. Each skill is checked against **My skills** (your practice and scores) and, optionally, your résumé, and marked have, weak or missing.
- **Where each gap leads:** the course module that teaches it best, preferring the course you've already started and the more specific course (GenAI skills go to the GenAI course). That decision is a new shared rule with shared cases.
- **What each gap offers:**
  - **Learn:** opens that module.
  - **Practise:** a practice interview on that module.
  - **Plan:** today's day plan, unchanged.
- **Saving:** a job can be saved (Android gets the saved-jobs list Windows and the Web have).
- **Where it lives:** Skills & jobs, with a shortcut from Study.

### 3.4 Progress dashboard (one page)
- **Learning progress page:**
  - courses, with percent done and module mastery;
  - reviews, with due, done, retention and a 30-day forecast;
  - practice interviews, with a score trend per course;
  - skills;
  - a 12-week activity calendar.
- **Simple charts, no new library:**
  - bars for reviews per day and lessons per week;
  - a line for mock scores;
  - a calendar heat map.
  - Each chart has a text summary for screen readers.
- **Data:** all from your own records on the device; nothing is sent.
- **Home:** the "Learning progress" card shows Study course progress (bug fixed) and the reviews due.

---

## 4. Step by step
- **9.8.0-dev.1, shared rules and fixes:**
  - the review scheduler with migration and the review log;
  - the job-gap-to-module rule;
  - the dashboard series (per day and week);
  - shared cases;
  - the Android Home card fix.
- **9.8.0-dev.2, review:** four buttons, one Due today queue, the catch-up cap, statistics and reminders on all three platforms.
- **9.8.0-dev.3, practice interview:** per course and module, the GenAI question set with answer outlines, and history.
- **9.8.0-dev.4, job check:** one flow with My skills, gaps linked to modules (Learn / Practise / Plan), and saved jobs on Android.
- **9.8.0-dev.5, dashboard and release:**
  - the Learning progress page with charts on all three platforms;
  - Speed check and Windows perf comparison;
  - then 9.8.0, with its release folder and readiness document.
  - Stop before 9.9.

## 5. Platform notes
- **Android:**
  - new code in new files; `AppViewModel` gains entry points only;
  - no new permission (the reminder already exists);
  - charts drawn with Compose Canvas.
- **Windows:** new routes under `/learn/*` and `/career/*` (added to the service worker's network-only list); notices through the existing reminder service.
- **Web:**
  - the same rules in browser storage, with the in-browser model for grading;
  - no reminders outside the open app.

## 6. Data model changes
- **No database change** (Android v17, Windows v7).
- **Additive fields in `study.json` and browser storage:**
  - card `ease` and `interval`;
  - `review_log`;
  - per-course mock history;
  - Android `jobs.json`.
- A damaged file is kept aside, never overwritten (the 9.7 rule).

## 7. Privacy impact
- **Nothing new leaves the device.** Grading, extraction and charts are local.
- **Job descriptions and résumés** stay on the device, as today.
- **Personal context in practice interviews** stays behind the existing per-course opt-in (`study.memories.local`, `study.projects.local`).
- **Web voice answers** still use the browser's recognizer only after a confirmation (unchanged; see D8).

## 8. Performance impact
- **Review statistics and charts** are computed from small JSON files, with the log capped at 5,000 entries.
- **Target:** the dashboard opens in under 300 ms on the phone, measured on the device.
- **Practice interview:** written questions need no model call.
- **The chat path is unchanged.**

## 9. Testing
- **Shared cases** for the scheduler, migration, the job-gap-to-module rule and the dashboard series (Python, JS, Kotlin).
- **Per-platform tests:** Node runs of the Web modules, Android unit and screen tests, and Windows route tests.
- **Release checks** as in 9.7, plus a Web dashboard check in headless Chrome.
- **Speed check** on the phone and the Windows perf comparison.
- **Real data:** tests use temporary folders only.

## 10. Rollback
- Installing 9.7.0 back over 9.8.0 works: the new JSON fields are ignored by older builds, and existing due days are kept.
- Source: the 9.7.0 commit and a source backup made before 9.8 starts.

## 11. Decisions for the owner
| # | Decision | Recommended | Alternative |
|---|---|---|---|
| D1 | When 9.8 starts | After 9.7.0 is validated on the phone and the computer; branch `dev/9.8.0` from that commit | Start now from the unvalidated 9.7.0 |
| D2 | Review rule | One four-button scheduler (Again/Hard/Good/Easy, SM-2-like) for Study cards and missed questions, existing due days kept | Keep the 1/3/7/14/30 ladder and add statistics only |
| D3 | Android Studio decks | Shown in the same Due today count and reminder; their own tables stay | Keep them separate |
| D4 | Catch-up after a break | At most 50 reviews a day; the rest move to the next days and the dashboard says so | No cap |
| D5 | GenAI interview questions | A written set of about 60 (with answer outlines), plus AI variants from the module's lessons | AI-written questions only |
| D6 | Job check against | My skills (your practice) first, résumé optional | Résumé text only (as Study's plan does today) |
| D7 | Charts | Simple built-in SVG (Windows/Web) and Compose Canvas (Android), no new library | A chart library (a new dependency) |
| D8 | Web voice answers (browser recognizer, may go online) | Keep as today (asks each time) | Add a Privacy Center switch for it |
| D9 | Reminders | Off by default on every platform; once a day | On by default |
| D10 | Name | 9.8.0 | — |
