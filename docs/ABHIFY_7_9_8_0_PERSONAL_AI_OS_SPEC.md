# Abhify.AI 7.9 Multimodal and 8.0 Personal AI OS: specification

| Item | Value |
|---|---|
| Date | 2026-11-27 |
| Version | `8.0.0` (Android versionCode 8000099, SHELL_REV `ui80.0`) |
| Built on | 7.8.0-dev.1 (uncommitted) |
| Databases | Unchanged. All new data is in separate files or fields |
| Report | [ABHIFY_8_0_0_FINAL_REPORT.md](ABHIFY_8_0_0_FINAL_REPORT.md) |

## 1. Owner decisions (2026-11-27)

| # | Question | Decision |
|---|---|---|
| D1 | Release name | **8.0.0 final**. This was chosen after a warning that the APK is development-signed, the installer is unsigned, and nothing has been tested on a real device. The report states this |
| D2 | Images | Text plus an optional vision model:<ul><li>Android reads text from a picked image (existing ML Kit) and can use it in chat, notes or research.</li><li>Windows offers a local image model, downloaded only when you press Download.</li><li>The Web app doesn't offer images.</li><li>No camera permission.</li></ul> |
| D3 | AI-suggested actions | **Yes, off by default.** A new permission. The local model suggests one action from the allowlist; it is validated and needs a preview, Do it, and allows Undo |
| D4 | 8.0 scope | All four:<ul><li>voice-first mode;</li><li>multi-step plans;</li><li>Abhi overview with a monthly review;</li><li>habit reminders.</li></ul> |

## 2. Rules every feature follows

- **Extend, never replace.**
  - Voice-first mode reuses the existing hands-free conversation.
  - Plans and suggestions become ordinary 7.8 proposals.
  - The overview reads each feature's own records.
  - Reminders add one optional field to habits.
- **Local only.** Nothing new is sent online.
  - Image questions go only to Ollama on this computer.
  - Suggestions use only the local model, and an online default model is refused.
- **Off until allowed.**
  - AI suggestions need `actions.suggest.local`, which is undecided on every install and upgrade.
  - That permission works only together with `actions.propose.local` and the action type's own switch.
- **No new Android permissions.**
  - The declared permissions are the same as in 7.8.
  - Reminders use the existing `POST_NOTIFICATIONS`.
  - No camera permission.
- **No silent downloads.** Image models download only on Download, through the existing model download and its disk check.

## 3. Shared rules (`os_core`)

The same rules are written three times: `backend/os_core.py`, `frontend/os-core.js` and Android `agent/OsCore.kt`. All three are checked against `backend/tests/data/os_cases.json`, which `make_os_cases.py` generates after its hand-checked assertions pass. Reference day: T = 20789 (2026-12-02, a Wednesday).

