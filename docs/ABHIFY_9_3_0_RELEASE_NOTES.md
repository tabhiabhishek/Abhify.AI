# Abhify.AI 9.3.0: release notes

**Released:** 2026-12-18, as a local release in `release/Abhify.AI-9.3.0` (not published).
**Version:** `9.3.0`, Android versionCode `9030099`.
**Previous release:** `9.0.0` (validated by the owner on 2026-12-14).

9.3.0 is the final release of the work built after 9.0.0. It was built and tested in steps: 9.1.0-dev.1, then 9.2.0-dev.1 to dev.9. The owner validated 9.2.0-dev.9 on the phone and the desktop. 9.3.0 adds a few fixes to that build (see [What changed after 9.2.0-dev.9](#what-changed-after-920-dev9)). It is waiting for the owner's own check.

**Rules kept:**
- Android, Windows and Web stay independent apps; nothing syncs by itself.
- Personal data stays on the device.
- The AI Privacy Firewall checks everything that could go online.

**Install details:**
- Same Android package (`ai.abhify.android`) and signing key as 9.0.0. Installing over 9.0.0 or any 9.2 build keeps your chats, memories and settings.
- No database schema change. Chat messages may now have the status values `stopped` and `no_answer`, in the column that already exists.
- **Permissions:** 10. 9.0.0 had 9; the new one is `FOREGROUND_SERVICE_MICROPHONE`, owner-approved, used only while the optional background "Hey Abhi" is on.
- No new dependencies.

---

## Android

### Adaptive AI: the right model for the question
- Each question is sorted into a kind: general, reasoning, coding, documents, summaries, research, Hindi and other languages (Devanagari or Hinglish), translation… Windows uses the same rules.
- When another installed model is better at that kind of question, Abhi **suggests** it with one tap. It never switches by itself.
- **Model Hub:**
  - Model cards list the parameters, the largest context, a memory estimate and the publisher's stated strengths.
  - **Benchmark** and **Compare** measure speed on your phone, with battery temperature and Android's thermal status. Results from an emulator are labelled as such.
- **Safer starts:**
  - A model that stops the app while starting is noticed the next time the app opens.
  - A failed model switch keeps the previous working model.

### Switching phone models by name
- Say or type "switch to qwen 1.5b", "use the 0.5b model" or "change to gemma". The name is checked against the models installed on this phone:
  - **Several match:** Abhi asks which one.
  - **Not installed:** Abhi says so, with the download size.
  - **The switch fails:** Abhi says so in the chat.
- "Switch to the fastest / best model" picks the smallest / largest installed model. When it's already in use, Abhi says "Already using the best installed model (…)" and nothing reloads; Auto mode stays Auto.

### Cloud help for current information (optional, off by default)
- Turn it on in Settings → AI providers. It applies when:
  - a question needs current information the phone can't look up, or
  - the phone's model fails, gives nothing, only declines, or only repeats the question.
- Abhi then asks **"Ask <provider>?"** and shows exactly what would be sent. Only that one message goes, and only after the AI Privacy Firewall checks it again right before sending.
- Your next message is answered on the phone again.
- With cloud help off, Abhi suggests a larger model that is already installed ("switch to qwen 1.5b"). Nothing is switched, downloaded or sent by itself.

### Conversation reliability
- **Stop:**
  - Stopping keeps the partial answer, marked "Stopped: partial answer (you stopped it)."
  - Stopping before the first word shows "Stopped before answering."
  - Either way the chat is free again within 3 seconds, and the reply stays after you reopen the chat.
- **Clean history for the model:** stopped, failed, empty and repeat-only answers stay visible but aren't given back to the model as earlier answers. The same goes for a question left without an answer. Small models used to refuse the next question in that situation.
- **Answers that only repeat your question** are recognised. The check is deliberately strict: Hindi, Hinglish and English are covered, and translations, quotes, code, short answers and clarifying questions never count. Such answers are marked "No answer: the model only repeated your question."
- **Honest status:** Home, the orb's spoken label and the opening screen all say the same thing:
  - "No AI model yet"
  - "Downloading an AI model"
  - "Starting the phone model"
  - "Ready · the phone model starts on your first question"
  - "Ready"
  - "Needs attention: the phone model couldn't start"

### Music: your own music apps by voice or text
- **Commands:**
  - "play Kesariya on YouTube", "play songs by Arijit Singh", "kesariya gaana chalao"
  - "pause", "next", "previous", "resume", "what's playing"
  - "volume up / down", "mute", "set the volume to 40%", "awaaz badhao"
- Apps are understood by their full name, including speech-recognition spellings: YouTube, YouTube ReVanced, InterTune, YouTube Music, Spotify, JioSaavn, the phone's Music app…
- **Without Notification access**, next, previous, pause and play still work, sent like a headset button to the app that's playing (no permission needed). Abhify can't see the song then, so the reply says the command was sent, not that the track changed.
- **With Notification access** (optional), Abhify shows what's playing and the artwork, confirms results, and controls only the apps you allow one by one (Allow / Deny / Revoke).
  - It never reads, saves or sends your notifications.
  - On Android 13+ with an app installed from a file, turning it on takes two steps:
    1. App info → ⋮ → Allow restricted settings.
    2. Turn on "Abhify music control" in Notification access.
- **Privacy:** song names go only to the music app you named. Nothing about your music is saved or sent to an AI.

### "Hey Abhi" while other apps are open (optional, off by default)
- Turn it on in Settings → Assistant & voice → **Also listen in other apps**. It needs the offline wake word.
- A notification shows whenever it listens. Speech stays on the phone.

### Personal Knowledge Graph
- Abhi overview → **Connections** shows how your notes, projects, goals and documents link up.
- Links Abhify found itself are labelled apart from links you made. You can confirm, hide or link items yourself.
- The graph is built on the phone and never sent anywhere. It isn't used as chat context.

### Storage & data
- Settings → App → Storage & data (also under More) shows what Abhify keeps on the phone, measured file by file.
- **Where the space goes:** the AI models usually use most of it, and the page shows which installed model isn't in use and what removing it frees.
- Cleanups ask first.
- You can start an encrypted backup to your own Google Drive; nothing uploads by itself.

### Look and feel
- **Compact Settings:** one sideways row of categories, folding parts, one-row choices, and "Jump to" where a category is long.
- Tidier Tasks, Search, History, Sync, Privacy and Model Hub pages.
- Fades on sideways-scrolling rows; sizes and dates stay on one line.
- The optimized Android package is about 29 MB (the debug package about 86 MB stays as a fallback).
- **What's new in 9.3** card on Home after the update.

## Windows and Web
- **Private search:** Online search is set to **Ask every time** on new installs. Before searching, it shows where the search goes and the exact words. You can also choose Automatic or Local only.
  - **The AI Privacy Firewall checks every search**, including the AI's own search tool, guest chats, News and weather/exchange-rate lookups.
  - The search library's providers are named honestly.
  - Research answers stay on the computer unless you agree otherwise.
- **Adaptive AI:** with "Pick the best model for each question" on (off by default), Hindi, coding and reasoning questions go to a measured, fast-enough model with that strength. Model Hub shows measured speeds.
- **Knowledge graph:** `GET /graph`, `GET /graph/items`, `POST /graph/corrections`. These are local to this computer.
- **What's new in 9.3** card; better badge contrast; toast width on phones (Web).
- **Tests** never touch your real data folder.

## What changed after 9.2.0-dev.9
- **Stop:** the chat is always freed. The emulator showed the chat stuck on "Thinking" after Stop; a 3-second watchdog now finishes the answer, saved once.
- **Stopped replies are kept:** the first 9.3.0 build showed them but didn't save them when the 3-second watchdog finished the answer (emulator). 9.3.0 was rebuilt with the fix; the first build is kept unchanged in `release/_superseded/Abhify.AI-9.3.0-build1`.
- **No crash after an early Stop:** the second 9.3.0 build crashed on the emulator (debug APK) when Stop came before the first word. The part of the app that writes an answer was one piece too large for Android's interpreter in the debug build; it is now split in two, with no change in behaviour. The optimized APK was never affected. The second build is kept unchanged in `release/_superseded/Abhify.AI-9.3.0-build2`.
- **History:** a question left without an answer is no longer given to the model with the next question.
- **Best model:** "switch to the best model" in Auto mode says "Already using…" and stays in Auto.
- **Status:** no "Ready" on the opening and welcome screens before a model is installed.
- **Music:** next, previous, pause and play work without Notification access (the owner's phone kept asking for "Allow restricted settings").
- **What's new:** the card is now for 9.3 and lists models by name and cloud help.

## Testing
- Each build was checked with automated tests:
  - backend: pytest;
  - Android: unit tests, lint and screen tests;
  - packages: an APK check of package, signing certificate and permissions;
  - Windows Sandbox: a fresh install and an upgrade from 9.0.0;
  - Web: offline/update and layout checks.
- Every step checked that the real data folder was unchanged.
- An emulator (Android 15 x86_64) re-tested each build. The owner validated 9.2.0-dev.9 on the phone and the desktop.
- 9.3.0's own results and package checksums are in `ABHIFY_9_2_X_RELEASE_READINESS.md` (section "9.3.0") and `manifests/release-manifest.json`.
