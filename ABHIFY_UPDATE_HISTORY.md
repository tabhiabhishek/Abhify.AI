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
| `release/Abhify.AI-9.0.0/` | The validated 9.0.0 release (APK, installer, portable, Web) with `android/`, `windows/` and `web/SHA256SUMS.txt`, `manifests/release-manifest.json` and `docs/`. The only release folder kept; there is no older rollback copy |
| `CHANGELOG.md` | Every change, version by version |
| `README.md` | Install and overview |
| `docs/` | Only what the build, installer and tests use: install guides, signing, release process, updates, OAuth setup, privacy matrix, the API reference and specs |

To verify a download, run `Get-FileHash <file>` in PowerShell and compare it with the matching `SHA256SUMS.txt`.

---

## 5. What comes next
- **Git:** the 9.0.0 work is not committed yet (your choice: commit after a few more versions and enhancements). Nothing is on GitHub beyond 8.2.0.
- **Next version 9.0.1 or later** (no more reuse of 9.0.0). Candidates are listed in the recommendations of 2026-12-14: measured phone-model numbers, protection against the app being closed while a model loads, GPU for large models, the "All models" view on Windows and Web, and production signing before wider sharing.
- **Git commit, push, tag and GitHub release** only on your word (publish flow).
