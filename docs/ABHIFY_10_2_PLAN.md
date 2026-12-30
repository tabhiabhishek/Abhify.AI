# Abhify.AI 10.2: speed, voice, assistant, courses and UI/UX (plan)

**Date:** 2026-12-28 · **Branch:** `dev/10.2.0` in `D:\Abhify.AI-10.2`, made from `dev/10.1.0` at `7df8d06` (10.1.0-dev.2, committed locally with the owner's approval; not pushed). **No commit, tag, push or publish without the owner's approval.**

**What the owner asked for (2026-12-28):**
1. Switching between pages on desktop and Web takes time.
2. The desktop doesn't hear the owner's voice as accurately as the phone.
3. The Android assistant doesn't follow what it is told. The owner picked three symptoms: it does the wrong action, mishears voice commands, and ignores saved instructions.
4. The 13 courses from the owner's screenshot must show up in Study on Android and Windows.
5. UI/UX items 8–13: skeleton loaders, optimistic UI where safe, preventing layout shifts, responsive layouts, empty states, and smooth page transitions (with reduced-motion support).

**Decisions (AskUserQuestion, 2026-12-28):**
- Commit 10.1 locally first and build 10.2 on a new branch.
- Show the courses as 13 separate courses, with progress kept.
- Desktop voice: offer the bigger model and tune recognition.
- Android assistant: fix the three symptoms above.

**Unchanged:**
- no new Android permission;
- no new dependency;
- no database schema change (Windows v7, Android v17);
- no network service;
- no telemetry;
- the privacy firewall rules.

## A. Study: the 13 courses (all three platforms)
**What was wrong:** the 13 courses exist, but only as modules inside one ready-made course, "AI Agents in Practice" (track `agents`). So they never appeared as courses of their own.

**The change:**
- **The course file** (three byte-identical copies):
  - 13 new tracks, one for each module, reusing the same module and lesson ids;
  - each new track has `"group": "AI Agents in Practice"`, which shows as a heading in Courses;
  - `agents` gets `"hidden": true`. It is kept, because courses already started from it keep working and stay in My courses, but it is no longer offered.
- **Courses list:** hidden tracks are skipped, and grouped tracks are shown under their heading (Web/Windows `study-ui.js`, Android `StudyScreens.kt`).
- **Skill links:** `moduleForSkill` (Python, JS, Kotlin) and "study this skill" skip a hidden track unless you started it.
- **Progress carries over:** when one of the new courses is first created and an `agents` course exists, these are copied for that module from the bundled course:
  - lessons done and exercises;
  - module test results and scores;
  - saved lesson text;
  - flashcards.

  The bundled course itself is not changed.
- **Tests:** the track-list pins and the "ids are unique" checks skip hidden tracks; the shared learning cases are regenerated; new tests cover hiding, grouping and the progress copy.

## B. Desktop voice (Windows)
- The More accurate and Most accurate models also get the user's saved name as a hint. This happens only with the preferences consent, and speech stays on the PC. Whisper repeating that hint back is never a request.
- `/transcribe` returns `confidence`. After 3 unsure clips in a row on Standard, the app offers More accurate once (about 484 MB, downloaded only if the user agrees) and points to the speech-language setting.

## C. Android assistant
**Wrong actions:**
1. Typed messages also go through the app-action matcher (pages, brief me, plan my day, new chat, notes, to-dos) before the command center, so typing and speaking give the same result.
2. "Abhi, …" in front of a command is stripped for app actions too (it was already stripped for music and commands).
3. The wake word keeps the original text after the name, so punctuation, "what's" and "to-do" survive.
4. Loose matches are tightened:
   - "find / look up" only becomes a local search when it is clearly about the user's own things;
   - music apps open only by their name, not by words found in the app's package name;
   - "documents" opens Documents;
   - pages the phone doesn't have say so, instead of going to the AI.

**Mishearing:**
1. The recognizer is asked for up to 5 alternatives, and the first one that a command matcher accepts is used.
2. Page and command words are added to the biasing strings (Android 13+).

**Ignored instructions:**
1. The user's own instructions come before the app's default style line, and a chosen answer length or style replaces "be concise".
2. A saved answer language wins over "reply in the language you spoke".
3. App text (the guide, the companion summary) moves out of the "user's instructions" block.
4. Confirmed preference memories ("call me …", "answer in Hinglish") are always included when memories are allowed.

**For the owner to decide (not changed):**
- **Online answers on the phone** get the current message only. This is the 9.1 privacy-firewall rule, so saved instructions don't reach a cloud model. Changing it would send the user's own instructions online, after a firewall check, and needs the owner's decision.
- **Alarms** are not supported. Adding them needs the `SET_ALARM` permission, which requires approval.
- **App actions** (goals, focus) stay off until the user allows them (consent, unchanged).

## D. Page switching speed (Windows/Web)
- The page animation plays only the first time a page is shown (a short fade after that). Home cards and chat messages don't animate again on every visit.
- **Home:**
  - shows its last data at once and refreshes in the background when stale;
  - requests run in parallel, with shorter timeouts;
  - asks for 3 recent chats, not 50;
  - is not rebuilt by every 30-second connection check.
- **Study:** Today and Courses show the last data at once, with no wipe to placeholders on each visit.
- **Web:** the Study data is parsed once and kept in memory.
- **Backend:** `/system/diagnostics` runs its slow parts (GPU check, sizes) off the event loop and caches them, so other requests don't stall.
- **Measured:** a new browser check measures tab-switch time and layout shift (CLS) before and after.

## E. UI/UX items 8–13
- **8. Skeleton loaders:** shown only on a first load with no data yet (Home, Study, News, Chat history), never as a wipe on revisits.
- **9. Optimistic UI**, only where success is predictable: pin or unpin a memory, mark a task done, archive a project. Each is rolled back with a notice if the request fails. Never for AI answers, downloads, files or anything irreversible.
- **10. Layout shifts:** space is reserved for Home sections that appear later, lists are patched instead of replaced, and media has a size. Measured with CLS.
- **11. Responsive layouts:**
  - the Web checks at 360–1920 px stay;
  - a check at 200% zoom is added;
  - Android screenshots at large font scale and in landscape.
- **12. Empty states:** Integrations, News before the first load, Study Today, and the phone's Model Hub with no model installed. Each has a next action.
- **13. Page transitions:** a short cross-fade (View Transitions API where available), no motion when "reduce motion" is on, and focus kept.

## Order and checks
1. Implement **A → B → C → D → E**.
2. Version `10.2.0-dev.1`, then the full suites:
   - backend and Web;
   - Android unit tests, lint and screenshots;
   - the APK check;
   - the Windows build and Sandbox (fresh install, and an upgrade from 10.1.0-dev.2);
   - the Web checks, plus the new speed and CLS check.
3. A readiness report with automated, Sandbox, browser, emulator and physical results kept apart. Then stop for the owner.