| Rule | Behaviour |
|---|---|
| `is_stop(text)` | The whole utterance (after "hey/ok Abhi, please") is one of: stop, stop listening, goodbye, bye, good bye, exit/end/stop voice mode, that's all, thats all, that is all |
| `SILENCE_LIMIT` | 2 silent turns in a row end voice-first mode (Windows/Web) |
| `looks_like_request(text)` | 2–40 words, doesn't end with "?", and the first word is one of: add, create, schedule, set, start, begin, remind, book, plan, log, track, put, new, check, tick, mark |
| `suggest_prompt(text, today, allowed)` | Lists only the switched-on, suggestable types (never `memory.save`) with their JSON shapes. "none" is allowed. Asks for JSON only |
| `from_model(reply, text, today, platform, enabled)` | <ul><li>Takes the first `{…}` in the reply.</li><li>The type must be suggestable, switched on and available on this platform.</li><li>The title (except for focus) must be 1–120 characters and share a word of at least 3 letters with the user's text. A focus label must too, if one is given.</li><li>Dates: YYYY-MM-DD, "today" or "tomorrow", today or later. A calendar event needs a date.</li><li>Time: HH:MM (24-hour).</li><li>Minutes: a whole number (event 1–1440, default 60; focus 1–180, default 25).</li><li>Returns a 7.8 proposal with `source: "ai"`.</li></ul> |
| `plan(text, today, platform, enabled)` | <ul><li>"plan my/this/the week": a "Focus block" each of the next 5 weekdays at 09:00 for 50 min, plus a "Weekly review" on the last of them at 17:00 for 30 min.</li><li>"plan/prepare (me) (for) (my/an/the) interview (for/as <role>) on <date>", with a date after today: a goal "Interview prep: <role>" (target that date); "Interview practice" at 18:00 for 45 min on each of the 3 days before (only days after today); "Interview" at 10:00 for 60 min on the day.</li><li>"plan (my) study/studying/revision/learning (for/of) <topic> by <date>", with a date at least 2 days ahead: a goal "Learn <topic>", a habit "Study <topic>", and up to 6 sessions "Study: <topic>" at 19:00 for 45 min every 2 days from tomorrow until before the date.</li><li>Each step carries `allowed` (its type is switched on).</li><li>No plan when no step is allowed.</li></ul> |
| `monthly(inp, today)` | <ul><li>The last 30 days (today−29 … today) next to the 30 before.</li><li>Learning: the 7.6 period counts.</li><li>Focus: completed focus sessions and minutes, rounded half up.</li><li>Goals: active, done in the period (marked done, last change in the period), past the target date, average progress.</li><li>Habits: the 30-day rate, or this week's count for weekly habits.</li><li>Actions: done (undone ones count as done too) and undone.</li><li>Up to 6 highlight sentences, with a fixed text when there is nothing.</li></ul> |
| `clean_remind(v)` | Returns "HH:MM", or null when empty. Anything else is an error |
| `due_reminders(habits, today, now_min, fired)` | A habit qualifies when it isn't archived, has a valid reminder time that has passed, is due today and not checked off (habit stats `due_today`), and its key "id\|YYYY-MM-DD" isn't in `fired` |
| `prune_fired(fired, today)` | Keeps only today's keys |

## 4. Features

### 7.9 Ask about an image (Windows app)

- **Where:** the image button next to the chat microphone, the sidebar ("Ask about an image") or Ctrl+K. Hidden in the Web app.
- **Backend:** `vision.py`.
  - `status()`: the four models with their registry sizes, digests, licences and estimated memory, plus which are installed.
  - `ask(image, question)`:
    - Checks the type by content (JPEG, PNG or WebP), allows up to 8 MB and limits the question to 1000 characters.
    - Uses the first installed model, or the chosen one.
    - Calls Ollama `/api/chat` with `images`, on this computer only, with a 300 s timeout. Stores nothing.
- **Models**, read from the Ollama registry on 2026-11-27:

  | Model | Size | Licence |
  |---|---|---|
  | moondream:1.8b | 1,738,451,197 B | Apache-2.0 |
  | granite3.2-vision:2b | 2,437,852,465 B | Apache-2.0 |
  | qwen2.5vl:3b | 3,200,627,168 B | Apache-2.0 |
  | gemma3:4b | 3,350,272,403 B | Gemma Terms of Use |
- **Routes:** `GET /vision/status`, `POST /vision/ask`.
- **Errors:** 422 for a bad image, 409 when no model is installed, 503 when Ollama is down or the model fails.
- **Download:** the existing `POST /setup/models/pull` with confirm=true.

### 7.9 Text from an image (Android)

- **Where:** More → "Text from an image".
- **Reading:** a picked JPEG, PNG or WebP goes through `DocumentReader.read` with the existing OCR permission dialog.
- **The text is editable.** You can then:
  - ask about it in chat (as an attachment, with the same consent rules);
  - save it as a note in the chat's project, the first project, or a new "Inbox";
  - add it to a research notebook (a "note" source);
  - copy it.
- The image isn't kept.

### 8.0 Voice-first mode (all platforms)

- **Windows/Web:**
  - `startVoiceFirst()` sets `voice.first` and turns the conversation on for the session. A banner says how to end it.
  - `deliverTranscript` sends each turn to `voiceFirstTurn`, which handles the stop phrases and the silence limit.
  - After each answer the app listens again even when Hands-free is off. The Hands-free setting itself is not changed.
