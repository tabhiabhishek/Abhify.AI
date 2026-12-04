# Abhify.AI conversational intelligence (8.11.0): assessment, work done and results

**Date:** 2026-12-03 · **Baseline:** 8.10.0 (built; awaiting physical validation) · **Result:** 8.11.0 built; **not validated on a physical device**; no Git operation done (waiting for the owner).

Part A (sections 1–4) is the Phase 0 assessment as written before any change. Part B (sections 5–12) is the final report.

Each finding below was checked in the code. Where something exists only partly, that is said.

## 1. What already exists

| Brief item | Windows | Web (standalone) | Android | Notes |
|---|---|---|---|---|
| Streaming answers, Stop, Regenerate | ✓ | ✓ (WebLLM) | ✓ | Android repaints at most every 60 ms (8.9) |
| Thinking indicator | ✓ dots (spoken to screen readers) | ✓ | ✓ animated dots (8.10) | |
| Interrupt by **tap** while speaking | ✓ (tap mic or orb) | ✓ | ✓ (tap the core) | `startListening` stops the reader; Android `VoiceState.interrupt()` |
| Interrupt by **voice** (barge-in) | ✗ | ✗ | ✗ | The Windows/Web microphone already requests browser echo cancellation; nothing listens while Abhi speaks |
| Weather in Chat | ✓ Open-Meteo, on by default, city only | ✗ (no backend; the browser model has no tools) | ✓ Open-Meteo, on by default | **No code path opens a website for weather.** Windows: `realtime.py`; Android: `intel/Realtime.kt`. Without a city, it asks or uses the saved place. |
| News / web search / FX in Chat | ✓ (news, DuckDuckGo web search; FX off by default) | ✗ | news ✓, FX ✓ (off), **no general web search** | Android web search needed an approved provider (Brave/Tavily) in 6.2 |
| Switch model by voice/text | ✓ local Ollama models only (`model_switch.py`) | ✓ picker | "which model" answer + picker (`ModelSwitchIntent`) | No "switch to Groq/Gemini/OpenRouter" by text yet |
| Claude / OpenAI | only via **OpenRouter** or a **custom OpenAI-compatible server** | ✗ | only via **OpenRouter** | No native Anthropic or OpenAI provider exists |
| Online fallback | ✓ opt-in (8.9) | ✗ | ✓ opt-in (8.9) | |
| Wake word | ✓ opt-in, Windows built-in recogniser (SAPI, English) | ✗ (browsers can't listen in the background) | ✓ opt-in, Vosk, foreground only | Tested in 7.1: SAPI did **not** recognise "Abhify", "Abhi" or "Aira"; "Hey Nova" works |
| Files in Chat with auto-summary | ✗ ("Add file" goes to Knowledge) | ✗ | partly (pick documents as context) | Parsing: Windows PDF/TXT/MD; Android PDF/DOCX/images (OCR); no XLSX/PPTX/CSV |

## 2. Likely causes of the reported problems

- **"Abhi keeps talking after I start speaking"**: only a tap interrupts; nothing listens during speech (no barge-in).
- **"Voice only after TTS finishes"**: by design today: the microphone opens again after the answer is spoken (voice-first mode).
- **"Weather opens a website"**: not from app code (see above). Possible causes:
  - the Web app has no live data, so its browser model may suggest a site;
  - a small local model writing "check weather.com" when live data was off or failed;
  - an online provider answering without the live block.
  The platform is needed to confirm.
- **"Wrong model switching"**:
  - Windows text commands cover local models only;
  - asking for "Claude" or "OpenAI" can't match anything installed, so it's treated as an ordinary message;
  - online models are switched only in the picker.
- **"Wake name doesn't work"**: the Windows recogniser can't reliably hear non-English names like "Abhi".

## 3. Proposed plan (additive, no new permissions)

| Phase | Work | Platforms | Needs a decision? |
|---|---|---|---|
| 1 Speed | Measure time to first token, first audio, speech-to-text and TTS on this PC (Ollama) and the emulator; only change what the numbers show | all | no |
| 2 Barge-in | Windows/Web: while Abhi speaks, listen with browser echo cancellation plus a voice-activity check; speech stops playback and starts a new turn with the context kept. Android: the same with `AcousticEchoCanceler` and the existing microphone permission, foreground only | all | **yes (Q3)** |
| 3 Live info | Make every "current" question answer inside Chat with sources. Web app: an honest "needs the Windows or Android app" note. Android: general web search needs a provider | Windows, Android | **yes (Q1)** |
| 4 Model switching | "Switch to Groq / Gemini / OpenRouter / my local model / the fastest model / for this question only" by text or voice, checked against what is actually configured, with a truthful confirmation | Windows, Android | **yes (Q2)** |
| 5 Wake word | A custom name works best with a recogniser that handles arbitrary words | Windows, Android | **yes (Q4)** |
| 6 Files in Chat | 📎 in the composer: PDF, DOCX, TXT, MD, CSV, **XLSX, PPTX** (read with the built-in zip/XML readers, no new libraries), automatic summary, follow-up questions, page/slide/sheet references, temporary files removed, nothing saved without asking | Windows, Android | **yes (Q5)** |

## 4. Questions for the owner

1. **Weather**: on which platform did a weather question open a website, and what did you ask?
2. **Claude / OpenAI**:
   - (a) through OpenRouter (already supported; these models are paid there, so they're used only if you allow paid models), or
   - (b) add direct Anthropic and OpenAI providers with your own keys (new integrations, paid APIs).
3. **Barge-in**: may the microphone stay open while Abhi speaks, during voice conversations only, with echo cancellation? There is a visible "listening" state and no recording is kept. No new permission is needed.
4. **Wake name "Hey Abhi"**:
   - Android: try it with the existing Vosk model;
   - Windows: either keep the built-in recogniser with an English-sounding phrase, or add Vosk to Windows (the `vosk` Python package plus the same ~40 MB English model, downloaded on request).
5. **Files**: OK to support XLSX, PPTX and CSV with the built-in readers, and **not** old binary `.doc` (unsafe to parse without a large library)?

---

# Part B: final report (8.11.0)

## 5. Owner decisions applied

| Question | Answer | What was done |
|---|---|---|
| Weather opening a website | seen on the Android phone | A weather-only question is now answered by the app itself from the Open-Meteo data, on Android and Windows; the model is not asked and no link is written |
| Claude / OpenAI | only providers I have | Recognised by name; used only when a connected provider (OpenRouter, custom server) offers such a model; otherwise Abhi says it isn't set up and keeps the current model |
| Barge-in | yes, all platforms | Windows, Web and Android |
| Wake word | add Vosk on Windows | Downloaded on request with SHA-256 checks; one test download made into a temp folder (both checksums matched) |
| Old `.doc` | not supported | Refused with "save it as .docx" |
| APK | ship the original full-size APK | Full APK (arm64 + x86_64); the optimized build type stays in the project, unused |

## 6. What changed, per feature

### 6.1 Model switching by text or voice (Windows, Android)
- Commands:
  - "switch to Groq/Gemini/OpenRouter/my server";
  - "use … for this question: …" (one answer only); "use … for the next question"; "use … for this conversation";
  - "switch to Groq and explain …" (switch, then answer);
  - "back to my local/default model";
  - "use the fastest model" (measured speeds, Adaptive AI); "use the best model" (largest installed).
- Checked before switching: the online-providers switch in the Privacy Center, the provider being configured and healthy, Ollama reachable and the model installed. A failure answers "I couldn't switch: (reason). Still using (model)." Nothing is claimed that didn't happen.
- Shared rule: `backend/model_switch.parse_provider` → `tests/data/switch_cases.json` → Android `chat/ModelSwitchIntent.parseRoute` (parity test).
- **Fix found by the latency run:** "back to my local model" chose the first installed model when the default was saved without `:latest`.

### 6.2 Files in Chat
- **Windows app:** a paperclip button and drag-and-drop in Chat; `backend/chat_files.py`.
  - Formats: PDF (pypdf), DOCX/XLSX/PPTX (zip and XML, standard library), TXT/MD/CSV.
  - References: `p. 3`, `§ Heading`, `Sheet!A1:D60`, `slide 4`, `lines 1-80`.
  - Limits: 25 MB, 600 pages, 4,000 zip members and 150 MB unpacked (zip bomb). XML entities are refused; encrypted and scanned PDFs are explained.
  - Long files: parts are chosen by word overlap with the question within a 14,000-character budget, kept in document order. The prompt marks the text as **untrusted data**.
  - With files attached: no web tools for that turn and no online fallback; an online model is refused with an explanation.
  - Lifetime: `<data>/cache/chat_files/` for 24 hours. Removed with the file chip, with the conversation, or at the next start. Not added to Knowledge or memory.
  - UI: a chip per file (reading spinner, ready with kind and parts, or the error reason), with Cancel (stops the upload), Retry and Remove.
  - An automatic summary request uses the brief's sections. Reopening a conversation brings back its files.
- **Android:** the existing attachment was extended, not replaced.
  - New formats: XLSX (`[Sheet: …]` with cell references) and PPTX (`[Slide N]`); `.doc` is refused.
  - Several files at once (up to 5, joined with `=== name ===` headers), Retry after an error, and an automatic summary after reading.
  - The "untrusted data" sentence is added for attachments only, so the pinned prompt fixtures stay unchanged.
  - The existing consent question before a file goes online is unchanged.
- **Web (standalone, no backend):** not available (the button is hidden); the browser model has no file reader. The app guide says so.

### 6.3 Voice interruption (barge-in)
- Shared rule: `tests/make_barge_cases.py` → `barge_cases.json` → `frontend/voice-core.js` and Android `voice/BargeIn.kt`.
  - The first 300 ms learn the background level (room and any leaked echo), capped at 0.08.
  - Speech means a level of at least max(0.02, 3× background) held for 300 ms; dips up to 120 ms are allowed.
  - In the cases, a cough, silence and leaked echo never trigger.
- **Windows/Web:**
  - While Abhi reads an answer in a voice conversation, the microphone opens with the browser's echo cancellation, noise suppression and auto gain.
  - On detection: the reader stops (pending parts and natural-voice requests are cancelled), "interrupted" shows, and Abhi listens. The chat thread is unchanged.
  - States shown: idle, listening, processing, speaking (the chip says "Speaking · talk to interrupt") and interrupted.
  - Setting: Settings → Voice → "Interrupt by speaking" (on by default).
- **Android:**
  - While speech plays in the conversation panel, `BargeWatcher` reads the microphone with `VOICE_COMMUNICATION`, plus `AcousticEchoCanceler` when the phone has one.
  - On detection it calls the existing `interrupt()`, the same path as tapping the core: the stream is cancelled, generation stops and Abhi listens.
  - It uses the existing RECORD_AUDIO permission and works in the foreground only. The microphone is released before listening starts.
  - It uses the existing "Allow interrupting" setting, whose text now says talking works.
- Only the sound level is computed; no audio is kept anywhere.

### 6.4 Wake word with Vosk (Windows)
- `backend/wake_vosk.py`, downloaded on request:
  - the Vosk 0.3.45 Windows package from PyPI (13,997,596 bytes, SHA-256 `6994ddc6…7c10ac`); only its 4 DLLs are kept, none of its Python code;
  - `vosk-model-small-en-us-0.15` (41,205,931 bytes, SHA-256 `30f26242…942498`), the same file as Android.
- Checksums are checked before unpacking, with a zip-slip guard. Files are replaced only after everything checks out, and Remove is available.
- Recognition goes through libvosk's C API (ctypes) with a grammar of the wake phrases plus `[unk]`.
- Audio: the visible window streams 16 kHz mono PCM over a local WebSocket (`/voice/wake/stream`, loopback only, same origin) while the engine says "listening". It stops:
  - when the window is hidden;
  - while Abhi listens or speaks;
  - after a detection (a 90 s pause until the interaction ends);
  - when paused from the chip, or turned off.
- After an update it waits for a new confirmation (existing rule). The built-in Windows recognizer is unchanged and remains the default.
- **Finding:** the small English model has no "abhi" or "abhify", so a name grammar can never match them.
  - New rule on Windows and Android (shared cases `wakeforms_cases.json`): unknown words are replaced by known sound-alike spellings.
    - "abhi" → "abby", "abbie", "abi";
    - "abhify" → "abby fi", "abby fai", "abby fy".
  - The detection still reports the real name.
  - Android checks the vocabulary through JNA (`vosk_model_find_word`; the Java binding lacks it). If that lookup fails, it behaves exactly as before.

### 6.5 Weather (verified, not rebuilt)
- Already in place from earlier in this cycle: weather-only questions are answered by `weather_core` (Python) / `WeatherCore.kt` from Open-Meteo.
  - The answer covers now, today, tomorrow and this evening's rain chance (hourly, 5–10 pm), with the attribution.
  - No link, and the model is never asked. Shared cases: 17.
- Verified now (new test). None of these asks the model or writes a link:
  - no network → "I couldn't get the weather right now … won't guess";
  - no city → asks for the city and says the app never reads the device location;
  - an unknown place → an honest answer.
- Checking the original complaint on the owner's Android phone: **not done** (it needs the phone).

### 6.6 Platform independence
- No shared backend or sync was added.
- Windows features run on the local backend.
- Android runs on the phone: no network for files or barge-in, and the Vosk model download is the existing Android one.
- The standalone Web app gets barge-in only; files and the Vosk wake word are hidden there.

## 7. Latency (this computer, qwen2.5 on Ollama, isolated data folder)

| Measurement | Before (8.10 behaviour) | After (8.11) | Notes |
|---|---|---|---|
| Time to first token, ordinary question (warm model) | 74 ms | 74 ms | Median of 3; total 1.3–1.4 s |
| Weather question: first text | 66–71 ms (model) | 29–32 ms (app) | |
| Weather question: complete answer | 2.1–2.5 s | 58–61 ms | 8.10 path re-created by turning the app answer off. The model also **misread the evening rain chance (said 10%; the data said up to 45%)** |
| Model switch by text (local target) | 1,454 / 868 / 873 ms | 679 / 352 / 363 ms | Three commands; the gain comes from the Ollama address fix below |
| Ollama connection from a new client | 2,237 ms (`localhost`) | 183 ms (`127.0.0.1`) | Windows tries IPv6 `::1` first, but Ollama listens on IPv4. Default address changed; a custom `OLLAMA_BASE_URL` is respected |
| TTS cancellation on barge-in (browser) | no barge-in | 1–5 ms | From detection to the reader stopped |
| Barge-in detection after speech starts | – | 300 ms by rule | Plus one 50 ms frame |
| Vosk wake word: CPU per 100 ms of audio | – | about 2–3 ms | 36–82 ms per 2.4–3.8 s clip |
| Vosk model load | – | 9.9 s cold, 0.4 s warm | Loaded when the stream starts |
| Wake detection in the browser test | – | 4.3 s from turning it on | Includes the model load and 1.5 s of silence before the phrase in the test file |
| Document reading (save + parts) | – (no files in Chat on Windows) | PDF, 60 pages: 37–45 ms · DOCX, 400 paragraphs: 6–7 ms · XLSX, 2,000 rows: 13–15 ms · PPTX, 40 slides, and TXT, 1 MB: a few ms | Choosing parts for a question: 6–16 ms |
| Speech recognition (Whisper) and first natural-voice audio | – | not re-measured | Unchanged in 8.11; the isolated test folder has no Whisper or Piper model |

A note on the test harness: the latency script stalled when it was started as a plain script, because the scratch folder came first on the import path. Started through a wrapper, it completed every time. This was a harness problem, not an app problem.

## 8. Tests (kept separate)

| Kind | Result |
|---|---|
| **Automated, backend** (pytest; isolated data folder; Node harnesses for the Web rules) | Final full run: 1,236 passed (section 11). New tests: `test_chat_files_811` (16), `test_switch_811` (4), `test_barge_811` (3), `test_wake_vosk_811` (5), weather failures (1), app-guide cases (+4 questions) |
| **Automated, Android** (JVM unit tests, lint, assemble) | **709 tests, 0 failures, 4 skipped; lint clean.** New: `Files811Test` (5), `Barge811Test` (2), `WakeForms811Test` (2), plus `Switch811Test` and `Weather811Test` from earlier in 8.11 |
| **Real engine, Windows (scripted)** | Vosk with the verified downloads. Detected: "Hey Nova", "Hello Nova, what is the weather", "Hey Abhi" (as "hey abby"). Rejected: "What is the weather today", "I went to the store yesterday", "Hey there", "Have a baby", "I have an appointment". The voices were synthesized by the Windows voice, not a person |
| **Browser** (headless Chrome, fake microphone from a synthesized WAV, local backend, real Ollama) | The Vosk wake word detected "Hey Abhify" and voice input started. A DOCX attached through the paperclip input showed the chip "DOCX · 1 part"; the summary request carried the file id, and the local model summarised it ("Rent is 1200 per month"). Barge-in fired: the watcher started, the voice stopped in 1–5 ms, and the phase went from interrupted to listening. No page errors |
| **Emulator** (BlueStacks) | See section 11 |
| **Windows Sandbox** | See section 11 |
| **Physical devices** | **Not done.** Still needed: barge-in with a real speaker and microphone (echo), "Hey Abhi" spoken by a person on Windows and Android, files from the phone's storage, and the weather question on the owner's phone |

## 9. Safeguards kept
- No commit, tag, push, merge, publish or deployment.
- No database schema change. No new Android permission (RECORD_AUDIO already existed).
- No paid API, no telemetry, no Google Drive activation, no sync, no signing-key change.
- The only downloads were the two Vosk files: owner-approved, checksum-verified, into a temp folder for the test. In the app they download only when the owner presses Download.
- Attached files are never sent online by the Windows app. Android keeps its per-file consent.
- Previous releases are untouched; 8.11.0 gets new folders.

## 10. Known limits and follow-ups
- Barge-in sensitivity is a fixed rule (3× the background, 300 ms). Loud speakers without hardware echo cancellation may need a higher factor; tune it after physical tests.
- The Vosk small model is English. Hindi names work only through English sound-alikes; a Hindi wake model would be a separate, larger download.
- Scanned PDFs in Chat on Windows aren't read (no OCR on Windows); Android Documents has OCR.
- Model listing still makes several Ollama calls (300–700 ms); caching it is a possible follow-up.
- The large files (`app.js`, `AppViewModel.kt`) were not split (postponed by the owner).

## 11. Final regression and release

| Check | Result |
|---|---|
| Backend full suite (pytest, isolated data folder) | **1,236 passed, 0 failed, 3 skipped** |
| Android unit tests + lint + assemble | **709 tests, 0 failures, 4 skipped; lint clean**; APK 8.11.0 / 8110099, arm64 + x86_64, 85.3 MB |
| Browser (headless Chrome) | wake word, files in Chat, barge-in: all passed, no page errors (section 8) |
| Windows Sandbox, upgrade from 8.2.0 | **42/42** (8.2.0 → 8.11.0 in 37 s; memories, conversations, settings, goals, events and documents preserved) |
| Windows Sandbox, fresh install | **34/34** |
| Emulator (BlueStacks) | **not done for 8.11.0**: after an `adb reboot` (it had been up 23 h and was unstable before) the emulator stayed offline to ADB; it needs a restart of BlueStacks by the owner |
| Physical devices | **not done** (owner) |

Release folder `release/Abhify.AI-8.11.0` (new; 8.10.0 and earlier untouched, their checksums still verify):

| Artifact | Size | SHA-256 |
|---|---|---|
| `android/Abhify.AI-8.11.0-debug.apk` (full-size, development-signed) | 85,253,147 bytes | `ec46cf879c67d33a94a969d239440f188bab0067b46a0e817621cd7c37a41645` |
| `windows/installer/Abhify.AI-8.11.0-Setup.exe` (not Authenticode-signed) | 128,595,916 bytes | `7ce69c503950f6a39730471e7828c1c579673e1e3d3ff29115edce57ddfe1aad` |
| `windows/portable/Abhify.AI-8.11.0-Portable.zip` | 15,535 files | `82cbc7e8fe712fb0acc1bdf023df402ee4a1c491e355af629a4113b5b75c7553` |
| `web/standalone/` (no backend) | 59 files | per-file sums in `web/SHA256SUMS.txt` |

All checksum files verify (Android 1/1, Windows 15,537/15,537).

## 12. Git

Nothing was committed, tagged, pushed, merged, published or deployed. Branch `release/7.0.0` at `b523113`, with all 8.2.1–8.11.0 work uncommitted. The next steps need the owner:
1. Physical validation of 8.10.0 and 8.11.0.
2. Explicit approval for the Git operations.
