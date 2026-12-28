# Abhify.AI 10.1.0-dev.3: audit after the owner's physical test of dev.2, and decisions

**Date:** 2026-12-28 · **Branch:** `dev/10.1.0` (`D:\Abhify.AI-10.1`), on the local commit `7df8d06` (10.1.0-dev.2). Nothing committed, tagged, pushed or published.

The owner tested 10.1.0-dev.2 on the Windows PC and the Android phone and reported four problems:
1. Study courses from a catalogue screenshot can't be found.
2. The Android assistant doesn't follow instructions.
3. Windows hears the voice less accurately than the phone.
4. Desktop and Web are slow to switch pages.

The owner also listed six UI/UX improvements.

## Roadmap (owner, 2026-12-28)
| Stage | Scope |
|---|---|
| **10.1.0-dev.3** (this build) | Stabilization: the Study courses, and the Android assistant's routing |
| 10.2.x | Page-switching performance on Windows and Web, measured before and after |
| 10.3.x | Assistant reliability and speech recognition: a Windows voice benchmark (WER/CER/latency) from the owner's recordings, then fixes |
| 10.4.x | UI/UX: skeleton loaders, safe optimistic UI, no layout shifts, responsive layouts, empty states, accessible transitions |

## 1. Study courses: cause found and reproduced
- **No screenshot pipeline was involved.** In 9.9.0 the courses from the catalogue screenshots were typed into the built-in catalogue (`backend/study_tracks.json`, with identical copies for the Web and Android) as **one** entry, "AI Agents in Practice", holding 13 modules.
- The dev.2 release contains it on all three platforms. It only appeared under "Add a course" with that one name, so no course carried the names the owner looked for.
- **Nothing failed to save, and there is no platform filter.** A course appears in My courses only after it is added, and it is stored in that installation's own study data (Windows `data/study.json`, the Web's browser storage, the phone's study file). There is no sync, and nothing was changed there.
- The lesson titles inside the modules were written by Abhify in 9.9.0. The screenshots give only the course names, tags and lesson counts. Lesson text is written by the AI when a lesson is opened, as for every built-in course.

**Owner's decisions:**
1. Keep the outlines, and show "Outline written by Abhify AI — not the original course's material."
2. Keep all 13 courses, including Full-Stack AI Agents (Java, Spring), which is in the screenshot.
3. Use the catalogue titles exactly as shown, without completing a cut-off title.
4. Group the courses in the catalogue.
5. Keep the old entry for anyone who added it.
6. Carry progress over without losing or duplicating it.
7. Test every platform separately.

**Titles, as shown in the two screenshots supplied on 2026-12-28 (resources.criodo.com):**

| Course id | Catalogue title (as shown) | Cut off | Lessons listed | Tag |
|---|---|---|---|---|
| agt-pdf | OpenDataLoader PDF | | 5 | AI/ML |
| agt-coach | Build an AI Interview Coach wit… | yes | 8 | Backend |
| agt-backend | AI for Backend Developers | | 6 | Backend |
| agt-langgraph | LangGraph for E-commerce | | 10 | AI |
| agt-crewai | CrewAI: E-commerce Agent Te… | yes | 10 | AI |
| agt-rag | RAG Agents for E-commerce | | 10 | AI |
| agt-mcp | MCP & Tool Use for E-commerce | | 10 | AI |
| agt-prod | Production AI Agents | | 10 | AI |
| agt-harness | Agent Harnesses for Developers | | 10 | AI |
| agt-prompt | Prompt Engineering 101 | | 10 | AI |
| agt-springai | Spring AI for E-Commerce | | 8 | AI |
| agt-fullstack | Full-Stack AI Agents: Java, Spr… | yes | 8 | Backend |
| agt-pydata | Python, Pandas, ML & GenAI fo… | yes | 8 | Data |

Every listed lesson count matches the number of lessons in Abhify's outline.

**Implemented:**
- Each course is a separate catalogue entry with `"group": "AI Agents in Practice"`, `"outline_by": "abhify"` and `"catalogue": {title, cut_off, lessons, tag, source}`.
- The old entry gets `"hidden": true`: it is not offered and "study this skill" skips it, but it stays in My courses.
- **Progress carry-over:** when one of the 13 is added and the old entry's course exists, the course copies, for that module only, the lessons done, exercises, the module test, practice scores and written lessons.
  - Flashcards, wrong answers, activity days and history are not copied, so nothing is reviewed or counted twice. The per-skill lesson counts use lesson ids, which the old and new course share.
  - The old course is not changed.
  - Adding the course again returns it unchanged.
- The same rules apply in `backend/study.py`, `frontend/study-local.js` and `android/.../learn/StudyService.kt`.

## 2. Android assistant: causes found in the code
The path is: input, the wake word, music and volume, the app actions (speech only), the command center, Abhi actions and workflows, then the chat (routing, consent, privacy firewall).

| Symptom | Cause | dev.3 |
|---|---|---|
| A typed "brief me", "plan my day", "add a to-do …" got words, not the action | typed messages skipped the app-action registry that speech uses | typed commands use the same registry; to-dos and notes ask to Confirm in a dialog (with Undo); destructive requests open the confirmation screen; "what should I do?" and "explain this" in a conversation still go to the AI |
| "Abhi, open study" not recognised | the name in front was stripped only for music and the command center | stripped for app actions too (and a custom assistant name) |
| Commands after the wake word missed | the rest of the phrase was rebuilt from normalised words ("what's" → "what s", "to-do" → "to do") | the spoken words are kept as they were |
| "Open google" opened YouTube | the music matcher counted package-name parts ("com.google.android.youtube") | "com", "google", "android", "apps", "media" … are not part of an app's name |
| "Look up the capital of France" opened a phone search | the command center's search caught any "find / look up" | on the phone, only searches of the user's own things ("my", notes, chats, documents …) search; the rest is answered |
| A page only Windows/Web has went to the AI | missing page = "answer normally" | the reply says the phone doesn't have that page |

- **Success reporting:** actions report their real result, and a failure says "Nothing was changed". This was checked in the code and is pinned by tests.
- **Not changed in dev.3, kept for 10.3:**
  - Instruction placement in the prompt: the app's style line comes before the user's instructions, the voice-language line, and app text inside the user-instructions block.
  - Preference memories dropped by the relevance filter.
  - The recogniser's alternative results.
  - Whether the small phone model (Qwen2.5 1.5B in the owner's screenshots) is capable enough. This needs examples of ignored instructions.
- **Unchanged by rule:** online answers get the current message only (the 9.1 privacy firewall). Nothing in dev.3 sends more to any online provider.

## 3. Windows voice: kept for 10.3
- Windows transcribes on the PC (faster-whisper); Android uses the phone's recogniser.
- No change ships in dev.3, because no accuracy claim can be made without measurements.
- **Needed from the owner:** 10–20 short clips recorded with the PC microphone (English, Hindi, Hinglish), with the exact words said. These become a local WER/CER/latency benchmark.

## 4. Page switching: kept for 10.2.x
Likely causes, found in the code but not yet measured:
- the page animation replays on every visit;
- Home makes 7–9 requests one after another (including 50 chats);
- Home is rebuilt on every 30-second health check;
- Study wipes to placeholders on each visit;
- `/system/diagnostics` blocks the event loop.

10.2 starts with a switch-time and layout-shift measurement in the browser checks.