- **Android:**
  - The "🎙 Voice-first" chip (Home) or the overview button calls `VoiceState.startFirst()`.
  - The app listens again after each answer even when auto-listen is off.
  - The stop phrases end it, and the overlay shows how.
- **Actions:** when a proposal, plan or suggestion check appears instead of an answer, Abhi says "Check the card on screen and tap Do it" and doesn't listen again. Actions are never confirmed by voice.

### 8.0 Multi-step plans (all platforms)

- **Order in chat:** fixed phrases first, then plans, then AI suggestions.
- **Every allowed step** is registered as an ordinary pending proposal with its own id (15 minutes). The card shows a checkbox per step.
- **"Do the selected steps"** applies the ticked steps one by one; each is logged and can be undone on its own. Unticked steps are declined.
- **Switched-off types** are shown without a checkbox.
- **Routes:** Windows `POST /actions/plan`; Web `local.plan`; Android `ActionsStore.plan`.

### 8.0 AI-suggested actions (all platforms)

- **When it runs:**
  - only for request-like messages that match no phrase or plan;
  - only with both permissions and at least one switched-on suggestable type.
- **Which model:**
  - Windows: the Ollama default model with `temperature 0`, JSON format, at most 160 tokens, and the online-provider check.
  - Web: the on-device model, only when it is already loaded (it never starts a download).
  - Android: `StudyAndroid.backgroundAi`, the phone's model, which refuses while another answer is being written.
- **While waiting:** Windows/Web show "Checking whether Abhi can do this…"; Android shows a dialog with "Skip, just answer".
- **When there is no suggestion:** the chat answers as usual.
- **Routes:** Windows `POST /actions/suggest`.

### 8.0 Abhi overview and monthly review (all platforms)

- **Read-only page:** Today (agenda, habits still due, focus today, reminders shown), the monthly review (highlights plus numbers compared with the 30 days before), goals, skills, research and Abhi actions. Each section has shortcuts, and a voice-first start button.
- **Routes:** Windows `GET /os/overview`, `GET /os/monthly`. Web: `os-ui.js` local. Android: `OverviewScreen`.

### 8.0 Habit reminders (all platforms)

- **Data:** an optional `remind` "HH:MM" on a habit, set in the new-habit form and on each habit card.
  - Windows: `PATCH /habits/{id}`, where `null` clears it.
  - Web: the local store.
  - Android: `HubStore`.
- **Android:**
  - `HabitReminders.schedule` (on app start and after each change) runs a unique 15-minute periodic WorkManager job while any active habit has a reminder.
  - `HabitReminderWorker` posts one notification per due habit and day. Tapping it opens Goals & habits.
  - Already-reminded keys are kept in the preferences `habit_reminders` (today only).
- **Windows/Web:** the page checks once a minute while it is open (`POST /os/reminders/check` or the local store) and shows a toast.

## 5. Storage

| Platform | New data |
|---|---|
| Windows | Habit field `remind`; `data/reminders.json` (`{"schema":1,"fired":[keys]}`, today only, no content) |
| Web | Habit field `remind`; `abhify.reminders.v1` |
| Android | Habit field `remind`; SharedPreferences `habit_reminders` |

No database schema changes, and nothing removed.

## 6. Tests

| Area | Tests |
|---|---|
| Shared cases | 73 (`os_harness.js` in three time zones, `OsCore80Test`, `test_os_80.py::test_os_cases`) |
| Windows | `test_os_80.py`: plans, suggestions (permission, local model only, strict, never memories, online default refused), reminders, overview read-only, vision |
| Web | `os_local_harness.js` (28 checks in three time zones), `test_os_js_80.py` (wiring, no external URLs) |
| Android | `Intel80Test`: plans, suggestions, reminder times, wiring, no camera, the same declared permissions |
| Sandbox | New step `personal_ai_os_80` |
| Browser E2E | `e2e80.py` (scratchpad): desktop and Web flows, including a real local-model suggestion |
