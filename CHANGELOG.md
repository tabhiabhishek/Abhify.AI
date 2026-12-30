# Changelog

All notable changes to Abhify.AI. Format: [Keep a Changelog](https://keepachangelog.com/); versions follow [SemVer](https://semver.org/).
The database schema version is listed separately, because not every release changes it.

## [10.5.0-dev.1]: Study (development build)

The first 10.5 build, to the approved plan `docs/ABHIFY_10_5_0_IMPLEMENTATION_PLAN.md` (owner approval 2026-12-30: decisions 1–7 and P0–P3 as recommended). The privacy block H1–H5, course-delete cleanup (B1), Web memory relevance and Hindi search (part of M2) and the `update_item` removal already shipped in 10.4.0-dev.2, so they are not repeated. Report: `docs/ABHIFY_10_5_DEV1_RELEASE_REPORT.md`. **No new Android permission, no new dependency, no database migration, nothing sent online.**

- **Course from my notes (S1, all 3 platforms).** Study → Custom → "Make a course from my notes": paste notes or read a file (Windows: PDF, Word, PowerPoint, Excel, CSV or text, read on this computer by the chat-files readers; Web and Android: .txt or .md). The text is shown before it is used. The local model drafts the outline (Windows: Study's local-only model rule; Web and Android: on the device). The notes are data, never instructions, and are never saved: only the outline, plus a course history line "Outline made from your notes (file name)". Each platform reads as much as its model can (Windows 12,000, Web 6,000, Android 3,000 characters) and says when long notes were cut. Shared rules and cases: `study_core.notes_for_outline` / `notes_prompt`, `study-core.js`, `StudyCore.kt`, `tests/data/study_105_cases.json`.
- **Practice that adapts (S2, all 3 platforms).** Each module remembers its last 10 answers. Practice asks for harder questions after 8 or more of the last 10 (at least 5) are right, and easier ones after 4 or fewer, and the page says why. Module tests stay at medium. Shared rule: `adaptive_difficulty` (whole numbers only, so the platforms decide the same way).
- **Earlier Study copies shown, removed only when you ask (S3, all 3 platforms, owner decision P2).** Every import still keeps a copy of the current Study data first, and nothing is deleted automatically. Study's data card now says how many copies imports have kept and their size, and "Remove older copies" (asks first) keeps the newest 3. Files with other names are never touched. New routes `GET /learn/copies`, `POST /learn/copies/remove` (this computer only).
- **Android: the "share memories online" switch is retired (owner decision 2).** It changed nothing: since 9.0 an online AI gets only the current question (AI Privacy Firewall). It is no longer shown in setup, the online AI card or the Privacy Center, and always counts as off. Its stored value is left as it was (no migration; older backups restore as before).
- **Android Recovery Kit: large data gets a plain message (B4 step 1, owner decision P3).** Making a kit needs about 12 times the data's size in memory (measured in 10.4.0). Before any kit work starts, the app estimates the data's size, and if it won't fit says so and changes nothing, instead of closing. The kit format is unchanged; writing kits as a stream is planned for later.
- **Knowledge reads Word, PowerPoint and Excel files (X1, Windows).** Uploads and the watched folder, and again when the index is rebuilt, with the chat-files readers (standard library, zip-bomb limits). These files are scanned for passwords and keys like text files and skipped if one is found. Old binary `.doc` is still refused with a clear message.
- **Tests:** `test_study_105.py` (Python and JavaScript reproduce the shared cases, notes course, adaptive practice, copies), `test_knowledge_office_105.py`, `Study105Test.kt`, `Privacy105Test.kt`, `RecoveryKitSize105Test.kt`, and the browser check `packaging/release/web_study_notes_check.py`. B-T1: `test_media_privacy_100` no longer leaves the Whisper download in the "error" state for later tests.

## [10.4.0]: UI/UX, privacy fixes and the Personal Recovery Kit (final)

The final 10.4 build: 10.4.0-dev.1 (UI/UX and accessibility), dev.2 (privacy and data-integrity fixes) and dev.3 (Personal Recovery Kit), plus two fixes found while checking dev.3. Report: `docs/ABHIFY_10_4_0_RELEASE_REPORT.md`. No new permission, dependency or database migration.

- **Recovery Kit: the kit's Key ID is remembered after its own restore (all 3 platforms).** Found by the Windows Sandbox kit run: on a new install, the restored settings predate the kit's Key ID, so the next kit didn't offer "Use my existing Recovery Key". The Key ID (identifier only, never the key) now comes from the kit's sealed manifest.
- **Android: the whole row selects a choice** on "What unlocks the kit?" and "Settings" in the Recovery Kit, not only the round button. TalkBack reads each row as one radio button.

## [10.4.0-dev.3]: Personal Recovery Kit (development build)

From the owner's "Personal Recovery Kit, Security Key Export & Offline Restore" brief, built to the approved design `docs/ABHIFY_PERSONAL_RECOVERY_KIT_DESIGN.md` (decisions D1-D11, refinements R1-R8), after 10.4.0-dev.2 passed the owner's physical tests (2026-12-30). Report: `docs/ABHIFY_10_4_DEV3_RELEASE_REPORT.md`. **No new Android permission, no new dependency, no database migration (Windows 7, Android 17), no second encryption system, no cloud upload, no change to the existing backup formats.**

- **Personal Recovery Kit (all 3 platforms).** Windows: Settings > System & data. Web: Settings > Privacy & Security. Android: More > Personal Recovery Kit. The kit is a folder the user chooses (a USB drive, D6) with four files:
  - `AbhifyAI_Encrypted_Backup.abk`: each platform's existing encrypted backup format (D1);
  - `AbhifyAI_Backup_Manifest.json`: counts, versions and hashes only, no personal content;
  - `AbhifyAI_Recovery_Guide.txt`: steps to restore, never a key or password;
  - `AbhifyAI_Integrity_Report.txt`.
  The kit is written as `.part`, read back, opened again with the key and compared before it gets its final name. A failed kit is removed.
- **Recovery Key (D2, D3).** The default is a generated 36-character key, shown once in 9 groups (copy, print, or write it down). Two random groups from 1-8 are typed back before the kit is made (R4). The user's own passphrase of at least 12 characters is the alternative (R8). PBKDF2-HMAC-SHA256 with 600,000 rounds. The key is never stored, logged or sent anywhere; only its Key ID (8 characters, Recovery Key kits only, R3) is remembered. An existing key is never replaced without the user choosing "Create a new Recovery Key".
- **Not in the kit:** online provider keys (D4), phone pairings and companion tokens (stripped from the copy, D10), and the Windows search index (`data/chroma`), which is rebuilt after a restore (D5).
- **Check a kit, kit details and print the guide again**, without the key (file hashes) or with it (opens and compares).
- **Restore from a kit.** Every file is checked first: a changed, damaged or missing file, a wrong key, a kit from another platform (D9) or a newer app is refused with a plain message. Windows shows what the kit holds and does a full restore after "I understand" (D7). It applies on the next start, after an encrypted safety copy of the current data; on a new install that holds no data yet no safety copy is needed (B2). The search index is rebuilt afterwards. Android adds what the kit holds (as an ordinary restore), after saving a safety copy into the chosen folder; its settings are used only if chosen. Web shows new / already here / different per category; different items keep this browser's version unless "Use the kit's version" is ticked (D8). A safety backup of the browser is downloaded first, and the data is written in one transaction (R5).
- **Web backups (also the ordinary one):** the passphrase needs at least 10 characters; a restore keeps this browser's version of items that differ, and writes everything at once or nothing.
- An abandoned restore preview is deleted when the dialog closes and at the next start (R6). The kit folder can't be inside the app's data, the app or Windows folders (R7).
- New: `backend/recovery_kit.py`, `/recovery-kit/*` routes (this computer only, never cached), `frontend/recovery-kit.js` and `recovery-kit-ui.js`, Android `backup/RecoveryKit.kt`, `RecoveryKitAndroid.kt` and `ui/RecoveryKitScreens.kt`. Tests: `test_recovery_kit_104.py` (encryption, tamper, wrong key, reinstall-style restore into a temporary folder, no-leak), `test_recovery_kit_web_104.py`, `RecoveryKit104Test.kt`. Release check: `packaging/release/recovery_kit_ui_check.py` (headless Chrome, throw-away data).

## [10.4.0-dev.2]: privacy and data-integrity fixes, 10.4 stabilization (development build)

From the owner's "10.4 Sandbox Validation + Security Stabilization" brief, after 10.4.0-dev.1 passed the Windows Sandbox, browser and emulator checks (`docs/ABHIFY_10_4_DEV1_SANDBOX_VALIDATION.md`). The privacy block H1–H5 of the 10.5–10.9 audit ships here (owner Decision 1). Report: `docs/ABHIFY_10_4_DEV2_RELEASE_REPORT.md`. No new permissions, dependencies, background services or database migrations.

- **Deleted memories and chats leave semantic search on disk (H1, P0, Windows).** A delete now always removes the item from the search index, whatever the consent setting. Turning off semantic search, revoking its consent or turning memory off drops the index. The index stores only numbers and ids, never text or titles (the new `abhify_personal_v2`). The old `v1` index, which kept text, is purged at start-up and compacted, and an interrupted purge resumes. The main database now uses `secure_delete` and a WAL checkpoint after deletes, so deleted text isn't left in free pages.
- **Ollama cloud models and an Ollama on another computer count as online (H2, Windows, owner Decision 2).** The app checks the real endpoint: every address of the Ollama host must be this computer, and a cloud model (`-cloud` tag or reported remote) goes to ollama.com. Such models go through the AI Privacy Firewall and get the current question only. Project chats, Study, Career MCQs, indexing and image questions refuse them with a clear message. The model lists label them "online (Ollama cloud)" or "online (another computer)".
- **Transcript and image text never goes to an online model (H3, Windows).** When "Ask about this" from a transcript or an image would go to an online model, the app explains why and answers on this computer, or the user cancels. The server blocks it as well, and no web search is made for that message. The block is logged with "(not sent)".
- **Study Discover is checked and logged (H4, Windows).** MIT Learn and OpenStax lookups go through the firewall's outbound check, including every redirect, and are recorded in Privacy activity without the private content. Discover and Ollama online models appear in Connections.
- **Android privacy wording (H5, wording only).** The online destination line, the memories switch, the route explanation, the consent labels and the diagnostics now say what is really sent: the current question only, with memories, chats, files and the user's name kept on the phone. The guides were fixed to match. The "is similar to" message is also fixed.
- **Deleting a course clears its Due today items (all 3 platforms).** Its missed questions and practice interviews go with it, and items left by a course deleted in an earlier version are hidden.
- **Career MCQs with an online model choice (Windows)** are written by the model on this computer instead of failing with "not installed".
- **Web: only relevant memories in an answer.** With up to 8 memories all are used. With more, the pinned ones plus the 4 that best match the question are used (the Windows rule), instead of the last 20. Web personal search now finds Hindi and other non-Latin words.
- **Knowledge agent:** the `update_item` step, which never ran, was removed from its steps and description.
- **Android:** the Study page says Study is included in backups. HEIC/GIF images get a clear "save it as JPG or PNG" message.
- **10.4.0-dev.1 validation fixes (Windows and Web):**
  - the Memory page shows the shared error state with Try again, and the shared empty state;
  - the Home offline banner placeholder is one line, so the banner no longer jumps;
  - "Get a key" links are at least 24 px;
  - a failed switch no longer shows "..".

## [10.4.0-dev.1]: UI/UX & accessibility (development build)

P1-P6 from the owner's 10.4 brief, after 10.3.0-dev.1 passed the physical PC and phone tests (2026-12-29). Plan and audit: `docs/ABHIFY_10_4_PLAN.md`; measurements before and after (throw-away data, headless Chrome, 9 widths): `docs/ABHIFY_10_4_DEV1_RELEASE_READINESS.md`. **No database schema change (Windows 7, Android 17), no new Android permissions, no new dependencies, no AI engine, routing, Privacy Firewall or model changes.**

- **Loading placeholders shaped like their content (P1).** Windows and Web: `skeleton(n, shape)` draws cards, list rows, a lesson or stat tiles; they appear only after 150 ms (a fast load shows none), are announced once as "Loading" and are still with reduced motion. Used in Study (progress, course, interview, lesson, MCQs, plan), chat history, Memory, the system details and Agents history; Study's quiet refresh still shows no placeholder. Android: `SkeletonList`, `SkeletonCourseCard`, `SkeletonLesson`, `SkeletonStats` (space kept from the start, visible after 150 ms); History and Memory no longer flash "nothing here" before their first load; Study course list and lesson, Knowledge graph search, Career and Resumes show placeholders.
- **Safe optimistic switches (P2).** One helper per platform (`optimistic()` in app.js, `Optimistic` on Android): the change shows at once, is saved, and is undone with a message if saving fails; a second tap while saving is ignored. Windows/Web: lesson done, exercise done, memory pin. Android: lesson and exercise done, chat pin and archive, Knowledge favourite, Studio plan lesson and task; the News bookmark now takes its mark back if saving fails. Never used for delete, restore of a backup, export, downloads or anything that asks to confirm.
- **No layout jumps (P3).** Windows and Web: Home remembers each section's height per window width (heights only, never content; at most 16 widths) and reserves it before the first paint, from a small start-up script allowed by its SHA-256 in the Content-Security-Policy (as the two existing ones); the Web app's on-device banner is reserved the same way; Home's local sections start drawing during the connection check; the date line and the search bar no longer change height. Returning start-up layout shift (CLS) is now 0.009-0.093 on Windows and 0.010-0.020 on the Web at 600-1920 px (10.3.0-dev.1: 0.13-0.70); the very first start, before anything is saved, measured 0.12-0.37 (was 0.14-0.70). Android: the Search progress bar has a fixed slot.
- **Responsive and accessible (P4).** No horizontal overflow at 360-1920 px; the Study reminder switch and picker checkboxes/radios are 24 px targets (0 controls under 24 px, was 1 per width); Android Settings fold-open rows 48 dp, heading semantics on Search groups and Career cards, error messages announced, ErrorBanner buttons move under the message at large font sizes.
- **Distinct "nothing here" states (P5).** Windows and Web: `stateHtml` kinds empty, nomatch, loading, offline, unavailable, permission, error and ok (each with its own sign; only error is an alert), an optional Try again button, and `failState()` that tells offline from an error; Home's chats and projects, chat history, News, Agents and Career use them, so a failed load is never shown as empty. Android: `LoadState` + `StateView`; Agents tabs use EmptyState; Knowledge graph errors show Try again.
- **Transitions (P6).** Windows/Web: after switching pages with the keyboard the page heading takes focus (mouse and touch leave focus alone); page fades stay opacity-only and stop with Reduce animations or the system setting (measured: nothing animating). Android: route pages fade in at most 150 ms (none with reduced motion), a page's card rise plays once per run, notices don't slide with reduced motion, and the system animation setting is read again when the app resumes.
- New release check `packaging/release/web_ui_check.py` and measurement tool `packaging/perf/ui_104.py`. What's new lists these changes on all three platforms; the Web app's cache version changed.

## [10.3.0-dev.1]: Assistant & Voice Intelligence (development build)

P1-P8 from the owner's 10.3 brief, after 10.2.0-dev.2 passed the physical PC and phone tests (2026-12-29). Plan and owner decisions: `docs/ABHIFY_10_3_PLAN.md`; benchmark: `docs/VOICE_BENCHMARK.md`. **No database schema change** (Windows 7, Android 17), **no new Android permission**, no new dependency, no cloud speech recognition, nothing downloads by itself.

- **Personal vocabulary (P1, all three platforms).** Your own words with optional "sounds like" spellings and a language (English, Hindi, Hinglish). Windows: kept in `data/voice_vocab.json` (in backups), given to the "More accurate" Whisper models as hotwords and used to correct transcripts. Android 13+: given to the recognizer as biasing strings; all phones: corrected after recognition. Web: corrected after recognition (the browser's recognizer takes no hints). Every correction is shown with "Use as heard"; a sound-alike that could mean two of your words, or a common word, is never changed. Not synced, never sent to any provider. Shared rules: `vocab_core.py` / `vocab-core.js` / `VocabCore.kt` with one case file.
- **Push-to-talk (P2).** Windows and Web: hold Ctrl+Shift+Space (or Ctrl+Alt+Space, or Off, in Settings → Voice), or press and hold the Chat microphone; a tap still toggles. Android: press and hold the Chat composer microphone (listening, processing, done; slide away to cancel); the composer now uses the chosen recognition language (bug fix). The microphone is used only while you hold.
- **Recognition (P3).** Hinglish (experimental) speech language on Windows and Web (Whisper: Hindi with a romanized Hinglish prompt on the more accurate models; browser: en-IN). Android: up to 3 results with confidence and the language preference; with English and Hindi both chosen, Android 14+ switches between en-IN and Hindi. Raw text is kept; no model replaced.
- **Voice benchmark (P4).** `packaging/voice/voice_bench.py` measures WER, CER, latency, real-time factor, time to first segment, model load time, CPU, RAM and GPU per model and device; 36 fixed English/Hindi/Hinglish sentences; Settings → Voice → Record benchmark clips (Windows) saves clips with their exact reference on this computer (not backed up, not uploaded). Real-speech dataset: **missing** (reported). Synthetic English (Windows voices) measured and labelled synthetic.
- **Understanding with confidence (P5/P6).** Typed and spoken requests go through one understanding step (`assist_core.py` / `assist-core.js` / `AssistCore.kt`, 42 shared cases): unsure → one short question with choices; "find …" is not always your own things; "search the web for …" now looks things up on the web (real-time rule, Windows and Android); delete requests find the item and open it, Abhi deletes nothing; things the app can't do get an honest answer.
- **Follow-ups (P7).** "Which one is faster?" / "the second one": for an online model (which gets the current message only, the 9.1 rule) the follow-up is rewritten on this device into a full question and shown to you to send, edit or cancel; unclear references are asked about.
- **Best model for each task (P8).** Windows `GET /models/advice` and Android's "Best for…" card: the best installed model for conversation, reasoning, coding, documents, summaries, research, Hindi & Hinglish and translation, with reasons and the not-installed model that would fit. Nothing switches or downloads by itself; the opt-in "Pick the best model for each question" setting is unchanged.
- New API routes (this computer only): `/voice/vocab` (GET, POST), `/voice/vocab/{eid}` (PUT, DELETE), `/voice/bench/clips` (GET, POST), `/voice/bench/clips/{cid}` (DELETE), `/models/advice`. What's new lists these changes on all three platforms; the Web app's cache version changed.

## [10.2.0-dev.2]: calmer Home and Study, fewer background checks, Performance Center (development build)

P1-P5, approved by the owner on 2026-12-29 after 10.2.0-dev.1 passed the physical PC and phone tests. Measured before and after on throw-away data: `docs/ABHIFY_10_2_PERF.md`. **No database schema change (Windows 7, Android 17), no new Android permission, no new dependency, nothing sent online: all measurements stay on the device.**

- **Home (Windows).** Home is drawn once at start-up instead of three times. The 30 s connection check now redraws only the connection status, unless the connection was lost or came back. Home's cards reload at most once a minute while you are not using it, and at once after an action that changes them. Two Home loads never overlap, and unchanged sections are not rebuilt. Order, customization and the Web Home (redrawn on every visit, as before) are unchanged. Start-up requests 60 -> 30; requests during 75 s idle on Home 102 -> 19.
- **Wake word (Windows).** The page checks the wake-word status once a second while the wake word is on, a test runs or Settings is open, as before, and every 15 s otherwise, with one timer. The server's wake-word watchdog no longer runs while the wake word is off. Nothing changes for the microphone, the privacy firewall or the phone (whose wake word was already event-driven). `/voice/wake` requests at start-up 21 -> 1, idle 75 s 75 -> 5; with the wake word on 31 -> 30 in 30 s (unchanged responsiveness).
- **Study (Windows and Web).** Coming back to Study shows the page as you left it at once: same view, course, lesson and scroll position, no loading placeholders. It refreshes quietly in the background only after 60 s or after a change (any grade or edit), and replaces only what changed. A refresh never overwrites a page you are working in (revision, mock interview, story or course editor, practice). Return to Study: 4 requests and 3 placeholders -> 0 and 0; 10 quick Study/Home switches: 15 Study requests -> 0. Progress, flashcards and scheduling are stored exactly as before.
- **Hardware checks (Windows).** The GPU list (`nvidia-smi`), data-folder size, free space and package versions are read in a worker thread, one read at a time, and kept for 60 s; an older result is returned at once while a fresh one is read. Diagnostics say how old the facts are ("Hardware checked N s ago"); `?fresh=1` measures again. Missing `nvidia-smi` means no GPU, no error. Only sizes are read; nothing is changed. Repeat diagnostics 100 -> 43 ms; `/setup/recommendation` about 97 -> 43 ms.
- **Performance Center (new).** Windows: start-up time, page-switch times per page, Home and Study load times, response time per API path, the active model with its preparation time, time to first words, tokens per second and answer duration, CPU, RAM, GPU and model memory, data-folder size, when the hardware was last checked, and a history with Clear history. Web: only what the browser can measure (start-up, page times, stored history; memory where the browser reports it). Android (AI models -> In use): start-up, page drawing, answer speed and memory; CPU and GPU use are shown as not available (no new permission). Values not known are shown as "Not available"; cached values say how old they are. History is kept on the device only (at most 400 entries on Windows/Web, 200 on the phone).
- What's new lists these changes on all three platforms; the Web app's cache version changed.

## [10.2.0-dev.1]: faster page switching and Windows start-up (development build)

The first 10.2 Performance and Stability build, as the owner decided on 2026-12-29: a physically tested baseline before the next optimizations (P1-P5, planned for 10.2.0-dev.2). Measurements: `docs/ABHIFY_10_2_PERF.md`. **No database schema change, no new Android permission, no new dependency, nothing new sent online. The Android app is unchanged apart from its version.**

- **Page switching (Windows and Web).** Every page enters with a 0.12 s fade and no movement, instead of a 0.34 s fade-and-rise. Home no longer brings its sections in one after another (about 0.55 s). Chat messages, news cards and Home's cards play their entry animation once, when they first appear, instead of on every visit. With reduced motion turned on in the system, pages appear at once. Measured on throw-away data on the build PC, median tab switch: Windows 354 -> 131 ms, Web 347 -> 126 ms (4x slower CPU: 379 -> 156 ms and 364 -> 146 ms).
- **Windows start-up.** Every HTTP client used to build its own TLS context and load the whole certificate bundle (about 150 ms of CPU each, blocking the app's other requests). The app now builds the same default context once and shares it; certificate and host-name checks are unchanged. The slowest start-up request went from about 2.2 s to 0.2 s.
- **Study review dates.** Checked between midnight and 05:30 India time: Windows, Web and Android already use the local date. Two tests computed "today" in UTC and failed in that window; they now use the local date, and new tests pin 01:00 IST.
- What's new (Windows and Web) lists these changes; the Web app's cache version changed so browsers load the new styles.

## [10.1.0-dev.3]: stabilization after the owner's physical test of dev.2 (development build)

The owner tested 10.1.0-dev.2 on the Windows PC and the Android phone on 2026-12-28 and asked for a stabilization candidate. Audit and decisions: `docs/ABHIFY_10_1_DEV3_AUDIT.md`. **No database schema change, no new Android permission, no new dependency, nothing new sent online.** Windows voice accuracy (10.3), page-switch speed (10.2) and the UI/UX items (10.4) are not in this build.

- **Study: the 13 catalogue courses are separate courses (all three platforms).**
  - **Why they were missing:** in 9.9.0 they were added as modules of one catalogue entry, "AI Agents in Practice", so no course had the names you looked for. No screenshot was processed and nothing was lost.
  - **Now:** 13 courses under the heading "AI Agents in Practice" in Study → Courses, each titled exactly as in the catalogue screenshot you supplied. Four titles are cut off there and are kept as shown, with "…": the missing part isn't guessed.
  - **The outline is marked:** "Outline written by Abhify AI — not the original course's material." on the course card, in My courses and on the course page. The catalogue's lesson count is shown and matches the outline.
  - **The old entry:** "AI Agents in Practice" is no longer offered, but if you added it, it stays in My courses unchanged.
  - **Progress carries over once:** adding one of the 13 courses copies what you did in the old entry for that module (lessons done, exercises, module test, practice scores, written lessons). The old course isn't changed. Flashcards stay with the old course, so nothing is reviewed twice. Adding the course again copies nothing.
  - "Study this skill" never points to the old entry. The two Spring courses suggest Java examples.
- **Android assistant: typed and spoken commands do the same thing.**
  - **Typed commands run the app's actions**, as speech already did: open a page, brief me, plan my day, a new chat, and a to-do or note after a **Confirm** dialog (with Undo). Deleting, exporting or restoring data still opens the confirmation screen. In the middle of a conversation, "what should I do?" and "explain this" still go to the AI.
  - **"Abhi, …"** (or your assistant's name) in front of a command no longer stops it from being recognised.
  - **After the wake word,** your words are kept as spoken ("what's", "to-do", punctuation), so commands match.
  - **"Open google" no longer opens YouTube:** the "com", "google" and "android" parts of an app's package name don't count as its name.
  - **Search:** "find / look up …" searches the phone only for your own things ("find my notes about…"). Other questions are answered.
  - **Pages the phone doesn't have** get a clear answer instead of an AI guess.
  - Every action still reports its real result. A failure says "Nothing was changed".

## [10.1.0-dev.2]: Security and Recovery, after the owner's first review (development build)

The owner reviewed 10.1.0-dev.1 on 2026-12-28 and approved it with five decisions. Still **no database schema change** (v7, with the separate device-key table: decision 1), **no new Android permission, no new dependency.**

- **Windows safety copies are encrypted (decision 3).**
  - **What:** the copies the app makes on its own: before an update (`abhify-backup-pre-upgrade-*.abz`), before a database upgrade (`abhify-pre-schema-v*-*.abz`, the database only), before a restore (`abhify-backup-pre-restore-*.abz`), and before a Data & Sync restore (`abhify-pre-restore-*.abz`, the database only).
  - **How:** a random 256-bit key protected by Windows for the signed-in account (DPAPI, as API keys already are), in `secrets\safety-copies\`, never in a backup. No passphrase. The usual `.abz` format (AES-256-GCM), with `"kdf": "windows-user"` in the header. Each copy is read back and checked before it counts. A key file is never overwritten, so older copies stay readable.
  - **Never a plain fallback:** if a copy can't be encrypted, the step stops. The database isn't upgraded; the restore is cancelled with your data unchanged (Backups says why); the installer logs a warning; a Data & Sync restore changes nothing.
  - **Rollback:** each safety copy has **Check & restore…** in the backup list (opened with the Windows account, previewed, restored on the next start). A database-only copy puts back the database alone. A restore no longer leaves a plain `pre-restore-<time>` folder: the data it replaces is in the encrypted copy.
  - **Limits:** a safety copy opens only on this PC under the same Windows account. Copies made by earlier versions stay as they were, labelled "not encrypted (made by an earlier version)". The update **from 10.0.0** still makes a plain pre-upgrade `.zip`, because the installer runs the old version's code for that step.
- **Phone backup retention spelled out (decision 2):** the scheduled-backup card says how many are kept (default 5), that older scheduled ones are removed only after a new one was saved and checked (deleted from the phone folder, or moved to Drive's trash), and that the Windows app never deletes backups on its own. The behaviour itself is unchanged.
- **Re-pairing and the certificate (decisions 4 and 5):** step-by-step re-pairing for phones that used the old `http://` address (Tailscale unchanged); the fingerprint check is spelled out, with "don't continue if it differs or you can't see it", on the PC and in `docs/MOBILE_INSTALLATION.md`; the microphone and app-install limits of a self-made certificate are documented.
- **Release checks:** the Sandbox opens the encrypted `--backup` copy inside the Sandbox to check what it holds.

## [10.1.0-dev.1]: Security and Recovery (Stage 1 of the production-readiness roadmap; development build)

Approved by the owner on 2026-12-28 as 10.1 (decisions 1–6). Plan: `docs/ABHIFY_10_1_IMPLEMENTATION_PLAN.md`. Built on 10.0.0's source in its own worktree, so the 10.0.0 release stays independent. **No database schema change** (Windows v7, Android v17), **no new Android permission, no new dependency.**

- **Encrypted backups by default.**
  - **Windows:** Backup now and Export ask for a passphrase (10+ characters) and write `.abz` (AES-256-GCM, PBKDF2-SHA-256, 600,000 rounds, authenticated in 4 MB chunks). Each file is written under a temporary name, read back in full and checked, then renamed; a failure leaves nothing. A file is never overwritten.
  - **Plain backups:** only as an explicit choice after a warning. The old `GET /backup/export` (plain zip) answers 410.
  - **Restore:** shows what a file holds before anything changes (preview, then confirm).
  - **Safety copies:** pre-upgrade, pre-schema and pre-restore copies stay plain, on this computer, labelled "safety copy". Nothing is deleted automatically. (Changed in 10.1.0-dev.2.)
  - **Android:**
    - a passphrase is required, unless "Save without encryption" is ticked (with a warning);
    - the saved file is read back and checked before History says "Saved and checked";
    - scheduled backups are always encrypted, never plain; forgetting the passphrase pauses them;
    - new files use 600,000 rounds, and files are read only with 100,000–5,000,000 rounds (9.x files with 210,000 still open);
    - the memory export warns that it isn't encrypted.
  - **Web:**
    - 600,000 rounds (10.0 files with 310,000 still open), with bounds;
    - the file is opened again before it downloads;
    - a restore preview;
    - the connection to a computer, consents and the privacy log are never exported or restored.
- **Older backups restore.**
  - `backend/tests/data/legacy_backups/` holds a full zip and an `.abx` made by **running the 9.8.0 and 9.9.0 backend code** with fake data. They are restored by tests.
  - Android 9.x formats (210k rounds and plain) and the 10.0 Web format are restored by tests.
- **Paired devices.**
  - **Pairing:** a one-time pairing code (15 minutes, single use) replaces showing the key; the key is given only in the redeem response. Old `#pair=` links still work.
  - **Expiry and renewal:**
    - a device unused for 90 days stops, and is told why;
    - devices paired before 10.1 got a full 90 days;
    - keys renew weekly, with a 5-minute grace;
    - an old key used after that stops the device as a likely copied key.
  - **The PC:** lists Expired or revoked devices with the reason, plus Pair again. The bookkeeping is an additive side table, `member_tokens`; the schema version is unchanged, so 10.0 can still open the database.
  - **Limits:**
    - pairing attempts are counted by the real peer address (a forwarded-for header counts only from the PC itself), and the table is bounded;
    - per device per minute: chat 30, voice 20, uploads 10, with a 429 and Retry-After;
    - the PC itself is never limited.
  - **Privileges:** deleting all chats or all memories is this-computer only.
  - **Redaction:** bare provider keys are masked in logs and in remote answers.
  - **SQL:** a test fails on any new SQL built from unreviewed parts, and injection strings are only text.
- **HTTPS on the local network** (the owner's choice):
  - with LAN access on, the network is served only over HTTPS (port 8443 or the next free one), with this PC's own certificate (ECDSA P-256, 2 years, in `secrets/`, never in a backup);
  - the fingerprint is shown on the PC;
  - plain HTTP stays on 127.0.0.1;
  - **phones paired over the old http:// address pair again once**.
- **Security headers:**
  - a Content-Security-Policy (inline start-up scripts allowed by hash only; no eval, no plugins, no framing) and nosniff, no-referrer, DENY and Permissions-Policy on everything the Windows app serves;
  - the standalone Web copy carries a `<meta>` policy;
  - the news-picture inline handler became a listener;
  - `web_csp_check.py` opens every tab and a Mermaid diagram in Chrome with a negative control.
- **Every chat on Windows:** `GET /conversations?limit&offset&q` (default 50 as before, at most 200, with total and next_offset); History has a title search and Show older.
- **Stall detection:**
  - chat and embedding calls to Ollama stop when nothing arrives for 300 s (chat) or 600 s (embeddings), with no cap on a long answer that keeps coming;
  - the page's stream reader stops after 330 s of silence;
  - nothing half-written is saved.
- **Docs:** `ABHIFY_RECOVERY_PROCEDURE.md` (new), `MEMBERSHIP_AND_REGISTRATION.md` and `MOBILE_SETUP.md` (referenced by the code, now written), `MOBILE_INSTALLATION.md` (HTTPS, fingerprint, pairing codes), and the backup sections of the install, update and release docs.

## [Unreleased: 10.0.0-dev.7]: gaps found by the 9.8 / 9.9 / 10.0 check: media in the privacy firewall, model downloads through the gate, the phone's Open button and Home review (source only)

A check of every 9.8, 9.9 and 10.0 deliverable against the code found these gaps; this step closes the ones below. What is still open is listed in `docs/ABHIFY_10_0_RELEASE_READINESS.md`.

- **Media in the privacy firewall (9.9 plan section 7), all three platforms.** Text from transcripts, images (text recognition and image answers) and audio is named as private in the firewall's source list on Windows, the Web and the phone (it was already refused as "unknown source"; now it is refused as private, with the reason shown). Three new shared firewall cases (51 in all) run on every platform.
- **Model downloads through the outbound gate (D9), Windows.** The speech model (Whisper) download now passes the gate and is recorded in the outbound activity log before it starts; a refused host stops it with a plain error. Ollama model downloads (Ollama fetches them itself) are recorded in the same log, so Integrations shows them.
- **"How do I ..." gets an Open button on the phone** (as on Windows and the Web): the answer comes as before, and a line under it offers "Open <page>" for the page the question is about.
- **"Your review" on the phone's Home (D3)**, as on Windows and the Web: this month's highlights, study days, lessons, focus minutes and goals completed, from the same review as Abhi overview, built off the main thread. It can be hidden or moved like every Home card; a phone with a saved card order gets it after Learning progress.

**Checks (automated only):** backend and Web 1,626 passed, 5 skipped, 0 failed; Android 967 tests, 0 failures, lint 0. New: `test_media_privacy_100.py`, `GuideOpen100Test`, `HomeReview100Test`.

## [Unreleased: 10.0.0-dev.6]: one user guide and release helpers (source only)

**One user guide (plan 2.7).** The in-app guide (the text Abhi uses to answer "how do I ...", the same on Windows, Web and the phone) now covers 9.9 and 10.0: transcripts and their sections, search and exports; reading text in images, scanned PDFs, Hindi, the camera and Share to Abhify; Chart this; commands in chat; Running now; Integrations; Personalization and accessibility; the Web backup. `docs/ABHIFY_USER_GUIDE.md` is made from it by `packaging/release/make_user_guide.py`, and a test fails when the two differ.

**Release helpers.** `packaging/release/set_version.py` sets the version in all 11 places at once (version.py, the Web cache names, What's new, gradle versionCode and versionName, the phone's What's new and the test pins), and writes nothing when a place isn't found exactly once.

## [Unreleased: 10.0.0-dev.5]: Personalization in one place, accessibility, a Web backup and the model fallback (source only)

**Personalization in one place (plan 2.4).** Windows and Web Settings: one "Personalization" category holds Appearance, Answer style and AI personalization (they were three categories); Voice has its own. "Open personalization" in chat or the launcher goes straight there. The phone's Personalization was already one section of Settings; its page entry opens Settings.

**Accessibility (plan 2.6).**
- **High contrast:** Windows and Web (Appearance → High contrast, and automatically when the system asks for more contrast), stronger text, borders and focus rings; Windows' forced-colours mode keeps every control and chart outlined. Phone: Settings → Appearance → High contrast (secondary text and lines as strong as the main text).
- **Reduce animations on the phone:** an in-app switch, as well as the phone's own setting (the Web app already had one).
- **Real dialogs (Windows and Web):** every sheet is marked modal; focus moves into it when it opens, Tab stays inside the one on top, and focus returns to where you were when it closes.
- **TalkBack:** emoji used as icons are no longer read out; each row's label says what it is.

**A backup for the Web app (D11).** Settings → Privacy & data → Backup of this browser: everything the app keeps in this browser (its saved settings and data, and the in-browser AI's chats and memories), encrypted with your passphrase (PBKDF2-SHA-256 with 310,000 rounds, AES-256-GCM, the browser's own Web Crypto), saved as a file. Downloaded AI models are not included. Restoring first saves a backup of what is in the browser now, then puts the backup's settings back and adds its chats and memories, and reloads the page once. Nothing is sent anywhere.

**The model fallback chain (plan 2.6), Windows.** When the chosen model on this computer fails to load and another local model worked last time, that model answers this one message and the chat says so ("big:70b couldn't load, so qwen2.5:7b … answered this message"). The conversation keeps its model. Online models never stand in; when Ollama itself isn't running, the error is shown as before. In a streamed answer the fallback is used only if no text had appeared yet.

**Checks (automated only):** backend and Web 1,619 passed, 5 skipped and 1 failed in the full run (a guard that `app.js` reloads the page only after an app update: the restore's one reload moved into the backup module); then it and the backup tests pass. Android 964 tests, 0 failures, lint 0. New: `test_web_backup_100.py` (round trip, wrong passphrase, changed file, newer version, nothing readable in the file), `test_fallback_100.py`, `Access100Test`. SHELL_REV `ui1000.6`.

## [Unreleased: 10.0.0-dev.4]: Integrations, the remaining privacy switches, Related items, and every download through the firewall (source only)

**Integrations (all three platforms; approved plan 2.5, D8).** One page lists every outside connection the app can make: whether it is on, when it was last used, what leaves the device, the Privacy Center switch that gates it, and how to turn it off. There are no plugins; nothing else can connect.
- **Windows** (`GET /integrations`, `GET /integrations/activity`): turning a connection off uses the feature's own existing setting (online AI, live information, Google Drive, phone companion), so nothing new can change your data. The activity log merges the firewall's decisions, requests without your content, the tools answers used and Privacy Center changes; it never records text, addresses or keys.
- **Phone:** the phone's connections, each with "Open its settings", and the firewall's log (time, host, decision).
- **Web:** the connections the Web app has (news feeds only).

**Weather and exchange rates on the phone get a switch (D10).** Privacy Center → Live information → "Weather and exchange rates" (`live.info.online`, phone only). An existing phone keeps its current setting (on unless you had turned live information off); a new phone is asked. The switch and the live-information setting are one: changing either changes both.

**Missing privacy checks added.**
- **Windows Knowledge Graph (D6):** Study lessons, STAR stories and research notebooks now appear only with "Your projects and to-dos" on, like projects and goals (on for existing installs, so nothing changes today). I used this switch rather than the Study switches, because those also depend on the memory switch and would have hidden lessons whenever memory is off.
- **Phone project agents:** reading a project now needs "Your projects and to-dos", and comparing documents needs "Your documents", like the Windows agents (both on for existing installs).

**Every download goes through the firewall (D9, Windows).** App-update checks and packages (only the addresses you configured and the signed manifest names), automatic setup, natural-voice and wake-word downloads now pass the content-free gate and are logged by host. News feeds and article pages did since dev.1.

**Related items (plan 2.3).** Windows projects and transcripts show a "Related" list: the same links the Knowledge Graph finds (recorded ones first), behind the same switches, each opening where it lives. **Phone Graph:** every kind of item now opens where it lives (documents, projects, to-dos, goals, lessons and stories were not clickable before).

**Not done in this step:** career items in the phone's Graph (planned; the phone's career data has no stable ids for links yet).

**Checks (automated only):** backend and Web 1,614 passed, 5 skipped and 1 failed in the full run (the new activity route was documented with a query string the route check doesn't read; reworded, it passes). Android 962 tests, 0 failures, lint 0. New: `test_integrations_100.py`, the D6, updates and downloads checks in `test_egress_100.py`, `Integrations100Test`. One older test (`test_setup_manager`'s resumable download against a local http server) now swaps in a pass-through gate: the gate rightly refuses plain http to this computer. SHELL_REV `ui1000.5`.

## [Unreleased: 10.0.0 study]: write or edit your own course, module tests, Course MCQs tab (source only, not built)
- **Custom tab (Study, all three platforms):** write a course yourself (modules and lessons, no AI needed) or let the AI draft one from a topic, then edit it: rename, reorder, add or remove modules and lessons. Progress stays with the lessons you keep; removing a finished lesson asks first; removed ids are never reused. Ready-made courses stay read-only.
- **Module tests:** 10 questions on one module, scored at the end; 70% passes and the best score is kept (shown on the Roadmap and in Course MCQs). Each answer also counts for mastery and review, like practice.
- **Course MCQs tab:** pick any course, then practise one module, all modules or weak topics first, or take a module test. The course's "Practice" tab is now called "MCQs", and every Roadmap module has "MCQs" and "Module test".
- Shared rules in `backend/course_edit.py` (reference), `frontend/study-core.js` and Android `learn/CourseEdit.kt`, checked against `tests/data/course_edit_cases.json` on all three. New routes: `POST /learn/courses/own`, `PUT /learn/courses/{cid}/outline`, `POST /learn/courses/{cid}/test`. Test scores are stored in each course in the existing Study data (no schema change). Web shell revision ui1000.4.

## [Unreleased: 10.0.0-dev.3]: the command center: open pages, search and start things from chat (source only)

**Say it in chat (all three platforms; approved plan 2.2, D4/D5).** The shared intent rules from dev.1 now run before anything else in the chat. Nothing is sent anywhere to decide; anything else you type is answered exactly as before.
- **Open a page, at once:** "open my calendar", "show transcripts", "go to settings", "take me to my goals", and in Hinglish "calendar kholo", "mera goals dikhao". The chat says "Opened Calendar." A page the app doesn't have (for example the image page in the Web app) is answered normally instead.
- **Search, at once:** "find documents about RAG", "search for vector databases", "where did I note the wifi password?". Windows and Web open the search panel with your words; the phone opens Search and runs it.
- **Proposals, never done for you:**
  - "start an AI task to summarise this week's news": Windows opens AI tasks with the request filled in; you choose what it reads and press Start. The Web app and the phone offer it as an agent plan;
  - "create a project called Thesis": Projects opens with the name filled in; you press Create;
  - "create a learning plan for MLOps for the next month": the Learning agent's plan is offered (Plan it, then Start).
- **"How do I …?" (Windows and Web):** a question about a page ("how do I add a goal?", "where is the calendar?") gets the usual answer with an "Open Goals & habits" button first. The phone gets this in a later step.
- Questions are never commands ("how do I open settings?" is answered, not acted on).

**Shared rules:** `guide_target` added to `intent_core.py` / `intent-core.js` / `IntentCore.kt` (10 shared cases, with the 38 intent cases). The phone reads the page list through a small `Pages` loader.

**Checks (automated only):** backend and Web 1,602 passed, 5 skipped, 0 failed; Android 952 tests, 0 failures, lint 0. New: `test_command_100.py` (the chat handler in Node on Windows and Web: what opens, what is filled in but not started, what is offered, what is answered as before), `Command100Test`. SHELL_REV `ui1000.3`.

## [Unreleased: 10.0.0-dev.2]: one workspace: Running now, one page list for navigation, Home with your review, the Knowledge hub (source only)

**Running now (all three platforms; roadmap 7.7 "agents are inspectable and cancellable").** One page lists everything working in the background, each with Cancel and Open; work waiting for your answer comes first. It refreshes while open.
- **Windows** (`GET /running`): AI tasks, agent workflows (running, paused or waiting for your answer), Knowledge documents being indexed, model downloads, automatic setup and an update download. Each Cancel uses the feature's own cancel, so work done so far is kept as before.
- **Phone:** agent workflows, AI tasks, other AI jobs, model downloads, a transcription and a document import.
- **Web:** this browser's active agent workflows.
- Launcher, More, the palette and quick access; it is also in the page list.

**One list of pages draws the navigation (D3, plan 2.1).**
- **Windows and Web:** the command palette now lists every page from `destinations.json`, and finds a page by the words people use for it ("agenda" finds Calendar). The duplicates the audit found are gone ("Monthly review", "Connections" and "Habits (check in)" were three more ways to the same two pages). Commands and deep links that aren't pages stay as they were.
- **Every launcher, sidebar and phone quick-access entry is checked against the list** (labels and icons). Fixed on the way: the phone launcher showed Goals with ✅ (the AI tasks icon), Research was 🔍 in one list and 🔎 in another, Settings 🎛 and ⚙; the Windows sidebar said "System" where the launcher says "System & data". The phone keeps its own wording where it differs ("My skills", "Model Hub", "Privacy"), recorded in the list.

**Home with your review (D3).** Windows and Web Home has a "Your review" section: this month's highlights and numbers (study days, lessons, focus minutes, goals completed) with "Open the full review". It can be hidden or reordered in Customize Home like the other sections. The full overview stays where it was.

**One Knowledge hub (D3).** The Knowledge page (Windows and Web) and the phone's Knowledge tab now link everything you keep from one row: Transcripts, Research, Memory, Projects and Connections (Graph); on the phone also Knowledge Center. Every page stays as it is; nothing was removed.

**Not done in this step, on purpose:** the phone keeps its two search pages (Search and Knowledge Center) until the command center's search arrives in dev.3, so nothing you use today disappears before its replacement exists.

**Checks (automated only):** backend and Web 1,595 passed, 5 skipped and 4 failed in the full run, all four older tests pinning the exact palette entries or Home sections that this step deliberately changed; updated to check the page list instead, they pass (31). Android 950 tests, 0 failures, lint 0. New: `test_running_100.py`, page-list checks for the launcher and sidebar (Windows/Web) and for the launcher and quick access (phone), `Workspace100Test`.

## [Unreleased: 10.0.0-dev.1]: foundations, and backups that cover all your data (source only)

**Backups cover everything (approved D1, the 9.9.1 data-safety fix, folded into dev.1 by the owner's request to start 10.0).**
- **Windows** backups now include `data/transcripts/` (9.9), `workflows.json` and `agent_runs.json` (9.7) and `reminders.json`. Restore works as before: the current copy of each item is kept aside, never deleted.
- **Phone** backups now include `study.json` (all Study courses), `routines.json`, `workflows.json`, `agent_runs.json`, `task_meta.json`, `task_reminders.json`, `knowledge_updates.json`, and the tables `card_reviews` (9.8 review history), `quiz_answers`, `interview_views`, `memory_dismissed` and `workspace_links` (project links, with each linked chat, document or memory remapped on restore). Restore stays additive: it never overwrites or deletes.
- **A data inventory on each platform:** everything the app writes is either backed up or listed with the reason it is left out (search indexes, caches, downloaded models and voices, device and sync records, Graph corrections by design). A test fails when a new file or table is in neither list.
- Found and fixed on the way: restoring a table keyed by text (viewed interview questions) failed; the duplicate check now uses SQLite's row id.

**Foundations (approved plan, dev.1):**
- **One list of pages** (`destinations.json`, identical on all three platforms): 34 pages with their group, icon, the words people use for them, and their key on each platform; tests check every key exists. Navigation is drawn from it in dev.2.
- **Command center rules** (`intent_core.py` / `intent-core.js` / `IntentCore.kt`, 38 shared cases): open a page ("open my calendar", "calendar kholo"), search ("find documents about RAG", "where did I note …"), start an AI task, create a project, create a study plan. Questions ("how do I open settings?") are never commands. Wired into chat in dev.3; opening and searching will run at once, the rest will be proposals (D4).
- **Connector registry** (`connectors.json`, identical on all three platforms): every existing outside connection with its hosts, Privacy Center switches, what leaves the device, its risk and how to disconnect. No new connection (D8).
- **Outbound gate for requests without your content (D9), Windows:** news feeds pass the Privacy Firewall's new gate (only the listed publishers; every redirect hop public https) and article pages you open are logged too, in their own log (hosts only, never addresses or text). Updates and downloads follow in dev.4.
- **Tool log, Windows:** the tools each local answer used (names only, never the question or results), for the Integrations page.

**Repository:** the release scripts in `packaging/release/` had never been committed (the `release/` ignore rule also matched them since 9.2); they are now in git, so the tests that use them pass in a clean checkout.

**Checks (automated only):** backend and Web 1,593 passed, 5 skipped, 3 failed in the full run, then 0 after the fix: two needed the release scripts now committed, one was a speed limit that failed while the phone suite ran at the same time and passes alone; Android 947 tests, 0 failures, lint 0. New: `test_data_inventory_100.py`, `test_foundations_100.py`, `test_egress_100.py`, `Backup100Test`, `Foundations100Test`.

## [9.9.0]: Multimodal 2.0 (2026-12-28)

This is the release of the approved 9.9 plan (dev.1 to dev.5 below), built as a local release in `release/Abhify.AI-9.9.0`. It is not published and **not yet validated by the owner on a real phone or computer.**
- Text in images (Windows OCR, Hindi on the phone), Share to Abhify and Take a photo on the phone, Transcripts on all three platforms (with transcription on capable phones and video scenes on Windows), one knowledge search with times in citations, and Chart this on all three platforms.
- Android versionCode `9090099`.
- No new Android permission and no database schema change (Android stays v17, Windows v7). New dependencies: pywinrt on Windows (about 0.5 MB), ML Kit's Devanagari text model on Android (about 2 MB).
- Same package and signing key, so it installs over 9.8.0 and keeps all data.
- Details: `docs/ABHIFY_9_9_0_RELEASE_NOTES.md`. Checks and open items: `docs/ABHIFY_9_9_RELEASE_READINESS.md`.

## [Unreleased: 9.9.0-dev.5]: Chart this on all three platforms, media timings in the phone's Speed check, Sandbox step for transcripts (source only, built as 9.9.0)

**Chart this (all three platforms; no model, nothing stored or sent).**
- Turn a table into a bar, line or pie chart on the device: a CSV, TSV or text file, an Excel file (Windows and the phone: the first sheet; the Web asks you to save it as CSV), a pasted table, or the text read from an image ("Chart this" next to "Read the text" on Windows and in "Text from an image" on the phone).
- One shared rule decides the chart: dates or months make a line, otherwise bars; a pie only when you ask and the numbers allow it. Three new shared rules read the table: `rows_from_lines` (text read from an image: "Jan 1,250 980", OCR's "1 ,250" joined back), `rows_from_cells` (Excel as Abhify reads it, the first sheet) and `rows_from_text` (CSV only when it really is CSV, so "1,250" stays one number); 21 new shared cases (171 in all).
- Drawing: one y-axis from zero, thin bars with a surface gap, 2 px lines with markers, a recessive grid, up to 7 pie slices with the rest in "Other", and a fixed colour order checked for colour-blind separation on the light and dark themes (`--chart-*` tokens). Every chart has the summary sentence, a legend for 2+ series (values and percentages for a pie), a hover title on each mark, and a table view; Copy the summary, Download .svg (Windows/Web), Ask about it in chat.
- Windows: `POST /media/chart` reads a CSV, TSV, text or Excel file into rows (10 MB limit); nothing is kept.

**Measurements.** The phone's Speed check also times text recognition on one page (the synthetic sample, with the Hindi-and-English model when that setting is on). Windows timings (OCR per page, transcription per minute of audio, video scenes per minute) are measured for the 9.9.0 readiness document.

**Windows Sandbox:** new step `transcripts_keep_text_only`: an imported subtitle file is kept as one JSON file of text and times, and exports as WebVTT.

**Checks (automated only):** backend and Web 1,588 passed, 3 skipped, 0 failed; Android 943 tests, 0 failures, lint 0; charts rendered in headless Chrome on both themes and looked at (bars were first flattened by the app's own `.bar` style, fixed). SHELL_REV `ui990.5`.

## [Unreleased: 9.9.0-dev.4]: one knowledge search: transcripts, video scenes and image text in search, notebooks and the Graph, with times in citations (source only, built as 9.9.0)

**Three new Privacy Center switches (D11), all off until you turn them on:**
- **Search my transcripts** (`search.transcripts.local`, Windows, Android, Web);
- **Search text read from images** (`search.image_text.local`, Windows: readings saved to Knowledge from Ask about an image);
- **Search video scenes** (`search.video_scenes.local`, Windows: scene descriptions saved with a video's transcript).
Each also needs local search itself ("Local semantic search" / "Search my chats, memories and Study"); image text also needs "Your documents".

**Windows.**
- **Local search** finds lines in saved transcripts (indexed in windows of about a minute), described video scenes and image text, each with its shared citation: "talk.mp3, 12:40", "lecture.mp4, scene at 01:00", "Screenshot … (image text).md, image text". A transcript result opens Transcripts at that time.
- **Research notebooks** can pin them (new source kinds transcript, video scene, image text on all three platforms' notebook rules).
- **Knowledge Graph:** saved transcripts appear as items and link by shared words like everything else.
- **Answers:** a Knowledge excerpt of a saved transcript is cited with its time ("talk (transcript).md, 01:30"), and every time an answer mentions is checked against that transcript (shared rule, 2 s tolerance). A time that isn't there gets a note under the answer: "Check: 05:00 is not a time in the transcript quoted, so that part may be wrong."
- No new route, no database change: the existing search index gains the new kinds and drops them when a switch is turned off.

**Phone.** Search shows matching transcript lines ("📝 Transcript · talk, 01:30") with both switches on; tapping one opens Transcripts from that time.

**Web.** The search box finds lines in the transcripts kept in this browser, with their times, behind "Search my transcripts"; a result opens Transcripts at that time. SHELL_REV `ui990.4`.

**Checks (automated only):** backend and Web 1,586 passed, 3 skipped, 0 failed; Android 942 tests, 0 failures, lint 0. New: `test_search_media_99.py` (each switch, timed windows, image text, notebooks, Graph, cited times and the check), Web search in Node, phone gating.

## [Unreleased: 9.9.0-dev.3]: Transcripts on all three platforms, video scenes on Windows, transcription on capable phones, speech language (source only, built as 9.9.0)

**Transcripts (D7: text and times only, never audio).**
- **New Privacy Center switch "Keep transcripts you save"** (`media.transcripts.local`, Audio and video) on Windows, Android and the Web, undecided until you choose. Without it a transcript is shown once and nothing is kept; saved ones stay until you delete them.
- **Windows:** after "Transcribe audio or video", **Save to Transcripts**. The new Transcripts page lists saved and imported transcripts, each with sections (pauses and topic changes, no model), search with times, `.srt` / `.vtt` / `.md` export, "Ask about it in chat", "Add to Knowledge", rename and delete. Stored as one small JSON file per transcript in `data/transcripts/`; no database change. **Correction (2026-12-28): that folder is not yet in Windows backups; fix proposed as 9.9.1.**
- **Web:** the same Transcripts page, kept in this browser; you add `.srt`, `.vtt`, `.txt` or `.md` files (the Web app doesn't transcribe audio itself, owner decision).
- **Phone:** Transcripts (launcher and More): add a subtitle or transcript file, see sections, search, share `.srt` / `.vtt` / `.md`, ask about it in chat. A saved transcript is a Library document of the new kind "Transcript" in the Windows app's `.md` layout, so "Ask your documents" can quote it with its times. Additive: a new value in the existing kind column, no new column or table.
- **Import:** `.srt` and `.vtt` cues, timed text (`[12:40] text`, `0:12 - text`, or a time on its own line, as Abhify's own `.md` export and copied video transcripts have) and plain text (one line per paragraph, no times). One shared rule on all three platforms (`parse_transcript`, 12 new shared cases), and the same `.md` layout everywhere (3 shared cases).

**Transcribing on the phone (D8, revised by the owner on 2026-12-23: auto-detect).**
- On Android 13 and later, when the phone has an **on-device** speech recognizer that accepts audio files, "Transcribe a recording or video…" turns an audio file, or a video's sound track, into a transcript on the phone.
- How: Android's own decoder reads the sound into 16 kHz mono in the app's cache (deleted afterwards); it is split at pauses into pieces of 4–20 s, and each piece goes to the on-device recognizer, so every line has its start time. The standard recognizer, which may send audio online, is never used for files. No new permission (the existing microphone permission, which the recognizer needs), no library, no download.
- Checked each time the screen opens. Phones without it (older Android, no on-device recognizer) see why, and the file import. If a phone's recognizer refuses audio files, that is remembered until the next Android update, then tried again. Up to 2 hours per file; keep the screen open while it works.
- **Not yet proven on a real phone:** support differs between phones and the emulator has no on-device recognizer, so this needs your phone test.

**Windows: video scenes (D9, off by default, per video).** "Transcribe audio or video" gains "Videos: also find the scenes": only the keyframes are decoded (fast), and a new scene starts where the picture changes strongly; times are keyframe times (within a few seconds of the cut). Optionally the image model on this computer describes each scene in one line (slow; at most 40 scenes). Scenes are saved with the transcript and listed in its `.md` export. Frames are kept only in memory, and only for scenes being described.

**Language you speak (Windows and Web).** Settings → Voice → Language you speak: Automatic, English or Hindi, for the microphone in Chat, Voice-first mode and Study's mock interview (Study's browser mic was fixed to US English). "Transcribe audio or video" has its own language choice.

**Also:** `media-core.js` (dev.1) was missing from the Web app's offline files; it and the new `media-ui.js` are now cached (SHELL_REV `ui990.3`). The voice conversation mode already existed (Hands-free, Voice-first), so nothing was added there.

**Checks (automated only; not yet tested on a real phone or in a browser by hand):** backend and Web 1,580 passed, 3 skipped, 0 failed (the full run found 2 failures in the shared-case runners, fixed, and those files re-ran clean); Android 942 tests, 0 failures, lint 0. New: `test_transcripts_99.py` (library, permission, export round trip, real video scenes from a generated clip), `test_media_ui_99.py` (Web page in Node: identical `.md` to Windows), `Transcripts99Test` (same `.md` on the phone, splitting at pauses, resampling, when the phone may transcribe).

## [Unreleased: 9.9.0-dev.2]: text in images and scanned PDFs on Windows; Share to Abhify, Hindi text and the camera on the phone (source only, built as 9.9.0)

**Windows: Windows' own text recognition (owner decision D2).**
- **What it reads:**
  - "Ask about an image" gains **Read the text**: the text in a photo, screenshot or scan, read by Windows on this computer. No image model or download is needed. You can correct the text, copy it, ask about it in chat, save it to Knowledge or add it to a research notebook.
  - **Scanned PDFs:** pages without a text layer are now read in Knowledge uploads, Chat attachments and watched folders. Answers cite them as "page 3, OCR". Before, such PDFs were refused and such pages skipped.
- **Screenshots:** paste one (Ctrl+V) or drop an image into the panel. A pasted screenshot is named with its date and time.
- **Permission:** a new Privacy Center switch, **Read text in images** (`media.ocr.local`), undecided until you choose; the panel asks the first time. Without it nothing is read and scanned pages are skipped, as before.
- **Languages:** the ones installed in Windows. Hindi needs Windows' Hindi language pack, and the app says how to add it. Nothing is installed by the app.
- **Speed (this PC):** 10 dense scanned pages (30 lines each) in 4.3 s, the median of 3 runs (the plan's target: under 30 s).
- **New dependency:** the small pywinrt packages (MIT, about 0.5 MB): `winrt-runtime` 4.2.1 and eight Windows namespace packages, 4!10.0.28000.2957.
  - Added to `requirements.txt` (Windows only) and to the hash-locked `requirements.lock`; every other pinned version is unchanged.
  - A new Sandbox step checks OCR in the installed app.
- **New routes:** `GET /ocr/status`, `POST /ocr/image`.

**Phone.**
- **Share to Abhify:** share images, PDFs or text from the gallery, a screenshot or another app.
  - Images and PDFs become a chat attachment, read on this phone with the usual text-recognition question.
  - Shared text goes into the chat box (not sent).
  - A share during first-run setup isn't taken.
- **Hindi text in images (D4):**
  - Settings → Documents → **Text in images: English / Hindi and English**, using ML Kit's Devanagari model (bundled, about 2 MB).
  - English stays the default, as before.
- **Take a photo (D5):** on "Text from an image", through the phone's own camera app. The photo is saved in the app's cache and deleted after it is read.

**No new permission** on any platform (no camera or media permission). No database change. Nothing leaves the device. SHELL_REV `ui990.2`.

## [Unreleased: 9.9.0-dev.1]: the shared media rules, and image models that fit this computer (source only, built as 9.9.0)

The first step of the approved 9.9 plan, Multimodal 2.0 (`docs/ABHIFY_9_9_IMPLEMENTATION_PLAN.md`), on the branch `dev/9.9.0` from 9.8.0 final.

**New shared rules** (`backend/media_core.py`, `frontend/media-core.js`, Android `media/MediaCore.kt`), pinned by 138 cases in `backend/tests/data/media_cases.json`. No screens use them yet. They cover:
- **Times and subtitles:** clock times ("12:40", "1:02:03"); reading `.srt` and `.vtt` into timed segments (cue settings, styling tags and NOTE/STYLE blocks left out); writing both formats back.
- **Transcripts:** sections at long pauses and topic changes (no AI model), each with a title; search with times, including "quoted phrases".
- **Citations:**
  - one reference for every source: "report.pdf, page 3", "lecture.mp4, 12:40", "photo.png, image text";
  - a check that every time an answer cites exists in the transcript.
- **Charts from data:**
  - reading CSV (comma, semicolon or tab, quoted cells);
  - numbers such as "1,250", "1,00,000", "₹ 400", "12.5%" and "(40)";
  - a bar, line or pie series with a one-line text summary for screen readers.
- **Model fit:** whether a model fits a device (memory, graphics memory, free disk), with the reason. A model that doesn't fit is never recommended.

**Windows, image questions (Ask about an image):**
- **Fit:** each image model now says whether it fits this computer, and why; the one that fits best is marked "Recommended for this computer". Downloading a model that is too big asks with a warning first.
- **Model choice:** when more than one image model is installed, the question picks it. Charts, tables and documents go to granite3.2-vision; reading text and screenshots to qwen2.5vl; anything else to the best all-round model. A model that doesn't fit is used only when it's the only one.
- **Fixes:**
  - the disk-space check before a download now uses the real size of image models (it assumed 5 GB);
  - the Model Hub now labels qwen2.5vl and moondream as image models.

SHELL_REV `ui990.1`. No database, permission or network change. Nothing new leaves the device.

## [9.8.0]: Learning & Career (2026-12-23)

This is the release of the approved 9.8 plan (dev.1 to dev.5 below), built as a local release in `release/Abhify.AI-9.8.0`. It is not published. **Validated by the owner on the phone and the computer on 2026-12-23.**
- Four-button review with one Due today list, course practice interviews with 61 written GenAI questions, "What do I still need for this job?", and the Learning progress page, on all three platforms.
- Android versionCode `9080099`.
- No new permissions, no new dependencies and no database schema change (Android stays v17, Windows v7). New fields are added to the existing Study files.
- Same package and signing key, so it installs over 9.7.0 and keeps all data.
- Details: `docs/ABHIFY_9_8_0_RELEASE_NOTES.md`. Checks and open items: `docs/ABHIFY_9_8_RELEASE_READINESS.md`.

## [Unreleased: 9.8.0-dev.5]: the Learning progress page (source only, built as 9.8.0)

- **Study → Progress** (new, on all three platforms): one page across your courses, built only from your own records (nothing estimated, nothing sent):
  - **Last 12 weeks:** an activity calendar (reviews, lessons finished, practice interviews, active days).
  - **Courses:** lessons done and percent for each course, and lessons finished per week (last 8 weeks).
  - **Reviews:** due today (and how many wait), remembered % (30 days), reviews in the last 30 days, review streak, reviews per day (14 days) and the 30-day forecast.
  - **Practice interviews:** the score line for each course, with whether it is going up, down or steady.
  - **Skills:** My skills overall, with a link to the job check.
  - Every chart has a text summary for screen readers. Charts are plain SVG (Windows, Web) and Compose Canvas (phone); no new library.
- The same shared rule (`learning_core.dashboard`, 82 shared cases) on all three platforms. New route (Windows): `GET /learn/progress` (read-only).
- **Fixes found while checking the screens in a browser:** in the job check, gap rows now wrap on a phone (the Learn and Practise buttons were pushed off screen) and the skill chips wrap; the interview header no longer repeats the module name.

## [Unreleased: 9.8.0-dev.4]: "What do I still need for this job?" (source only, built as 9.8.0)

- **One job check** on all three platforms. Each skill a job asks for is marked have / developing / not practised from **My skills** (and the skills you list). Your résumé is optional and counts for that check only; it is never stored.
- **Every gap links to the module that teaches it**, using the shared rule from dev.1: GenAI skills go to the GenAI course, and a course you've started comes first. Each gap offers:
  - **Learn:** opens that course at its roadmap (the course is added to My courses first if you haven't started it).
  - **Practise:** a 4-question practice interview on that module (dev.3).
  - **Plan:** the existing day-by-day interview plan, with the job description filled in.
- **Windows and Web:** Skills & jobs → Jobs has a new "What do I still need for this job?" card (with "Save this job"), and a saved job's "Skill match" now shows the same linked gaps. Study's interview-plan form links to it.
- **Phone:** Career → Match has a new "What do I still need? (My skills)" panel for your saved job descriptions (Career's existing list, not a second one), with an option to also count your active resume.
- **New route (Windows):** `POST /career/check`; `GET /career/jobs/{id}/match` also returns `gaps`.
- **No data change:** nothing new is stored.

## [Unreleased: 9.8.0-dev.3]: practice interview on a course or one module (source only, built as 9.8.0)

- **New "Interview" tab on every course** (Windows, Web, phone): a practice interview on the whole course or on one module, with 4–10 questions.
- **Written GenAI question set:** 61 interview questions over all 14 modules of the Generative & Agentic AI Engineer course (concepts, practical and system-design questions), each with a 3–4 point model answer outline. After you answer, "A good answer covers" shows the outline; it is also in the transcript.
  - The same file on all three platforms: `backend/interview_bank.json`, `frontend/interview-bank.json`, Android `assets/interview_bank.json` (a test keeps them identical). The Windows package now includes it.
- **Other courses** get one question per lesson ("Explain …, and give an example") until they have their own written set.
- **Choosing questions** (shared rule, the same on all three platforms): questions you haven't had in this course come first, spread across the modules, with one behavioural (STAR) question in about four. No model is needed to start; the answers are scored as before by the model on your device (relevance, depth, structure, quotes checked against your answer).
- **History per course:** each course lists its earlier interviews with the module and score, and the score trend. The last 20 interviews of each course are kept, plus the last 20 general mock interviews (before: 20 in all).
- **Unchanged:** the general mock interview (from your interview plan or weakest skills).
- **Data:** additive fields on interview sessions (`course_id`, `course`, `module_id`, `module`; per question `qid`, `module`, `outline`). No database change.

## [Unreleased: 9.8.0-dev.2]: four-button review on all three platforms (source only, built as 9.8.0)

- **Four buttons (Again / Hard / Good / Easy)** on flashcards, each showing when the card comes back. Windows, the Web and the phone use the same shared rule.
  - Your existing cards keep their due day; on their next review they continue from their old step.
  - The two-button answer still works for older callers ("I remembered" = Good).
  - Missed quiz questions keep their timing: a first miss comes back tomorrow, a repeated miss the same day.
  - One change to know: a brand-new card answered Good now comes back in 1 day (it was 3); Easy gives 3 days.
  - Cards are no longer retired after 5 right answers; their gaps keep growing (up to 180 days).
- **One "Due today" queue** (renamed from Daily revision) across all courses, flashcards and missed questions, oldest first, at most 50 a day. The rest wait for the next days and the count is shown.
  - On the phone, Studio deck cards due are shown next to it with a "Review Studio decks" button; the daily Study reminder now counts them too.
- **Review statistics** on Study Today: reviewed today, last 7 days, remembered % (last 30 days), review streak, and a 7-day bar chart of what's coming up (with a text summary for screen readers).
- **Review reminder, off by default.** Windows: one notice a day while Abhify is open. Web: one notice inside the app while it is open. Phone: the existing daily Study reminder.
- **Data:** additive fields only (`ease`, `interval`, `reviews` on cards and missed questions; `review_log`, at most 5,000 entries; `settings.review_reminder`). No database change.
- **New routes (Windows):** `GET /learn/review/today`, `PUT /learn/review/reminder`; `POST /learn/cards/{id}` also takes `grade`.

## [Unreleased: 9.8.0-dev.1]: the shared Learning & Career rules, and the Home learning card fix (source only, built as 9.8.0)

The first step of the approved 9.8 plan (`docs/ABHIFY_9_8_IMPLEMENTATION_PLAN.md`). The owner chose to begin before 9.7.0 is validated (D1 changed).

**New shared rules** (`backend/learning_core.py`, `frontend/learning-core.js`, Android `learn/LearningCore.kt`), pinned by 62 cases in `backend/tests/data/learning_cases.json`. No screens use them yet.
- **Review:** one four-button scheduler (Again / Hard / Good / Easy, D2), with the same steps as Android's deck scheduler but in whole days.
  - **Migration:** existing Study cards keep their due day. On their next review they start from the interval of their old step (for example step 1 → 3 days) with ease 2.5. The two-button answer maps to Good / Again.
  - **Due today:** one queue, oldest first, at most 50 a day; the rest wait for the next days (D4).
  - **Also:** a 30-day forecast, a review log capped at 5,000 entries, and statistics (today, 7 and 30 days, how much was remembered, streak).
- **Job gaps:** each skill a job asks for is linked to the module that teaches it best (D6), checked in this order:
  1. a course you've started;
  2. the course covering most of the job's skills;
  3. a module whose title names the skill;
  4. the more focused module.

  So "RAG" for a GenAI job opens the GenAI course's RAG module, not the general AI/ML course.
- **Dashboard series:** per day and per 7-day week, the 12-week activity calendar with 5 levels, and a score trend (up / down / flat).
- Rounding is half up in every language.

**Fixed (Android):** Home's "Learning progress" card never showed Study courses, because the course and lesson counts were never passed. It now shows them, and counts Study's due cards and missed questions with the decks' (one Due today count, D3). `StudyService.Snapshot` gains `lessonsDone` (additive).

Tests: `backend/tests/test_learning_98.py` (Python, the JS port in Node, the three course-file copies) and Android `LearningCore98Test` (the shared cases and the Home card).

## [9.7.0]: the Agent Workspace (2026-12-22)

This is the release of the approved 9.7 plan (dev.1 to dev.5 below), built as a local release in `release/Abhify.AI-9.7.0`. It is not published. **Validated by the owner on the phone and the computer on 2026-12-23.**
- Android versionCode `9070099`.
- No new permissions, no new dependencies and no database schema change (Android stays v17, Windows v7). Workflows are kept in a JSON file.
- Same package and signing key, so it installs over 9.6.0 and keeps all data; 9.6.0 can be installed back over it.
- Details: `docs/ABHIFY_9_7_0_RELEASE_NOTES.md`. Checks and open items: `docs/ABHIFY_9_7_RELEASE_READINESS.md`.

## [Unreleased: 9.7.0-dev.5]: search by meaning for agents, the phone Speed check, Windows speed comparison (source only, built as 9.7.0)

**Search by meaning for agents.** Every search now starts its result with a line saying how it was found.
- **Windows:** agents already searched by meaning through the local embedding model, when Ollama is running. Otherwise they match words.
- **Phone (new):** memories, chats and notes are searched by meaning when:
  - the embedding model is already installed (Model Hub → Semantic search), and
  - "Local semantic search" is on.

  Each kind has its own small index beside the Knowledge Center's, and only changed items are embedded again. Otherwise, or on any failure, the phone matches words.
- **Web:** matches words, and says so. There is no embedding model in the browser, and adding one would be a large download.
- Nothing is downloaded and nothing leaves the device.
- **Not changed:** chat's personal context (earlier chats) still matches words on every platform. Ranking it by meaning would have to fit chat's 0.6-second limit for personal context, and that was validated in 9.6.0. It is left for a later step with the owner's OK.

**Phone Speed check** (Model Hub → In use → Speed check). It runs Benchmark's fixed test, which is unchanged: Benchmark's code now sits in one shared function with the same text and the same saved record. It then times a 5-step agent run on the same model: Learning's writing steps, each one given the one before, up to 96 tokens each. That run isn't saved as a workflow. Then it compares with the owner's 9.6.0 Benchmark, with this limit:
- model load, first token and tokens/s within 10 %;
- no rise in memory while the model is loaded (2 % noise allowed).

The comparison is made only for the same model, context and threads on a real phone, never on an emulator. The report is kept as `speed_check.txt` in the app folder, with Copy result; nothing is sent. Tests: `SpeedCheck97Test` (5).

**Windows speed comparison** (`packaging/perf`, throw-away data). See `docs/ABHIFY_9_7_RELEASE_READINESS.md`.

## [Unreleased: 9.7.0-dev.4, part 2]: agents create things after you approve the exact list; chat offers a workflow (source only, built as 9.7.0)

**Creating things (owner decisions, 2026-12-22): exact list first; the workflow yes is the permission.**
- When a step would create to-dos, goals, calendar events or notes, the agent first drafts them (one call to this device's model). The step then waits with the exact list, for example "Add 2 calendar events: "Exam" on 2027-01-05 at 09:30 for 120 min …". Nothing else is created. If you say no, nothing is created.
- Every drafted item is checked: a title, real dates not in the past, a sensible time and length, no repeats, at most 5. Anything that fails is left out and counted in the question. It is never repaired or guessed.
- If the model's answer can't be read, or nothing usable is left, the step is skipped and you aren't asked.
- **Where things go:**
  - Goals and events are created through Abhi actions, on every platform.
  - To-dos are created through Abhi actions on the phone only. Windows and the Web have no general to-do list, so there the step says so without asking.
  - Each one is in Abhi actions → What Abhi did, with Undo.
  - Abhi actions' own on/off switches aren't needed: your yes on the exact list is the permission.
  - Notes are saved in Knowledge (Windows, phone) or beside the reports (Web).
- The drafted list is saved with the workflow, so it survives a restart. Retry drafts it again and asks again.
- **Not yet:** flashcards, and changing a saved item. These still say they aren't available.
- **New in the code:** `actions.run_for_agent` (Windows), `runForAgent` (Web, Android).
- The shared rules are in all three cores (`prepare_prompt`, `parse_items`, `items_text`, `create_available`), pinned by shared cases.

**Chat offers a workflow.**
- Only explicit words get the offer: "ask the research agent to …", "use an agent to …", "start a workflow to …", "agent: …".
- Abhi then shows "Plan this with an agent?" with Plan it and Just answer:
  - **Plan it** makes the plan and opens it in Agents; nothing runs until Start.
  - **Just answer** lets the chat answer as usual.
- Abhi actions are still checked first, as before.
- On the phone the offer is a dialog; on Windows and the Web it is a chat card.

202 shared cases. Tests:
- Windows runner +5.
- Web engine +7 and Web screen +4 Node checks, plus the offer wiring.
- Android engine +2 and view +2.

Service worker `SHELL_REV` `ui970.4` (dev.5: `ui970.5`).

## [Unreleased: 9.7.0-dev.4, part 1]: agents read your data, with permission (source only, built as 9.7.0)

Reading steps now read your own data on each platform (before, they said "not available yet"). They are read only and use word matching; search by meaning comes in dev.5. Each source is behind its existing Privacy Center switch, checked on every read. If a switch is off, the step is skipped, says which switch it is, and the next step is told there is nothing (it gets nothing).

- **Agenda and focus, goals and habits, study** (Home's sections):
  - Windows and Android: "Your projects and to-dos", as chat's personal context.
  - Web: "Your saved memories", as chat in the Web app.
- **My skills** (Career): the same switches.
- **Memories:** "Your saved memories". Expired memories are left out.
- **Chats and notes:**
  - Windows: "Local semantic search" (as before).
  - Android: chats under "Local semantic search"; project notes also need "Your projects, to-dos and notes".
  - Web: chats, lessons and stories under "Search my chats, memories and Study".
- **Documents:**
  - Windows: as before.
  - Android: "Your documents", with an excerpt around the match.
  - Web: refused (documents live on the computer and phone apps).

The text a reading step gives the agent is the same on every platform (`query_words`, `rank_items`, `found_text`, `records_text` and `career_text` in the three workflow cores), pinned by 20 new shared cases (162 in all).

Tests: Windows runner +3; Web +7 Node checks; Android `readingHelpers` + the shared cases.

## [Unreleased: 9.7.0-dev.3]: the Agents screen on every platform (source only, built as 9.7.0)

A new **Agents** page with five views:
- **Agents:** the directory (what each agent does and never does, whether this device's model is big enough) and "Make a plan". A plan is shown first; nothing runs until Start.
- **Active:** planned, running, paused and stopped workflows with their steps and results; Start, Pause after this step, Resume, Retry from a step, Cancel.
- **Approvals:** everything waiting for your yes, with the exact action (and for a search, the exact words). On the phone the project agent's waiting run is here too.
- **History:** finished workflows together with AI tasks (Windows and phone), the project agent's runs (phone; stored since 6.x but never shown) and Abhi actions, read from their own stores. Nothing is copied or deleted from here.
- **Reports:** finished reports with what was sent online (if anything) and the audit trail.

Where:
- **Windows/Web:** sidebar and launcher "Agents" (`frontend/workspace-ui.js`, loaded on first use). On the Web it runs on the on-device model in this browser; a saved report stays in this browser.
- **Android:** More → Agents, the launcher and Quick access (`ui/WorkspaceScreens.kt`, `agent/WorkspaceView.kt`; new route `AGENTS`, appended).

Cancel and Delete ask first. No new permissions, dependencies, downloads or database changes. `actions-ui.js` gains a read-only `activityLog()`. Service worker `SHELL_REV` `ui970.3`.

Tests: `test_workspace_ui_97.py` (17 Node checks plus wiring) and `WorkspaceView97Test` (4); the route-list pins in three older Android tests gain `AGENTS`.

## [Unreleased: 9.7.0-dev.2]: the workflow engine on every platform (source only, built as 9.7.0)

The engine that runs an agent's plan step by step, on Windows (`backend/workflow_runner.py`, routes `/agents` and `/workflows/*`), Android (`agent/WorkflowEngine.kt`, `ui/WorkspaceState.kt`) and the Web app on its own (`frontend/workflow-engine.js`). Each platform runs its own workflows with its own model and data; nothing is shared. No screens yet (dev.3). No new permissions, dependencies or downloads; no database change (workflows are kept in `workflows.json` on Windows and Android and in browser storage on the Web, with atomic writes; a damaged file is kept aside).

### Added
- **Plan first, then run.** A request is matched to an agent (or you choose one). The device's own AI writes a short plan, which must pass the shared checks; otherwise the agent's usual steps are used, and the reason is shown. Nothing runs until Start.
- **The AgentGate.** Every step goes through one gate:
  - its risk comes from the read-only catalogue;
  - a step no agent may do is refused outright and **never offered for approval**;
  - going online and saving wait for your answer, with the exact action shown;
  - online words must pass the Privacy Firewall, even after you said yes.
- **Only the Research agent goes online.** On Windows it uses web search through the existing Live information path (settings, firewall, activity log). On the phone, which has no general web search, it searches recent news. The Web app never goes online for agents. What was sent is listed with the workflow.
- **Pause, Resume, Cancel and Retry.** Pause takes effect after the current step. Retry runs a step and everything after it again, and asks again for approvals.
- **Restarts.** A workflow that was running when the app or page closed comes back "paused" and resumes from its last finished step (D7, no background service).
- **Time limits:** 5 minutes per step and 30 minutes per workflow. They count running time only, so waiting for your answer doesn't use them up.
- **Asking another agent for help.** One agent may ask another, at most 3 times per workflow, and the helper can't ask anyone else. It gets only the asking step's own text, and can't ask you for approval. Every hand-over is in the audit trail.
- **Honest outcomes.** A workflow is never "completed" when a step failed or nothing was done. Missing data is reported, not invented: a step with nothing to work on says what is missing.
- **Saving a report** goes to Knowledge after you agree. The report says whether anything was sent online.
- **One instruction per writing step,** kept in the catalogue, so all three platforms send the model the same prompt (pinned by shared cases).

### Not yet
- Reading documents, memories, study, career, agenda and goals inside workflows is connected in dev.4, with their existing consent. Until then those steps say they aren't available yet; on Windows, documents, memories and notes can already be searched.

## [Unreleased: 9.7.0-dev.1]: task fixes and the shared workflow rules (source only, built as 9.7.0)

First step of the approved 9.7 plan (`docs/ABHIFY_9_7_IMPLEMENTATION_PLAN.md`, decisions D1–D9 as recommended), on the local branch `dev/9.7.0`. No new permissions, dependencies or downloads; no database change (Android v17, Windows v7). Nothing new is visible yet apart from the fixes.

### Fixed
- **A damaged task history file is kept, not overwritten** (Android, Windows; C1). Before, an unreadable `tasks.json` loaded as empty and the next save replaced it, losing every task. It is now moved aside as `tasks.damaged-<time>.json`, as `routines.json` already was.
- **No pointless "Send … online?" question for AI tasks** (Android; C2). A task's input is your own material, so the Privacy Firewall always keeps it on the phone; the question's "Online" answer could never happen. The task now runs on the phone straight away, and the privacy activity log still records "(not sent)".
- **Task history keeps 200 tasks and says when it is full** (Android, Windows/Web; C3). Before, it kept 50 and dropped the oldest silently.
- **Deleting a task needs `confirm=true`** in the Windows API, like projects and backups (C4). The app already asked first.
- **A project-agent run waiting for your approval survives the app closing** (Android; C5). It is offered again on its project's page ("Open it" or "Discard"); nothing is applied until you approve, and the saved copy is removed the moment approval starts, so a crash can never offer the same changes twice. Kept for 7 days at most.

### Added (not visible yet)
- **Shared workflow rules** on all three platforms: `backend/workflow_core.py`, `frontend/workflow-core.js`, `android/.../agent/WorkflowCore.kt`, pinned by 131 shared cases in `backend/tests/data/workflow_cases.json`. Plan checks (known step types only, at most 8 steps, dependencies only on earlier steps, plain short arguments, online steps only for the Research agent and never on the Web app), state changes, delegation limits (depth 1, 3 per workflow, no loops or repeats), time limits (5 minutes per step, 30 per workflow) and an honest outcome (never "completed" when a step failed or nothing was done).
- **The agent catalogue** `agents.json` (identical copies in `backend/`, the Android assets and `frontend/`): Research, Documents, Learning, Career, Productivity, Knowledge and Coding, with what each does and never does, its step types, who it may ask for help, the model size it needs and its platforms. No agent has a step that deletes data, changes settings or privacy, sends messages, uploads personal data, spends money or runs code.
- The Windows installer now includes `agents.json`, and the Web app caches the two new files for offline use.

## [9.6.0]: personal context, memory intelligence, Home your way, reliability and storage (2026-12-21)

Final release of the approved 9.6 plan (dev.1 to dev.5 below), built as a local release in `release/Abhify.AI-9.6.0` (not published). **Validated by the owner on the phone and the computer on 2026-12-22.** The owner validated 9.3.0 on the phone first (decision D7). Android versionCode `9060099`. No new permissions, no new dependencies, no database schema change (Android stays v17, Windows v7): the planned v18 task table (D5) wasn't needed because phone AI tasks already keep their state in their own file. Same package and signing key, so it installs over 9.3.0 and earlier builds and keeps all data; 9.3.0 can be installed back over it. Details: `docs/ABHIFY_9_6_0_RELEASE_NOTES.md`; checks and open items: `docs/ABHIFY_9_6_RELEASE_READINESS.md`.

## [Unreleased: 9.6.0-dev.5]: performance baselines and storage (source only, built as 9.6.0)

### Added
- **Performance baselines:** `packaging/perf/perf_windows.py` measures start-up, the context step before the model (10/50/100 saved messages), prompt size, real first-token time from Ollama and memory, with throw-away data. `packaging/perf/compare.py` compares runs (median over several runs per side, because desktop first-token times vary a lot). 9.3.0 and 9.6.0 measured on this PC; results in `build/perf/`. No regression against the plan's limits (+150 ms).
- **Windows Storage page** (System → Storage): sizes per category, the AI models folder (shown only), two safe cleanups with a preview and a confirmation (old rotated app logs; leftover temporary files: never the privacy activity log, a pending restore, chat files from the last 24 hours or anything in use), and every backup with its size, deleted one at a time after you confirm.
- **Android Storage:** Projects on their own line (protected, never deleted from there).

## [Unreleased: 9.6.0-dev.4]: reliability (source only, built as 9.6.0)

### Added
- **The last model that worked (D4):** Android and Windows remember the last model that loaded / answered. When a model can't start, the error names that model and offers it with one tap; nothing switches by itself. Windows also remembers models that failed to load (names and times only; "Ollama isn't running" doesn't count).
- **Android:** a model load under memory pressure first frees the app's own spare memory; an optional "unload the model when it hasn't been used for 5/15/30 min" (Never by default); an AI task that was running when the app was closed now shows in Continue working as "interrupted, can be resumed".
- **Windows:** a read-only integrity check at start (database quick check, readable settings/privacy/memory files, data folders), shown on the System page. It never repairs, moves or deletes anything.

## [Unreleased: 9.6.0-dev.3]: memory intelligence, Home your way, new GenAI course (source only, built as 9.6.0)

Third step of the approved 9.6 plan, on `dev/9.6.0`. No new permissions, dependencies, downloads or database changes (Windows keeps its extra details in the existing memory side file; Android uses its existing preferences and review columns). Everything only suggests: no memory is merged, replaced, deleted or saved without the user's choice.

### Added
- **Memory checks on Windows and the Web app**, the same rules as the phone's: possible contradictions, near-duplicates and sensitive details. "Remember that …" in a Windows or Web chat is no longer saved silently when it looks sensitive, is already saved or may contradict a saved memory; the reason is shown instead. New `backend/memory_checks.py` and `frontend/memory-checks.js`; shared cases in `backend/tests/data/memory_checks_cases.json` run on all three platforms.
- **Hindi and Hinglish contradictions** on all three platforms ("main Mumbai mein rehta hoon" vs "Lives in Pune"). A Hindi spelling is never flagged against an English one ("पुणे" vs "Pune").
- **"Memories that may need a look"** in the Windows/Web Memory page, with "Keep both" / "Keep it" remembered so the same suggestion isn't shown again.
- **Optional "never used" review** (Off by default; 30–180 days) on all three platforms. A suggestion only.
- **"Why it's useful"** line for each memory in the list.
- **In-chat corrections** ("no, I meant …", "mera matlab … tha", "मेरा मतलब … था"): the answer uses the correction at once, and when a saved memory still says the old thing Abhi *offers* to update it (a note under the answer). The memory is never changed by itself; not in private chats, with memory off or not allowed.
- **Android Home your way:** every Home card can be hidden or moved (Settings → Appearance → Home); new cards Next 7 days (the app's own calendar events; the phone's calendar is never read), Learning progress and Recently changed. The default order is the 9.3.0 order.
- **New Study course: "Generative & Agentic AI Engineer"** (14 modules): Python for AI, LLM foundations, prompt engineering, RAG, vector databases (FAISS, ChromaDB, Pinecone, Weaviate, Milvus), agentic architectures, agent frameworks (LangChain, LangGraph, CrewAI, AutoGen, Semantic Kernel, LlamaIndex), MCP, LLMOps, cloud AI platforms, observability and evaluation, fine-tuning, an ML/NLP refresher and build projects. Same file on all three platforms; the skills taxonomy is unchanged.

### Fixed
- **Web app: `app.js` failed to load** (a line break inside a string, added in dev.2's language rule). A new test now syntax-checks every Web module with Node.

## [Unreleased: 9.6.0-dev.2]: unified personal context (source only, built as 9.7.0)

The second step of the approved 9.6 plan, on `dev/9.6.0`. No new permissions, dependencies, downloads or database changes. Everything added here goes into the **local** prompt only: online answers still get only the current message after the AI Privacy Firewall, and tests check it on all three platforms.

### Added
- **Abhi uses what your device already knows, when it's relevant** (Android, Windows, Web app):
  - **Your earlier chats** (owner decision D2: on by default). The best one or two matching questions and answers from your other chats, ranked by shared words, how recent they are and how reliable (your own words count more than the AI's earlier answer). "Remember that …" turns are never reused, so a memory you deleted can't come back through an old chat. Stopped or failed answers are left out. Switch: Memory → "Use my earlier chats as context".
  - **Your goals, today's agenda, habits, study and focus time**, when the question is about them ("what are my goals?", "aaj ka schedule", "meri padhai kaisi chal rahi hai"). The lines are the same ones Home shows. General questions ("what is the goal of gradient descent?") don't trigger it.
  - **The saved summary of a long chat** (Android, Chats → Summarize), once older messages have left the prompt window. Windows and the Web app have no saved chat summaries.
- **One budget.** Personal context gets only what the documents left (priority: this chat, memories, documents, other chats) and is skipped with an attached file, in a project chat and in a private chat. A 400 ms limit on the phone (0.6 s on Windows) skips a slow read instead of waiting for it.
- **Listed under the answer**: "💬 earlier chat …" on Android, "Earlier chat: …" / "Home: goals" on Windows and the Web app.
- **Why a memory was used** (Android): the memories list under an answer shows the matched words, for example "(matched: exam)".
- **Replies in your language with every persona** (owner decision D3). A Hindi or Hinglish message now gets "reply in the same language and mix" with every answer style, not only Friend. English prompts are unchanged.

### Fixed
- **Hindi words are no longer dropped from document search** (Android). The search query left out every word with a vowel sign: an all-Hindi question fell back to slower matching, and a question mixing Hindi and English searched only the English words.

## [Unreleased: 9.6.0-dev.1]: correctness and safety (source only, built as 9.7.0)

The first step of the approved 9.6 plan (`docs/ABHIFY_9_6_IMPLEMENTATION_PLAN.md`), on the local branch `dev/9.6.0`. It will be built only after 9.3.0 passes the owner's phone test. No new permissions, dependencies or database changes.

### Fixed
- **Windows: expired memories stay out of every answer.** The AI's own memory search could still return them; it now uses the same rule as the rest of the app. Expired memories are still kept and shown in Memory.
- **Hindi words stay whole when matching** (Android in 17 places: memories, documents, context, chat search, projects, career, courses, quizzes, news; Windows: memory search and the meaning-search fallback). Hindi vowel signs used to cut words apart ("समझना") or drop them, so Hindi questions missed Hindi memories and documents.
- **"Remember that …" in chat** (Android) uses the Memory screen's checks. A near-duplicate or a possible contradiction is no longer saved silently; the note under the answer says why, and Personal memory offers keep-both or replace.
- **Expired memories no longer appear in briefings** (Android).
- **Deleting a memory also removes its text from the correction log** (Android), including memories deleted before this version.
- **A damaged chat database is never lost without a copy** (Android). Android's default is to delete a corrupt database. Now the damaged files are copied to the app's `damaged-databases` folder first, and only removed once the copy is complete; if copying fails, nothing is deleted. A read-only health check runs at start, and Storage & data shows a problem only when there is one.

### Added
- **Hindi and Hinglish follow-ups** ("aur?", "kyon?", "iska example do", "इसका उदाहरण दो") are understood like English ones (Android and Windows), so retrieval also searches the topic being discussed.
- **Release check for oversized methods:** `packaging/release/dex_method_check.py`, run by `run_checks.sh`, fails when any method in the debug APK exceeds 30,000 code units or 255 registers. It would have caught the 9.3.0 Stop crash (76,318 units); 9.3.0 final's largest method is 14,486.

### Tests
- Backend 1391 passed (10 new: `test_memory_96.py`, `test_followup_96.py`, `test_dex_method_check_96.py`). Android 843, 0 failures (10 new: `HindiWords96Test`, `HindiFollowUp96Test`, `Dev1Fixes96Test`). Lint 0 errors.

## [9.3.0]: final: the 9.1 and 9.2 work released, Stop that always frees the chat, music buttons without access (2026-12-18)

The final release of everything built since 9.0.0 as 9.1.0-dev.1 and 9.2.0-dev.1 to dev.9 (owner decision 2026-12-18: released as 9.3.0, versionCode 9030099). The owner validated 9.2.0-dev.9 (debug APK) on the phone and the desktop; 9.3.0 adds only the fixes below and waits for the owner's check. Same package and signing key as 9.0.0; the 10 Android permissions of 9.2.0-dev.5 (one more than 9.0.0: `FOREGROUND_SERVICE_MICROPHONE`, owner-approved, used only by the optional background "Hey Abhi"); no new dependencies; no database schema change. The full feature list since 9.0.0 is in `docs/ABHIFY_9_3_0_RELEASE_NOTES.md`; each step is in the sections below.

### Fixed since 9.2.0-dev.9 (Android)
- **Stop always frees the chat.** On the emulator, Stop could leave the chat on "Thinking" until the app was closed. The end of an answer is now a small separate step that shows and stores it once. If it hasn't run 3 seconds after Stop, it is done anyway with what is on screen, marked Stopped. A New chat started meanwhile is never touched.
- **A question left without an answer** (a Stop that stored nothing, a crash) is no longer given to the model before the next question. Two questions in a row made small models refuse. Regenerate no longer sends the question twice.
- **"Switch to the best model" in Auto** (the default): when the phone would answer anyway, it says "Already using the best installed model (…)" and stays in Auto (before: "Switched to…" and the picker moved to the phone model).
- **No "Ready" before there is a model:** the opening screen and the welcome screen's logo now say the same as Home.
- **Music: next, previous, pause and play work without Notification access** (owner's phone: "next track" kept asking for "Allow restricted settings" and the track didn't change). Without access they go as a media button, like a headset button, to the app that's playing (no permission). The reply says it was sent, not that it changed. Access stays optional, for what's playing, artwork, confirmation and choosing an app. Its help now gives both Android steps: Allow restricted settings, then turn on Notification access (the first alone doesn't).
- **What's new for 9.3** lists models by name and cloud help.
- **A stopped reply is kept after reopening the chat** (found by the emulator on the first 9.3.0 build, fixed before release): the 3-second Stop safety net now knows the conversation as soon as it exists, so it saves the stopped reply instead of nothing. The first 9.3.0 build is kept unchanged in `release/_superseded/Abhify.AI-9.3.0-build1`.
- **No crash after an early Stop** (found by the emulator on the second 9.3.0 build, debug APK; fixed before release): the answer's work now runs in its own part of the code. In the debug build it was one method too large for Android's interpreter (76,318 code units, 394 registers), which crashed (or, in earlier builds, hung) when Stop interrupted it. Now it is 2,868 + 14,486 units. The optimized APK was never affected. Nothing changes in what the app does. The second build is kept unchanged in `release/_superseded/Abhify.AI-9.3.0-build2`.

## [9.2.0-dev.9]: development candidate: conversation reliability R1–R5 (2026-12-18)

Everything in 9.2.0-dev.8, plus fixes for the five problems an emulator run of dev.8 found (Android 15 x86_64 emulator, not a physical phone). Android only; Windows and Web are unchanged apart from the version. No new permissions, dependencies or database changes (the existing `status` column of chat messages gains the value `no_answer`). Automated, simulated, Sandbox and screen tests only; not validated on devices.

### Fixed (Android)
- **R1, Home orb status.** With no AI model the orb's TalkBack label still said "Ready". The Home status line and the orb's label now come from one function and always match: "No AI model yet", "Downloading an AI model", "Starting the phone model", "Ready · the phone model starts on your first question", "Ready", "Needs attention: the phone model couldn't start", or the activity (Listening, Thinking…).
- **R2, answers that only repeat the question.** Small models sometimes answer a Hinglish question by repeating it. Such an answer is now recognised (conservatively: no new words other than pronoun swaps, same order, same shape; asking to repeat, translate, quote or correct, code, short answers and clarifying questions never count) and marked "No answer: the model only repeated your question."
  - Cloud help on: the existing "Ask <provider>?" dialog, now showing the exact message that would be sent. The AI Privacy Firewall checks that message again right before it goes.
  - Otherwise: Abhi names a larger model already on the phone and what to say ("switch to qwen 1.5b"). Nothing is switched, downloaded or sent by itself.
- **R3, model history.** Stopped, failed, empty and repeat-only answers stay visible in the chat but are no longer given to the model as earlier answers. The question they left unanswered is left out of the model's history too, so it stays well-formed. The chat on screen and in the database is unchanged.
- **R4, Stop.** A Stop before the first word left nothing to store, so the reply vanished when the chat reloaded. It now shows and stores "Stopped before answering." A stopped partial answer keeps its text, marked "Stopped: partial answer (you stopped it)." It is stored once.
- **R5, "switch to the best model".** When already on the best (or fastest) installed model, Abhi says "Already using the best installed model (…)" and nothing reloads. A better model that isn't installed is named, never downloaded. A switch by name or to fastest/best that the model can't start is now said in the chat.

## [9.2.0-dev.8]: development candidate: phone models by name, cloud help, storage tips, emulator fixes (2026-12-16)

Everything in 9.2.0-dev.7, plus the owner's decisions of 2026-12-16 and fixes from an emulator run of dev.7 (Android 15 x86_64; emulator only, not a physical phone). Android only; Windows and Web are unchanged apart from the version. No new permissions; the database is unchanged. Automated, simulated, Sandbox and screen tests only; not validated on devices.

### Added (Android)
- **Switch to a phone model by name**, typed or spoken: "switch to qwen 1.5b", "use the 0.5b model", "change to gemma". It is checked against the models installed on this phone, like the desktop. Several matches: Abhi asks which. Not installed: Abhi says so, with the download size. Before, such a message went to the model, which could claim it had switched.
- "Switch to the fastest/best model" now picks among the installed models (the smallest / the largest). Before, it kept the model in use.
- **Cloud help for current information** (Settings → AI providers, off by default). When a question needs current information the phone can't look up, or the phone's model fails, gives nothing or only declines ("I'm sorry, but I can't assist with that"), Abhi asks "Ask <provider>?" with Send / Stay on this phone. Only that one question goes, and only when the AI Privacy Firewall finds nothing personal in it. The AI mode doesn't change, so the next message is answered on the phone again. The answer is labelled, and says a cloud model may not know events after its training date.
- **Storage & data → Where the space goes**: how much the AI models use (usually most of it, and they must stay on the phone to answer offline), which installed model isn't in use and what removing it frees, and the size of your own data with a link to the manual, encrypted backup to your own Google Drive. Nothing uploads by itself.
- A new install is asked whether answers may use the saved memories: in setup (step "Privacy and memory") and when the first memory is saved. Until chosen they aren't used, as before.

### Fixed (Android, from the emulator run)
- More → Saved prompts and the Storage & data cleanup preview crashed (a scrolling text inside a scrolling dialog).
- Picking a model while an answer was being written did nothing and said nothing. The picker now says why, with Stop answer. A second pick while the first model is still starting waits its turn.
- Home said "Ready" with no AI model; it now says "No AI model yet", and the chat's "No AI model on this phone yet" has an Open Model Hub button.
- The "weren't used" memory note showed under every answer; now once.
- Small models sometimes repeated an instruction about page markers in document answers; the instruction is now given only for documents that have page, sheet or slide markers.
- Wording: setup gives the recommended model's real size (it said "about 1 GB" while recommending 0.5 GB); "More → Model Hub" everywhere; the welcome screen no longer mentions cloud sync; "1 memory"; What's new lists Storage & data.
- The download notification updates at most twice a second (Android dropped updates above five per second).

## [9.2.0-dev.7]: development candidate: UI regression fixes (2026-12-16)

Everything in 9.2.0-dev.6, plus five small fixes from a UI regression check of dev.6 (owner ok 2026-12-16). No new features, permissions or settings; the database is unchanged. Automated, simulated, Sandbox and screen tests only; not validated on devices.

### Fixed (Android)
- Rows that scroll sideways (Settings categories and "Jump to", choices such as Answer style, Search filters and projects, History folders) fade at the edge where there is more, instead of ending in a cut-off word.
- Appearance → Text size: all four sizes fit the bar ("Largest" was half faded).
- Storage & data: a size stays on one line ("345 KB", "0 B" broke between number and unit).
- Privacy: "Set by … · Dec 16, 2026, 12:31 PM" no longer breaks inside the date.

### Fixed (Windows and Web)
- At phone width, notices ("Limited mode: …") use the screen width instead of half of it (they covered the Ask box in seven short lines). Web cache `abhify-v9.2.0-dev.7+ui920.5`, so open pages update once.

## [9.2.0-dev.6]: development candidate: Storage & data on Android, a 29 MB optimized APK, UI audit of every page (2026-12-16)

Everything in 9.2.0-dev.5, plus the UI fixes the owner approved on 2026-12-16 after a page-by-page audit of Android, Windows and Web, an Android Storage Manager, and the optimized APK as the main Android package. No new permissions; the database is unchanged. Automated, simulated, Sandbox and screen tests only; not validated on devices.

### Added (Android): Storage & data
- **Settings → App → Storage & data** (also More → Storage & data): what Abhify keeps on the phone, **measured file by file**: AI models (each one), speech engine, unfinished downloads, the database (with the stored text of conversations, memories, documents, document sections and search vectors inside it), saved files (projects, goals, habits, calendar, study and career progress, notebooks, routines), Google Drive files, search index, temporary cache, exports, logs, settings, files managed by Android, and anything not recognised ("Not classified": shown, never deleted). Android's own figures for the app (installed app, data, cache) are shown beside them, with the part the app can't measure file by file.
- Separate actions, each with a preview (what goes, what stays, the space, that it can't be undone, and the consequence), then a new measurement showing the space really freed:
  - **Clear temporary cache only** (the safe default): news pages and text-recognition scratch files; files changed in the last 2 minutes (maybe in use), exports and unfinished downloads are kept.
  - **Remove unfinished downloads** (a paused model download, a model download that failed its check, downloaded app updates); not while a download is running.
  - **Rebuild search indexes**: the semantic index file and the search vectors inside the database; documents, their text and sections are kept, and the index is built again in Knowledge or as you ask. The database file doesn't shrink (SQLite reuses the room); the page says so.
  - **Logs and diagnostics**: shows what is kept and why; the last crash report stays unless you tick "Also delete the last crash report".
  - **Downloaded models**: name, size, in use or installed; remove one at a time. The model in use can't be removed, nor any model while a download or a model start is running. The semantic search model and the speech engine can be removed too.
  - **Exports**: delete only the ones you tick. Backups live where you chose (a folder or Google Drive), outside the app's storage, and are never deleted here.
  - **Saved content** (conversations, archived conversations, memories, documents, projects, goals, Drive): links to their own pages, where deleting asks first. No cleanup includes them, and there is no "delete everything" action.
- Safety is enforced in the cleanup code, not only on screen: a deletion re-checks each file's type from its path, never touches saved content, databases, models, settings or unrecognised files (even if asked), never follows links out of the app's folders, can be stopped, and reports any file it couldn't delete. Only this phone's app folders are involved; Windows and Web data are on their own devices.
- The old "Clear temporary cache" (it emptied the whole cache folder, including shared exports and a speech-engine download in progress) now follows the same safe rules.

### Changed (Android packages)
- The release has two APKs: **optimized** (R8-shrunk, arm64 only, about 29 MB; the main candidate) and **debug** (about 86 MB; the fallback). Same package, version, development certificate and permissions, so either installs over the current app with `adb install -r` and keeps your data. The optimized APK becomes the only package only after it passes on the phone.

### Added (release tooling)
- `packaging/release/`: the release, Sandbox, APK comparison, checksum and Web update/layout check scripts, kept in the repository with instructions (they were in temporary folders). The Web update check takes about 30 s instead of 6 minutes (the test server is closed before the offline step).

### Not changed: the splash screen
- The app still waits for the AI model before showing the ready screen. Opening at once and loading the model in the background would feel faster, but needs careful handling of a message sent before the model is ready; it waits for timings on the phone.

### Changed (Android Settings)
- **Compact top:** the categories are one row that stays at the top and scrolls sideways (before: three rows of buttons that scrolled away). "Jump to" is one row and appears only where a category has three or more parts.
- **Shorter switch text:** long explanations show two lines with **More** / **Less**; the switch sits next to its title.
- **Tidy choices:** options are one bar or one sideways-scrolling row of chips (tone, speed, language, answer style, text size, OCR, processing profile), not several wrapped rows with a lone button.
- **Assistant & voice:** **Wake word** and **Conversation** fold to a one-line summary and open with a tap (the page was taller than eleven screens). "Jump to" opens the part it scrolls to.
- **Regrouped:** the last crash report moved to App → Diagnostics; the Home switches live only in Appearance → Home (the AI category links there); Documents is one "Document processing" card (was a card inside a card); an out-of-date line "Wake phrase: not available" was removed.

### Changed (other Android pages)
- AI tasks and other segmented bars: a soft fade shows there is more to scroll (the last name looked cut off), and the selected one scrolls into view.
- Search: type and time filters each in one sideways-scrolling row (they took six rows). History: short "From"/"To" labels with the date format below; folders in one row. Sync: buttons no longer wrap inside themselves. Privacy summary: a long item sits above its answer. Models: one heading style.

### Changed (Windows and Web)
- The "What's new" badge is readable in dark mode (contrast was 1.9:1). The "Where the AI runs" options have shorter labels that fit a phone-width window. The web cache moves to `abhify-v9.2.0-dev.6+ui920.4`, so open pages update once.

### Not changed
- Permissions (10), privacy rules, music control, the background wake word, the splash screen, the database.

## [9.2.0-dev.5]: development candidate: "Hey Abhi" in other apps, song requests, volume by voice (2026-12-16)

Everything in 9.2.0-dev.4, plus the three Android features the owner approved on 2026-12-16. Android only; Windows and Web are unchanged apart from the version number. Automated, simulated, Sandbox and screen tests only; not validated on devices.

### Added (Android)
- **"Hey Abhi" while other apps are open** (off by default): Settings → Assistant & voice → **Also listen in other apps**. It needs the wake word switch and the offline wake word (Vosk). Say "Hey Abhi", wait for the short beep, then the command (up to 6 seconds).
  - Music, song requests and volume are done at once and answered aloud. Any other question becomes a notification; tapping it opens Abhify with your words in the chat box (not sent).
  - A permanent notification shows while it listens, with **Stop** (which turns the switch off). It pauses while Abhify itself is on screen, where the normal wake word works.
  - Speech is recognised on the phone by Vosk only; nothing is uploaded and nothing is sent to an AI.
  - It stops by itself at 15% battery or below (unless charging) and after repeated microphone errors; Settings says why. It does not work with the screen off.
- **Song requests:** "play Kesariya on Spotify", "play songs by Arijit Singh", "play Shape of You by Ed Sheeran", "kesariya gaana chalao". The words go only to that music app (Android's "play from search"); they are not saved or logged. Without a named app: the approved app that is playing, then the preferred app, then the only approved app; otherwise Abhi asks which app. A denied app is never used. "Play a game", "play chess" and the like still go to the AI.
- **Volume by voice or text:** "volume up/down", "louder", "quieter", "mute", "unmute", "set the volume to 40%", "volume to max", "awaaz badhao / kam karo". Changes only the phone's media volume, like the volume keys.
- What's new card: the 9.2 items now include "Hey Abhi in other apps" and song requests/volume.

### Changed
- **One new permission: `FOREGROUND_SERVICE_MICROPHONE`** (owner-approved), used only while the new switch is on. The APK now declares 10 permissions (9 before). The 7.1.1 rule "the microphone is released when you leave the app" still holds whenever the switch is off.

### Not changed
- Music privacy rules (per-app Allow/Deny/Revoke bound to the signature, no notifications read, music replies never saved or given to a model), Windows and Web features, the database.

## [9.2.0-dev.4]: development candidate: music from the owner's screenshots, What's new for 9.2 (2026-12-16)

Everything in 9.2.0-dev.3, plus fixes from the owner's dev.3 screenshots. Automated, simulated, Sandbox and screen tests only; not validated on devices.

### Fixed (Android music)
- **"Hai Abhi …" is understood.** Greetings like "hai", "hy", "hiya", "helo" and the names "Abi", "Abby", "Avi" are recognised; before, the whole sentence went to the AI.
- **Speech-recognition spellings of an app's name:** "YouTube revengeance", "YouTube vance", "re vanced" and similar find YouTube ReVanced, never the original YouTube; "OuterTune" finds InterTune. Unrelated apps (e.g. Telegram) are still not matched.
- **"Open music app and play some music"** opens the phone's Music player. If that player can't take a play request, the reply says it was opened, not that it is playing.

### Changed
- **What's new card for 9.2** on Home (Android, Windows and Web): this version's new features at the top until you tap **Got it**; it comes back once for each new build. Android has a "Music settings" button, Windows/Web a "Search settings" button.

### Not changed
- Permissions (the same 9), music privacy rules, search behaviour.

## [9.2.0-dev.3]: development candidate: music by app name, private search (2026-12-15)

Everything in 9.2.0-dev.2, plus fixes from the owner's phone test and the Windows search review. Automated, simulated, Sandbox and screen tests only; not validated on devices.

### Fixed (Android music)
- **Apps open by their full name.** "Open YouTube ReVanced" opened the original YouTube (only the word "youtube" was matched). Every spoken word must now match the app's name or package, among the music apps Android already lets Abhify see: YouTube, YouTube ReVanced, InterTune, JioSaavn, the Music player and others. If a name fits two apps, the one playing, then the approved one, is used. Chat apps and browsers are not treated as music apps.
- **"Resume / continue / keep / start playing"** are music commands (they went to the AI).
- **Clearer help when music access is off:** the reply explains Android's "restricted settings" step.
- **Settings → Music** shows the package under apps with the same name and the last command's result.

### Changed (Windows: search and privacy)
- **Online search setting:** Ask every time (default for new installations; shows where it goes and the exact words first), Automatic (an upgraded installation keeps this), Local only.
- **Every search goes through the AI Privacy Firewall**, including the AI's own search tool, guest chats and News tab searches. Each request (retries included, and weather and exchange rates) is checked again right before it is sent.
- **"DuckDuckGo" honesty:** the ddgs library asks several services (Wikipedia, Grokipedia, Google, Startpage, Yahoo, DuckDuckGo, Mojeek, Brave). This is now named in Settings and in the prompt, each request is checked against that list and logged (no words), and "DuckDuckGo only" can be chosen.
- **Research answers stay on this computer:** Auto routing and the online fallback never move them to a cloud model without your OK; a cloud model you chose says what was sent.
- "No results" is no longer shown as an error; search time limit and result count settings; the lookup time is shown ("Sources verified · 3.2 s").
- SearXNG (tried during development) is not included (owner decision: no extra service to install).

### Not changed
- Permissions (the same 9), music privacy rules, Web standalone features, Android search.

## [9.2.0-dev.2]: development candidate: fixes from the 9.2.0 audit (2026-12-15)

Everything in 9.2.0-dev.1, plus fixes for what the owner found on the phone. Automated, simulated and screen tests only; not validated on devices.

### Fixed
- **Android music control understands natural requests.** "Hey Abhi, open YouTube and play some music" (also as speech recognition writes it: "hay abhi can you…") was answered by the AI instead of the music control. Greetings, polite openings ("can you", "please"), endings ("for me", "now") and "open X and play some music" are now music commands.
- **The YouTube app** (not only YouTube Music) can be opened, approved and controlled; it was added by name to the app list, like the other music apps (no new permission). "YouTube" and "YouTube Music" stand in for each other when only one is installed.
- **Starting music in a named app.** When you name an app that isn't playing, Abhify asks that app to start through Android's standard "play from search" request. It says "Playing" only after it sees the app playing; otherwise it says what it did, or opens the app and asks you to pick something. A plain "play music" still never opens an app by itself, and a denied app is never started.
- **Settings "Jump to".** Each Settings category with several groups has a "Jump to" row (Assistant & voice: Name · Voice · Music) that slides the page to that group. A music answer that points to Settings has an "Open Music settings" button.
- **Tests never touch your real data folder** (Windows tests). A test run started without its data-folder setting could write test entries into `%LOCALAPPDATA%\AbhifyAI`; every test session now uses its own throw-away folder.

### Not changed
- Permissions (the same 9), the music privacy rules (per-app Allow/Deny/Revoke bound to the app's signature, no notifications read, nothing saved or sent), Windows and Web features.

## [9.2.0-dev.1]: development candidate: Adaptive AI (Phase 2) and the Personal Knowledge Graph (Phase 3) (2026-12-15)

**Development candidate, not production-validated.** `release/Abhify.AI-9.2.0-dev.1`, built from branch `dev/9.1.0` (uncommitted, on top of the 9.0.0 safety commit `98fd0c8`). It contains everything in 9.1.0-dev.1, plus the two sections below. Android versionCode 9020001 (installs over 9.0.0 and 9.1.0-dev.1 and keeps data); Web cache `abhify-v9.2.0-dev.1` / `ui920.1`. Automated, simulated and screen tests only: no physical-device validation yet.

### Phase 3: Personal Knowledge Graph

Extends the 8.5 "Connections" (Abhi overview → Connections) on all three platforms; no second memory system. Automated, simulated and screen tests only. No new permissions or dependencies, and no database migration.

- **Two kinds of link, labelled apart.**
  - **Recorded:** facts the app already stores.
    - Windows: a chat or document in a project, a goal for a project.
    - Android: a chat, document or memory linked to a project; a note or to-do in a project; a to-do linked to a goal.
  - **Suggested:** the existing shared-words rule, always labelled as a guess.
  - One shared rule (Python reference `os_core.graph`, identical in `os-core.js` and Android `OsCore.graph`), checked by `backend/tests/data/graph_cases.json`.
- **More sources.**
  - Android: documents, projects, to-dos, written lessons, interview stories and goals.
  - Windows and Web: goals.
  - Each stays behind its existing Privacy Center switch.
- **Exploring.**
  - Search links by topic or title.
  - Filter by source type and by date.
  - "Related to" any item.
  - A simple map (plain SVG on Windows and Web, a Compose drawing on Android; no new library). Tap a point to focus on it.
- **Your corrections.**
  - Confirm a suggestion, hide any link, link two items yourself with an optional note, and show hidden links again.
  - **Storage:** kept on each device apart: `data/graph_corrections.json` on Windows (not in backups), browser storage on Web, and an `abhify_graph` preferences file on Android (system backup is off). They hold item ids and your note only.
  - **Migration:** links hidden in 8.9 move in once.
  - **Deleted items:** corrections pointing at a deleted item are removed the next time the graph is built.
- **Privacy:** the graph is built on the device and never sent anywhere. It is not used as chat context.
- **Windows endpoints:** `GET /graph`, `GET /graph/items`, `POST /graph/corrections` (this computer only). `/graph/connections` (8.5) is unchanged.

### Phase 2: Adaptive AI, completed since 9.1.0-dev.1

Source changes since the 9.1.0-dev.1 build. Automated tests only. No new permissions, dependencies or database changes.

#### Phone
- **A model that stops the app while starting is noticed.** Each phone-model start writes a small "starting" mark that is removed once the start finishes. If the mark is still there the next time the app opens, Android stopped the app during the start, usually because memory ran out.
  - A GPU start that never finished switches the GPU off for that model; the CPU is used instead.
  - After two such starts in a row, the model is no longer started by itself. Chat explains why and names another installed model. **Model Hub → In use → Try starting again** lets you retry.
  - The GPU test is covered the same way.
  - Only a model id and a count are kept, and they are not in backups.
- **The benchmark keeps more:** battery temperature before and after, Android's thermal status (normal, light, moderate…), and whether it ran on an emulator. **Compare** shows these, and emulator results are labelled "not on a phone". Older benchmark records still load.
- **Model Hub cards** list parameters, the largest context, the memory estimate (labelled as an estimate) and the publisher's stated strengths.
- **Test GPU compares like for like.**
  - It runs Benchmark's own prompt twice on the CPU and twice on the GPU, with the settings chat uses: memory-saving mode for large models, and the same free-memory check first. It used to run one short prompt once.
  - It reports load time, time to first words, tokens/s and memory for each side, and refuses to start while an answer is being written.
  - The result is saved per model and shown in **Compare**.
  - The decision rule is unchanged: the GPU is used only when it gives the same answer and is more than 10 % faster. The GPU stays off until this test passes.
- **Background memory:** already present since 4.x/7.x (the model unloads after a while in the background, and at once under memory pressure). No change.

#### Windows
- **Model Hub:** installed models show the speed measured on this computer (tokens/s, time to first words, number of answers). Nothing is shown before a model has answered.
- **Strength labels:** the Model Hub's labels now match the ones the model picker uses, adding phi-4 (reasoning) and llava/vision (vision). A test keeps the two lists equal.

## [9.1.0-dev.1]: development candidate: Adaptive AI and personal music control (2026-12-14)

**Development candidate, not production-validated.** `release/Abhify.AI-9.1.0-dev.1`, built from branch `dev/9.1.0` (uncommitted, on top of the 9.0.0 safety commit `98fd0c8`). Automated tests only: no physical-device or real-music-app validation yet. Android versionCode 9010001 (installs over 9.0.0 and keeps data); Web cache `abhify-v9.1.0-dev.1` / `ui910.1`.

### Adaptive AI
- **Task categories** (Windows and Android use the same rules, checked by `backend/tests/data/task_cases.json`): general, reasoning, coding, document, summary, research, Hindi and other languages (Devanagari or Hinglish), translation, speech, image.
- **Phone: a one-tap suggestion, never an automatic switch** (owner decision).
  - When an installed model suits the question better, a card above the chat box says so. It shows the publisher-stated strength, the measured speed (or "not measured yet"), and a **Use it** button.
  - It is shown only for models that can start with the memory free now and aren't measured as too slow (under 3 tokens/s).
  - "Not now" hides it for the conversation. Nothing is downloaded.
- **Windows:** with "Pick the best model for each question" on (off by default, as in 8.8), Hindi/translation, coding and reasoning questions go to a measured, fast-enough model with that strength (qwen/gemma: multilingual; coder: coding; deepseek-r1/phi-4: reasoning). Otherwise the 8.8 rules apply unchanged.
- **Phone model catalog:** publisher-stated `strengths` per model (Qwen3.5 4B: reasoning, multilingual, coding; Gemma 4 E2B: multilingual; Phi-4-mini: reasoning, coding).
- **Fix:** a failed phone model switch now keeps the previous working model (before, the new model stayed the default and the previous one was unloaded).
- **Benchmark (Model Hub → In use):** now also measures:
  - cold load time;
  - a Hindi check (the answer is in Devanagari: a script check, not a quality score);
  - a long-context check (a code word from about 500 tokens back);
  - repeated-run stability;
  - peak memory, and memory given back after unloading.
  
  It won't run during an answer. **Compare models on this phone** lists the measured values per installed model, apart from the catalog estimates.

### Personal music control (Android only)
- **What it does:** Abhi controls the user's own music app through Android's standard media sessions: play, pause, next, previous, seek, and what's playing (title, artist, album, artwork, progress). It never plays music itself.
- **Access:**
  - Android shows other apps' media sessions only to an enabled notification listener. The new `MediaSessionListener` service overrides **no** notification callback, so it never receives or reads a notification.
  - **No new `uses-permission`.** The service is protected by `BIND_NOTIFICATION_LISTENER_SERVICE` (only Android can bind it).
  - The user turns it on in Android settings, after an explanation in Settings → Assistant & voice → Music. On Android 13+, a sideloaded APK first needs "Allow restricted settings".
- **Per-app approval:** Allow, Deny and Revoke for each app.
  - An approval is bound to the package and its signing certificate. An update with the same signer keeps it; a different signer removes it.
  - A denied app stays denied. Sessions without a package name are never controlled.
  - An app can be approved only when Android lets Abhify check its signing certificate. Otherwise it is listed as "can't be approved".
  - Until an app is allowed, Abhify reads nothing from its session but its name and the controls it offers (no song details).
  - Only the controls an app actually reports are offered.
- **Honest results:** each command reports "sent", "accepted" or "confirmed" (the asked-for state seen within 2 s). Missing song details are reported as missing. With several approved apps, Abhi asks which one (or uses the one playing, or the preferred app).
- **Commands:**
  - "Play/pause/resume music", "Next/previous song", "What is playing?", "Open Spotify", "Open my music app";
  - a few Hindi forms ("gaana chalao", "agla gaana");
  - by voice or typed; they're handled before any AI.
- **`<queries>`** (owner-approved) names Spotify, YouTube Music, Amazon Music, Apple Music, JioSaavn, Musicolet and Poweramp, so they can be opened by name. It also includes the standard media-browser-service intent (owner-approved 2026-12-14), so other installed music players are listed and their signatures can be checked. No broad package visibility (no QUERY_ALL_PACKAGES).
- **Privacy:**
  - music answers are shown in the chat but **not saved**, and never given to a model: they are left out of the private-chat history and the memory search; nothing about songs is stored;
  - the in-memory log holds only app, command and result;
  - the decisions live in their own preferences file, which backups don't include;
  - the music code has no network access.
- **Windows and Web:** no music control. Windows could later use the system media controls (needs a new Python dependency, so it waits for approval). Browsers can't control other apps.

## [9.0.0]: stable: AI Privacy Firewall, faster two-way voice, Model Hub and final polish (2026-12-04)

### Released build (2026-12-07, version 9.0.0; `release/Abhify.AI-9.0.0`, earlier called final candidate 3). Validated by the owner on the phone and laptop (2026-12-14)
The earlier 9.0.0 builds below were deleted at the owner's request on 2026-12-14; their changes are all in this build.
Final candidate 2 plus the owner's follow-up requests. Windows and Web are unchanged (the same files as the final candidate).
- **Make room before a model starts:**
  - Before a large model starts (or when memory is tight), the app first unloads the previous model, then frees its own helpers: the search model, and the wake word model while it isn't listening. Each loads again by itself when needed.
  - If the start still fails, the app frees everything once more, waits 1.5 s and tries once again.
  - If that also fails, the message names an installed model you can switch to.
  - Other apps' memory and the disk cache are not touched. Android doesn't let an app close other apps without a new permission, and the disk cache doesn't use RAM.
- **Model Hub in three tabs:**
  - **Chat models:** download or switch.
  - **All models:** every model the app uses, and whether it is in memory now: chat models, search by meaning (bge-small), text recognition (ML Kit, built in), offline wake word (Vosk), and Android's speech recognition and text-to-speech. A **Free memory now** button shows free memory before and after.
  - **In use:** the model in use and its speed.
- **Settings → AI & answers** in clear groups:
  - AI: the mode, with one line explaining it, and where Model Hub, AI providers and Privacy are (More → AI & System, the approved single entry);
  - Answer style;
  - Custom instructions;
  - Home suggestions.

### Final candidate 2 (2026-12-07, same version 9.0.0; folder removed, included in the released build). Android only
Built from the final candidate after the owner's phone check: on an 8 GB phone (Redmi K50i, 7.3 GB reported, 1.7–2.4 GB "free"), Qwen3.5 4B, Gemma 4 E2B and Phi-4-mini were listed but refused to start. Windows and Web are unchanged (the same files as the final candidate).
- **Large phone models start on 8 GB phones:**
  - The free-memory check before loading counted the whole model file. The file is memory-mapped, so Android can drop and reload those pages, and Android's "free" figure leaves out memory that background apps hold (Android closes them for the app on screen).
  - Now only the working part must fit in the memory free right now: chat memory and work buffers, at least 700 MB, plus 300 MB.
  - The total-RAM and storage checks are unchanged. Below about 1 GB free the app still says "Close other apps".
  - The yellow note now reads "Fits this phone. Android may close apps in the background to make room; the first answer can take longer." instead of the warning.
- **Memory-saving mode for large models** (estimated 2.5 GB or more):
  - smaller work buffers (batch 256 instead of 512);
  - an 8-bit chat memory with flash attention, about half the size; if a model or CPU doesn't support it, the normal chat memory is used;
  - prompts are read in chunks of the batch size;
  - the search model is released before a large model starts (it reloads when needed).
  - New installs of large models start with context 1024 on phones under 10 GB. Context size can still be changed.
- **Model Hub on the phone:**
  - "AI models" is now called "Model Hub" (page, More, Home shortcut, voice "open model hub", hints).
  - The model list comes first, and every card has its own button: Download (size)…, Use for chat and Remove, or "in use". The download still asks for confirmation and runs the same SHA-256 check and real test answer.
  - The model in use (context size, Benchmark, Check file, Test GPU) and the performance numbers follow the list.
- Package name, versionCode 9000099, the 9 permissions and the signing certificate are unchanged, so the APK installs over 9.0.0 and keeps all data. No database schema change.

### Final candidate (2026-12-07, same version 9.0.0; folder removed, included in the released build)
Built from the updated build the owner checked on the phone and laptop on 2026-12-04, plus UI fixes from a page-by-page audit on all platforms (every page at small-phone and desktop widths, dark and light). No new features; no database schema, permission or network change.
- **Android:**
  - **AI providers:** order rows keep the name on one line, with "not ready" under it and the arrows aligned. "Get a free … key" lines up with the text. The Privacy warning and its link are stacked. The switching setting is now "Switch to another provider if one fails", and its text says it is on by default.
  - **AI models:** "best for this phone", "selected" and "in use" sit on their own line under the model name.
  - **Settings:** every category is visible (they wrap instead of scrolling off the edge). The "Save name" button and the Document processing choices are no longer squeezed or cut off.
  - **Privacy Firewall card:** labels and values share the width evenly. The buttons wrap.
  - **Memories, Voice, Focus and Goals:** squeezed or cut-off buttons fixed. 23 more choice and button rows wrap instead of hiding options past the edge (the Home quick-access carousel still scrolls).
  - **Fix:** on first use, two screens loading together could create the default "Personal" project twice. Creating the defaults is now one locked step (new concurrency test). Duplicates that already exist on a phone are not removed.
- **Windows and Web:**
  - **Phone widths:**
    - the desktop sidebar's group labels no longer appear in the bottom bar;
    - the chat box hint stays on one line ("Ask…" at 420 px or less);
    - Settings search gets its own line;
    - provider checkboxes are aligned;
    - the Models filters wrap;
    - dropdowns are full height.
  - **Settings categories** wrap at every width, so the last ones are no longer hidden.
  - **Shell revision** `ui900.1`, so installed copies fetch the new look.
- **Windows Sandbox test:**
  - the upgrade test can start from an installer anywhere (`-UpgradeFromPath`, mapped read-only) and states the version the old app must report (`-UpgradeFromVersion`). The earlier 41/42 came from using one label for both;
  - the upgrade data check now covers a project too.

### Updated build (2026-12-04, same version 9.0.0 at the owner's request; folder removed, included in the released build). Checked by the owner on the phone and laptop
- **Ask before sending online** (Windows, Android): on by default. Auto routing and the online fallback show the provider and the reason, and send only after you agree. Online mode on Android stays your own choice.
- **Switching between online providers:** if the chosen provider doesn't answer (before any text), the other connected ones are tried (OpenRouter, Groq, Gemini…), then the local model. Each attempt passes the AI Privacy Firewall again. A setting, on by default. This replaces the 7.1 rule "never retry on another provider", at the owner's request.
- **Optional daily limit** of online AI requests, enforced in the firewall gateway. **No cap by default.**
- **OpenRouter online search** (web plugin): off by default. OpenRouter charges for search even with free models, so turning it on needs a confirmation. Used only with OpenRouter and only for questions that need current information; the payload rules are unchanged.
- **Online model discovery** (Windows): read-only search of Hugging Face's public GGUF models (community, not verified by Abhify). Each file shows size, SHA-256 and a fit estimate; download is through Ollama after confirmation. The search words pass the firewall.
- **New phone models:**
  - Qwen3.5 4B (unsloth Q4_K_M, Apache-2.0), Gemma 4 E2B (Google QAT Q4_0, Apache-2.0) and Phi-4-mini (unsloth Q4_K_M, MIT), pinned revisions with SHA-256.
  - The phone's llama.cpp (b11669) already supports them.
  - Gemma 4 gets its own chat format (its `<|turn>` template isn't recognised by the built-in detection), and Qwen3.5's thinking is switched off (plus a filter that hides any `<think>` block).
  - Listed for you to choose; not recommended automatically until measured on a phone.
- **Web:** Qwen2.5 3B and Llama 3.2 3B for devices that report 8 GB or more, chosen in Settings (default unchanged). Their WebLLM libraries are vendored from the same pinned commit, with SHA-256.
- **Recommendations:** Settings shows a better model for this computer when one is available (Windows). Android's AI models list marks the best measured model.
- **What's new** shown again for this update.
- **Docs:** the version reports were merged into `ABHIFY_UPDATE_HISTORY.md` (project folder). Only the docs the build, installer and tests use remain in `docs/`.

Android 9.0.0 = versionCode **9000099**. The same development certificate as before. The Windows installer is not signed. SHELL_REV `ui900.0`. Built during development as 8.13.0, which was never released; 9.0.0 is the stable build of all 8.10–8.13 work. No feature removed; no database, permission or network change. Requested by the owner after validating 8.12.0 on the phone and the laptop.

- **AI Privacy Firewall** (Android, Windows and Web; owner brief "Cross-Platform Privacy Firewall"): personal data must never reach an online AI provider, the Abhify server's AI or an online search service.
  - **Always on and deterministic** (no AI decides). Every outbound AI and search request is inspected with its provenance:
    - only the current message, Abhi's generic instructions, public live results and a setting configured for that use (the weather place) can leave the device;
    - earlier messages, memories, documents, attachments, knowledge, projects, profile and tool data block the whole request;
    - PUBLIC may go online after consent; UNCERTAIN and PRIVATE stay local; mixed content is blocked whole, never stripped;
    - inspection errors fail closed.
  - **Classification:** emails, phone numbers, addresses and PIN codes, keys, passwords and tokens, card numbers (Luhn), ID, PAN and account numbers, local paths, the user's own name, project names and computer name, first-person health or money details, and references to personal or earlier context.
  - **One shared rule:** Python reference, 48 synthetic cases (`tests/data/firewall_cases.json`), the same verdicts in JS and Kotlin, and a self-test copy shipped with each app.
  - **Windows:**
    - `privacy_firewall.guard` checks the destination against an allow-list plus the full payload;
    - the provider adapter (`providers.stream_chat`) refuses anything without a pass bound to the exact messages, which covers streaming, retries, model switches, the Auto router and the online fallback (a fresh check each time);
    - live-information lookups (web and news search, weather, rates) are checked in the one lookup path;
    - a test fails if any module gains an HTTP client or provider SDK without review.
  - **Android:**
    - the online prompt is built only from provenance-tagged parts (name, history, memories, documents and projects are never added, whatever the older online-sharing switches say);
    - `HybridAi` sends to a provider or the Abhify server only messages the firewall approved;
    - `GuardedHttp` wraps the provider client (approved hosts only, approved messages only);
    - news search and live lookups run only for public questions;
    - Continue and AI tasks with online routes run on the phone.
  - **Web:**
    - no online AI providers, because a browser can't keep an API key secret;
    - every request the page makes goes through a gateway (fetch, XMLHttpRequest, sendBeacon): this site, your own Abhify computer, model files only;
    - an outside request may never carry text.
  - **Behaviour change** (owner decision): online requests carry only the current message. Earlier messages of the chat are no longer sent, even ones a cloud model answered.
  - **Settings → Privacy & data → AI Privacy Firewall** (all platforms): Always ON, what may leave, recent decisions (time, destination, decision, reason; never content) and "Test Privacy Firewall" with synthetic data.
  - **Network-level checks:**
    - a real backend with a fake provider on the same computer: only public questions arrived, carrying a system and a user message and nothing else;
    - headless Chrome on the Web app: only the site itself was contacted;
    - no fake secret appeared in any request or log. A log that kept a blocked address's query was found and fixed before release.
- **Model Hub, first step** (Windows): Discover models in AI models.
  - Search, plus filters (fits this computer, coding, reasoning, languages, small).
  - Recommendations for this computer, each with its reason: best overall, fastest, coding, reasoning, Hindi and other languages, low memory.
  - Publisher traits are labelled as such, and memory and speed are estimates, never benchmarks. Nothing downloads without confirmation.
- **Model picker opens instantly** (Windows/Web): Ollama's model list took 0.2–0.7 s on every open and every switch.
  - The backend remembers the last list and refreshes it in the background.
  - The page also remembers it, so the menu is drawn at once, even right after a restart.
  - A model that isn't in the list is still checked against Ollama. Downloads and removals refresh the list at once.
- **Two-way voice** (Windows/Web):
  - Abhi starts speaking with the first complete sentence, while the rest is still being written. Before, it waited for the whole answer.
  - Any spoken answer can be interrupted by talking, also while Abhi is still thinking. Before, this worked only in Hands-free conversation.
  - What you say then is sent at once, and the running answer stops: "↪ Interrupted: you asked something new".
  - A spoken turn ends after 1.2 s of quiet (was 1.6 s).
- **More accurate speech recognition** (Windows): Settings → Voice → Speech model offers three choices.

  | Choice | Model | Size |
  |---|---|---|
  | Standard | base, still the default | 145 MB |
  | More accurate | small, better with accents and names | 484 MB |
  | Most accurate | medium, slow without an NVIDIA GPU | 1.5 GB |

  - A model downloads only when Download is pressed, from the same source as before, and it works offline.
  - Whisper is now given the names "Abhify, Abhi" as a hint, so they are written correctly. The hint alone is never taken as a request.
- **Compact layout** (Android): Settings → Appearance → Layout: Comfortable or Compact, like the desktop. Spacing is about 10 % tighter; text keeps its size.
- **What's new** (all platforms): a short card on Home, once after an update, never on a new install. "Got it" hides it for good.
- **Opening while Abhi gets ready** (all platforms):
  - **First launch:** the complete introduction, at least 2.4 s.
  - **Returning users:** a shorter one, at least 1.2 s.
  - It stays until the app is ready (backend found, models listed, the chat model warming up), at most 4.5 s or 3 s.
  - A thin line in the logo's gradient and a status line ("Loading your AI model…") show progress.
  - Click, tap, Enter, Space or Escape skips it. With reduced motion it is a still lockup.
  - Android loads the phone's model behind it, with the voice warm-up's rules: only when the phone answers itself and isn't low on memory.
- **Memory is freed when Abhify isn't open:**
  - **Windows:** while a window is visible, the chat model is kept ready. About 20 s after the last window closes (or 3 min after it stops reporting), the chat model loaded by this app (Ollama keep_alive 0) and the Whisper model are released. Other apps' models are never touched.
  - **On-device AI in the browser:** freed after 5 min in a hidden tab, and loaded again on return.
  - **Android:** the phone's model is unloaded after 3 min in the background (never during an answer, a task or voice), and loaded again on return.
- **Interruption keeps your first words** (Windows): while Abhi speaks, the last 1.2 s of microphone sound is kept in memory only, so the start of your new question is not cut off. Interrupting now also works while Abhi is still thinking (verified while thinking, writing and speaking).
- **Speech-model hints measured:**
  - Standard keeps a short name hint.
  - More accurate and Most accurate use hotwords (Abhify, Abhi, PyTorch, TensorFlow, scikit-learn), because a prompt made them drop a leading "Abhi,".
  - Synthetic-voice test: word error 48 % (Standard) vs 30 % (More accurate). Standard fails on Hindi; More accurate gets it right.
- **Privacy:** choosing the browser's speech recognition in Settings now asks first, saying where the audio goes. The listening screen always names the online speech service.
- **Large documents:** text is embedded in batches of 64. A 16 MB file used to crash Ollama's embedding process. A failed indexing leaves no half-indexed copy.
- **Plain error messages:** Ollama not running, a crashed model process or a timeout are explained in one sentence, instead of raw connection errors.
- **Owner's extras before 9.0:**
  - **Documents index in the background with progress** ("Indexing notes.pdf: 42 % (2,048 of 4,900 parts) · you can keep working"), in a notice and in Knowledge. A failure gives a plain reason (`POST /knowledge/upload?background=true`, `GET /knowledge/upload/jobs[/id]`).
  - **The microphone stays open after a spoken question:** it is handed to the answer's interruption watcher, and the in-memory 1.2 s pre-roll starts at once. Interrupting at the very moment Abhi starts thinking keeps every word (verified: "What is the capital of France?"). It is released after 20 s unused, on Stop, or when nothing was recognised.
  - **Suggests "More accurate"** once, when Standard hears Hindi or another Indian language: a note in the chat with "Switch to More accurate" / "Not now". The 484 MB download starts only after "Switch".

## [8.12.0]: premium look and feel (2026-12-03)

Android 8.12.0 = versionCode **8120099**. The same development certificate as before. The Windows installer is not signed. SHELL_REV `ui812.0`. No feature removed; no database, permission or network change. **Not yet validated on a physical device.**

- **Home (Android):** "Today with Abhi" is now tiles instead of a list.
  - Top 3, Agenda, Focus, Goals and Habits each get an icon, a value, a progress bar where it fits, and one action, two tiles per row.
  - Tiles shrink slightly when pressed. A shimmering placeholder shows while the card loads.
  - Web/Windows: Top 3 joins the cards; the cards get icons and animated progress bars.
- **Settings in categories** (Windows/Web and Android): Appearance, AI & models, Answers, Assistant & voice, Live info, Privacy & data, App & connection, one at a time.
  - Windows/Web also has **Search settings**.
  - Every setting is where it was inside its category; "Test connection" now sits with the connection settings.
- **Appearance:**
  - Theme (System/Light/Dark) is now in Settings on Windows/Web, not only behind the header button.
  - **Accent colour**, six choices on all platforms. The Abhify blue stays the default; each colour has a light-theme version with readable contrast.
  - Windows/Web also gets **Comfortable/Compact** layout, **text size** (Small–Largest), **Reduce animations** and a shortcut to Customize Home.
  - Android: **choose which Home cards show**.
- **Notifications that say what happened:**
  - Windows/Web toasts show success, error, warning or info with an icon, a colour and a countdown bar.
  - Android has a new bottom notice (success/error/info) that slides in and goes after 3 s.
- **Desktop sidebar:** Workspace is split into Plan, Learn & grow, Assistant and Library. Each item has an icon tile, the active page is highlighted in the accent colour, and rows are roomier. The sidebar still collapses to icons.
- **Assistant name:** the choices are now **Abhify**, **Abhi** and **Custom…** (13 names before). Windows explains that the Vosk wake word hears both names.
- **Voices (owner request):** star ☆ the voices you like; then only your starred voices are listed (Show all to add more).
  - Saved by the voice's real name, so it survives speech-engine updates.
  - Online voices (Google/Microsoft) are allowed after a one-time note that the answer text goes to that service.
  - Windows/Web: this replaces the Female/Male/AI Robot/Deep… buttons, which only changed pitch and speed and often sounded the same.
- **Jarvis-like style (Windows natural voice):** "Calm UK male" is a calm British male Piper voice (northern_english_male, CC BY-SA 4.0, 63 MB, downloaded on request, SHA-256 checked). It is not a copy of any actor's voice.
- **New opening (brand identity, all platforms):** direction "from thought to achievement".
  - The halo's dots gather around the official Abhify mark and one soft light brightens once.
  - "Abhify.AI" is revealed left to right (Space Grotesk, ".AI" in the accent colour).
  - The fixed tagline **Think. Learn. Create. Achieve.** appears word by word, each word one colour stop of the logo's blue→green gradient (darker stops in light theme).
  - It shows once per cold start (Android) or session (Windows/Web) and lasts about 1.3 s; tap to skip; nothing waits for it.
  - Reduced motion (system or app setting) gives a still lockup for 0.3 s. The Android tagline constant changed to this text (it was "Learn AI. Think Deeper. Build the Future").
- **Feedback everywhere:** buttons, chips and tabs shrink slightly when pressed; cards lift on hover; progress bars animate. Answers get more line spacing, accent list markers, rules and striped tables.

## [8.11.1]: stabilisation after physical validation (2026-12-03)

Android 8.11.1 = versionCode **8110199**. The Android code is unchanged from 8.11.0, which passed the owner's phone validation; only the version moved, so all platforms share one version. The Windows installer is not signed. SHELL_REV `ui811.1`. No new feature; no database, API-removal or permission change.

- **Microphone that sends no sound (Windows laptop, Bluetooth earbuds):** found in the owner's laptop test. Voice input stopped with "No sound reached Abhify.AI".
  - Now a microphone that sends only digital silence is detected within a few seconds, without anyone speaking (a working microphone always has a little noise).
  - Abhify then tries the same microphone without the browser's echo cancellation and noise suppression (some Bluetooth hands-free inputs go silent with them), then the other microphones, such as the laptop's own.
  - It uses the first one that sends sound for this session and says which one. Choosing a microphone in Settings → Voice resets this.
  - If nothing sends sound, the message adds Bluetooth advice (close Teams/Zoom/Phone Link, turn Bluetooth off and on, pick the earbuds' "Headset/Hands-Free" input) and the full Windows privacy path.
  - A working microphone starts as before: the check adds about 0.07 s.
- **Natural-voice downloads failing ("ConnectError") on the laptop:**
  - Downloads now use the Windows proxy settings; the old downloader ignored them, while the Vosk downloader already used them.
  - They retry up to three times and resume a partial file.
  - An error now names the host and the reason ("huggingface.co couldn't be found (DNS)", "didn't answer in time", a refused or intercepted connection).
  - If this network still blocks the download: the voice row shows links to the exact files, and **Import downloaded files…** installs files downloaded in a browser. Each file is accepted only if its SHA-256 matches a published file.

## [8.11.0]: conversational intelligence (2026-12-03)

Android 8.11.0 = versionCode **8110099**. The same development certificate as before, so it installs over 8.2.x–8.10.x. The Windows installer is not signed. SHELL_REV `ui811.0`. No feature removed; no database schema change and no new Android permission. **Not yet validated on a physical device.**

- **Files in Chat:**
  - Windows: a paperclip button in the composer (or drop files on the chat). Android: the + button now takes several files at once.
  - Formats: PDF, Word (.docx), text, Markdown, CSV, Excel (.xlsx) and PowerPoint (.pptx). Old .doc files are refused with a clear message; save them as .docx.
  - Abhi summarises at once (overview, main points, findings, names/dates/figures, action items, conclusions, warnings). Follow-up answers cite the page, section, sheet or slide.
  - Long files are split into parts, and each question gets the parts that match it.
  - Each file shows reading → ready (or why it failed), with Cancel, Retry and Remove.
  - Read on the device with no new library. Damaged, oversized, zip-bomb and XML-entity files are refused. Text inside a file is treated as data, never as instructions.
  - Windows keeps attached files for 24 hours, or until removed or the chat is deleted. They never go to Knowledge or memory, and never to an online model (the chat says so); with files attached there is no online fallback. Android keeps its existing consent question before a file goes online.
- **Switching models by voice or text** (Windows and Android): "switch to Groq", "use Gemini for this question: …", "back to my local model", "use the fastest / best model", "use OpenRouter for this conversation".
  - Only providers that are set up and allowed. "For this question" switches for one answer only.
  - Abhi never claims a switch that didn't happen. Claude and OpenAI work only through a connected provider that offers them.
- **Interrupt Abhi by speaking (barge-in)** on Windows, Web and Android: in a voice conversation, start talking while Abhi speaks.
  - The voice stops at once (1–5 ms in the browser test), the rest of the answer is dropped and Abhi listens, in the same conversation.
  - Echo cancellation plus a shared voice-activity rule (learnt room/echo level, 300 ms of speech) keep it from hearing itself.
  - Only the sound level is measured; nothing is recorded. On by default; Windows/Web Settings → Voice → "Interrupt by speaking", Android "Allow interrupting".
- **Vosk wake word on Windows** (owner-approved, downloaded on request):
  - Settings → Voice → Wake word → Engine: Vosk. The engine (14 MB, pypi.org) and the small English model (41 MB, alphacephei.com) are SHA-256 checked; only the engine's DLLs and the model are kept.
  - The visible window streams its microphone to the local backend, where Vosk listens only for the wake phrase; nothing is saved or sent. Pause, the hidden-window rule and "paused after an update" work as before.
- **Names the model doesn't know** (Windows and Android): "Abhi" and "Abhify" aren't in Vosk's English vocabulary, so the wake word listens for sound-alike spellings ("abby", "abby fi"). The detection still reports your name.
- **Weather answered from the data** (Windows and Android): a weather-only question is answered by the app from Open-Meteo (now, today, tomorrow, this evening's rain chance), with the attribution and no link, and without asking the model. In the comparison the model had read the evening rain chance wrongly (10% instead of up to 45%); the app answer is correct and takes about 60 ms instead of 2.5 s. No network, no city or an unknown place gets an honest answer.
- **Faster local AI on Windows:** the default Ollama address is now `127.0.0.1` instead of `localhost`. On Windows, "localhost" tries IPv6 first and each new connection waited about 2 s. A custom `OLLAMA_BASE_URL` is unchanged.
- **Fix:** "back to my local model" picked the first installed model when the default was saved without its `:latest` tag.
- **Abhi's app guide** has four new sections (files in Chat, switching models, interrupting, wake word).

## [8.10.0]: fast and polished (2026-12-03)

Android 8.10.0 = versionCode **8100099**. The same development certificate as before, so it installs over 8.2.x–8.9.x. The Windows installer is not signed. SHELL_REV `ui810.0`. No feature removed; no database, API or permission change. **Not yet validated on a physical device.**

- **Optional smaller Android build:** an "optimized" build type shrinks unused library code and carries only the phone's chip type (arm64): 85 MB → 29 MB. It was checked on an emulator (every screen, plus a real on-device chat).
  - **The release ships the original full-size APK with every feature (owner's choice).** Make the small one with `./gradlew assembleOptimized` if ever wanted.
- **Tablets and landscape (Android):** on wide screens the tabs move to a side rail; phones keep the bottom bar.
- **Calmer Home:** after your first chat, the greeting sits beside a small orb (Android) or the tagline goes (Windows/Web), so Today, Top 3 and the check-in show without scrolling. First-time users keep the full welcome.
- **Microphone (Windows/Web):** the voice-conversation button now lives in the Chat composer, next to dictation, image and Send. It no longer floats over every page. Voice is still one tap away on Home (the orb) and through Voice-first mode.
- **Premium polish (owner brief):**
  - Typography: balanced headings, better paragraph rhythm and line height in answers, styled quotes and links, readable tables with a header that stays visible.
  - States: loading states show a spinner (they showed the empty "∅" sign), and there is a new success state.
  - Feedback: consistent hover and press feedback and clear focus states.
  - Accessibility: the thinking dots are announced to screen readers.
  - Android: an animated thinking indicator (still text with "Remove animations").
  - Small phones (320–380 px): three Home shortcuts per row with readable 12 px labels that no longer break mid-word.
- **Responsive audit:** 12 widths (320–1920 px) × 9 pages × dark and light: no horizontal overflow, no JS errors, and the microphone only in Chat.

## [8.9.0]: Abhi, your companion (2026-12-02)

Android 8.9.0 = versionCode **8090099**. It uses the same development certificate and installs over 8.2.x / 8.8.x. The Windows installer is not signed. SHELL_REV `ui89.0`. Database schemas and Android permissions are unchanged. **Not yet validated on a physical device.**

- **Natural voice (Windows):** a human-sounding voice that runs on the computer (Piper).
  - Settings → Voice & speech → Natural voice offers Hindi female, Hindi male, English female and English male.
  - The engine (GPL-3.0) and the voices (CC BY or CC BY-NC-SA, personal use) are **downloaded only when you tap Download**, never part of the installer. Each file is checked against its published SHA-256.
  - Choose Female or Male. Language Auto speaks Hindi for Hindi answers and English otherwise.
  - About 0.3 s to prepare a sentence once the voice is loaded. Any failure falls back to the browser voice.
- **Friend mode:** Personality → Friend (Windows: Settings → Answer style; Android: next to Patient tutor and Socratic).
  - A warm, casual companion that shows interest, asks a gentle follow-up and replies in your language and mix (Hindi, English or Hinglish).
  - It is supportive on sensitive topics and always honest that it is an AI.
- **Abhi knows the app:** a built-in guide (the same file on all platforms) answers questions like "how do I turn on the natural voice?" or "routine kaise banaye", pointing to where things are.
  - On Windows, local models also see your current settings (read-only).
- **Online fallback (off by default):**
  - Windows: Settings → Adaptive AI → "Fall back to online…". When the local model is missing or fails before writing anything, a provider you connected answers and the answer says so.
  - Android: AI providers → "Online backup for On this phone".
  - Both need online AI allowed in the Privacy Center. It is never used for project chats; memories and documents follow your Privacy settings.
- **Companion check-in:** Home asks "How are you feeling today?" once a day. A tap starts a friendly chat; "Not now" hides it until tomorrow.
- **Smoother long answers on Android:** the streaming answer is repainted at most every 60 ms.
- **Quality pass (owner checklist A–D):**
  - Connections links can be hidden ("not useful") and stay hidden.
  - Deleting all conversations, expired history or a project now also clears the local semantic index at once.
  - New tests cover a 3,000-message conversation (bounded prompt), large inputs (capped), database upgrade integrity, consistent deletion, and Connections and recommendations with the network blocked.

## [8.8.1]: fixes, faster chat formatting, a living look, a tidier More (2026-12-02)

Android 8.8.1 = versionCode **8080199**. It uses the same development certificate and installs over 8.2.x / 8.8.0. The Windows installer is not signed. SHELL_REV `ui88.1`. Database schemas and Android permissions are unchanged. **Not yet validated on a physical device.**

- **Fixes from an independent review of 8.3–8.8:**
  - Windows Connections now respects the Privacy Center switches for memories, projects and documents.
  - "Size the context to the model" no longer flips size between answers (each flip reloaded the model).
  - The voice language hint can no longer lock onto one language.
  - A damaged routines file is moved aside instead of failing every minute.
  - Routine, priority and Connections rules now give identical results on Windows, Web and Android for unusual input (emoji, booleans, digit strings, sort ties).
  - A clear message for a wrong language code in transcription.
- **Faster, smoother chat on Android (regex audit):**
  - Chat formatting re-reads the answer on every streamed word. A heading pattern that could stall for seconds on long runs of spaces is now linear.
  - The link check no longer scans to the end of the paragraph at every word starting with "h".
  - Link and HTML patterns are compiled once.
  - On desktop, a streamed 8k answer measured 3.7 s of formatting work before and 0.12 s after.
  - The "claimed action" check (all platforms) and the code-question hint (Windows) no longer slow down on long whitespace or long unbroken text.
  - Output is unchanged; new tests guard both speed and output.
- **Living aurora (all platforms):**
  - The background follows the part of the day (dawn, day, dusk, night) and glows while Abhi is thinking or listening.
  - Android updates it 4 times a second, not every frame, to save battery.
  - Off with "reduce motion".
- **Dynamic pages (Android):**
  - Page groups and cards rise in one after another; list rows press in and their arrow nudges forward.
  - **Quick access** on More shows the pages you open most, once you have opened them twice. Counts stay on the phone.
  - Off with "Remove animations".
- **A tidier More (owner-approved):**
  - Removed the duplicate rows Documents (it is in Knowledge), Search everything (the search icon on every tab) and Resume Assistant (classic) (it is in Career).
  - The text recognition (OCR) settings moved to Settings.
  - Storage has its own icon.
  - Nothing was removed from the app itself.

## [8.8.0]: Personal Intelligence, Connections, Routines, Transcripts, Adaptive AI (2026-12-02)

One cumulative build of 8.3 to 8.8, on top of 8.2.1 (below). Android 8.8.0 = versionCode **8080099**. It uses the same development certificate as 8.2.x and installs over it. The Windows installer is not signed. SHELL_REV `ui88.0`. Database schemas and Android permissions are unchanged; new data lives in new JSON files. No screen or feature was removed or renamed. **Not yet validated on a physical device.**

- **8.3 Personal Intelligence Hub (all platforms).**
  - **This week** on Abhi overview: study days, practice answers, focus minutes, habit check-ins, goals completed and Abhi actions, each compared with the week before.
  - **Top 3 today** on Today with Abhi: up to three priorities for today, ticked off as you go. A new day starts empty. Windows: `data/priorities.json` (in backups).
- **8.4 Learning & Career Intelligence (all platforms).** **Your learning path** in My skills: up to 6 next steps, from the skills your saved jobs need first, then your weakest skills, each with the reason. Windows/Web: one tap opens Study.
- **8.5 Personal Knowledge Graph (all platforms).** **Connections** on Abhi overview: chats, notes, memories, lessons, stories, research notebooks, projects and documents that talk about the same things. Each link says why, for example "Both mention autoscaler, autoscaling, horizontal". Tap an item to open it.
  - Computed on request from your own data on the device; nothing is stored or sent.
  - Memories are included only while memory is on (Windows) or allowed in the Privacy Center (Web, Android).
- **8.6 Intelligent Automation Hub (Windows, Android).** **Routines**: open a finished AI task and choose **Repeat as routine** (Android: **Repeat**). Pick a time and, optionally, weekdays.
  - Each run is an ordinary AI task, with its result, retry and cancel in AI tasks.
  - Routines run only while Abhify is open (Android: in the foreground). One run per scheduled time; a time missed while the app was closed runs once when it opens later that day.
  - A new or resumed routine never runs immediately. Pause, Run now and Delete; deleting keeps the tasks it ran.
  - Windows: `data/routines.json` (in backups). Android: `routines.json`.
  - Not on the Web app, which has no AI tasks.
- **8.7 Multimodal (Windows).**
  - **Transcribe audio or video** (Knowledge page or Ctrl+K): mp3, m4a, wav, ogg, flac, mp4, mkv, mov, webm and more, up to 1 GB. It uses the speech model already on this computer (Whisper).
  - The result has timestamps, with Ask Abhi about it, Copy, Download .md and Save to Knowledge (asks first). The uploaded file is not kept.
  - **Better short voice turns:** when Whisper is unsure about the language of a short clip ("yes", "next one"), it is transcribed again in the language of your earlier voice turns. A language you chose is never overridden.
  - Android voice is unchanged (it has no Whisper model; adding one would need a large download).
- **8.8 Adaptive Personal AI.**
  - **Speed by model.** Windows: on the Performance page. Android: on AI models. The average speed and time to the first words over each model's last 50 answers, measured on your device. Numbers only.
  - **Adaptive AI (Windows, Settings, both off by default):**
    - **Pick the best model for each question.** When a chat uses the default model, a quick question can go to your fastest model and a detailed one to your largest model that is still fast enough. The answer shows which model answered and why. A model you picked is never changed.
    - **Size the context to the model.** 8k or 16k tokens when the model supports it and memory is free.
- **Tests (Python reference, then JS and Kotlin against the same cases):**
  - shared cases for weekly, priorities, learning path, connections and routine schedules (`os_cases.json`, `skills_cases.json`) and for speed, context and model choice (`adaptive_cases.json`);
  - route tests (`test_os_80`, `test_intel_78`, `test_media_87`, `test_adaptive_88`);
  - a Web-local harness for Connections;
  - Android `OsCore80Test` (relate, routines), `SkillsCore76Test` (learning path), `Routines86Test` and `Adaptive88Test`.

## [8.2.1]: foundation (2026-12-02)

Android 8.2.1 = versionCode **8020199**. It uses the same development certificate as 8.2.0 and installs over it. The Windows installer is not signed. SHELL_REV `ui82.1`. Database schemas and Android permissions are unchanged. No screen or feature was removed.

- **Better answers on the phone.** The offer of the larger phone model (Qwen2.5 1.5B instead of 0.5B) now depends on the phone's **total** memory, not on the memory that happens to be free that second. That kept hiding the offer on 8 GB phones. Free memory is still checked right before the model loads.
  - If the better model is **already downloaded** but not in use, Home offers a one-tap "Use it".
  - The AI models list marks **"best for this phone"**.
  - Nothing downloads without a tap.
- **Android screen tests.** Every main tab is rendered in dark and light at phone size on the build PC (Robolectric + Roborazzi, test-only), so layouts are checked before a build reaches you.
  - They run on request: `./gradlew testDebugUnitTest -Pscreens`. Images go to `app/build/screens/`.
  - Nothing is added to the app.
- **Automatic tests on GitHub (CI).** `.github/workflows/ci.yml` runs the backend + JS tests (Windows) and the Android unit tests + lint on every push.
  - It is read-only and uses no secrets.
  - Its first run happens on the first push of this version.
- **No default user name (Windows).** A new install used to call every user "Abhi", the assistant's own name, and told the AI so. Now the name stays empty until you set it. A saved name is kept.
- **Backup note after an update (Windows).** The first time the app opens after an update, it says which backup the installer made before updating, and where to find it (More → System & data).
- **Robustness:** two guards that only matter in test environments. The app no longer assumes a native-library folder and a system feature list are always present.
- **Tests:** `Ui821Test` (Android) and `test_8_2_1_no_default_user_name_and_backup_checkpoint` (Web/Windows).

## [8.2.0]: one name per thing, a calmer Home, every page one tap away (2026-12-01) · STABLE BASELINE

**Stable baseline (2026-12-02):** the owner validated 8.2.0 on a real Android phone and Windows laptop. It is tagged `v8.2.0` and is the mandatory starting point for all further development ([stable baseline](docs/ABHIFY_8_2_0_STABLE_BASELINE.md), [development rules](docs/ABHIFY_DEVELOPMENT_BASELINE.md)).

Android 8.2.0 = versionCode **8020099**. It uses the same development certificate, so it installs over 8.1.x and keeps your data. The Windows installer is not signed. SHELL_REV `ui82.0`. Database schemas and Android permissions are unchanged. No page or feature was removed; what changed are names, repeated buttons and repeated cards.

Owner-approved from the UI audit: A (mistakes), B (names), C (Home), D (duplicate buttons) and E (new conveniences).

- **A. Mistakes fixed:**
  - **Web:** the System page button "Models & setup" ran the setup wizard; it is now "Run setup again".
  - **Android:**
    - The Documents page said semantic search wasn't available, while Knowledge Center offers it.
    - The chat chip "Memory on" read like a switch but opened a page; it is now "Memory (on) ›".
    - The second Settings group called "Performance" is now "Document processing".
- **B. One name per thing (all platforms):** **Chat** (was Assistant / AI Assistant), **AI tasks** (was AI Task Runner / Tasks), **Knowledge** (was Knowledge folder / Documents & Knowledge / Knowledge & collections), **AI models**, **Memory** (was Memory & history / Personal memory) and **Projects** (was Workspaces / Workspace). "Personal memory" stays as the backup-category name inside backup files.
- **C. Calmer Home:**
  - **Web:**
    - **One row of shortcuts.** The header chips Tasks/Projects and the hero chips Chat/New AI task/Practise MCQs/Today's news repeated it.
    - **Pin any page.** Customize Home > Shortcuts lists 18 pages; the default is 8.
    - **Customize Home** can now also hide whole sections: Shortcuts, Today with Abhi, Cards, Your briefing.
    - **Cards hidden by default.** The Quiz, Your documents and Interview practice cards repeated a shortcut. They start hidden on a fresh Home and can be shown again; a saved layout is kept exactly.
    - The project to-do card is now called "Today's plan".
  - **Android:**
    - **One tile grid.** "Your spaces" has 8 tiles: Chat, Study (with the quiz score), Documents, Knowledge (with corrections to review), Memory, Projects, AI tasks, Career. It replaces the Active projects, Learning, Knowledge, AI Task Runner, Recent chats, Quiz score, Saved prompts and Drive cards.
    - The Phone AI card is a single line.
    - **Shortcuts have Edit**, so you can pin any of 14 pages.
- **D. Fewer duplicate buttons:**
  - **Launcher:** it now lists every page once.
    - **Web:** it adds Study and the 7.4–8.0 pages. Question Bank and MCQs sit under "Study practice".
    - **Android:** it adds Career and a "Plan & Abhi" group. The duplicate "System (in Settings)" and "Performance (in AI models)" items are gone, and AI providers was added.
  - **Web:**
    - The sidebar "Tools" button only reopened the launcher, so it is gone.
    - The chat "Agent" button repeated AI tasks, so it is gone.
  - **Android chat:**
    - **Talk** is the one voice chip. Voice-first is the **"Keep listening after each answer"** switch inside the Talk panel, and it stays in Abhi overview.
    - The empty chat shows one provider prompt, not three.
- **E. New conveniences:**
  - **Knowledge is one home (Android):** Saved, Projects and Documents, with Knowledge Center one tap away.
  - **Recent items first in Search:**
    - **Web:** Ctrl+K lists your last 5 chats and projects.
    - **Android:** the search page lists recent chats and projects.
  - **Pin to Home:** see C.
  - **A three-card first-run tour on both apps** covers the orb, Today and the model chip. It shows once and is skipped in automated test browsers.
- **Not changed:**
  - **Android Career** still opens the shared Question Bank and MCQ screens. They are the same screens as in Study, by design, and tests pin that.
  - **Web Overview** keeps its short "Today" summary next to the monthly review.
- **Tests:** `test_ui_82.py` (Web) and `Ui82Test` (Android). Pinned names and orders were updated to the approved design, and the contrast and safety checks are unchanged.

## [8.1.1]: calmer Home, quieter chat, "change the model" works (2026-12-01)

Android 8.1.1 = versionCode **8010199**. It uses the same development certificate as 8.1.0, so it installs over it and keeps your data. The Windows installer is not signed. SHELL_REV `ui81.1`. Database schemas and Android permissions are unchanged.

What changed, from the owner's phone test of 8.1.0. Nothing was removed.

- **Android Home:**
  - The solid blue hero card is now a calm glass card from the preview: the halo orb, the greeting, one Ask box, three quick chips (Summarise my day, Start a focus, Quiz me) and the model chip.
  - "Today with Abhi" is compact, with one line per section (Agenda, Focus, Goals, Habits) and its action. Agenda items, goal progress bars and the habit check chips are all kept.
- **Android chat answers:**
  - One quiet row: Copy · Read · 👍 · 👎 · **⋯**.
  - The **⋯** sheet holds Actions, Share, Save to Knowledge, Save as a note, Regenerate and Correct.
  - Continue, Retry after a failure and Open AI Providers stay visible.
- **Android composer:** the model chip, Talk and Voice-first sit on one scrollable line, and chip labels never wrap. Before, "Voice-first" broke into "Voice-firs / t".
- **"Change the model" (all platforms):** a typed request like "hai abhi can you change the model", "switch model" or "use a different model" is now answered by the app, not by the model. Before, the small phone model replied "I can't assist with that".
  - **Android and the Web app:** the model picker opens.
  - **Desktop:** the installed models are listed and the model menu opens.
  - "Switch to <name>" still switches directly. Questions about models ("what is a model?") still go to the AI.
- **Web/Windows:** the chat avatar is now a small blue and green A-mark.
- **Tests:** `Ui811Test` (Android), and new cases in `test_model_switching.py`.

## [8.1.0]: the Abhify logo look (2026-12-01)

Android 8.1.0 = versionCode **8010099**. It is signed with the same development certificate as 8.0.x, so it installs over them and keeps your data. The Windows installer is not signed. SHELL_REV `ui81.0`. Database schemas are unchanged. No feature was added, removed or hidden, and navigation is unchanged.

Owner-approved from the Synapse 2.0 preview: the particle-halo orb with the A-mark, logo colours in style 1 (dark) and style 5 (light). The look and feel was the owner's "you decide".

- **Logo palette, all platforms.** The design tokens keep their names but now use the logo's colours:
  - **Dark theme:** navy backgrounds, logo blue for actions and highlights, logo green for live data.
  - **Light theme:** deepened blue `#2456E0` and green `#3E9B1F`. The logo green `#7ED957` is only 1.8:1 on white, so it is not used there.
  - All text still meets 4.5:1 contrast in both themes.
- **New orb, all platforms.** The orb on Home, Chat, the briefing, voice, News and the launcher is redrawn:
  - three rings of data points turning at different speeds;
  - a navy disc with a blue-to-green rim, carrying the logo's A: a blue left leg and a green right leg;
  - a light swoosh that travels along the curve.
  - **States:**
    - Thinking speeds everything up.
    - Listening turns the rings green and adds a ripple.
    - Errors and offline turn the orb grey or coral and still.
  - Small and still orbs keep one ring so the A stays sharp. The chat avatar is a small A-mark.
- **Background and motion (Web/Windows):**
  - a slow navy aurora and a faint field of data points behind the content;
  - Home cards rise in with a short stagger;
  - controls press in when clicked or tapped;
  - brand-coloured text selection, focus rings and scrollbars;
  - all motion stops with the system's "reduce motion" setting.
- **Android:**
  - the same palette in the dark and light colour schemes;
  - the logo-blue chat bubble, hero card and navigation pill;
  - the orb is drawn natively.
- **Tests:**
  - Pinned design values were updated to the approved palette, and the contrast checks stay as strict as before.
  - New tests: `test_8_1_orb_is_the_particle_halo_around_the_logo_a_mark` and Android `Brand81Test`.

## [8.0.1-dev.1]: stabilization fixes, development build for physical validation (2026-12-01)

Android 8.0.1-dev.1 = versionCode **8000101**, signed with the same development certificate as 8.0.0 (installs over it and keeps data). The Windows installer is not signed. SHELL_REV `ui80.1`. Database schemas unchanged. No new features. Report: [docs/ABHIFY_8_0_1_DEV1_BUILD_REPORT.md](docs/ABHIFY_8_0_1_DEV1_BUILD_REPORT.md); review: [docs/ABHIFY_8_0_RELEASE_READINESS_REVIEW.md](docs/ABHIFY_8_0_RELEASE_READINESS_REVIEW.md).

- **Fixes since 8.0.0:**
  - The desktop sidebar's Knowledge entry works again; it had been broken since 7.4.0-dev.1.
  - An answer that claims an action ("Task created", "I've scheduled …") while no tool ran gets a note saying nothing was done (all platforms).
  - Android Auto tries the provider you selected first. The Auto chip names who answers next, and changing a provider's model refreshes it.
  - Long chat answers no longer get clipped on phones; nested lists render.
  - Home has shortcuts and an identity line, and a model recommendation that appears only for a verified, comfortable upgrade.
- **Fixes from the stabilization cycle:**
  - The Web app's offline cache installs again. It never did in standalone packages, because one optional file was missing.
  - On online page loads, the offline copy of the page now refreshes.
  - At phone width, More reaches every page: Calendar, Focus, Goals, Skills, Research, Abhi actions, Overview, Voice-first, Image.
  - Navigation labels are at least 11 px.
- **Tests:** backend 1,157 passed / 0 failed / 3 skipped; Android 669 / 0 / 4; lint 0 errors.

## [8.0.0]: Multimodal (7.9) and Personal AI OS (8.0) (2026-11-27)

Android 8.0.0 = versionCode **8000099**. SHELL_REV `ui80.0`. Database schemas unchanged (Windows SQLite v7, Android ChatDb v17, Web IndexedDB v1). Specification: [docs/ABHIFY_7_9_8_0_PERSONAL_AI_OS_SPEC.md](docs/ABHIFY_7_9_8_0_PERSONAL_AI_OS_SPEC.md); report: [docs/ABHIFY_8_0_0_FINAL_REPORT.md](docs/ABHIFY_8_0_0_FINAL_REPORT.md).

The owner chose to call this build 8.0.0. Release status:
- The APK is signed with the development certificate. The Windows installer is not signed.
- It has not been tested on a real phone or laptop yet (checklist in the report).

Owner decisions:
- **Images:** Android reads text from a picked image on the phone. Windows can use an optional local image model, downloaded only when you press Download. The Web app doesn't offer images. No camera permission.
- **AI-suggested actions:** allowed with a new permission, off by default.
- **8.0 scope:** voice-first mode, multi-step plans, Abhi overview with a monthly review, and habit reminders.

- **7.9 Ask about an image (Windows app).**
  - An image model on this computer (Ollama) answers questions about a picture or screenshot.
  - No image model is installed by default. The panel lists four models with their real download size, memory need and licence, read from the Ollama registry on 2026-11-27: `moondream:1.8b` (1.6 GB), `granite3.2-vision:2b` (2.3 GB), `qwen2.5vl:3b` (3.0 GB) and `gemma3:4b` (3.1 GB).
  - A model downloads only when you press Download, through the existing model download and its disk check.
  - The image is checked by content (JPEG, PNG or WebP, up to 8 MB). It is not stored, and it is never sent to an online provider.
  - Open it from the image button next to the chat microphone, the sidebar or Ctrl+K.
- **7.9 Text from an image (Android).**
  - Pick a photo or screenshot. Its text is read on the phone with the existing text recognition, which asks first as for documents.
  - You can correct the text, ask about it in chat, save it as a note, add it to a research notebook or copy it.
  - No camera permission; the image isn't kept.
- **8.0 Voice-first mode (all platforms).**
  - One tap starts the existing hands-free conversation: Abhi listens, answers aloud and listens again, even when Hands-free or auto-listen is off.
  - Saying "stop", "goodbye" or "that's all" ends it. On Windows/Web, so do two silent turns in a row.
  - When a proposed action appears instead of an answer, Abhi says so and waits: actions are never confirmed by voice.
  - The same voice engines, privacy notes and consent as before.
- **8.0 Multi-step plans (all platforms, part of Abhi actions).**
  - The phrases "plan my week", "prepare for interview as <role> on <date>" and "plan study for <topic> by <date>" become a list of steps.
  - Steps are goals, habits and calendar events. Each one is an ordinary proposal, approved, logged and undone on its own.
  - Steps whose action type is switched off are shown but can't be done.
- **8.0 AI-suggested actions (all platforms).**
  - New Privacy Center permission **`actions.suggest.local`** ("Abhi's AI may suggest actions"). It is undecided (off) on every install and upgrade, and works only together with `actions.propose.local` and the action type's own switch.
  - Only messages that start like a request ("remind me …", "schedule …") and match no fixed phrase or plan are checked.
  - The check uses the local model only: Ollama on Windows, the already-loaded on-device model on Web, the phone's own model on Android. It is never an online provider.
  - The model's reply must name a switched-on action type, use the user's own words in its title, and give a real date (today or later) and time. Memories can never be suggested.
  - A suggestion appears as the same preview card, labelled "Suggested by the AI on this device".
- **8.0 Abhi overview and monthly review (all platforms).**
  - One read-only page across Today (agenda, habits still due, focus), the monthly review, goals, skills, research and Abhi actions, with shortcuts to each.
  - The monthly review covers the last 30 days next to the 30 before: study days, lessons, practice accuracy, focus minutes and sessions, goals completed and overdue, each habit's 30-day rate, and Abhi actions done.
- **8.0 Habit reminders (all platforms).**
  - Each habit can have a reminder time ("HH:MM"). It fires once a day, only when the habit is due and not checked off yet.
  - Android: a notification from a WorkManager check every 15 minutes (Android may delay it). It uses the existing notification permission and runs only while some habit has a reminder.
  - Windows/Web: a reminder appears in the app while it is open.
- **Shared rules:** `backend/os_core.py` = `frontend/os-core.js` = Android `agent/OsCore.kt`, checked against `backend/tests/data/os_cases.json` (generated with hand-checked assertions by `make_os_cases.py`).
- **Navigation:**
  - Windows/Web: sidebar Abhi overview (first in Workspace), Voice-first mode and Ask about an image (Windows app only), after Abhi actions; Ctrl+K entries; an image button in chat (Windows app).
  - Android: More rows "Abhi overview" and "Text from an image" (after Abhi actions); a "🎙 Voice-first" chip next to "🗣 Talk".
- **API (Windows):**
  - `POST /actions/plan`, `POST /actions/suggest`;
  - `GET /os/overview`, `GET /os/monthly`, `POST /os/reminders/check`;
  - `GET /vision/status`, `POST /vision/ask`.
- **Storage (additive):**
  - Habits gain an optional `remind` field.
  - Windows `data/reminders.json` holds only today's reminder keys, never content. Web: `abhify.reminders.v1`. Android: the `habit_reminders` preferences.
- **Tests updated, not weakened:**
  - The exact "undecided" consent lists now include `actions.suggest.local`.
  - The three Android tests that pin the exact screen list include `OVERVIEW, IMAGE_TEXT`.
  - The 7.8 Web harness copies `os-core.js`, which `actions-ui.js` now imports.
  - The version pins say 8.0.0.

## [7.8.0-dev.1]: Learning & Career, Knowledge & Research, Abhi actions (development build, 2026-11-27)

Android 7.8.0-dev.1 = versionCode **7080001**. SHELL_REV `ui78.0`. Database schemas unchanged (Windows SQLite v7, Android ChatDb v17, Web IndexedDB v1): the new data is in separate files. Specification: [docs/ABHIFY_7_6_7_8_INTELLIGENCE_SPEC.md](docs/ABHIFY_7_6_7_8_INTELLIGENCE_SPEC.md). Owner decisions: jobs and gap match on Windows/Web (Android's career screens unchanged); research evidence local only; actions from fixed phrase patterns only; a new permission plus a switch per action type, all off by default.

- **7.6 My skills (all platforms).**
  - One score per skill, derived from practice already recorded: Study answers, career practice answers, lessons done, flashcards learned and missed questions waiting.
  - Nothing new is stored, and building the view writes nothing.
  - Answers count 60% (fully after 10), lessons 30%, flashcards 10%; parts without practice are left out.
  - Levels: Strong, Developing or Needs work, with how much evidence there is.
  - "Focus next" names up to 3 skills.
- **7.6 Weekly learning report (all platforms).** This week next to last week: active days, lessons finished, study minutes, practice answers and accuracy.
- **7.6 Saved jobs and job match (Windows, Web).**
  - Save a job description with its application stage, dates, next step and notes. The page shows a pipeline count and overdue next steps.
  - The match marks each required or nice-to-have skill as have, weak or missing, from My skills and the skills you list. It uses the same skill rules as the Study interview plan.
  - Android keeps its existing Career screens.
- **7.7 Research notebooks (all platforms).**
  - Ask a question, pin up to 30 sources from your own material, add notes, and let the **local** model draft a short brief from the pinned sources only.
  - Sources are found with the existing search, each kind behind its own permission.
  - Every claim must cite a source, like [S1]. Uncited claims and citations to sources that don't exist are shown; nothing is rewritten.
  - Each source shows how old it is ("date unknown" when there is no date).
  - Removing a source marks the brief as out of date.
  - Briefs use Windows local Ollama only: a cloud chat model choice falls back to the local default. Android and Web use the on-device model.
- **7.8 Abhi actions (all platforms).**
  - When your own words match a fixed pattern, chat shows a preview card ("Do it" / "Not now") instead of sending the message to the AI. Examples: "add goal … by 2027-03-01", "add habit …", "check off habit …", "start focus 25 min on …", "add event … tomorrow at 9:30am for 45 min", "save memory: …", and "add to-do …" (Android).
  - Proposals need the new Privacy Center permission **`actions.propose.local`** *and* that action type's own switch. Every switch is off by default, also after an upgrade, and both are checked again on "Do it".
  - Each action runs through the feature's own code.
  - The activity log records only the action, status, time and the id of what was created, never any content.
  - Undo works for 7 days.
  - "Remember that …", Android voice actions and the project agent are unchanged.
- **Navigation:**
  - Windows/Web: sidebar Skills & jobs, Research and Abhi actions (after Goals); Ctrl+K entries.
  - Android: More rows "My skills", "Research" and "Abhi actions" (after Goals & habits).
- **Storage:**
  - Windows: `data/jobs.json`, `data/notebooks.json`, `data/actions.json` (all in backups).
  - Web: `abhify.jobs.v1`, `abhify.notebooks.v1`, `abhify.actions.v1`.
  - Android: `notebooks.json`, `actions.json` (in `AppFiles.NAMES`).
  - A damaged file is kept aside as `*.corrupt-<ts>.json`.
- **Shared rules:**
  - `skills_core.py` / `skills-core.js` / `learn/SkillsCore.kt`;
  - `research_core.py` / `research-core.js` / `workspace/ResearchCore.kt`;
  - `actions_core.py` / `actions-core.js` / `agent/ActionsCore.kt`;
  - cases in `skills_cases.json`, `research_cases.json` and `actions_cases.json` (generated with hand-checked asserts).
- **Tests updated (expectations only, never weakened):**
  - The consent "undecided" lists now include the new cell (backend, JS, Android, Sandbox script).
  - The two Android tests that pin the exact route list now pin the new exact list.

## [7.5.0-dev.1]: Personal Intelligence Hub (development build, 2026-11-27)

Android 7.5.0-dev.1 = versionCode **7050001**. SHELL_REV `ui75.0`. Database schemas unchanged (Windows SQLite v7, Android ChatDb v17, Web IndexedDB v1): goals and habits are in separate files.
- **Today with Abhi (all platforms).** A new section on Home, between the Ask box and the existing cards, with four cards:
  - **Agenda:** today's imported calendar events, in local time.
  - **Focus:** focus minutes today and for the last 7 days.
  - **Goals:** the three nearest goals, with progress.
  - **Habits:** today's habits, with a one-tap check-in.

  Empty cards link to the feature instead. Every existing Home card is unchanged and in the same order.
- **Goals (all platforms).** A goal has a title, an optional "why" and target date, and milestones; progress is milestones done ÷ total, or set by hand when there are none.
  - Read-only links: Study courses, project next actions and AI tasks (Windows), project to-dos (Android), Study courses (Web).
  - Mark done, archive, reactivate or delete (deleting asks first).
  - "From a memory…" makes a goal from a goal memory. The memory itself is not changed.
- **Habits (all platforms).**
  - Schedules: every day, chosen weekdays, or N times a week.
  - One check-in a day; the last 7 days can be corrected, never the future.
  - Shows the current and best streak and 7- and 30-day completion.
  - A day that is due but not yet checked doesn't break a streak. A missed day is shown neutrally, with no reminders.
- **Briefing (extended, all platforms).**
  - The existing briefings keep every section. New sections are appended when there is something to show: Today's agenda, Focus, Goals, Habits, Study (unfinished courses) and **From your memories**.
  - Goal memories appear only when the `assistant.memories.local` permission is on.
  - The **Web app** gets its first briefing, built only from this browser's records. It never calls a backend or the network.
- **Shared rules:**
  - `hub_core.py`, `hub-core.js` and `HubCore.kt` produce identical results.
  - Shared cases are in `tests/data/hub_cases.json`, generated by `make_hub_cases.py` from hand-checked facts.
- **Navigation (additive):**
  - Windows/Web: Goals in the sidebar after Focus, plus "Goals & habits" and "Habits (check in)" in Ctrl+K.
  - Android: a "Goals & habits" row after Focus in More.
  - Nothing was moved or removed.
- **API (local-only):**
  - `GET /hub/today`, `GET /hub/links`;
  - `GET/POST /goals`, `PATCH/DELETE /goals/{id}`, `POST /goals/from-memory/{memory_id}`;
  - `GET/POST /habits`, `PATCH/DELETE /habits/{id}`, `POST /habits/{id}/check`;
  - `GET /briefing` accepts `offset` (the device's UTC offset in minutes).
- **Backups** include `goals.json` and `habits.json` (Windows and Android). The Web app keeps `abhify.goals.v1` and `abhify.habits.v1` in this browser.

## [7.4.0-dev.1]: personal memory, semantic search, calendar and Focus Mode (development build, 2026-11-26)

Android 7.4.0-dev.1 = versionCode **7040001**. SHELL_REV `ui74.0`. Database schemas unchanged (Windows SQLite v7, Android ChatDb v17, Web IndexedDB v1): new data is in separate files.
- **7.3.3 Personal memory management (all platforms).**
  - Each memory shows when it was added and last used, with its purpose and how long it is kept.
  - Edit, set a purpose, choose a retention period and see its change history (actions only, never content).
  - Expired memories are kept but never used in answers.
  - A weekly card, "What Abhi learned about you this week", lists new, expiring, unused and duplicate memories.
  - The Windows Assistant saves a memory only when you explicitly ask it to remember something. Windows memory details live in a side file (`data/memory/meta.json`).
- **7.3.4 Local semantic search (all platforms).**
  - Search by meaning across chats, memories, lessons, stories, projects and notes, on your device only.
  - It is behind a new Privacy Center switch, **Search → search.semantic.local**, which is off until you turn it on (also for existing installs).
  - Deleted or no-longer-permitted items are never returned.
  - If embeddings are unavailable, Windows falls back to keyword search and says so.
  - The existing keyword search is unchanged.
- **7.4 Calendar (all platforms).**
  - Import an `.ics` file: you see a preview first, choose the events, and duplicates are skipped.
  - Repeating events are supported: daily, weekly, monthly and yearly, with interval, count and until.
  - Time zones are read from the file's own VTIMEZONE; a missing one is shown.
  - Edit or delete events. Events stay on the device; nothing is synced.
- **7.4 Focus Mode (all platforms).**
  - Pomodoro (25/5/15, a long break every 4) or custom sessions, with pause, resume and cancel.
  - Sessions keep time across restarts.
  - Link a session to a task, read-only: project to-dos (Android), projects' next actions and AI tasks (Windows), Study courses (Web), or free text.
  - Today and last-7-days totals, plus history.
- **Navigation (additive):** Calendar and Focus in the Windows/Web sidebar after Tasks and in Ctrl+K; two rows after "AI Task Runner" in Android's More screen. Nothing was moved or removed.
- **API (local-only):**
  - `GET /memory/review`, `POST /memory/review/done`, `GET /memory/{id}/history`, plus `purpose`/`keep_days` on `PATCH /memory/{id}`;
  - `GET /search/semantic`, `GET /search/semantic/status`, `POST /search/semantic/reindex`;
  - `POST /calendar/preview`, `POST /calendar/import`, `GET/PATCH/DELETE /calendar/events…`;
  - `GET /focus`, `POST /focus/start|pause|resume|cancel`, `PUT /focus/settings`, `GET /focus/tasks`.
- **Backups** include `calendar.json` and `focus.json` (Windows and Android).

## [7.3.2-dev.1]: privacy hardening (7.3.1) and consent completion (7.3.2) (development build, 2026-11-26)

Android 7.3.2-dev.1 = versionCode **7030201**. SHELL_REV `ui73.2`. Database schemas unchanged.
- **7.3.1 privacy fixes:**
  - Android voice no longer switches silently to an online recognizer.
  - A Windows web search written by the AI can't carry your personal details, and is shown under the answer.
  - Android Career suggestions ask before resume data goes online.
  - The project-chat consent names the project's instructions.
- **7.3.2 Privacy Center completion:**
  - **Online speech recognition** (Android): asked before first use, provider named, never a silent fallback.
  - **Online AI providers** switch (Windows and Android): off means zero requests.
  - **Encrypted Drive backups** permission (Android), with the account and contents named; unknown accounts are blocked and a revoke stops queued uploads.
  - Every fallback AI provider is named before data is sent.
  - Permission review: on/off, sensitive, who set what and when, recent changes.
- **Android prompt assembly** moved into a tested component; prompts are byte-identical (20 captured cases) and a final check refuses online prompts with denied material.
- **Windows build:** `av` 18.1.0 (yanked) → 18.1.1.

## [7.3.0-dev.1]: Privacy Center, unified consent (7.3 M1; development build, 2026-11-26)

Android 7.3.0-dev.1 = versionCode **7030001**. SHELL_REV `ui73.1`. Database schemas unchanged: Windows SQLite v7, Android ChatDb v17.
- **Privacy Center on all three platforms.** One place shows what the Assistant, Study and AI Tasks may use: memories, your name, documents, projects and to-dos, and (Android only) what an online AI may receive.
- **One consent policy, checked before any personal data is retrieved.**
  - Deny by default.
  - Read on every request, so a revoke applies to the next answer.
  - An unreadable state uses nothing personal and says so.
  - The same rules on Windows (`consent.py`), Web (`consent.js`) and Android (`ConsentPolicy.kt`), verified by one shared case file.
- **Nothing changes for an existing install.** The first start migrates the 7.2.1 settings, including Android's online switches. A **new install is asked once** whether the Assistant may use memories.
- **"Used:" labels.** Assistant answers now list exactly what they used: each memory, document and project record.
- **Tasks read only the documents you pick** (now also behind a permission). **Study progress never reaches the Assistant.**
- **Audit log** of grant and revoke events, with no content.
- **Backups include consent.** On Android, a restore can never turn an online permission on.
- **API:** `GET/PUT /privacy/consent`, `POST /privacy/consent/reset`, `GET /privacy/consent/audit`. All are local-only; a paired phone can't change consent.

## [7.2.1]: final stable release (2026-11-25; physical validation passed 2026-11-26, owner-reported; not production-signed)

**Note:** links in older entries to per-version reports in `docs/` refer to files removed at the 7.2.1 consolidation. Tracked ones remain in Git history.

Android 7.2.1 = versionCode **7020199** (final = 99). SHELL_REV `ui72.5`. Database schemas unchanged: Windows SQLite v7, Android ChatDb v17. **Feature freeze:** this release adds no features beyond 7.2.1-dev.2. It consolidates 7.2.0-dev.1 → 7.2.1-dev.2 into one stable baseline.
- **Included, from the development builds:**
  - Study with courses and interview preparation (7.2.0-dev.1).
  - Study enhancements: mock interview, resume tailoring, report, model check, reminders, offline packs and widget on Android (7.2.0-dev.2).
  - Privacy patch: filtered cloud prompts, project-memory enforcement, Study respects the memory switch, microphone fix, upload delete with 7-day Trash, safer Android defaults, unused install permission removed (7.2.1-dev.1).
  - Windows installer update fix for stray processes (7.2.1-dev.2).
- **Documentation:**
  - New canonical `docs/ABHIFY_AI_COMPLETE_DOCUMENTATION.md` (31 sections, full API route table).
  - Concise root README with architecture, privacy, RAG and install diagrams.
  - `docs/README.md` index classifying the historical reports, which are kept unchanged.
  - The pre-7.2.1 README is kept as `docs/archive_README_pre_7.2.1.md`.
- **Test change, reported:** the API-route documentation guards (`test_readme_documents_every_api_route` and the route checks in `test_desktop_56`, `test_realtime` and `test_voice_71`) now check the complete documentation instead of the README.
- **Release packaging:** `release/Abhify.AI-7.2.1/` holds the installer, portable zip, APK, release notes, checksums, install guide, signing guide and test summary.

## [7.2.1-dev.2]: Windows installer update fix (2026-11-25; development build, not production-signed)

Android 7.2.1-dev.2 = versionCode **7020102**: only the version changes, the Android code is the same as 7.2.1-dev.1. SHELL_REV `ui72.4`.
- **Windows update no longer fails with "Error opening file for writing: …\runtime\_asyncio.pyd".** This was reported on the owner's laptop. Cause: an Abhify.AI process the app's run file didn't know about kept the old program files locked, for example a leftover instance, or an earlier update attempt that had already removed `runtime\python.exe`. The old installer only stopped the recorded process.
  - In a normal install this showed the error.
  - In a silent install it skipped the locked files, leaving a mix of old and new files.
- **How the installer behaves now:**
  - It stops every `python.exe` / `pythonw.exe` running from the Abhify.AI install folder. Nothing else is touched.
  - It removes the old program files and checks they are really gone, retrying.
  - If something still holds them, it asks you to close Abhify.AI and click Retry. It never continues with a mixed install.
  - The uninstaller does the same.
  - Your data (`%LOCALAPPDATA%\AbhifyAI`) is never touched, and it is backed up before the update.
- **Sandbox upgrade test:** now includes a stray Abhify process during the update (`upgrade_clears_stray_process`).

## [7.2.1-dev.1]: privacy patch (2026-11-25; development build, not production-signed)

Android 7.2.1-dev.1 = versionCode **7020101**. SHELL_REV `ui72.3`. No database or data-format migration. Plan: `docs/ABHIFY_7_2_1_DEV1_PRIVACY_PATCH_PLAN.md`. Report: `docs/ABHIFY_7_2_1_DEV1_REPORT.md`.
- **Online models get less (F1, F1b, Windows).** Checked by capturing the real requests the app sends to a provider.
  - Questions about your projects, tasks or this computer are answered by the app itself ("…stay on this computer"); the provider isn't called.
  - Your user name is no longer sent.
  - After switching a chat from a local model to an online one, earlier answers from the local model (which can quote your memories or records) are left out, with a note under the answer.
- **Projects with memory off (F2, Windows).** The AI can no longer save memories there; it is checked in the memory tool itself.
- **Study personal context (F3, Windows and Android).** It follows the app-wide memory switch. When memory is off, nothing personal is used, and your ticked items are kept for later.
- **Documents (F4).** They stay shared knowledge by design (your decision); a test documents the rule.
- **Delete uploaded documents (F5, Windows).**
  - Knowledge → Uploaded documents → Delete removes a document from search and answers at once and from every project.
  - The file is kept in Trash for 7 days.
  - Deletion works on this computer only.
- **Microphone (Desktop and Web).**
  - Very quiet microphones (such as laptop microphone arrays) are no longer cut off with "the microphone isn't picking up sound". Any real sound goes to Whisper.
  - The speech threshold adapts to room noise.
  - Only true silence counts as "no sound", and that message now names the likely causes: mute key or Windows microphone privacy.
  - Test microphone shows the measured level.
- **Android.**
  - The unused "install other apps" permission is removed.
  - New installs start with online chat history off; existing installs keep their setting.

## [7.2.0-dev.2]: Study enhancements (2026-11-24; development build, not production-signed)

Android 7.2.0-dev.2 = versionCode **7020002**. SHELL_REV `ui72.2`. Plan: `docs/ABHIFY_7_2_0_DEV2_PLAN.md`. Owner-approved: Mermaid (vendored, hash-pinned) and the daily reminder's notification permission (already declared; asked only when turned on). The Pyodide code runner was not approved.
- **Mock interview:**
  - Questions come from your interview plan's skills, alternating with behavioural themes.
  - The question is read aloud with your single soft voice, and a per-question timer runs.
  - You answer by typing or by voice. On Windows, speech is transcribed by Whisper on this computer. On the Web, the browser's own speech recognition is used, after a notice.
  - Each answer is scored for relevance, depth and structure, quoting only your own words. Sessions are saved with a summary and a full transcript.
- **Resume tailoring:**
  - Your most relevant bullets are rewritten for a job.
  - A rewrite that adds a number or a skill that isn't in your resume is left out, with the reason.
  - The job's skills that your resume doesn't show are listed. Nothing is saved.
- **Personal context (Personal AI Brain opt-in), per course:**
  - Off by default. You tick goals, notes and projects for one course.
  - Lessons say what they used. Chats are never used.
- **Diagrams:** lessons can include a Mermaid diagram, drawn locally (strict security). The text is shown if drawing fails. Android shows the text.
- **Progress report:** a printable page from recorded numbers only. Save it as PDF from the print dialog.
- **Model quality check:** 3 short probes; the result is cached per model with honest advice. A model is never blocked.
- **Course streak:** now counts any study activity on the course, not only focused time. No time is invented.
- **Drive sync for Study:** the merge rules are prepared and tested in `study_sync.py`. They are not connected; the live sync protocol is unchanged.

## [7.2.0-dev.1]: Study, for courses and interview preparation (2026-11-23; development build, not production-signed)

Android 7.2.0-dev.1 = versionCode **7020001**. SHELL_REV `ui72.1`. No new dependencies and no new Android permissions. Spec: `docs/specs/ABHIFY_STUDY_V1.md`. Report: `docs/ABHIFY_7_2_0_DEV1_STUDY_REPORT.md`.
- **Study tab** (Windows, Web and Android, each standalone): Today, Courses, Interview plan, STAR stories, plus Discover (unchanged).
- **Courses:**
  - 5 ready-made tracks (AI/ML, Software Engineering, Data Science, Cloud, Behavioural) and courses on any topic (AI-written outline).
  - On first open each course asks for your goal (preset role or custom), your level (beginner, intermediate, advanced or custom) and minutes a day.
  - Changing them later keeps every bit of progress. The earlier version is kept, and the course shows what changed. Finished lessons are never assigned again.
- **Lessons** are written on demand for your goal and level, then saved: in simple words, going deeper, advanced, real-world example, code, common mistakes, exercise, interview questions and follow-ups. Each lesson has an AI tutor that sees only the lesson and your goal.
- **Practice and revision:**
  - Unlimited MCQs: the next 5 load as you scroll, with no repeats. Practice stops when nothing new comes back instead of generating forever.
  - You can practise all modules, one module, or weak topics first.
  - Flashcards and missed questions follow spaced repetition (1, 3, 7, 14, 30 days). A question missed twice comes back the same day.
  - Daily and weekly revision.
- **Course dashboard** from recorded data only:
  - progress, lessons and modules done, real study time and score;
  - exercises done, weak topics, items to revise and streak;
  - next lesson, weekly milestones, capstone project and learning history.
- **Interview plan:**
  - Paste a job description to get its required and preferred skills and your gaps against your resume. The resume is used only if you paste it.
  - You also get a day-by-day plan to your interview date.
  - A new plan keeps the old one as a version, and moves skills you already have at Ready to the end.
- **STAR stories:** a bank covering 8 behavioural themes, with AI coaching. The tighter version is dropped if it adds any number that isn't in your story.
- **Data:**
  - Windows saves to `data/study.json`: atomic writes, a `.bak` of the last good file, and an unreadable file kept as `study.corrupt-*.json` (never overwritten). It has a schema version and is included in backups.
  - The Web app saves in this browser, with the same protections.
  - Export and Import are on every platform. Nothing syncs between devices.
- **Privacy:** Study uses local models only. A cloud chat model choice falls back to the local default, so lessons, answers, resumes and stories never go online. The Personal AI Brain link is deferred.
- **Voice:** one soft, friendly voice (Android): calmer pace and a warmer tone. Other voices are offered only when the phone really has them.
- **Robustness for small local models:**
  - AI output length is capped;
  - lesson headings in other styles are normalised;
  - a lesson must contain its sections, with one automatic retry;
  - list items written as one string are split.

## [7.1.0-rc.2]: fixes from the owner's real-phone test (2026-11-23; release candidate, not production-signed)

Android 7.1.0-rc.2 = versionCode **7010052**. SHELL_REV `ui71.4`. New Android library: Vosk 0.3.47 + JNA 5.13.0 (owner-approved; offline wake word). No new Android permissions. Report: `docs/ABHIFY_7_1_0_RC2_REPORT.md`.
- **Android crash (found from the phone's crash report):** the citation checker used a regex flag, `(?U)`, that Android's ICU engine rejects; desktop Java (and so every unit test) accepts it. Every answer crashed about a second in, typed or spoken. Fixed with explicit Unicode classes. The answer's cleanup step can no longer throw, and a test forbids the flag.
- **Android hardening:**
  - the native engine's token callback can't leave a pending Java exception;
  - native crashes, low-memory closes and ANRs are recorded from Android's exit records;
  - a local voice-pipeline log (no personal text) is attached to crash reports.
- **Weather and live questions (Android):** when current information can't be fetched (offline, no city), the app says so itself and the model isn't asked, so it can't invent today's weather.
- **Android voices:** Male / Female / Assistant each use the voice you pick (with ▶ preview) when the phone's speech engine doesn't label voices by gender; before, all three fell back to the same default (female) voice. The engine name and voice count are shown. Test microphone.
- **Android wake word:** offline Vosk engine, optional (41 MB, verified SHA-256, from alphacephei.com), with Install / Cancel / Test / Remove. Off by default, listens only while the app is open.
- **Android chat:** the empty screen shows a heading ("Ask <name> anything") instead of a greeting that looked like an answer.
- **Windows/Web microphone:**
  - after an update the page reloads once, so the new code runs (before, the first visit still ran the old cached code);
  - Whisper's invented words on silence ("Thank you.") are dropped;
  - "The microphone isn't picking up sound (device)" when nothing is heard;
  - Settings → Voice → Test microphone with a live meter;
  - short phrases with "chat"/"assistant" are no longer swallowed as a command that answered "How can I help?".
- **Windows:**
  - online AI is offered in the model picker ("+ Add Gemini, Groq or OpenRouter");
  - Model Library: "Available to download", 11 more models read from the Ollama registry (sizes, digests, licences), offered but never auto-chosen;
  - opens in its own app window (Edge app mode; tray option to go back to a browser tab);
  - the installer has an update mode ("Update Abhify.AI <old> → <new>", skips the setup pages, keeps all data).

## [7.1.0-rc.1]: voice and microphone stabilization (2026-11-23; release candidate, not production-signed)

Android 7.1.0-rc.1 = versionCode **7010051** (new stage rule: dev.N = N, rc.N = 50+N, final = 99, so it installs over 7.1.0-dev.2). SHELL_REV `ui71.3`. No new Android permissions. Windows database: schema v7 adds three empty bookkeeping tables for the 7.2 Data & Sync work (additive; a backup is made first). That work is included but its entry is hidden in this release (owner decision). New Python dependency `cryptography` (owner-approved, used by the hidden 7.2 work). Report: `docs/ABHIFY_7_1_0_RC1_VOICE_REPORT.md`.
- **Windows desktop:** the large orb in the middle of Home and the Assistant is now a real "tap to talk" button. Before, it looked like the microphone but did nothing. Speech recognition on this computer (Whisper) no longer depends on which AI answers: with "On-device AI" chosen, the microphone used to say the computer wasn't reachable. Two quick clicks no longer open two microphone sessions.
- **Standalone Web:** the microphone works without a computer. It uses the browser's own recognition after a one-time notice that the browser's maker processes the audio online. Before, it always asked for a computer that a standalone Web app never has. Browsers without recognition (Firefox) get a clear message, and typing still works. Microphone errors no longer give Windows-specific advice on phones.
- **Android crash fixes:**
  - Recognition can't crash the app: a stale result from an earlier session is ignored, and every recogniser error has a plain message. If the on-device recogniser fails, Android's standard recogniser is tried once.
  - If no AI is set up, the voice companion says so, puts your words in the message box and stops listening, instead of looping.
  - Any failure while preparing an answer becomes a message, never an uncaught exception.
  - Low-memory phones no longer load the AI model while the microphone listens.
  - Leaving the app releases the microphone.
  - Retry and Dismiss buttons for voice errors.
  - A local crash report (Settings → Voice & Conversation) for diagnosing future crashes on the phone; it is never uploaded.
- **Android voice:** exactly three output voices, Male, Female and Assistant. They are resolved against the voices the phone's speech engine really has installed. When there is no match, the app says so and uses the default voice. Preview and Stop preview. Older saved styles map to the nearest of the three.
- **Android wake word (optional, off by default):**
  - "Listen for <your assistant's name> while Abhify is open", using the name from Assistant identity, any script, with small misrecognitions tolerated. The name must open the phrase, so ordinary speech doesn't trigger it.
  - Only on phones with on-device recognition, so audio never leaves the phone. Only while the app is open on screen; a pill on every screen shows it, with Stop.
  - Not available: background or screen-off listening (it would need a new permission and a permanent notification).
- **Tests:** backend `test_voice_711.py`; Android `V711VoiceTest`; browser checks with a simulated microphone (desktop end to end, Web consent flow). No physical phone or laptop microphone was tested.

## [7.1.0-dev.2]: assistant identity, voice styles, Windows wake phrase, faster answers, cross-origin security (2026-11-20; development build)

Database schema: unchanged (v6; new settings are key/value preferences). No new dependencies. No new Android permissions. SHELL_REV `ui71.2`. Android 7.1.0-dev.2 = versionCode **7010002**. Reports: `docs/ABHIFY_7_1_0_DEV2_REPORT.md`, `docs/ABHIFY_7_1_0_DEV1_STABILIZATION.md`.
- **Independent platforms:** Windows, Android and the Web app each keep their own name, voice and settings; the standalone Web build (`abhify-platform=web`) never contacts a backend and runs the AI in the browser.
- **Assistant identity** (`backend/identity.py`, `chat/Identity.kt`, web `validateAssistantName`/`identityAnswer`): suggested names or a custom one (validated, any script), used in prompts, the UI and voice; "What is your name?" / "Who are you?" answered by the app with the current name. Shared cases `backend/tests/data/identity_cases.json` on all three.
- **Voice & speech:** styles Female / Male / AI Robot / Assistant / Friendly / Deep / Soft / Energetic / Custom mapped onto the real installed voices (gender only from the voice's own name or engine marks; Robot is a labelled pitch effect), language, voice, speed 0.75–1.5×, pitch and volume (Custom), preview / stop / restore; desktop profile stored by the backend, Web in the browser, Android in its own settings (pitch added).
- **Wake phrase (Windows):** "Hey <name>" with the Windows built-in offline recognizer (`backend/wakeword.py`; no dependency, no download, no audio leaves the PC): off by default, explicit confirmation, listens only while an Abhify.AI window is visible, pauses after each activation, paused again after an update, "Test my wake phrase". Measured on synthetic speech: 6/6 detected, 0/24 false activations for "Hey/Hello Nova"; per-name results (some names, e.g. Abhify, Abhi, Aira, weren't recognised). Web: honestly unsupported (no offline engine in browsers). Android: not implemented (needs an approved engine/permission).
- **Performance:** the agent's tools are offered only when a message asks for one (memory, documents, the web); general questions skip the tool round. Warm first token 5.5 s → 0.95 s (llama3.2, measured).
- **Hardware report:** CUDA version supported by the NVIDIA driver and the Vulkan runtime.
- **Security (from the stabilization pass):** CORS no longer trusts `*.netlify.app` / `*.vercel.app`; cross-site requests to the API are refused (CSRF); a loopback connection counts as this computer only with a loopback Host (DNS rebinding).

## [7.1.0-dev.1]: voice, cloud providers on Windows/Web, branding, real-time honesty (2026-11-20; development build, not released)

Database schema: unchanged (v6). No new dependencies. No new Android permissions. SHELL_REV `ui71.1`. Android 7.1.0-dev.1 = versionCode **7010001** (source; only place detection changed). Report: `docs/ABHIFY_7_1_0_DEV1_REPORT.md`.
- **Voice (Windows desktop / web):** speech recognition runs on this computer by default (Whisper); the browser's recognition (audio sent to Google/Microsoft) only when chosen. The Whisper model is never downloaded silently any more (before: a hidden ~145 MB download on first use, or a raw error offline): `GET /voice/status`, `POST /voice/model/download` (confirm, this computer only), a clear 409 when missing. Listening: visible state with a live level meter, stops on silence after speech (also when you start talking at once), at 60 s (was 15 s), when the window is hidden or the microphone disappears; Cancel discards. The transcript goes into the message box to check, edit, send or discard; Hands-free conversation (off by default) sends it and listens again after the answer is read. Microphone choice (falls back to the default if unplugged), clear messages for blocked / missing / busy microphones. Read aloud: per-answer Listen, a Stop chip, a choice of system voice (local voices first), "Read answers aloud: spoken questions / every answer / never".
- **Cloud AI providers on Windows/Web** (`backend/providers.py`): Google Gemini, Groq, OpenRouter (same endpoints and free-model rules as Android) and a custom OpenAI-compatible endpoint (https, or a server on this computer; private/link-local addresses refused, re-checked before each request, no redirects). Keys tested with the provider before saving, encrypted with Windows DPAPI in `<data>/secrets/` (never in backups, never returned, only masked). Saved providers are checked at start. Cloud is used only for a model picked in the chat (one-time consent per provider) or the opt-in Auto router (coding / complex questions; off by default). No fallback between providers. Cloud chats never receive memories or documents; project chats stay local. Every answer is tagged provider · model · cloud. Optional, skippable setup step; More → AI & System → AI providers.
- **Branding:** the header and sidebar show the official Abhify.AI mark again (`brand/logo-mark-96.png`) and the full name "Abhify.AI"; 7.0 had replaced it with a drawn orbit symbol.
- **Real-time:** "weather in my location / here / near me" no longer geocodes the word "location" (it answered for a US town and saved it as your city); it uses the saved city or asks (same on Android). A missing reading (weather, exchange rate, system status) gets the app's own answer instead of a remembered number. Calculations and code questions are answered without a web search tool.

## [7.0.2]: hardware-aware local model setup (2026-11-19; packages in `release/Abhify.AI-7.0.2/`)

Database schema: unchanged (v6). Android 7.0.2 = versionCode **7000299** (development certificate, updates 7.0.1/7.0.0). SHELL_REV `ui70.6`. No new dependencies, no new Android permissions.
- **Windows/desktop:** `backend/hardware_advisor.py` + `backend/model_catalog.json` (sizes, digests, quantization and licences read from the Ollama registry). `GET /setup/advice` reports this computer (each fact labelled verified / estimate / unavailable: Windows version from the build, CPU name from the registry, RAM, NVIDIA GPU + driver via nvidia-smi, other adapters via WMI, disk, Ollama) and recommends one model: a model that is comfortable (GPU <= 70 % of VRAM; CPU <= 50 % of RAM left after a max(4 GB, 30 %) reserve, up to the 7-8B tier), preferring the GPU and an already-installed model (no duplicate download), never the largest that merely fits. `POST /setup/use-model` runs a real inference first and only then makes the model the default. The setup wizard and Model Library show it; downloads still need confirmation (progress, cancel, resume).
- **Android:** the recommendation is now stable, not the largest that fits (the best compatible model leaving 3.5 GB for Android and apps, within the memory free now, and not while the phone overheats); low battery is a warning; the device step shows phone, SoC, CPU features, Vulkan, battery and the execution mode (CPU until the GPU passes a per-model test). Download, verification and the self-test before activation are unchanged.
- **Web:** the browser capability report (secure context, WebAssembly, WebGPU adapter, buffer limit, logical processors, memory estimate, storage quota, isolation), each labelled; a model is offered only when browser storage holds it; a real test answer before the browser AI is marked ready.
- **Citations** (from 7.0.2-dev.1): remarks about source ages checked against real publication times; the publisher/date attribution after a marker no longer counts as a claim (23 shared cases).

## [7.0.2-dev.1]: source-age checks (2026-11-19; source, not built)

Database schema: unchanged (v6). Android 7.0.2 (7000201) in source.
- A remark that names sources ("the information on [W1] and [W2] is from 1 and 2 days ago") is checked against the sources' real publication times (±1 unit) instead of being marked unsupported; a wrong age is still unsupported. Chained references ("on [W1] and [W2]") recognised. Seen live with llama3.2 after the 7.0.1 build; 21 shared cases.

## [7.0.1]: citation integrity, internal release (2026-11-19; packages in `release/Abhify.AI-7.0.1/`)

Android 7.0.1 = versionCode **7000199** (debug certificate, updates 7.0.0). SHELL_REV `ui70.5`. Also in 7.0.1: a marker used as the NAME of a source ("the information on [W1] is from…", "see [W2]") is kept as a reference instead of being marked unsupported (live false positive), while "According to [W1], …", "In [W1], X…" and any sentence whose numbers aren't in the source stay fully checked (18 shared cases).

### 7.0.1-dev.1

Database schema: unchanged (**v6**). No new dependencies. SHELL_REV `ui70.4`. Report: `docs/ABHIFY_7_0_0_CITATION_INTEGRITY.md`.
- **`backend/citations.py`** (and `Citations` in Android `intel/Realtime.kt`, same rules): after generation, an answer keeps only citations backed by its retrieved sources. Ids not in the source registry are removed; a sentence whose cited source lacks its facts (numbers must match) is moved to the one other source that has them (small local models misnumber facts), else marked `[unsupported]`; links that are not one of the sources are removed. Immutable registry with a fingerprint; `live.integrity` reports what changed and the page shows it. Applied before the answer is shown or saved.
- **Sources:** links into private/loopback/`.local` hosts are never shown; a publication time after the retrieval time becomes "date not given".
- **Voice:** `[unsupported]` is never read aloud (web and Android).
- **Tests:** shared cases `backend/tests/data/citation_cases.json` (11) run on both platforms, plus fuzzing (no marker outside the registry survives).

## [7.0.0]: Abhify.AI 7.0 Synapse release (2026-11-19)

Everything in 7.0.0-dev.1 and 7.0.0-dev.2 below, packaged for Windows (installer and portable ZIP), Android (7.0.0, versionCode 7000099) and web (backend package, Docker, configuration template) in `release/Abhify.AI-7.0.0/` (kept out of Git). Database schema **v6**. SHELL_REV `ui70.3`. Also: the Workspace items fit the icon rail at 600–1023 px; the Model Library shows badges in one row.

## [7.0.0-dev.2]: in-chat model switching and Model Library (2026-11-19; source)

Database schema: **v6** (additive: `conversations.model`, `messages.model`; `migrate()` backs the database up first). No new dependencies.
- **Root cause fixed:** typing "switch the model to llama3.2" went to the current model, which replied "Sure, I'll switch the model to Llama3.2" while the response's own `model` field still said qwen2.5. Model commands ("switch/change the model to …", "use the … model", "set the default model to …", "which model are you?") are now recognised by the app (`backend/model_switch.py`) and carried out for real, checked against Ollama's installed chat models; a failure (not installed, ambiguous, Ollama down) says why and keeps the previous model. Loose phrasing ("switch to X") only counts when X is an installed model.
- **One source of truth:** each conversation's model is stored on the backend (`conversations.model`). The model for a turn is the one sent by the picker, else the conversation's, else the global default; switching conversations restores it; new chats inherit the default. `PUT /models/conversation/{id}` (picker). A stored model that was removed falls back to the default with a notice.
- **Proof of the serving model:** answers carry `served_by`, the model name Ollama returns in its own response metadata, stored per message (`messages.model`) and shown under each answer. Live check: `tests/test_model_switch_live.py` (opt-in `ABHIFY_LIVE_OLLAMA=1`) passed against the local Ollama (llama3.2 ⇄ qwen2.5).
- **Model picker:** installed status, in memory (`/api/ps`), Ollama's own capabilities (`/api/show`, never assumed), parameter size, quantization, disk size, a "good for" note for known families, Active/Default badges; "Model switched to …" confirmation; errors keep the previous model.
- **Model Library** (More → AI Models, sidebar → Models): installed models, Make default, Remove (confirmation; the default and the embedding model are refused), Download a named model only after confirmation with live progress and Cancel (`POST /setup/models/pull/cancel`; Ollama resumes later), Refresh.
- **Sidebar:** a Workspace group (Tasks, Projects, Knowledge, Models, Tools, System) under the five destinations; phones keep the five-item bar.
- **Version:** desktop/web `7.0.0-dev.2` (SHELL_REV `ui70.2`). `7.0.0-dev.1`'s installer stays as built.

## [7.0.0-dev.1]: Synapse redesign, web and desktop (2026-11-18; installer built: `dist/windows/7.0.0-dev.1/`)

Database schema: unchanged (**v5**). No new dependencies, no API change. SHELL_REV `ui70.1`. Report: `docs/ABHIFY_7_0_WEB_DESKTOP_REDESIGN.md`; reference mockup `docs/design/concepts/option-a-synapse.html`.
- **Look:** the approved "Synapse" identity. Obsidian background (#06070D) with soft violet and cyan glows; glass cards with a violet hairline, 16 px radius, an inset highlight and a soft shadow; violet (#9D7BFF, dark text on it) as the primary colour and electric cyan (#3DE0FF) for live data. A matching light palette (#F6F5FF background, #5B3FE0 violet); text contrast is at least 4.5:1 in both themes, and a test checks it.
- **Type:** Space Grotesk (headings, big numbers, wordmark), Inter (body) and JetBrains Mono (times, sources, model names, eyebrow labels). The three variable fonts are bundled in `frontend/fonts/` with their SIL OFL licences and precached by the service worker, so the shell still renders offline. No CDN.
- **Neural core:** an SVG sphere with two orbiting rings (18 s / 11 s) and a breathing pulse replaces the old ring orb in the brand mark, the Home hero, the briefing card, the assistant welcome, News and Talk (voice overlay). Its states are idle, thinking (faster), listening (cyan) and unavailable (grey and still). It stays still with reduced motion.
- **Navigation:** the same five destinations, with line icons. The sidebar shows the core, the "Abhify" wordmark and "AI Assistant" (no wrapping); the active item is a violet pill with an inset ring. A new **Active model** card shows the model that answers next and the real connection state (for example "Local · ready"). Collapse still works; phones keep the bottom bar with the active item in a violet pill.
- **Components:** primary, glass-outline secondary and ghost buttons; `.qa` quick actions; mono source chips with freshness colours (live cyan, recent violet, cached amber, unavailable grey); violet→cyan progress bars; restyled inputs, dialogs, toasts, skeletons, and empty and error states; a subtle message-appear animation and a card hover lift (existing motion tokens).
- **Version:** desktop/web `7.0.0-dev.1` (`backend/version.py`, service-worker cache `abhify-v7.0.0-dev.1+ui70.1`).
- **Tests:** 550 passed, 2 skipped (was 541 passed, 2 skipped; 9 new in `test_web_desktop_70.py`; `test_web_desktop_61.py` now pins `ui70.1` / `abhify-v7.0.0-dev.1`).

## [2.0.0-dev.8]: premium redesign and chat model choice, in progress (not built)

Database schema: unchanged (**v5**). No new dependencies. Design: `docs/PREMIUM_REDESIGN_SPEC.md`.

### Internal 6.2: Real-Time Intelligence Engine (2026-11-18; version unchanged, SHELL_REV `ui62.1`)
- **`backend/realtime.py`:** works out which current information a question needs (news, web, weather, fx, projects, tasks, system) and retrieves it **before** the model runs, so it no longer depends on a small model choosing the `web_search` tool. It dates and validates the evidence and cites it as [W#]/[L#] for whichever model is selected (the model never changes).
- **Connectors:**
  - Google News; web search via DuckDuckGo (existing), or Brave/Tavily with `BRAVE_API_KEY` / `TAVILY_API_KEY` from the environment;
  - Open-Meteo weather and Frankfurter (ECB) rates, both **off by default**;
  - projects, tasks, and read-only system status.
- **Safety and behaviour:**
  - Freshness states (live/recent/historical/cached/unavailable); a per-category cache; a timeout, one retry and a rate limit.
  - Retrieved text is untrusted: turns containing it run without tools. Guests get external sources only.
- **API:** `GET /realtime/status`, `PUT /realtime/settings`, `POST /realtime/lookup`. `/chat` and `/chat/stream` return `live` (the stream sends `{"type":"live"}` events before tokens) and accept `refresh_live`.
- **Web:** live indicator, source chips with details and original links, Refresh, and a Settings → Live information section. A model's "[W4](#)" renders as the citation.
- **Fixed:** `news_center.feed()` reported a recent cached copy as not cached.
- **Tests:** 533 passed, 2 skipped.

### Internal 6.1: web/desktop audit fixes (2026-11-18; version unchanged, SHELL_REV `ui61.1`)
- **Fixed:**
  - An endless request loop when the backend stopped with Home open.
  - Stop vanishing during streaming.
  - Empty answers from tool-bound models: one retry with the same model, without tools.
  - Project "Continue" loading the chat twice.
  - Esc and focus in dialogs.
  - Direct links and refresh (`/home`, `/assistant`, `/study`, `/more`, `?tab=`).
  - Overflow at 360 px.
  - Offline states in Task Runner and System.
- **New in the Assistant:** Retry and Regenerate (`regenerate: true`), copy message and copy code, built-in code highlighting, headings and tables, source chips, follow-ups, and a context indicator.
- **Interaction modes** (Quick, Deep, Research, Coding, Learning, Planning, Creative) ported from Android. They never change the model.
- **Motion tokens** aligned with Android (120/220/340 ms).
- **Packaging:** `news_sources.json` is now included (the dev.8 package returned 500 on `/news/categories`).
- **Tests:** 460 passed, 2 skipped. Details: `docs/ABHIFY_6_1_WEB_DESKTOP_REPORT.md`.

### Internal 5.6/6.0: desktop insights, agent, premium UI, companion (2026-11-18)
- **Grouped search:** `/search` gains filters (`types`, `days`, `project`, `sort`) and grouped results.
- **Read-only project overview:** `/projects/{id}/overview`.
- **Desktop Agent 2.0:** `/agent/tools`, `/agent/plan`, `/agent/apply` (needs approval, verified), `/agent/undo`, and a counts-only audit log.
- **Briefings:** morning, evening and weekly. Skills gain a learning path and revision plan. Local evaluation at `/eval/retrieval`. All routes are PC-only.
- **Web redesign (Neural Futuristic):** one design system shared with Android's tokens; five destinations (sidebar on desktop, bottom bar on phones); Home dashboard; editorial News; fixes for the Settings sheet scroll, the palette at 390 px, the active News category and the hard-coded "Abhi" greeting. The service worker shell revision `ui56.1` makes installed browsers pick it up.
- **News images:** a duplicate story keeps its own image (`news_center.merge`), with JS-harness regression tests.
- **Friendly AI on the desktop:** `companion_ai.py` adds a charter, follow-up retrieval and an earlier-turn summary to the chat. Backend tests: 443 passed, 2 skipped.

### Internal 5.5: desktop Today and Skills (2026-11-18)
- `GET /plan`: today's plan from projects' recorded issues and next actions, most recently updated projects first. No due dates are invented, because desktop projects have none.
- `GET /skills` (`min_answers` 3–20): MCQ skill levels, accuracy, trend after 10 answers, and the next topic to practise.
- Both routes are PC-only and never cached by the service worker. The web shows Today in the Home briefing and Skills in Study. Backend tests: 409 passed, 2 skipped.

### Next internal build: desktop parity and Personal AI Brain (2026-11-18)
- **Web: five destinations**, Home · Assistant · Study · News · More.
  - Study holds Discover and opens the existing Question Bank and MCQs pages; More groups every existing page.
- **Backend `brain.py`:**
  - `GET /discover` (live MIT OCW + OpenStax, provider links; cost only as the source states);
  - `GET /briefing` (records only);
  - `GET /search` (conversations, memories only when memory is on, projects, AI tasks, knowledge files, saved news).

  All are `local_only`, never cached by the service worker, and documented in the README.
- **Web:** News English/Hindi/Both selector, Home briefing, universal search in the Ctrl+K palette. Browser check 11/11.
- **Android:** internal build `build/internal/Abhify-5.4-dev.1.apk` (see [docs/ABHIFY_NEXT_BUILD_REPORT.md](docs/ABHIFY_NEXT_BUILD_REPORT.md)).

### Android 5.4 Personal Voice Companion (2026-11-18)
- Android only (`build/Abhify-5.4.apk`): hands-free voice conversation, voice commands through a typed App Action Registry, Voice & Conversation settings, Conversation data controls. The desktop backend is unchanged. See [docs/ABHIFY_PERSONAL_VOICE_ASSISTANT.md](docs/ABHIFY_PERSONAL_VOICE_ASSISTANT.md).

### Android 5.3 and shared news catalog (2026-11-18)
- Android 5.3 (`build/Abhify-5.3.apk`): five destinations, grouped More, neural core states, Home command center, Study Discover, News in English/Hindi/Both. See [docs/ABHIFY_5_2_IMPLEMENTATION_REPORT.md](docs/ABHIFY_5_2_IMPLEMENTATION_REPORT.md).
- Desktop backend:
  - `news_sources.json` (shared) gains Hindi feeds marked `"lang": "hi"`, Hindi labels and Hindi search terms.
  - `news_center.plan` now picks feeds by the `language` preference (`en`, `hi` or `both`), so the English desktop feed is unchanged.
  - Hindi results are cached under their own keys.
  - The web UI language selector is the next step.
- Audit: [docs/ABHIFY_5_2_PRODUCT_AUDIT.md](docs/ABHIFY_5_2_PRODUCT_AUDIT.md). Design: [docs/ABHIFY_NEURAL_DESIGN_SYSTEM.md](docs/ABHIFY_NEURAL_DESIGN_SYSTEM.md).

### Android 5.1 Personal Intelligence (2026-11-17)
- Android 5.1 (`build/Abhify-5.1.apk`): chat focus with adaptive answers, response preferences, project status with continuation summaries, Continue working and suggestions on Home, routing explanation, more precise memory. See [docs/ABHIFY_5_1_IMPLEMENTATION_REPORT.md](docs/ABHIFY_5_1_IMPLEMENTATION_REPORT.md).
- **Desktop parity:**
  - `backend/intelligence.py`: the same focus rules as Android; on the shared labelled set it scores 57/60 with the same misses.
  - `/chat` and `/chat/stream` take an optional `focus` (auto by default; when it isn't chosen the call is unchanged) and return a `focus` label.
  - Web: a focus selector next to the model chip, and the label under answers.
  - Projects: `PATCH /projects/{id}` takes `status`; project chats use the brief; the project page shows "Where you left off" and the status editor.
  - Answer style: `PUT /preferences` takes `answer_detail`, `answer_depth`, `answer_style`, `answer_language` (same choices as Android; defaults change nothing); Settings → Answer style on the web.
  - Home: `GET /suggestions` and a "Continue working" + suggestions section (project you last updated, unfinished AI task, open issues, a failed task); dismiss with ✕.
  - Checked live with Ollama (llama3.2) and in headless Edge (12/12) on an isolated data folder.

### Backup coverage and command palette (2026-11-17)
- **Backup:** `data/tasks.json`, `data/projects.json` and `data/career_mcq.json` are included in local backups and restored with them.
- **Command palette:** also finds projects and AI tasks by name (loaded locally when the palette opens).
- Android Local RAG, Knowledge Center and controlled learning: see [docs/CHANGELOG.md](docs/CHANGELOG.md) and [docs/ABHIFY_LOCAL_RAG.md](docs/ABHIFY_LOCAL_RAG.md).

### Career milestone (2026-11-10)
- **Career MCQ practice:**
  - **Endpoints:** `POST /career/mcq`, `POST /career/mcq/answer`, `GET /career/mcq/stats`.
  - **Sources:** a resume or document from the knowledge folder, any topic, or both.
  - **Batches on demand,** with schema-constrained output on the chosen model.
  - **Validation and deduplication:** validated question by question; duplicates filtered across batches; a new angle each batch.
  - **Labels:** answers labelled AI-generated (never "verified").
  - **Progress:** in `career_mcq.json`.
- **MCQs tab:**
  - **Answering:** a tap answers, with the right option and explanation; Review mode.
  - **Batches:** "Generate more" and "Refresh unanswered" keep progress.
- **Question Bank:**
  - **Refresh:** keeps filters.
  - **Generated and curated:** generated questions are added to the curated ones instead of replacing them.
  - **Renamed tabs:** Question Bank and MCQs.
- **News:**
  - **In-app reader:** `GET /news/article/{id}` reads the story's own text from the publisher's page (public https only, redirects checked) and summarises exactly that story.
  - **Cards:** open the reader instead of the website.
  - **Read more:** the first shows the full text, the second opens the original.
  - **Refresh:** single-flight, a stale-response guard, the previous stories kept on failure, a status line.
- **Pull-to-refresh** on News, Question Bank and MCQs (touch screens), without reloading the page.
- Details: `docs/ABHIFY_CAREER_*.md`, `docs/ABHIFY_REFRESH_BEHAVIOR.md`, `docs/ABHIFY_NEWS_IN_APP_READING.md`.

### Stability milestone (2026-11-09)
- **Fixed: Quiz from document.**
  - The quiz step now uses Ollama's schema-constrained output on the same chosen model.
  - The parser reads malformed small-model JSON item by item, so a single unquoted string no longer rejects the whole quiz.
  - Quiz settings (3/5/10 questions, difficulty), a running score, and answers recorded in quiz progress.
- **Study plan:** objectives, topic order, sessions, revision, practice and a progress checklist. Study plans and quizzes need a minimum source length. Task results can be exported as Markdown.
- **Streamed chat:** `POST /chat/stream` shows the answer while it is written, with Stop. Warm answers now show first words in 0.1–0.4 s instead of after the whole answer.
- **Voice warm-up:** `POST /chat/warm` loads the chosen chat model (and Whisper in Private voice mode) when the microphone starts. Cold voice question: first words 14.3 s after speaking (was 29.2 s).
- **News Listen:** the browser's speech synthesis reads the briefing on screen. Pause, resume, previous/next item, stop, replay and speed. No new AI request. Voice answers are read in full (no 600-character cut).
- **Projects:**
  - `projects.json` (no database change), `/projects` API;
  - instructions, archive/restore, export, document associations (references);
  - project chat retrieving only from the project's documents;
  - Task Runner project source.
  - Delete needs confirmation and keeps everything else.
- **Settings:** sections for AI & models, System & your data, General, Voice & audio, Application. Performance and System & data left the sidebar (still in the launcher and palette). Pages opened from Settings no longer stack.
- **`start.bat`:**
  - opens the app if it is already running;
  - starts Ollama if needed;
  - opens the browser only when the backend answers;
  - `start.bat stop`.
- Details: `docs/ABHIFY_MASTER_ENHANCEMENT_REPORT.md`.

### Added
- **Choose the AI model in chat.** A model chip above the chat box lists the chat models really installed in Ollama on this computer (`GET /models`, from Ollama's `/api/tags`; embedding models left out). The choice belongs to the conversation (kept in this browser), is sent with each message (`POST /chat` takes an optional `model`) and is checked by the backend: a model that isn't installed is refused with a clear message (`400`), never silently replaced. Each new answer shows the model that wrote it.
- **Default chat model** in Settings (`PUT /models/default`, saved in `settings.json`; the embedding model is unchanged). If `LLM_MODEL` is set in the environment, the setting is shown as locked. Paired phones keep using the computer's default model (model choice is PC only).
- **Light, dark and system themes** (header button; applied before the first paint, no flash).
- **Sidebar on wide screens** (icon rail from 600 px, full sidebar from 1024 px, collapsible): Learn sections, Knowledge folder, Memory & history, System & data, Settings. Phones keep the tab bar.
- **A short logo reveal on the first load of a session** (no delay; nothing waits for it; off with reduced motion).
- **Home** (new start page):
  - an "Ask Abhify.AI" box that starts a new chat;
  - cards built from real data: continue the last conversation, quiz score, cached AI headlines, knowledge-folder size, AI status and default model, interview practice.
- **Full pages on wide screens:**
  - Memory & history, System & data (with companion access) and Knowledge folder open in the main area beside the sidebar, one at a time, with the sidebar showing which is open.
  - Phones keep the bottom sheets. The element IDs are unchanged.
- **Switching chat models frees memory:** when chat moves to another model, the previous chat model is released in Ollama straight away (`keep_alive: 0`), so two chat models don't sit in GPU memory together. The embedding model is never touched.

- **"Aurora" visual identity** (shared with Android 4.6):
  - a deep-indigo night or a warm lavender-white, lit by a static aurora background;
  - a colour per feature on the sidebar, tabs and Home cards;
  - the **AI orb** in the Home hero and the chat welcome, showing the real state (ready, listening, thinking, AI unavailable; still with reduced motion);
  - orb avatars on answers;
  - colour-coded starter prompts;
  - the deep aurora on your messages;
  - page glides and press feedback.
  - Design system: `docs/AURORA_DESIGN_SYSTEM.md`.
- **AI Action Center:** Summarize, Explain simply, Key points, Translate…, Quiz me and Flashcards under every new answer. Each is a follow-up through the normal chat (same chosen model and checks).
- **Performance page** (sidebar, and System & data → Performance; `GET /system/performance`, PC only), from real measurements only:
  - CPU and RAM (psutil);
  - NVIDIA GPU use and VRAM (nvidia-smi);
  - the models Ollama has loaded, with their VRAM and unload time;
  - the last answer's speed.
  - It samples every 3 s only while the page is open.
- **Each answer shows its speed** (tokens/s, with token count and total time in the tooltip), taken from Ollama's own response metadata; nothing is shown when Ollama doesn't report it.

- **News Center** (`docs/NEWS_CENTER.md`; `GET /news/categories`, `GET /news/feed`, `GET /news/search`, `POST /news/ai`, `PUT /news/prefs`):
  - 15 categories from publisher RSS feeds and Google News (same catalog as Android), images, Read more to the original story;
  - search with dates, offline copy;
  - source manager: city, edition, language, topics, publisher priority and hiding;
  - an AI briefing / summary / explanation on the local model with numbered sources.
  - News AI runs with no tools, history or memory, and never writes personal memory (tested).
  - The classic AI-summarized `/news` view stays as the fallback.
- **Unified workspace** (`docs/UNIFIED_AURORA_WORKSPACE.md`):
  - the **Abhify brand opens a navigation launcher** with every destination (Workspace / AI System / Application), including direct **AI Models**, **Performance**, **System** and **Settings**;
  - it works in the expanded sidebar, the collapsed sidebar, the rail and on phones (header logo);
  - Esc, outside click and the keyboard work; opening it makes no request and loads no model.
  - Also: home quick actions; new Aurora tokens (sidebar surface, cyan focus ring, restrained glow); new command-palette entries.
- **AI Task Runner** (`docs/AI_TASK_RUNNER.md`; `/tasks…`, PC only): multi-step workflows (Document summary, Study plan, Quiz with source-checked quotes, News briefing, Custom) on knowledge-index documents, current News stories or pasted text.
  - Execution: one model call at a time on the chosen installed Ollama model (validated, never swapped) with the one-model-in-memory release; progress, cancel, retry from a step, restart-safe history in `<data>/data/tasks.json`.
  - Entry points: sidebar, Home and the command palette.
  - Results are never written to memory or chat history; Save to Knowledge requires `confirm=true`.
  - Opt-in live Ollama test: `ABHIFY_LIVE_OLLAMA=1`.
- **Command palette (Ctrl+K / ⌘K):** pages, commands, models, news categories, news search, ask the AI, and past conversations by title.
- **Customize Home:** show, hide and reorder the cards (this browser).
- **Action Center:** adds Checklist and Rewrite clearly.
- News briefings and the quiz/interview generators now go through the same "one chat model in memory" release as chat (found in the live browser test: a briefing left a second model loaded).

### Changed
- After a backend restart, the first switch away from the default chat model now releases the default, so two chat models never stay in GPU memory together (found and re-tested against live Ollama).
- New design tokens shared with the Android app; the pink accent and the glow backgrounds of dev.7 are retired. Opaque cards with hairlines instead of glass blur; chat answers read as text, your messages keep the brand gradient.
- Navigation and header icons (including Install) are official Material outlined icons (Apache-2.0) instead of emoji.

## [2.0.0-dev.7]: on-device AI on phones ("Abhify Lite"), in progress (not built)

Database schema: unchanged (**v5**). The PC app is unchanged; this release only adds an optional mode to the web app. Details: `docs/ON_DEVICE_AI.md`.

### Added
- **The AI on each person's own phone, no PC needed.** Settings → *Where the AI runs* → **This device** runs a small model in the browser on the phone's GPU (WebLLM 0.2.85 over WebGPU): Qwen 2.5 1.5B on phones that report 6 GB+ of memory, Llama 3.2 1B otherwise (and on iPhones). The default stays *My computer*.
  - One-time model download (~869 MB or ~695 MB) only after a confirmation that shows the size, memory use and source; a storage check runs first. Then it works offline.
  - Chats and "remember that …" memories are stored in the browser's IndexedDB on the phone; nothing typed leaves the phone.
  - Honest statuses (*not supported here* with the reason, *not set up*, download %, *AI ready · runs on this device*); *Remove on-device AI model* and *Delete on-device chats* in Settings.
- WebLLM and its two model libraries are vendored in `frontend/vendor/webllm/` with pinned SHA-256 hashes (`VENDORED.md`); no code is fetched from third-party hosts. Loaded only in this mode.
- `test_ondevice.py` (+ a Node harness): hashes, model choice, prompts, consent, no network in the chat path, PC mode unchanged.

### Changed
- `test_pwa.py`'s secret scan skips the hash-pinned `frontend/vendor/` (its embedded WebAssembly is random base64 that can look like a key).

### Not done
- Real-phone tests (Android, iPhone): NOT TESTED. Hosting the PWA for other people: not set up (needs the owner's decision).

## [2.0.0-dev.6]: invite-only device membership, unreleased (branch `feature/m2-knowledge-packaging`)

Database schema: **v5** (additive: `members` and `invitations` tables; v4 databases upgrade automatically with a backup taken first). Installer built from commit `a9325d2` (unsigned, not published). Details: `docs/MEMBERSHIP_AND_REGISTRATION.md`.

### Added
- **Per-device membership.** Every paired phone has its own revocable credential (only a SHA-256 hash is stored); "last seen" and expiry are tracked.
- **Invitations:** single-use, 128-bit, hashed, expiring (1 h to 30 days), created on the PC only, with rate-limited redemption (per client and global) and the same vague error for every failure.
- **Roles:**
  - *Your device*: the owner's phones, with the same access as before.
  - *Guest*: someone else's phone. News, interview questions, quizzes, transcription, and a guest chat with no access to the owner's memories, documents or history; nothing is saved.
  - Neither role can use admin actions.
- **Registration modes:** `invite_only` (the default, and the fallback for any invalid value) and `public` (anyone who can reach this PC can join as a *guest*).
  - Switching to `public` only works on the PC, after a confirmation warning; one click returns to invite-only.
  - Switching never deletes devices or data.
- **Owner panel** in Settings → System & data → Companion access: mode, devices, invitations, revoke, the actual port, and the Tailscale command.
- **Phone:**
  - `#invite=<code>` links are redeemed once and removed from the address bar.
  - "Join as guest" appears only in public mode.
  - Guest devices see an honest status, and personal controls are hidden (the server enforces this).

- **Automatic first-run setup** (`setup_manager.py`, `AUTOMATIC_SETUP.md`):
  - One confirmed plan (components, sizes, disk check), then everything runs in the background: the Ollama runtime if missing (official installer, Authenticode **Valid + Ollama Inc.** required, otherwise deleted and never run), the profile's models, and real validation (a chat answer + an embedding).
  - Versions and digests are recorded in `config/components.json`.
  - Pause, cancel, resume and retry; nothing is downloaded twice.
- **Offline-first test:** the full app with every non-local connection refused (`test_offline.py`). ChromaDB telemetry is switched off explicitly.
- **Update manager** (`updates.py`, `AUTOMATIC_UPDATES.md`):
  - It accepts only **Ed25519-signed manifests** from publisher keys configured in settings (no key in the repo).
  - Downloads are verified against size + SHA-256 (+ Authenticode) and resumable; installs need confirmation, re-verify the file, and archive it for rollback.
  - Model updates keep a backup and restore it if validation fails.
  - The publisher tool `packaging/windows/release_manifest.py` refuses keys inside the repo.

### Changed
- **Network binding:** with companion access on, Abhify.AI now still listens on **127.0.0.1 only** (Tailscale Serve forwards there).
  - Listening on the whole local network (plain HTTP) is a separate opt-in with a warning.
  - **If you used a phone over plain Wi-Fi with dev.5, turn on "Allow local-network access" and restart.**
- The dev.5 shared token is moved automatically into the device list as "Legacy paired device", so already-paired phones keep working until revoked.
- "Turn off companion access" revokes every device and open invitation (the rows are kept for the record).

### Known limitations
- Data is still **single-owner**: guests are kept away from the owner's data, rather than getting their own chats, memories or documents (that needs per-user isolation, a separate decision).
- The phone keeps its device credential in browser storage (owner's decision); it's revocable, and guest credentials expire after 30 days by default.
- **Update check behaviour change:** unsigned manifests are rejected since dev.6. No release channel or publisher key exists yet.
- The Whisper model is still downloaded on first use of private voice mode (not part of automatic setup).
- Automatic setup and the update flow are tested with stand-ins only; real runs: `UPDATE_RECOVERY_TEST.md` (NOT TESTED).
- Not tested on a real Android phone or iPhone.

## [2.0.0-dev.5]: hash-locked dependencies and a signing-ready pipeline, unreleased (branch `feature/m2-knowledge-packaging`)

Database schema: **v4** (unchanged). **No application code changes since dev.4**: the same 118 dependency versions, now installed from a lock. Details: `docs/FINAL_ACCEPTANCE_DEV4.md`.

### Added
- **`packaging\windows\requirements.lock`:** every direct and transitive dependency of the Windows build, pinned to the exact versions in the verified dev.4 installer (118 packages, 3,235 SHA-256 hashes).
  - The online build installs from it by default with `--require-hashes --only-binary :all:`; pip refuses any file whose hash differs.
  - `build.py --no-lock` resolves fresh, for example to refresh it.
  - `packaging\windows\lock.ps1` regenerates it in a throw-away venv.
  - The lock covers Windows x64 and Python 3.11 only (the bundled runtime); Docker, macOS and Linux keep `requirements.txt`.
- **Signing pipeline (not used yet; no certificate exists):**
  - `packaging\windows\sign.ps1` signs and timestamps one file, then verifies chain, timestamp and publisher.
  - `build.py --sign` makes NSIS sign `Uninstall.exe` (`!uninstfinalize`) and the installer (`!finalize`), and writes checksums **only** if the final file verifies as Valid; otherwise it deletes the output.
  - All configuration comes from `ABHIFY_SIGN_*` environment variables, never from files in the repo.
- `build.py --out-dir` for experiments. `build.py` refuses to overwrite an existing `dist\windows\<version>\` installer.

## [2.0.0-dev.4]: model-setup and reproducible-build fixes, unreleased (branch `feature/m2-knowledge-packaging`)

Database schema: **v4** (unchanged). Found during the dev.3 final acceptance run; details in `docs/FINAL_ACCEPTANCE_DEV3.md`.

### Fixed
- **D1, false "model installed".** A model download whose connection was cut, or whose stream ended early (Ollama restarted, network dropped), was reported as **done**.
  - A download now counts as done only after Ollama's final `success` event **and** after the model shows up in Ollama's model list.
  - Failures get plain-language messages ("Ollama isn't reachable", "the connection was interrupted, press Download again to resume", Ollama's own error text).
  - The setup test passes only for a real, non-empty answer, and shows Ollama's reason when a model can't load (for example, not enough memory).
- **D2, builds from `requirements.txt` produced an app that crashed on start.** `langchain-text-splitters` (used by `knowledge.py`) was not declared; it was only present in the dev environment.
  - It's now pinned in `backend/requirements.txt`.
  - `build.py` imports the app's own modules with the bundled runtime and fails the build if that doesn't work.
  - A test checks that every third-party import is declared, directly or through a declared package.

- **D3, document questions on the Minimal profile.** On a clean CPU-only PC, `qwen2.5:1.5b` answered "I don't have access to your documents" without searching them, although the PDF was indexed.
  - When a question explicitly refers to the user's own material ("my notes", "my documents", "the uploaded PDF", "knowledge base"), matching excerpts are now added to the prompt (like memories already are), and the answer cites them.
  - General questions are unchanged.
- **D4, the app couldn't start when Windows reserved ports 8000–8010.** Hyper-V, WSL2, Docker and Windows Sandbox reserve dynamic blocks of 100 ports; on the dev PC, 7914–8213 was reserved, so the launcher stopped with "No free port between 8000 and 8010".
  - The launcher now tries the last port that worked, then 8000–8010, then 18000 / 28000 / 38000, and finally any free port.
  - The working port is remembered, so the browser keeps the same address (saved settings, pairing and the installed PWA stay).
- **F7, online builds carried the builder's path.** `pip install --target` wrote 37 `bin\*.exe` console-script launchers embedding the build machine's `python.exe` path (and user name).
  - They are now removed; the app never used them.
  - The build-path check now scans every runtime file, not only `.pyc`.
  - The first dev.4 build (`24d75f81…`) had this problem. It was set aside in `build\` before any test or distribution and replaced by a rebuild.

### Changed
- Releases are built with the **online** build (`build.py` without `--site-packages-from`). It now works end to end. The offline build copies the whole dev environment, which also shipped unused packages (for example `langchain_community`, `sqlalchemy`).

### Added
- `packaging\windows\sandbox\run-sandbox-modeltest.ps1`: a clean-PC model-setup test in Windows Sandbox **with networking**. It installs the app and Ollama, then checks consent, a network error, an interrupted download and resume, a model that can't start, real inference, document Q&A from the knowledge folder, and a restart.

### Known limitations
- Unchanged from dev.3: unsigned; no second-physical-PC or real-phone acceptance yet.

## [2.0.0-dev.3]: release-blocker fixes, unreleased (branch `feature/m2-knowledge-packaging`)

Database schema: **v4** (unchanged). Fixes the blockers from `docs/INSTALLER_READINESS_AUDIT.md`. Details, root causes and test results: `docs/RELEASE_BLOCKER_FIXES_DEV3.md`.

### Fixed
- **B1, knowledge-folder watcher deadlock (high).** Switching or restarting the watcher could block for 10 s and briefly run two indexing threads (`start()` joined the worker while holding a lock the worker needed). The watcher now has explicit sessions: no join ever happens under that lock, joins are bounded, a new worker waits for a still-busy old one (never two indexing at once), and events or queue items from a previous folder are ignored. New deterministic regression tests.
- **B2, companion privacy (security).** A paired phone could read `/system/diagnostics` (including the token hash and the Windows user name in paths), `/backup`, `/setup/*` and the API docs.
  - Companion access is now an **allow-list**: a token only opens chat, learning content, voice, documents, memory, preferences, history and progress. Everything else, including any future route, is local-only.
  - Path fields are reduced to names, and error details are redacted for phones.
  - `/health` tells an unpaired caller only whether the AI is reachable.
  - `token_sha256` is never returned by any endpoint.
- **B3, honest phone status.** An unpaired phone no longer shows "AI ready". The status distinguishes not paired, token rejected, companion off, Ollama or model missing on the PC, PC unreachable, connection lost and offline, with an explanation banner. It says "runs on your computer", never that the AI runs on the phone.
- **F1:** the installer no longer ships 9,450 `.pyc` files containing build-machine paths. Bytecode is compiled with a neutral path, and the build fails if a build path is found.
- **F2:** `#pair=` links now work while the app is already open (`hashchange`). Other open windows pick up the token, and "Paired" is only shown once the PC accepts it.
- **F3:** logs never contain tokens. A central filter removes query-string values from access-log lines and masks bearer tokens, `Authorization` headers and `token=` / `pair=` / `key=` / `password=` values.
- **F6:** the installer's finish page opens `INSTALL.html` (generated from the install guide), not a `.md` file.

### Changed
- Version `2.0.0-dev.3`; the service-worker cache is versioned with it, so installed PWAs update.
- Builds go to `dist\windows\<version>\`, so the dev.2 installer, its `SHA256SUMS.txt` and its notes are never overwritten.
- The Sandbox test takes `-UpgradeFrom <version>` for a real installer-to-installer upgrade, and also checks the companion privacy, log redaction, bytecode paths and the HTML guide on the installed build.
- README rewritten to match the actual app: API, knowledge watcher, companion access, installer and phone setup.

### Known limitations
- The installer is still **unsigned** (SmartScreen warning expected).
- **Not yet tested** on a second physical PC, with a real model download on a clean PC, or on real Android or iPhone devices. Phone behaviour was checked with automated logic tests and server-side tests only.
- Changing the knowledge folder while a very large file is being indexed can answer "still finishing a large file, try again" (after up to 2 minutes). The old folder keeps being watched; nothing is lost.

## [2.0.0-dev.2]: Milestone 2, unreleased (branch `feature/m2-knowledge-packaging`)

Database schema: **v4** (adds per-file index tracking; v1–v3 databases upgrade automatically, with a backup taken first).

### Added
- **Watched knowledge folder** (`%USERPROFILE%\Abhify_Knowledge` by default, changeable).
  - Indexes PDF, TXT, Markdown and Python files.
  - Picks up new, modified, renamed and deleted files, and waits until copying has finished.
  - Detects changes by SHA-256; renames reuse vectors without re-embedding.
  - Replace-then-delete updates, so the previous version stays searchable if embedding fails.
  - Retries with backoff (locked files, Ollama down), plus a manual retry.
  - Pause/resume, rescan, per-file status and errors, live progress.
  - Exclusions: secrets by name and by content, VCS/venv/caches, temp files, databases, model weights, symlinks/junctions, anything outside the folder.
- **Safe embedding-model changes:** a mismatch pauses document search ("rebuild required"). The rebuild builds a new collection, validates it, switches atomically and keeps the old one.
- **Knowledge panel** in Settings (and from the 📚 chunk count in Chat).
- **Companion access (Mode B):** opt-in phone access to this PC.
  - Hashed access token and a `#pair=` pairing link.
  - Admin actions stay local-only, and requests through a tunnel or proxy count as remote.
  - The status bar says "via your computer" on a phone.
- **Update check:** opt-in HTTPS manifest. It validates the version, URL and SHA-256 and never installs anything.
- **Windows installer:**
  - per-user NSIS installer, no admin needed, with a bundled Python 3.11 runtime
  - desktop launcher with tray icon, single instance, port fallback, and a pre-upgrade backup
  - uninstall keeps user data unless you choose otherwise
  - build script with checksums and a package secret/user-data check
  - Windows Sandbox clean-machine test
- Docs: M2 knowledge folder, Windows installation, mobile installation (Modes A/B/C), release process, M2 test report.

### Fixed
- Watcher shutdown could wait on its own lock, and periodic retries could re-queue a file before it was processed (both found by the new tests).

Database schema: **v3** (v1.0.0 databases are upgraded automatically, with a backup taken first).

### Added
- **Abhify.AI branding:** logo, logo mark, favicon, PWA icons (normal, maskable, Apple) and new app name everywhere.
- **First-run setup wizard:** detects OS, CPU, RAM, NVIDIA GPU/VRAM, disk and Ollama, then recommends a model profile (Minimal / Balanced / Quality). It checks free disk space before any download, downloads only with explicit consent, and runs a local inference test. "Limited mode" lets you skip setup.
- **Per-user data directory** (`%LOCALAPPDATA%\AbhifyAI`), separate from program files, with `settings.json`, logs, cache and backups. Location can be set with `ABHIFY_DATA_DIR` or moved in the app.
- **Personal memory:** you control it. Add, edit, pin and delete memories, or switch memory off. The agent saves a memory only when you explicitly ask. Retrieval uses stemmed SQLite FTS5 and runs offline.
- **Persistent conversations:** chat history in SQLite survives restarts. "New chat", retention setting, delete-all.
- **Backups:** automatic before schema migrations, plus manual backup, export (zip download) and restore (validated, staged, applied on restart; previous data kept).
- **Data relocation:** copy, verify and switch on restart; the old folder is kept.
- **System & data panel** and **Memory & history panel** in Settings.
- `/system/diagnostics`, `/setup/*`, `/memory`, `/preferences`, `/conversations`, `/backup*` endpoints.
- 50 automated tests (pytest), with external services mocked.

### Changed
- Model names come from the selected profile (`settings.json`); `LLM_MODEL` / `EMBED_MODEL` env vars still override.
- The agent tells you when it's offline instead of waiting for web-search timeouts, and has `search_memory` / `save_memory` tools.
- Document uploads are de-duplicated by SHA-256, and originals are kept for future re-indexing.
- News: similar headlines from different outlets are merged; when offline, the app says so instead of retrying.
- Start scripts listen on **127.0.0.1** by default (`ABHIFY_HOST=0.0.0.0` to share on your LAN).
- Admin endpoints (backup, restore, data move, model download) only accept requests from the local machine.
- PDFs are read with `pypdf` directly; `langchain-community` was dropped (sunset upstream).
- Browser storage keys renamed `aitp_*` → `abhify_*`, with a one-time, non-destructive copy.

### Fixed
- SQLite connections were not closed after backups (`with sqlite3.connect()` doesn't close), which locked files on Windows.
- Chat history didn't load if the Chat tab was opened before the first connection check finished.

## [1.0.0]: AI Tech Pulse (baseline, Git tag `v1.0.0`)
- PWA with News, Interview, MCQ, Chat and Voice; FastAPI + LangGraph + Ollama + ChromaDB + SQLite progress; Faster-Whisper; offline fallback; Docker files (unverified).
