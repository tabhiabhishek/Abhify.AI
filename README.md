# Abhify.AI

**Your personal AI that runs on your own device: Windows, Android and the browser.**

### ▶️ [Try it in your browser: tabhiabhishek.github.io/Abhify.AI](https://tabhiabhishek.github.io/Abhify.AI/)

There's nothing to install. The AI runs inside your browser on your own device, and your data never leaves it. Use a recent Chrome or Edge with WebGPU. The first chat asks before a one-time model download (about 869 MB).

**Development (2026-12-30):** `10.5.0-dev.1` is a development build for the owner's review: 10.4.0 plus Study improvements on all three platforms. Make a course from your own notes or a file (the AI on your device drafts the outline; the notes are never sent online and never saved), practice questions that get harder or easier with your last answers, Study's earlier import copies shown with a Remove older copies button (nothing deleted automatically), Word, PowerPoint and Excel files in Knowledge on Windows, the Android "share memories online" switch retired (it changed nothing), and a plain message instead of a crash when Android data is too large for a Recovery Kit. `10.4.0` is the final 10.4 build: 10.4.0-dev.3 plus two fixes (a restored Recovery Kit's Key ID is remembered, so the next kit can reuse the same Recovery Key; on Android the whole row selects a Recovery Kit choice). `10.4.0-dev.3` was 10.4.0-dev.2 plus the Personal Recovery Kit on all three platforms. It saves an encrypted backup, a manifest, a printable recovery guide and an integrity report to a folder you choose, such as a USB drive. A Recovery Key is shown once and never stored, and the kit can be checked, and restored after a reinstall, without the internet (Windows: full restore after a safety copy; Android: adds; Web: keeps this browser's version unless you choose the kit's). Provider keys, phone pairings and the search index are never in the kit. `10.4.0-dev.2` was 10.4.0-dev.1 plus privacy and data-integrity fixes. Deleted memories and chats are removed from semantic search on disk; Ollama cloud models and an Ollama on another computer count as online and go through the AI Privacy Firewall; transcript and image text is never sent to an online model; Study Discover is checked and logged; the Android privacy texts say what is really sent; deleting a course clears its Due today items; and the Web app uses only the relevant memories and searches Hindi text. `10.4.0-dev.1` was 10.3.0-dev.1 plus UI/UX and accessibility on all three platforms: loading placeholders shaped like their content (none for a quick load), small switches that show at once and are undone with a message if saving fails (never deletes), Home that keeps its shape while it loads, offline, errors and empty screens that look different (with Try again), 24 px targets, keyboard focus on the page heading after switching pages, and no motion with reduced motion. `10.3.0-dev.1` was 10.2.0-dev.2 plus Assistant & Voice Intelligence on all three platforms: personal vocabulary (shown corrections, kept on the device), push-to-talk, Hinglish (experimental), a local voice benchmark with a clip recorder (real-speech dataset still missing), clarifying questions when a request is unclear, delete requests that only find and open the item, follow-ups shown to you before they go to an online model, and the best installed model for each task. `10.2.0-dev.2` was 10.2.0-dev.1 plus calmer Home and Study pages (no reloads or placeholders when you come back), fewer background checks, hardware checks that no longer hold up other pages, and a new Performance Center on all three platforms; all measurements stay on the device. `10.2.0-dev.1` was 10.1.0-dev.3 plus faster page switching on Windows and Web (a short 0.12 s fade) and a faster Windows start-up. `10.1.0-dev.3` was 10.1 Security and Recovery (encrypted backups and encrypted safety copies by default, safer phone pairing, HTTPS on the local network, security headers, every chat reachable on Windows) plus the stabilization fixes from the owner's physical test of dev.2: the 13 catalogue courses as separate Study courses, and the phone's assistant doing what typed and spoken commands ask. See CHANGELOG.

**Current state (2026-12-28):** `9.9.0` is built as a local release in `release/Abhify.AI-9.9.0` (not published) and **awaits the owner's check on the phone and the computer**. It adds **Multimodal 2.0**:
- text in images on Windows (Windows' own text recognition: photos, screenshots, scanned PDF pages) and Hindi text in images on the phone;
- "Share to Abhify" and Take a photo (through the camera app, no camera permission) on the phone;
- Transcripts on all three platforms (text and times only): save a transcription, add subtitle files, sections, search, export; video scenes on Windows; transcription on capable phones (on-device only);
- one knowledge search: transcripts, video scenes and image text in search, research notebooks and the Graph, each behind its own switch, with times in citations;
- Chart this: a table as a bar, line or pie chart on every platform.

See the [CHANGELOG](CHANGELOG.md) and `docs/ABHIFY_9_9_0_RELEASE_NOTES.md`. `9.8.0` (Learning & Career) is the latest validated release.

**Release `8.2.0`** is the stable baseline: validated by the owner on a real Android phone and Windows laptop (2026-12-02), tagged `v8.2.0` (see [Release status](#release-status) and the [8.2.0 stable baseline](ABHIFY_UPDATE_HISTORY.md)). It brings the Abhify logo look (logo blue and green, a particle-halo orb with the A-mark), a calmer Home with pinnable shortcuts, one name per thing, every page one tap away, "change the model" that opens the model picker, and a short first-run tour, on top of 8.0 (Abhi overview, voice-first mode, multi-step plans, AI-suggested actions, habit reminders, image questions). Next build: `9.0.0` stable (an instant model picker; voice that starts speaking while it writes and stops when you talk; a choice of a more accurate speech model on Windows; a compact layout on Android; a "What's new" card), built on `8.12.0` (a premium look and feel on every platform: Today as tiles, Settings in categories, accent colours, text size and layout, starred voices, a Jarvis-like voice, clear success/error notices), built on `8.11.1` (8.11.0 with the laptop fixes from physical validation: silent-microphone recovery and natural-voice downloads through the system proxy with an Import fallback; 8.11.0 = 8.10.0 plus files in Chat with automatic summaries, switching models by voice or text, interrupting Abhi by speaking, an offline Vosk wake word on Windows and weather answered from live data), Android passed the owner's phone validation; Windows awaits re-validation, together with `8.10.0` (tablet layout, calmer Home, microphone inside Chat, premium polish). It is one cumulative build of 8.2.1 (foundation) and 8.3–8.8: weekly progress and today's top 3, a learning path, Connections between your items, Routines (repeat an AI task on a schedule), transcripts of audio and video files (Windows), and speed by model with optional adaptive model choice. The previous public release was `7.2.1`; the 8.2.0 packages are development-signed (Android) and unsigned (Windows) and are not yet published on GitHub Releases.

<p align="center">
  <img src="docs/images/desktop-home-dark.png" alt="Abhify.AI home screen, desktop, dark theme" width="49%">
  <img src="docs/images/desktop-study-dark.png" alt="Abhify.AI Study screen, desktop, dark theme" width="49%">
</p>
<p align="center">
  <img src="docs/images/phone-home-light.png" alt="Abhify.AI home screen on a phone, light theme" width="24%">
  &nbsp;&nbsp;
  <img src="docs/images/phone-study-light.png" alt="Abhify.AI Study screen on a phone, light theme" width="24%">
</p>

Abhify.AI is a **local-first, privacy-first personal AI workspace**. It covers chat, voice, learning and interview preparation, a personal knowledge base, news, projects and tasks. AI runs on your own device by default. Online providers are optional, off by default and used only after you configure them.

## Features

- **AI assistant on your device.** It chats with local models: Ollama on Windows, llama.cpp on Android, WebLLM in the browser. Online providers (your own keys) are optional, and what is sent to them is filtered.
- **Voice.** Talk to it and have answers read aloud. It has microphone diagnostics that tell you clearly when no sound or no speech was detected.
- **Study.** Courses, lessons and quizzes, mock interviews, resume tailoring and progress reports. On Android it adds reminders, offline packs and a home-screen widget.
- **Knowledge base (RAG).** Upload documents or watch a folder, then ask questions. Answers come with sources, and everything stays in a local index.
- **Memory with consent.** It remembers only what you ask it to. Memory can be switched off globally or per project, and it is never sent to online providers.
- **Projects and Task Runner.** Project-scoped chats, documents and memory, plus multi-step tasks run by a local agent.
- **My skills, weekly report and saved jobs** (7.6, in development). One score per skill from your own practice, this week next to last week, and job descriptions with an application stage and a have/weak/missing skill match. Everything stays on the device.
- **Research notebooks** (7.7, in development). Pin sources from your own documents, chats, memories and lessons; the local AI drafts a short brief in which every claim must cite a source.
- **Abhi actions** (7.8, in development). Say "add goal …", "start focus 25 min" or "add event … tomorrow at 9am" and Abhi shows a preview to confirm; every action can be undone. Off until you allow it in the Privacy Center.
- **Today with Abhi, goals and habits** (7.5, in development). Home shows today's agenda, focus minutes, your nearest goals and today's habits. Goals have milestones; habits have daily check-ins and streaks. The briefing adds these sections, and the Web app gets its own briefing. Everything stays on the device.
- **Calendar and Focus Mode** (7.4, in development). Import `.ics` calendars with a preview, and run Pomodoro or custom focus sessions with daily and weekly totals. Everything stays on the device.
- **Search by meaning** (7.3.4, in development). Find chats, memories, lessons and notes by meaning, on your device only. It is off until you turn it on in the Privacy Center.
- **Live news and real-time answers.** News, web, weather and currency rates, with citation checks.
- **Phone companion (optional).** Pair a phone browser with the desktop over your LAN, using a token and invite-only membership.
- **Backups and safe upgrades.** One-click backups. The installer backs up your data before every upgrade and never deletes Ollama models or your files.

It ships as **three independent installations**. They share no runtime, no database and no automatic sync:

| Platform | What you get | AI runtime | Data stays in |
|---|---|---|---|
| **Windows desktop** | Full app: Assistant, Study, News, Knowledge, Projects, Task Runner, voice, backups, optional phone companion | Ollama (local); optional online providers | `%LOCALAPPDATA%\AbhifyAI` |
| **Android** | Native app: Assistant, Study (reminders, offline packs, widget), News, documents with OCR, workspace and to-dos, Career | llama.cpp on the phone; optional online providers | App-private storage |
| **Standalone Web** | Browser app: chat, memories, Study, voice | WebLLM on WebGPU (in the browser) | This browser only |

## Architecture

```mermaid
flowchart TB
  subgraph WIN["Windows desktop"]
    W1["App window (PWA UI)"] -->|127.0.0.1| W2["FastAPI backend"]
    W2 --> W3[("SQLite, Chroma, JSON stores, DPAPI secrets")]
    W2 --> W4["Ollama models, Whisper"]
  end
  subgraph AND["Android"]
    A1["Compose UI"] --> A2["Kotlin services"]
    A2 --> A3[("SQLite, app files, Keystore")]
    A2 --> A4["llama.cpp models, platform speech"]
  end
  subgraph WEB["Standalone Web"]
    B1["PWA UI (web mode)"] --> B2["In-browser services"]
    B2 --> B3[("localStorage, IndexedDB")]
    B2 --> B4["WebLLM (WebGPU)"]
  end
  CP["Online AI providers (optional, off by default)"]
  W2 -. "only when you pick a cloud model" .-> CP
  A2 -. "only when online AI is enabled" .-> CP
  PH["Paired phone browser (optional)"] -. "token, LAN opt-in" .-> W2
```

There is no connection between the three installations. Encrypted Google Drive portability exists in the code but is **hidden and not connected** in 8.2.0. Turning it on needs the owner's approval.

## Privacy model

- **Local by default.** Models, chats, memories, documents and study data live on the device.
- **Cloud prompts are filtered.** When you choose an online model, Abhify.AI sends it:
  - your question;
  - earlier replies from online models;
  - public live evidence (news, web, weather, FX).

  Memories, documents, local records, your name and local-model history are never sent. A question about your own records is answered locally, and no provider is called.
- **Memory needs your consent.** Memories are saved only when you ask ("remember that…") or, on Android, approve a suggestion. The memory switch, per-project memory and Study's per-course personal context all respect each other.

```mermaid
flowchart LR
  S["You say 'remember…'"] --> M[("Memory")]
  M --> Q{"Memory switch on?"}
  Q -- no --> X["Not used anywhere"]
  Q -- yes --> P{"Project chat?"}
  P -- "project memory off" --> X
  P -- "no project / allowed" --> U["Used in local answers, with labels"]
  U -. "never" .-> C["Online providers"]
```

## Local knowledge (RAG)

```mermaid
flowchart LR
  D["Your documents (upload / watched folder)"] --> I["Local index (Chroma + local embeddings; Android: BM25 + vectors)"]
  Q["Question about documents"] --> R["Retrieve top excerpts"]
  I --> R
  R --> F{"Project chat?"}
  F -- yes --> P["Only this project's documents"]
  F -- no --> A["All documents"]
  P --> L["Local model answer + sources"]
  A --> L
```

Deleting an upload removes it from search and moves the original to a Trash folder, which is purged after 7 days.

## Personal AI Brain: status

| Piece | Status in 8.2.0 |
|---|---|
| Intent and focus detection, live evidence with citation checks | Implemented |
| Memory with switches, project scope, Study personal context (opt-in) | Implemented |
| Cloud-prompt filtering | Implemented (7.2.1) |
| Android memory review queue | Implemented |
| Unified consent (Privacy Center: what Chat, Study and AI tasks may use; deny by default; grant/revoke audit log) | Implemented (7.3) |
| Memory review on Windows and Web, semantic and unified local search | Implemented (7.3.3–7.3.4) |

## Install

**Public availability:**
- **Web** is public. Use it at [tabhiabhishek.github.io/Abhify.AI](https://tabhiabhishek.github.io/Abhify.AI/), or host it yourself with `Abhify.AI-8.2.0-Web.zip` from [Releases](../../releases).
- **The Windows and Android packages are not published.** They stay private until production code signing is in place.

The steps below are for the owner's private builds.

**Windows:**
- Run `Abhify.AI-8.2.0-Setup.exe`. It installs per user, without admin rights.
- The setup wizard checks your hardware, then offers to install Ollama and a recommended model. Every download is confirmed first.
- Portable alternative: unzip `Abhify.AI-8.2.0-Portable.zip` and run `Start Abhify.AI.vbs`.

**Android:**
- Install `Abhify.AI-8.2.0-debug.apk` (sideload).
- To upgrade, install over the existing app. Do **not** uninstall first.

**Web (self-hosting):** serve the contents of `Abhify.AI-8.2.0-Web.zip` (the release folder's `web/standalone/`) over HTTPS or localhost. It is `frontend/` with `abhify-platform=web` and needs no backend. The first chat asks before downloading a model.

```mermaid
flowchart LR
  A["Run installer"] --> B{"Already installed?"}
  B -- no --> C["Install program files"] --> G["Start + setup wizard"]
  B -- yes --> D["Stop app, back up user data"] --> E["Stop stray Abhify processes"]
  E --> F{"Old files removable?"}
  F -- yes --> C
  F -- no --> H["Ask: Retry or stop without changes"]
```

Upgrades never touch your data, which is backed up first. Ollama models are never removed.

Full steps: [docs/INSTALL.md](docs/INSTALL.md).

## Build from source

| Target | Command |
|---|---|
| Backend | Python 3.11. In `backend/`, run `python -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt`, then `.venv\Scripts\python -m uvicorn main:app` |
| Windows package | `python packaging/windows/build.py` (output in `dist/windows/<version>/`) |
| Android | JDK 17. In `android/`, run `gradlew --offline testDebugUnitTest lintDebug assembleDebug` |
| Tests | `backend\.venv\Scripts\python -m pytest backend/tests -q`. Node.js 22 is needed for the JS harnesses |

## Release status

| Item | State |
|---|---|
| Automated tests | Backend, JS harnesses, Android unit tests and lint, Web screenshot sweep, Windows Sandbox install and upgrade. Results: [8.2.0 stable release completion report](ABHIFY_UPDATE_HISTORY.md) (7.2.1: [final release report](ABHIFY_UPDATE_HISTORY.md)) |
| Physical validation | **8.2.0: passed** (owner-reported, 2026-12-02, Android phone and Windows laptop). 7.2.1: passed (owner-reported, 2026-11-26) |
| Signing | Android: development certificate. Windows: unsigned. See [signing guide](ABHIFY_UPDATE_HISTORY.md) |
| Baseline | **8.2.0 is the mandatory development baseline** ([rules](ABHIFY_UPDATE_HISTORY.md)). Next: [post-8.2.0 roadmap](ABHIFY_UPDATE_HISTORY.md) (proposal only) |

## Documentation

- **[Complete documentation](docs/ABHIFY_AI_COMPLETE_DOCUMENTATION.md)**: the canonical reference. It covers architecture, every feature with its status, data locations, database, the full API route list, security, backup, configuration, testing, limitations and the roadmap.
- [Changelog](CHANGELOG.md)
- [Post-8.2.0 roadmap](ABHIFY_UPDATE_HISTORY.md): proposed 8.3–8.8 milestones (not implemented).
- [Earlier roadmap](ABHIFY_UPDATE_HISTORY.md): the 7.3–7.6 plan (history).
- [Documentation index](docs/README.md): every document in `docs/`.
- Roadmap specs: [7.3](ABHIFY_UPDATE_HISTORY.md), [7.4](ABHIFY_UPDATE_HISTORY.md), [7.5](ABHIFY_UPDATE_HISTORY.md), [7.6](ABHIFY_UPDATE_HISTORY.md).

## License

No license has been specified yet (there is no LICENSE file). All rights are reserved by the owner until one is chosen. Third-party components keep their own licences: llama.cpp (MIT), Qwen2.5 (Apache-2.0), Material Icons (Apache-2.0), Inter (OFL), WebLLM (Apache-2.0), Mermaid (MIT).
