# Abhify.AI 8.8.0: release report and physical validation checklist

**Build date:** 2026-12-02 · **Base:** 8.2.0 stable baseline (tag `v8.2.0`) + 8.2.1 foundation · **Status:** built and tested on the build PC; **not yet validated on a physical device**.

8.8.0 is one cumulative build of 8.3 → 8.8, added one version at a time. Every change is additive: no screen, feature or name was removed. Database schemas (Windows 7, Android 17) and Android permissions (the same 9 as 8.2.0) are unchanged. New data lives in new files.

## What is new, by platform

| Version | Feature | Windows | Web | Android |
|---|---|---|---|---|
| 8.3 | **This week** (Abhi overview) and **Top 3 today** (Today with Abhi) | ✓ | ✓ | ✓ |
| 8.4 | **Your learning path** (My skills): next steps from saved jobs and weak skills, with reasons | ✓ | ✓ | ✓ |
| 8.5 | **Connections** (Abhi overview): related chats, notes, lessons, research, projects and documents, with the reason for each link | ✓ | ✓ | ✓ |
| 8.6 | **Routines**: repeat a finished AI task on a schedule while the app is open | ✓ | n/a (no AI tasks) | ✓ (foreground only) |
| 8.7 | **Transcribe audio or video** (Knowledge page) and better short voice turns | ✓ | n/a | unchanged (no Whisper on the phone) |
| 8.8 | **Speed by model**, measured on your device | ✓ (Performance) | n/a | ✓ (AI models) |
| 8.8 | **Adaptive AI** (Settings, both **off** by default): pick the best model per question; size the context to the model | ✓ | n/a | n/a |

## Tests run on the build PC

| Check | Result |
|---|---|
| Backend + JS harnesses (`pytest`, isolated data folder) | **1187 passed, 0 failed**, 3 skipped (packaging staging; recreated by the Windows build) |
| Android unit tests (`testDebugUnitTest --rerun`) | **687 passed, 0 failed**, 4 skipped |
| Android lint | 0 errors (133 warnings, 17 hints) |
| Android screen tests (`-Pscreens`) | 16 screens rendered (8 tabs × dark/light) |
| Shared rules: same cases in Python, JS and Kotlin | weekly, priorities, learning path, connections, routine schedules, speed |
| Live check of the new Windows/Web screens (headless Chrome, 1440×900 and 390×844, dark and light) | no horizontal overflow on any of 36 views, no JS errors, no external requests; both Adaptive switches start off |
| APK | versionCode 8080099 / versionName 8.8.0; the same 9 permissions and 3 activities as 8.2.0; the same development certificate (`1d2d1fdb…`), so it installs over 8.2.x and keeps your data |

## Physical validation checklist (for the owner)

Install over your current 8.2.0 on each device; your data should stay. Tick each line.

**Android phone (APK)**
- [ ] Installs over 8.2.0 without uninstalling; chats, memories and settings are still there.
- [ ] Home → Today with Abhi: **Top 3** chips. Add up to three, tick one, and reopen the app: it is still ticked. A fourth item is refused.
- [ ] Abhi overview → **This week** shows this week's numbers with "(+N)" against last week.
- [ ] Abhi overview → **Connections** → Find connections. With a few chats or notes on the same topic, links appear with "Both mention …". Tapping an item opens it.
- [ ] My skills → **Your learning path** lists next steps with reasons (needs some skills or saved jobs).
- [ ] AI tasks: open a finished task → **Repeat** → set a time 2–3 minutes ahead → Save. Keep the app open: the routine starts and a new task appears. Pause, Run now and Delete work. Deleting keeps the tasks.
- [ ] AI models: after a few on-device answers, **Speed on this phone** appears under the model in use.
- [ ] Earlier features still work: chat (on-device and online), voice/Talk, Study, documents, memory, habit reminders, backups.

**Windows laptop (installer or portable)**
- [ ] The installer upgrades 8.2.0 in place; the backup note appears on the first start.
- [ ] Home: **Top 3 today** (Edit, tick, a new day starts empty).
- [ ] Abhi overview: **This week** and **Connections** (also projects and documents).
- [ ] Skills & jobs → My skills: **Your learning path**; "Open Study" works.
- [ ] AI tasks: finished task → **Repeat as routine** → weekdays and time → it runs at that time while the app is open. Pause, Run now, Delete, and the ↗ last run all work.
- [ ] Knowledge → **Transcribe audio or video**: try an mp3/m4a and an mp4. You should get a transcript with timestamps; check Ask Abhi about it, Download .md and Save to Knowledge (asks first). Without the speech model, a clear "install the speech model" message appears.
- [ ] Voice: a few short replies ("yes", "next") stay in your language.
- [ ] Performance: **Speed by model** fills after a few answers; Reset clears it.
- [ ] Settings → **Adaptive AI**: both switches start **off**. Turn on "Pick the best model…" with 2+ models installed. After each model has answered twice, a short question shows "⚡ Quick question: … is the fastest model measured here".
- [ ] Ctrl+K: "Transcribe audio or video", "Routines …" and "Connections …" open the right pages.
- [ ] Earlier features still work: chat, models, knowledge folder, projects, calendar, focus, goals & habits, research, actions, vision, backups.

**Web (standalone)**
- [ ] Top 3, This week, Connections and the learning path work with browser-only data; nothing calls a server.
- [ ] Routines, transcripts and the Adaptive AI settings are **not shown** (they need the Windows app).

## Not done / needs your decision

- **Commit, tag and push** of 8.2.1 + 8.3–8.8: waiting for your approval (and a GitHub sign-in; the account is signed out).
- **Full video understanding** (looking at frames) and **new large models** were not added; both need your approval for downloads.
- The APK is development-signed and the Windows installer is not Authenticode-signed, as in all earlier builds.
