# Abhify.AI 10.1.0-dev.3: readiness and test report (stabilization)

**Date:** 2026-12-28 · **Build:** `10.1.0-dev.3` (Android versionCode 10010003) · **Branch:** `dev/10.1.0` in `D:\Abhify.AI-10.1`, on the local commit `7df8d06` (10.1.0-dev.2), with uncommitted changes. **Nothing is committed, tagged, pushed or published.** · **Kind:** a development candidate for the owner's physical tests on the Windows PC and the Android phone.

> **This is not a production-readiness claim.** The automated, Windows Sandbox and browser checks below pass. **No physical-device test of dev.3 has been done**; that is the owner's step.

The owner tested 10.1.0-dev.2 on the PC and the phone and asked for stabilization. The audit, the causes found and the owner's decisions are in `docs/ABHIFY_10_1_DEV3_AUDIT.md`. dev.2's release folder (with its own report) and its local commit are unchanged.

## What dev.3 changes
| Area | Change | Platforms |
|---|---|---|
| Study | The 13 catalogue courses are separate courses under "AI Agents in Practice". Titles are exactly as in the supplied screenshots; four are cut off there and kept with "…". Every place the course appears says "Outline written by Abhify AI — not the original course's material." The old single entry stays for anyone who added it. Progress carries over once; the old course is unchanged and flashcards aren't duplicated | Windows, Web, Android |
| Android assistant | Typed commands use the same app actions as speech: to-dos and notes after Confirm, with Undo; delete, export and restore requests open the confirmation screen; mid-conversation "what should I do?" and "explain this" still go to the AI. Also: the assistant's name in front is stripped; the words after the wake word are kept as spoken; "open google" no longer opens YouTube; the phone is searched only for the user's own things; a missing page is named | Android |

**Unchanged:**
- no database change (Windows v7, Android 17);
- no new Android permission and no new dependency;
- nothing new is sent to any online provider;
- the privacy firewall is unchanged.

**Not in dev.3, by the owner's roadmap:** Windows voice accuracy (10.3, needs the owner's recordings for a benchmark), page-switch speed (10.2.x), and the UI/UX items 8–13 (10.4.x).

## Results, kept apart by kind

### Automated tests (this PC, temporary data folders only)
| What | Result |
|---|---|
| Windows backend and Web: `pytest backend/tests` | **1,731 passed, 0 failed, 3 skipped**, on the final version. Skipped: two opt-in live-Ollama tests, and one that needs the dev.2 installer inside the source folder |
| …new in dev.3: `test_study_courses_dev3.py` (9 tests) | Catalogue titles exactly as shown, the outline mark, the note on every course view, hidden-bundle rules, carry-over once (bundle untouched, no flashcards copied, re-adding copies nothing), a fresh course starts empty, the course listed with its title after a reload |
| …the Web, same scenarios: `js/study_courses_dev3_harness.js` | 16 checks, all pass (run inside the pytest suite with Node) |
| Android: `testDebugUnitTest` + `lintDebug` | **986 tests, 0 failures, 4 skipped; lint 0 errors** |
| …new in dev.3: `StudyCoursesDev3Test` (3) | The phone's catalogue, a fresh course, carry-over once, the old course untouched, listed after a restart |
| …new in dev.3: `AssistantRoutingDev3Test` (7) | Direct commands with the name in front; questions and ambiguous requests stay with the AI; confirmations kept and failures reported; typed and spoken commands take the same path and stay on the phone; personal-only search; "open google" never opens YouTube; the wake word keeps the user's words |
| Updated older tests | `MusicControl91Test` (music stays before any action or AI, typed too), `V711VoiceTest` (the wake word keeps punctuation), `StudyCoreTest` and `test_study` (20 catalogue entries), and the shell revision pins |
| Android screens (Robolectric screenshots) | 122 screenshots in the standard run, all pass. **New:** `StudyCoursesDev3ScreensTest`, 4 screenshots (Courses list and course page, dark and light), in `build/release-checks/10.1.0-dev.3/screens/courses-dev3/` |
| APK check vs 10.1.0-dev.2 | `problems: []`. Same package `ai.abhify.android` and signing certificate (`1d2d1fdb…`); **no permission added or removed**; versionCode 10010003. Optimized APK 30,752,187 bytes (dev.2: 30,732,015) |
| Method sizes | 178,880 methods; largest 16,262 units (limit 30,000) |
| Windows installer | `Abhify.AI-Setup-10.1.0-dev.3.exe`, 123 MB, sha256 `773393bc…`, not signed |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | listed before and after every build step, and again at the end: unchanged |

### Windows Sandbox (a clean, throw-away Windows; not a physical test)
| What | Result |
|---|---|
| Fresh install | **37/37 steps passed**, including the encrypted `--backup` copy opened inside the Sandbox |
| Upgrade from 10.1.0-dev.2 (the owner's current version) | **45/45 steps passed**. Data kept: memories, chats, settings, goals, events, documents, projects. The installer's pre-upgrade copy is now encrypted (`abhify-backup-pre-upgrade-*.abz`, made by dev.2's code) |

The Sandbox doesn't hold Study data. The carry-over happens only when a course is added, never at upgrade, so an update changes no Study data.

### Browser (headless Chrome on this PC; not a phone)
| Check | Result |
|---|---|
| Update from 10.1.0-dev.2's Web copy | ok (old cache dropped, new files served, opens offline, one host, no errors) |
| Layout (6 widths), agents, learning, media | all ok, no errors |
| Security headers and CSP (Windows-served and standalone, negative control) | ok; the injected inline script was caught |

The Web's course list is checked by the Web harness above and by the source rules. The layout screenshots show Study's first view, not the Courses list.

### Emulator
Not run for this candidate.

### Physical devices: **not done yet (the owner's step)**
| Device | Status |
|---|---|
| The owner's Windows PC | not tested |
| The owner's Android phone (APK) | not tested |

## What to test on the real PC and phone

**Study (Windows, Web and the phone, each on its own):**
1. Study → Courses. Under the heading "AI Agents in Practice" are 13 courses with the catalogue's titles. Four end in "…" with "(cut off there)". Each says "Outline written by Abhify AI — not the original course's material."
2. Add "RAG Agents for E-commerce". It appears in My courses with the note, and its page shows the note under the goal.
3. If you had added "AI Agents in Practice" before: it is still in My courses with its progress. A new course made from one of its modules starts with that module's lessons done and test score, and the old course is unchanged.

**Android assistant (type, then say, each):**
1. "Abhi, open study", "plan my day", "brief me": each does the action. Typing and speaking give the same result.
2. "add a to-do buy milk": a Confirm dialog appears and nothing is saved before Confirm. Afterwards there is an Undo button.
3. "delete all my chats": the Privacy and data screen opens, and nothing is deleted.
4. "open google": YouTube does **not** open. "open YouTube and play some music" still works.
5. "look up the capital of France" gets an answer. "find my notes about …" searches the phone.
6. In a conversation about a problem, "what should I do?" gets advice from the AI.

**Windows PC (install `Abhify.AI-Setup-10.1.0-dev.3.exe` over dev.2):** the update keeps your data, and an encrypted pre-upgrade copy appears in the backup list.

## Not in this candidate
- Windows voice accuracy: 10.3. It needs 10–20 short clips from the PC microphone (English, Hindi, Hinglish) with the exact words said.
- Assistant prompt order, preference memories and the recogniser's alternatives: 10.3.
- Page-switch speed: 10.2.x. UI/UX items 8–13: 10.4.x.
- No commit, tag, push, publish or deploy. No release signing; the Windows installer is not signed.
