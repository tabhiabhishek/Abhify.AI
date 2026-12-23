# Abhify.AI 9.8.0: release notes

**Built:** 2026-12-23, as a local release in `release/Abhify.AI-9.8.0` (not published).
**Version:** `9.8.0`, Android versionCode `9080099`.
**Previous release:** `9.7.0`, the Agent Workspace (validated by the owner on the phone and the computer on 2026-12-23).

9.8.0 is the release of the approved 9.8 plan, **Learning & Career**. It was built in five steps (dev.1 to dev.5) on the branch `dev/9.8.0`. **Validated by the owner on the phone and the computer on 2026-12-23.**

**Rules kept:**
- Android, Windows and Web stay independent apps; nothing syncs by itself.
- **Nothing new leaves the device.** Reviews, interview questions, the job check and the charts are computed from your own records on the device.
- **One shared rule set:** the review scheduler, the interview question choice, the job gaps and the progress page follow the same rules on all three platforms, pinned by 82 shared test cases.

**Install details:**
- Same Android package (`ai.abhify.android`) and signing key. Installing over 9.7.0 keeps your chats, memories, courses and cards.
- **No database change** (Android v17, Windows v7). New fields are added to the existing Study files (`study.json`, or browser storage on the Web); older files are read as before.
- **Permissions:** unchanged from 9.7.0. No new dependencies and no downloads.

---

## Review with four buttons (Study → Today)
- **Again / Hard / Good / Easy** on flashcards, each showing when the card comes back ("today", "tomorrow", "8 days").
- **Your existing cards keep their due day.** On their next review they continue from their old step.
- **Missed quiz questions keep their timing:** a first miss comes back tomorrow, a repeated miss the same day.
- **Two changes to know:**
  - a brand-new card answered Good now comes back in 1 day (it was 3); Easy gives 3 days;
  - cards are no longer retired after 5 right answers; their gaps keep growing, up to 180 days.
- **One "Due today" list** (it was "Daily revision"): flashcards and missed questions of every course, oldest first, **at most 50 a day**. The rest wait for the next days, and the app says how many.
- **Phone:** Studio deck cards that are due are shown next to it, with "Review Studio decks".
- **Statistics:** reviewed today, last 7 days, remembered % (last 30 days), review streak, and the next 7 days.
- **Reminder, off by default:**
  - Windows: one notice a day while Abhify is open;
  - Web: one notice inside the app while it is open;
  - phone: the existing daily Study reminder, which now also counts Studio deck cards.

## Practice interviews per course (open a course → Interview)
- Practise on the **whole course or one module**, with 4–10 questions.
- **The GenAI course has 61 written interview questions** over all 14 modules (concepts, practical questions and system design), each with a **model answer outline** shown after you answer ("A good answer covers"). Other courses get one question per lesson.
- **Questions you haven't had come first**, spread across the modules, with a behavioural (STAR) question about every fourth question. No AI is needed to start; your answers are scored as before by the model on your device.
- **History per course:** each course lists its interviews with the module and score, and whether scores are going up. The last 20 interviews of each course are kept.

## "What do I still need for this job?"
- **Computer and Web:** Skills & jobs → Jobs → "What do I still need for this job?" (and the Skill match of a saved job).
- **Phone:** Career → Match → "What do I still need? (My skills)", for your saved job descriptions.
- Each skill the job asks for is marked have / developing / not practised from **My skills**. Your résumé is optional and counts for that check only; it is never stored.
- **Every gap links to the module that teaches it** (for example RAG → "RAG pipelines" in the GenAI course; a course you've started comes first):
  - **Learn:** opens that course (it is added to My courses first if you haven't started it);
  - **Practise:** a 4-question practice interview on that module;
  - **Plan:** your day-by-day interview plan, with the job description filled in.

## Learning progress (Study → Progress)
- **Last 12 weeks:** an activity calendar.
- **Courses:** lessons done and percent per course, and lessons finished per week.
- **Reviews:** due today, remembered %, streak, reviews per day and the 30-day forecast.
- **Practice interviews:** the score line for each course, going up, down or steady.
- **Skills:** My skills overall, with a link to the job check.
- Every chart has a text summary for screen readers. Nothing is estimated; everything comes from your own records.

## Fixes
- **Phone Home:** the "Learning progress" card now includes your Study courses, lessons done and Study reviews due.
- **Job check on a phone-width browser:** the gap rows now wrap (found in the browser check before release).

## Known limits
- The Web app has no reminders outside the open app.
- The written question set covers the GenAI course only; other courses use their lessons.
- AI-written question variants per module were left out: the written set starts instantly and needs no model.
