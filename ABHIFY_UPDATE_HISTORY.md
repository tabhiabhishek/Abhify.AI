# Abhify.AI: complete update history and current state

**Current version: 9.0.0 stable** · Android, Windows and Web, each independent (no shared runtime, no sync).
- **Released build:** `release/Abhify.AI-9.0.0` (built 2026-12-07, **validated by you on the phone and laptop, 2026-12-14**). Earlier 9.0.0 builds were deleted at your request; the code is not committed yet.
This one report replaces the separate version reports that used to be in `docs/`; they are kept in Git history. The full
detail of every change is in `CHANGELOG.md`, and the technical reference is `docs/ABHIFY_AI_COMPLETE_DOCUMENTATION.md`.

---

## 1. What Abhify.AI 9.0 is today

**A personal AI assistant ("Abhi") that runs on your own devices first:**
- **Windows:** local models through Ollama.
- **Android:** llama.cpp on the phone.
- **Web:** WebLLM in the browser.

Online AI is optional and protected by the AI Privacy Firewall.

### Privacy and online AI
- **AI Privacy Firewall** (all platforms, always on):
  - Only your current message, Abhi's generic instructions and public live results can ever leave a device. Your name, earlier messages, memories, documents, files, projects and profile never do.
  - Checks are deterministic (no AI decides).
  - Anything personal or unclear keeps the whole request local.
  - A central gateway on each platform: approved destinations only, plus a pass bound to the exact text.
  - Settings → Privacy & data → AI Privacy Firewall shows a local activity log (never content) and "Test Privacy Firewall" (48 synthetic checks).
- **Hybrid AI router** (Windows and Android):
  - **Ask before sending online:** on by default. The provider and the reason are shown first.
  - **Switching:** if a provider doesn't answer, the other connected ones are tried (OpenRouter, Groq, Gemini…), and then the local model. A setting, on by default.
  - **Daily request limit:** optional, no cap by default.
  - **OpenRouter online search:** off by default. It is charged even on free models, so it needs your confirmation.
- **Web app:** no online AI providers, because a browser can't keep an API key secret. Every request the page makes goes through a gateway.
- **Keys:** Windows DPAPI, Android Keystore, never stored in the browser.

### Models
- **Windows:**
  - **Discover models:** search, filters, and recommendations for this computer with reasons (best overall, fastest, coding, reasoning, Hindi and other languages, low memory).
  - **Search online:** Hugging Face GGUF models, labelled as community uploads.
  - **Settings tip** when a better model for this computer is available.
  - **Instant model picker.**
  - **Memory:** models are released when no window is open.
- **Android:**
  - Qwen2.5 1.5B / 0.5B, validated on phones.
  - **New:** Qwen3.5 4B, Gemma 4 E2B and Phi-4-mini. You choose them; they aren't recommended automatically until measured on a phone.
  - Gemma 4 has its own chat format, and Qwen3.5's reasoning is hidden.
  - The model is unloaded after 3 minutes in the background.
- **Web:** Qwen2.5 1.5B and Llama 3.2 1B, plus Qwen2.5 3B and Llama 3.2 3B for devices that report 8 GB of memory or more. You pick in Settings.

### Voice (Windows)
- **Speaks while it writes.**
- **Interrupt while it thinks, writes or speaks.** Your first words are kept.
- **Speech models:**
  - Standard;
  - More accurate (better with Hindi, accents and names; offered when Hindi is heard);
  - Most accurate.
- **Browser speech recognition** only after an explicit question.
- **Wake word**, natural voices, Bluetooth microphone recovery.

### Everyday use
- Files in Chat with summaries (local only).
- Model switching by voice or text.
- Weather from live data.
- Documents indexed in the background with progress (16 MB files work).
- Study, projects, tasks, goals and habits, routines, research, transcripts.

### Look and feel
- An opening that covers start-up: full on the first launch, shorter afterwards.
- Settings in categories, accent colours, compact layout and text size.
- Today tiles (Android), and a What's new card after each update.

---

## 2. Version history (newest first)

| Version | Date | Highlights |
|---|---|---|
| **9.3.0 (final)** | 2026-12-18 | The 9.1/9.2 work released (owner decision: named 9.3.0, code 9030099), after the owner validated 9.2.0-dev.9 on the phone and desktop. Since 9.0.0: Adaptive AI, music control, knowledge graph, background "Hey Abhi", Storage & data, models by name, cloud help, conversation reliability (R1–R5). New in 9.3.0: Stop always frees the chat (3 s watchdog), unanswered questions left out of the model's history, "already using" in Auto, no "Ready" before a model, music next/previous/pause/play without Notification access (media button), stopped replies saved even when the watchdog ends the answer, no crash after an early Stop (the answer code split so the debug build's interpreter handles it). Rebuilt twice; earlier builds kept in `release/_superseded/Abhify.AI-9.3.0-build1` and `-build2`. Same package and key; 10 permissions; no schema change. Built in `release/Abhify.AI-9.3.0`. **Automated, simulated, Sandbox and screen tests; owner validation of 9.3.0 pending** |
| **9.2.0-dev.9 (development candidate)** | 2026-12-18 | Conversation reliability R1–R5 from the dev.8 emulator run (Android): Home orb label = Home status ("No AI model yet"); answers that only repeat the question recognised (cloud help asks with the exact message and a firewall recheck, else a larger installed model is suggested); stopped/failed/empty/repeat-only answers kept visible but out of the model's history; Stop keeps the partial answer or "Stopped before answering."; "Already using the best installed model". No new permissions; no schema change. Built in `release/Abhify.AI-9.2.0-dev.9`. **Automated, simulated, Sandbox and screen tests only; not validated on devices** |
| **9.2.0-dev.8 (development candidate)** | 2026-12-16 | Owner decisions 2026-12-16 (Android): switch to a phone model by name ("switch to qwen 1.5b"; fastest/best among installed); cloud help for current information, off by default and asked each time (one public question to your provider, then back to the phone); Storage & data "Where the space goes" with a manual encrypted Drive backup link. Emulator fixes: Saved prompts / Storage preview crash, a silent model pick during an answer, memory choice on a new install, "No AI model yet" on Home, a page-marker instruction small models repeated, wording, download notification rate. No new permissions; database unchanged. Built in `release/Abhify.AI-9.2.0-dev.8`. **Automated, simulated, Sandbox and screen tests only; not validated on devices** |
| **9.2.0-dev.7 (development candidate)** | 2026-12-16 | UI regression fixes of dev.6 (owner ok 2026-12-16): sideways rows fade at the edge instead of looking cut off, the Text size bar fits, Storage sizes and Privacy dates stay on one line, the Web/desktop notice uses the full width on phones (web cache `ui920.5`). No new features or permissions; database unchanged. Built in `release/Abhify.AI-9.2.0-dev.7`. **Automated, simulated, Sandbox and screen tests only; not validated on devices** |
| **9.2.0-dev.6 (development candidate)** | 2026-12-16 | Android Settings → App → Storage & data: sizes measured file by file by type (models, database, saved files, index, cache, exports, logs, not classified) beside Android's own figures; separate previewed cleanups (temporary cache only, unfinished downloads, search indexes, logs, selected exports, one model at a time; the model in use is protected), each measured again afterwards; saved content is never cleaned. Optimized APK (R8, arm64, ~29 MB) as the main candidate, debug APK as fallback. Release scripts moved to `packaging/release/`. Splash unchanged. UI audit of every page, owner-approved 2026-12-16. Android Settings: categories in one row at the top, two-line help with More, choices in one bar or row, Wake word and Conversation fold to one line, crash report in App → Diagnostics, Home switches only in Appearance, one Document processing card. Tasks, Search, History, Sync, Privacy and Models tidied. Windows/Web: readable What's new badge in dark mode, shorter AI location labels (web cache `ui920.4`). No new permissions (10); database unchanged. Built in `release/Abhify.AI-9.2.0-dev.6`. **Automated, simulated, Sandbox and screen tests only; not validated on devices** |
| **9.2.0-dev.5 (development candidate)** | 2026-12-16 | Android, owner-approved 2026-12-16: optional "Hey Abhi" while other apps are open (off by default; foreground service with a "listening" notification and Stop; on-phone Vosk only; stops at 15% battery; music, song requests and volume run directly, other questions become a notification that opens Abhify); "play <song> on <app>" (the words go only to that app); volume by voice. **One new permission: `FOREGROUND_SERVICE_MICROPHONE`** (10 in the APK). Windows/Web unchanged apart from the version. Built in `release/Abhify.AI-9.2.0-dev.5`. **Automated, simulated, Sandbox and screen tests only; not validated on devices** |
| **9.2.0-dev.4 (development candidate)** | 2026-12-16 | Android music fixes from the owner's dev.3 screenshots: "Hai Abhi" and similar greetings understood; speech-recognition spellings of YouTube ReVanced ("revengeance", "vance") and InterTune ("OuterTune") found; "open music app and play some music" opens the Music player. What's new card for 9.2 on Home (Android, Windows, Web). No new permission. Built in `release/Abhify.AI-9.2.0-dev.4`. **Automated, simulated, Sandbox and screen tests only; not validated on devices** |
| **9.2.0-dev.3 (development candidate)** | 2026-12-15 | Android music: apps open and are controlled by their full name (YouTube ReVanced, InterTune, JioSaavn, the Music player…), "resume playing", clearer help when music access is off, Music diagnostics. Windows: online search setting (Ask every time / Automatic / Local only), every search through the AI Privacy Firewall, the DuckDuckGo library's services named and checked, research kept on the local model, lookup time shown; SearXNG not included. No new permission. Built in `release/Abhify.AI-9.2.0-dev.3`. **Automated, simulated, Sandbox and screen tests only; not validated on devices** |
| **9.2.0-dev.2 (development candidate)** | 2026-12-15 | Fixes from the 9.2.0 audit: music control understands natural requests ("hey Abhi, can you open YouTube and play some music"), knows the YouTube app, and asks a named, allowed app to start playing, saying "Playing" only when it sees it; Settings "Jump to" row and "Open Music settings"; backend tests can no longer write into the real data folder. No new permission. Built in `release/Abhify.AI-9.2.0-dev.2`. **Automated, simulated, Sandbox and screen tests only; not validated on devices** |
| **9.2.0-dev.1 (development candidate)** | 2026-12-15 | Phase 2 completed (crash-during-start guard, benchmark temperature and emulator label, CPU vs GPU on the same workload, Windows measured speeds) and Phase 3, the personal knowledge graph (recorded links apart from labelled suggestions, search, filters, related-to, map, your corrections; Windows, Web and Android). Includes everything in 9.1.0-dev.1 | Built in `release/Abhify.AI-9.2.0-dev.1`. **Automated, simulated and screen tests only; not validated on devices** |
| **9.1.0-dev.1 (development candidate)** | 2026-12-14 | Adaptive AI: task categories (Windows + Android, shared cases), one-tap better-model suggestion on the phone, strength-aware pick on Windows, failed-switch rollback, richer benchmark + model comparison; Android music control of approved apps through media sessions (no new uses-permission). Built in `release/Abhify.AI-9.1.0-dev.1`. **Automated tests only; not validated on devices** |
| **9.0.0 (released)** | 2026-12-07 | Android: before a model starts, the previous model and the app's helpers are unloaded, with one retry and a named alternative; Model Hub tabs (Chat models, All models with Free memory now, In use); Settings → AI & answers regrouped. Windows/Web unchanged. **Validated by you on the phone and laptop (2026-12-14)** |
| 9.0.0 (final candidate 2, removed) | 2026-12-07 | Android: Qwen3.5 4B, Gemma 4 E2B and Phi-4-mini start on 8 GB phones (fairer memory check: the memory-mapped file no longer has to fit in "free" memory; memory-saving mode for large models; context 1024 for new large installs); "AI models" is now the phone **Model Hub**, with the list first and a button on each card. Windows/Web unchanged. Included in the released build |
| 9.0.0 (final candidate, removed) | 2026-12-07 | UI audit fixes on all platforms (every page at phone and desktop widths, dark and light): Android AI providers and AI models layout, all Settings categories visible, Privacy Firewall card, wrapping choice rows; Windows/Web phone bottom bar, chat hint, Settings search and tabs, provider checkboxes, model filters, dropdowns; default projects created once. Included in the released build |
| 9.0.0 (updated, removed) | 2026-12-04 | Ask before online, provider switching then local, optional daily limit (no cap by default), OpenRouter search (charged, opt-in), online model discovery (Windows), new phone models, more Web models, better-model tip in Settings, What's new refreshed. **Checked by you on the phone and laptop** |
| 9.0.0 (first, removed) | 2026-12-04 | AI Privacy Firewall on all platforms; strict online payload (current message only); Model Hub Discover; instant picker; two-way voice; speech model choice; opening while loading; memory release; background indexing; compact layout (Android); What's new card. **Validated on the owner's phone and laptop** |
| 8.12.0 | 2026-12-03 | Premium look: Today tiles, settings categories, accent colours, notices, starred voices, Jarvis-like UK voice, brand opening "Think. Learn. Create. Achieve." |
| 8.11.1 | 2026-12-03 | Laptop fixes: silent Bluetooth microphone recovery, voice downloads through the proxy + Import |
| 8.11.0 | 2026-12-03 | Files in Chat, model switching by voice/text, barge-in, Vosk wake word (Windows), weather from data |
| 8.10.0 | 2026-12-03 | Smaller fast build, tablet rail, compact Home, microphone in Chat |
| 8.9.0 | 2026-12-02 | Natural voices on request, Friend mode, app guide, online fallback (opt-in), check-ins |
| 8.8.0–8.8.1 | 2026-12-02 | Weekly progress and Top 3, learning path, Connections, Routines, transcripts (Windows), speed by model, adaptive AI; fixes and a living look |
| 8.2.0–8.2.1 | 2026-12-01/02 | Stable baseline: one name per thing, calmer Home, every page one tap away; foundation work |
| 8.1.0–8.1.1 | 2026-12-01 | The Abhify logo look; calmer chat; "change the model" opens the picker |
| 8.0.0 | 2026-11-27 | Multimodal (image questions) and Personal AI OS (Abhi overview, voice-first mode, plans, suggested actions) |
| 7.8 / 7.5 / 7.4 | 2026-11-26/27 | Learning & career, knowledge & research, Abhi actions; Intelligence Hub; memory, semantic search, calendar, Focus |
| 7.3.x | 2026-11-26 | Privacy Center with unified consent; privacy hardening |
| 7.2.1 | 2026-11-25 | Final stable release of the 7.x line (Study for courses and interviews; privacy patch) |
| 7.1.0 | 2026-11-20/23 | Voice, cloud providers (bring your own key), assistant identity, wake phrase |
| 7.0.x | 2026-11-18/19 | "Synapse" redesign, in-chat model switching, Model Library, hardware-aware model setup, citation integrity |
| 2.0.0-dev | 2026-10/11 | Milestone 2: knowledge, packaging, signing-ready pipeline, membership, on-device AI on phones |
| 1.0.0 | baseline | AI Tech Pulse (Git tag `v1.0.0`) |

---

## 3. Tests and validation

### 9.2.0-dev.3 (`release/Abhify.AI-9.2.0-dev.3`, 2026-12-15): development candidate, automated, simulated, Sandbox and screen tests only
| Check | Result |
|---|---|
| Backend (pytest) | **1,381 passed, 0 failed**, 3 skipped; the real data folder byte-identical before and after |
| Android unit tests | **786 passed, 0 failed**, 4 skipped; music 35/35 (12 new, from the owner's ADB report) |
| Android screen tests | **5/5** (run alone), 100 screenshots |
| Android lint and APK | No lint errors. APK rebuilt from scratch: `ai.abhify.android` 9.2.0-dev.3 / 9020003, certificate `1d2d1fdb…6246f`, the same 9 permissions; manifest identical to dev.2 except the version; zip-aligned |
| Windows Sandbox | Fresh install **34/34**; upgrade from the validated 9.0.0 **42/42** |
| Web | An installed 9.2.0-dev.2 copy updated to `abhify-v9.2.0-dev.3+ui920.2`, served the new page, opens offline, contacts only its own address, no errors |
| Previous releases | 9.0.0, 9.1.0-dev.1, 9.2.0-dev.1, 9.2.0-dev.2: every checksum verifies |
| Physical phone, laptop | **Not done** |

### 9.2.0-dev.2 (`release/Abhify.AI-9.2.0-dev.2`, 2026-12-15): development candidate, automated, simulated, Sandbox and screen tests only
| Check | Result |
|---|---|
| Backend (pytest) | **1,327 passed, 0 failed**, 3 skipped. Run with no `ABHIFY_DATA_DIR`: the real data folder was byte-identical before and after |
| Android unit tests | **774 passed, 0 failed**, 4 skipped; music 23/23 |
| Android screen tests | **5/5** when run alone. In the first, long sequential run 1 `ScreensTest` failure; details lost to the clean build that followed (OBS-1) |
| Android lint and APK | No lint errors. APK rebuilt from scratch: `ai.abhify.android` 9.2.0-dev.2 / 9020002, the same 9 permissions and certificate `1d2d1fdb…6246f`; the manifest only adds the YouTube visibility entry |
| Windows Sandbox | Fresh install **34/34**; upgrade from the validated 9.0.0 **42/42** |
| Web | See `docs/ABHIFY_9_2_X_PLATFORM_TEST_REPORT.md` |
| Previous releases | 9.0.0, 9.1.0-dev.1, 9.2.0-dev.1: every checksum verifies |
| Physical phone, laptop | **Not done** |

### 9.2.0-dev.1 (`release/Abhify.AI-9.2.0-dev.1`, 2026-12-15): development candidate, automated, simulated and screen tests only
| Check | Result |
|---|---|
| Backend (pytest) | **1,325 passed, 0 failed**, 3 skipped (2 need a live Ollama, 1 an old dev.2 installer). One test that reads the Windows build folder failed while the installer build was rewriting that folder; it passed when rerun after the build |
| Android unit tests | **766 passed, 0 failed** (4 skipped as before), including the shared knowledge-graph cases, the graph on a simulated phone (recorded links, corrections, deleted items, privacy switch) and the Phase 2 guard and benchmark tests |
| Android screen tests | Every page (each route and Settings category, dark and light, 360 dp) and the knowledge-graph explorer (list and map) render without errors |
| Android lint and APK | No lint errors. APK rebuilt from scratch: `ai.abhify.android` 9.2.0-dev.1 / 9020001, the same 9 permissions and development certificate `1d2d1fdb…6246f` as 9.0.0 and 9.1.0-dev.1 (installs over both); zip-aligned |
| Same rules on all platforms | Knowledge graph: the Web (21/21) and Android match the Python reference (`graph_cases.json`) |
| Windows Sandbox, fresh install | **34/34** |
| Windows Sandbox, upgrade from the validated 9.0.0 | **42/42**: 9.0.0 → 9.2.0-dev.1; memories, conversation, setting, goal, event, document and project kept |
| Web | An installed 9.1.0-dev.1 copy updated to `abhify-v9.2.0-dev.1+ui920.1` and the old cache was removed. It opens offline with no horizontal overflow and contacts only its own address. The knowledge-graph explorer works in Chrome (hidden links carried over, confirm, map, related-to; no overflow at 390 px; no errors) |
| Physical phone, laptop | **Not done** |

### 9.1.0-dev.1 (`release/Abhify.AI-9.1.0-dev.1`, 2026-12-14): development candidate, automated and simulated tests only
| Check | Result |
|---|---|
| Backend (pytest) | **1,317 passed, 0 failed**, 3 skipped (2 need a live Ollama, 1 an old dev.2 installer) |
| Android unit tests | **755 passed, 0 failed** (4 skipped as before): 6 Adaptive AI and 15 music-control tests (simulated media sessions) |
| Android lint and APK | No lint errors. APK rebuilt from scratch: `ai.abhify.android` 9.1.0-dev.1 / 9010001, the same 9 permissions and development certificate `1d2d1fdb…6246f` as 9.0.0 (installs over it); zip-aligned |
| Windows Sandbox, fresh install | **34/34**. A first attempt pointed the harness at the release folder, which the sandbox doesn't map; the installer never ran. Rerun with the byte-identical installer from `dist\windows\9.1.0-dev.1-b` |
| Windows Sandbox, upgrade from the validated 9.0.0 | **42/42**: 9.0.0 → 9.1.0-dev.1; memories, conversation, setting, goal, event, document and project kept |
| Web | An installed 9.0.0 copy updated to `abhify-v9.1.0-dev.1+ui910.1`, and the old cache was removed. It opens offline with no horizontal overflow and contacts only its own address. Network check: every outside request blocked, no secret in requests or logs, self-test 48/48 |
| Privacy, Windows network check | Only the public question reached the fake provider; email, phone, address, password, health and uncertain questions sent nothing; no earlier question or memory was sent |
| Physical phone, real music apps, laptop | **Not done.** See the checklist in the release report |

| Package (`release/Abhify.AI-9.1.0-dev.1`) | SHA-256 |
|---|---|
| Android APK (85.7 MB, development-signed) | `131c6736e3f8734e2b6674b7965748616b8465858cf205599f26dd150b142990` |
| Windows installer (128.8 MB, not Authenticode-signed) | `75c0e706831887a3e05717f94caf0166089795fab5a8035312409e6e7463e5c8` |
| Windows portable zip | `82b337af7c089b6d090fa8f5921e052b033230e7e903fe45433760c548ef3604` |
| Web standalone | 63 files, in `web/SHA256SUMS.txt` |

### 9.0.0 released build (`release/Abhify.AI-9.0.0`, built 2026-12-07): **validated by you on the phone and laptop** (2026-12-14)
This is the build earlier called final candidate 3. It contains everything from the 2026-12-04 updated build, the UI audit fixes, the large-model memory work and the phone Model Hub. The intermediate 9.0.0 builds were deleted at your request on 2026-12-14; their results are summarised here.

| Check | Result |
|---|---|
| Physical validation | **Done by you** on the phone (Redmi K50i) and the laptop: install over the earlier 9.0.0 with data kept, the Model Hub, the large phone models and the pages |
| Backend (pytest) | **1,311 passed, 0 failed** (3 skipped). One run under heavy load had a wake-word download test time out (it waits at most 4 s); it passed alone and in the full run on an idle machine |
| Android unit tests | **734 tests, 0 failures**, including: the default-project concurrency tests; `ModelMemory90Test` (your phone's numbers start Qwen3.5 4B, Gemma 4 E2B and Phi-4-mini, 600 MB free still blocks, make-room order, one retry, the wake model is never released while listening, every model listed, Free memory now) |
| Android lint and build | No lint errors (warnings: style hints and newer-library notices) |
| Android APK identity | `ai.abhify.android`, versionCode 9000099, the same 9 permissions and development certificate `1d2d1fdb…6246f` as every earlier 9.0.0 build; phone database schema 17 |
| Android screens | Every page and each Settings category, Model Hub tabs included, rendered at 360 dp, dark and light, reviewed by eye |
| Windows Sandbox | Fresh install **34/34**. Upgrade from both earlier 9.0.0 builds **42/42** each: memories, conversation, setting, goal, calendar event, document and project kept |
| Web | 27 pages at 390 px and 1280 px, dark and light (108 views): no overflow, clipped text or console errors. An installed copy updated from `ui900.0` to `ui900.1` and removed the old cache. Works offline. Only its own address was contacted |
| Privacy | Windows and Web network checks: only public questions reached a provider; personal and uncertain questions, earlier messages and memories never left; no secret in requests or logs. Self-test 48/48 on both. Provider switching, then the local model: every attempt passes the privacy gateway |

| Package (`release/Abhify.AI-9.0.0`) | SHA-256 |
|---|---|
| Android APK (85.5 MB, development-signed) | `ffd6b2ae97d9b264190bfbe79cada8cbe6ddb4ce286b3e8563bbc641175c40e5` |
| Windows installer (128.8 MB, not Authenticode-signed) | `252f63343cc0a1588e852d66850f47718e9b36d063f4859f6adc34974ef5bb96` |
| Windows portable zip (220.2 MB) | `a7e96a93ed5360dcf26ac4eaa9d0e2a930b27790a15b1e9bc88db592a89487c2` |
| Web standalone | 63 files, each listed in `web/SHA256SUMS.txt` |

## 4. Important files (keep these)

| File | What it is |
|---|---|
| `abhify-debug-signing-key.keystore` (root) and `C:\Users\Administrator\.android\debug.keystore` | Android signing keys. Never delete or replace them: a different key means the app can't update in place |
| `release/Abhify.AI-9.2.0-dev.1/` | Development candidate (Phase 2 Adaptive AI + Phase 3 knowledge graph, with everything in 9.1.0-dev.1). Not device-validated |
| `D:\Abhify_Backups\2026-12-15-phase2-9.1.0\` | The uncommitted Phase 2 work as a patch and new-files archive, before Phase 3 started |
| `release/Abhify.AI-9.1.0-dev.1/` | Development candidate (Adaptive AI, Android music control). Not device-validated |
| `D:\Abhify_Backups\2026-12-14-validated-9.0.0\` | Verified copy of the 9.0.0 release, a Git bundle of every branch, and the uncommitted 9.1 work (patch + new files) |
| `release/Abhify.AI-9.0.0/` | The validated 9.0.0 release (APK, installer, portable, Web) with `android/`, `windows/` and `web/SHA256SUMS.txt`, `manifests/release-manifest.json` and `docs/`. The only release folder kept; there is no older rollback copy |
| `CHANGELOG.md` | Every change, version by version |
| `README.md` | Install and overview |
| `docs/` | Only what the build, installer and tests use: install guides, signing, release process, updates, OAuth setup, privacy matrix, the API reference and specs |

To verify a download, run `Get-FileHash <file>` in PowerShell and compare it with the matching `SHA256SUMS.txt`.

---

## 5. What comes next
- **Git:** the 9.0.0 work is not committed yet (your choice: commit after a few more versions and enhancements). Nothing is on GitHub beyond 8.2.0.
- **9.1.0 in development** on branch `dev/9.1.0` (Adaptive AI + music control): automated tests pass (backend 1,315; Android 753); needs a build approval, then checks on your phone with real music apps.
- **Next version 9.0.1 or later** (no more reuse of 9.0.0). Candidates are listed in the recommendations of 2026-12-14: measured phone-model numbers, protection against the app being closed while a model loads, GPU for large models, the "All models" view on Windows and Web, and production signing before wider sharing.
- **Git commit, push, tag and GitHub release** only on your word (publish flow).
