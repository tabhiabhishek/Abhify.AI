# Abhify.AI 9.9: Multimodal 2.0, implementation plan

**Status:** **APPROVED by the owner on 2026-12-23 ("approve as recommended")**: every decision D1–D12 as recommended in section 11. Work happens on the local branch `dev/9.9.0` from `a99304f` (9.8.0 final). Each dev step is committed locally only with the owner's OK.
**Progress:** dev.1 committed locally (`5c7acc9`, owner's OK, 2026-12-23):
- the shared media rules `media_core.py` / `media-core.js` / `media/MediaCore.kt`, pinned by 138 shared cases;
- on Windows, the image models' fit for this computer and one recommendation, the question choosing the installed image model, the disk check knowing their real sizes, and the Model Hub labelling qwen2.5vl and moondream as image models.

**dev.5 committed locally (owner's standing OK, 2026-12-28):** Chart this on all three platforms (CSV, Excel, pasted tables, text read from images), the phone Speed check's text-in-images timing, the Sandbox transcripts step. Next: the 9.9.0 build, its measurements and readiness document.

**dev.4 committed locally (owner's standing OK, 2026-12-28):** transcripts, video scenes and image text in search (Windows, Android, Web), research notebooks and the Knowledge Graph (Windows), each behind its own switch (D11); times in citations and the citation check.

**dev.3 committed locally (owner's standing OK, 2026-12-28):** Transcripts on Windows, the Web and the phone (switch `media.transcripts.local`, D7); transcription on capable phones (D8 revised: on-device recognizer, Android 13+, auto-detected); video scenes on Windows (D9); the speech language choice on Windows and the Web.

**dev.2 committed locally (`9325de0`, owner's OK, 2026-12-23):**
- Windows: OCR with Windows' own text recognition (pywinrt, D2) for images (Read the text, paste or drop, save to Knowledge or a notebook) and for scanned PDF pages in Knowledge, Chat attachments and watched folders, behind the new switch `media.ocr.local`.
- Phone: Share to Abhify, Hindi text in images (ML Kit Devanagari, D4) and Take a photo through the camera app (D5).
- **Moved to dev.5:** charts and tables read from images, together with the chart screens ("Chart this").

**Findings in dev.1:**
- **A voice conversation mode already exists everywhere:**
  - Windows and Web: the Hands-free setting, and Voice-first mode, which listens again after each answer until "stop" or "goodbye";
  - Android: the 5.4 Voice Companion loop and Voice-first mode.
  - So dev.3 adds no second mode. It covers the gap found: the language choice (the Web recognizer uses the browser's language; Study's Web mic is fixed to `en-US`).
- **Consent switches:** each new switch is added in the step whose feature uses it (OCR in dev.2, kept transcripts in dev.3, media search in dev.4), so the Privacy Center never shows a switch that does nothing yet.
**Date:** 2026-12-23
**Asked for by the owner:**
- On 2026-12-22, in short:
  - photo and screenshot questions answered on the device;
  - text from scanned PDFs;
  - a voice conversation mode;
  - charts from your data.
- The roadmap's Phase 9.9, in full:
  - image intelligence (6.1), audio (6.2) and video (6.3);
  - one multimodal knowledge search with citations and timestamps (6.4);
  - hardware-aware model routing (6.5);
  - acceptance criteria (6.6): existing features kept, correct source and timestamp attribution, models validated per platform, resource use measured, the Privacy Firewall covering every outbound request, no recording without consent, no large automatic downloads.

**Scope:** 9.9 only. 10.0 (Personal AI OS) comes after it, with its own audit and plan.

---

## 1. Baseline

| Item | State on 2026-12-23 |
|---|---|
| Latest release | `release/Abhify.AI-9.8.0` (versionCode 9080099), **validated by the owner on the phone and the computer (2026-12-23)** |
| Git | `dev/9.8.0`, last commit `a99304f` (9.8.0 final). Working tree clean. |
| Source backup | `D:\Abhify_Backups\source-9.8.0-final-2026-12-23`: 969 files, checked against `a99304f`. 967 are byte-identical. The other two are `.bat` files, which the repository's line-ending rule exports with Windows line endings. |
| Schemas | Android ChatDb v17, Windows database v7 (unchanged since 9.6.0) |

**Proposal:** start 9.9 on a new local branch `dev/9.9.0` from `a99304f`. Each dev step is committed locally only with the owner's OK, as in 9.8.

---

## 2. What exists today (audit, all three platforms)

Abhify already has many multimodal pieces, but they stand alone: an answer about an image, a transcript or a read scan is shown once and then lost. **No media result reaches Knowledge, semantic search, the Knowledge Graph or research notebooks on any platform.** Connecting them is the main work of 9.9.

### 2.1 Images
| | Windows | Android | Web |
|---|---|---|---|
| Ask about an image | **Yes** (7.9). `vision.py` sends the image to a local Ollama vision model. Four listed models: moondream 1.8B, granite3.2-vision 2B (documents, charts), qwen2.5vl 3B (screenshots), gemma3 4B. Downloads need a confirmation. Nothing is stored. | **No.** The llama.cpp bridge has no image input. The model catalog has text models only. | **No.** The WebLLM models are text only. The panel says "Not available in the Web app". |
| Text from an image (OCR) | **No.** Scanned PDFs are refused ("needs OCR first"). | **Yes.** ML Kit, Latin script only, with a consent prompt and memory-profile limits. "Text from an image" can be saved to a note or a notebook. | **No.** |
| Scanned PDFs | Refused | **Yes.** Pages without a text layer are drawn and read with OCR. | No |
| Screenshots | The image file is picked by hand. No paste. | Picked from files only. No "Share to Abhify". | — |
| Camera | — | No (no camera permission) | — |
| Charts and tables | Only by asking the granite vision model | No | No |

### 2.2 Audio and voice
- **Windows:**
  - speech-to-text with local Whisper (faster-whisper base, small or medium, downloaded on request);
  - Piper natural voices (Hindi and English);
  - the Vosk wake word;
  - voice activity detection and barge-in.
- **Android:**
  - the phone's own recognizer: on-device where the phone supports it; the online recognizer only behind its consent;
  - language en-IN, hi-IN, both or auto (both and auto fall back to the phone's language);
  - the system text-to-speech, which reads Devanagari with a Hindi voice;
  - background "Hey Abhi" (off by default).
- **Web:** the browser recognizer (online, behind a one-time confirmation) with the browser's language; Study's mic is fixed to `en-US`; browser voices.
- **Voice conversation:** the pieces exist on all three platforms (speaking while the answer is written, barge-in, end-of-turn detection). **dev.1 checks** whether a hands-free loop (listen → answer → listen again) is already complete on each platform, and only fills the gaps.
- **Not anywhere:**
  - saved transcripts (Windows returns them once);
  - summaries, topics or sections;
  - search inside transcripts;
  - speaker labels;
  - a Hinglish-specific setting.
- **Nothing records or keeps audio on any platform today.** That stays true (see D7).

### 2.3 Video
- **Windows:** "Transcribe audio or video" reads the sound track (up to 1 GB, temporary copy deleted afterwards). It returns timed segments and Markdown with `[mm:ss]` stamps. Nothing is stored.
- **Android and Web:** nothing.
- **Not anywhere:** frames or scenes, `.srt` or `.vtt` subtitles, video questions.

### 2.4 Documents and knowledge search
- **Windows:**
  - Knowledge upload takes PDF, TXT and MD only (Chat attachments also read DOCX, XLSX and PPTX for 24 hours);
  - page citations from PDFs;
  - semantic search over chats, memories, lessons, stories, projects and documents, each behind its consent;
  - the Knowledge Graph by word overlap.
- **Android:**
  - PDF, DOCX, XLSX, PPTX and text files;
  - page-aware chunks cited as "report.pdf, page 3";
  - hybrid keyword and vector search (bge-small, English);
  - the Knowledge Graph.
- **Web:** word-matching search over chats, memories and Study. No documents.
- **No timestamp citation exists anywhere.**

### 2.5 Hardware-aware models
- **Windows:**
  - hardware detection: GPU, RAM, disk;
  - a hardware advisor and a confirmed download;
  - **but the vision and Whisper models are outside the catalog and the advisor;**
  - the task router has an IMAGE task that is never triggered, and it reads qwen2.5vl and gemma3 as "multilingual" instead of vision.
- **Android:**
  - a detailed device probe: RAM, SoC, CPU features, Vulkan, heat, battery;
  - a model selector, the 5-model text catalog, and Speed check.
- **Web:** WebGPU and memory checks; four text models.

### 2.6 Privacy
- Media never leaves the device today. Ollama, Whisper, OCR and the phone recognizer run locally; the online phone or browser recognizer is behind consent.
- The firewalls on all three platforms block any outbound AI request that carries documents or attachments. **That rule stays and is extended to images, audio and transcripts.**
- **Gaps:**
  - there are no consent switches for vision, OCR on Windows, or keeping transcripts;
  - the Web voice confirmation lives in an ad-hoc setting instead of the consent table;
  - model downloads are not shown in the privacy activity log.

### 2.7 Risks
- **Size and memory:** vision models are 1–3 GB. On a phone they compete with the chat model (Android already unloads the chat model during OCR).
- **New native code on Android:** image input in llama.cpp needs its multimodal library and a second model file per vision model. That is a significant architecture change, so it needs the owner's approval (D3).
- **The Web cannot match the others:** no local vision model that fits most browsers, and in-browser OCR or Whisper are new multi-megabyte dependencies.
- **Extending, not replacing:** existing screens (Windows vision panel, Android "Text from an image", Windows "Transcribe audio or video") are kept and gain "Save" actions. No second pipeline is built.

---

## 3. Design

### 3.1 One shared media rule set (Python, JS, Kotlin, pinned by shared cases)
The same approach as 9.8's learning core: `media_core.py`, `media-core.js` and `media/MediaCore.kt`, pinned by shared cases. They hold:
- **Timed segments:** parse and write `.srt` and `.vtt`; join short segments; format `mm:ss` and `h:mm:ss`.
- **Sections:** split a transcript into sections at long pauses and topic changes (word overlap, no model), with a title from the first sentence.
- **Search inside a transcript:** words and phrases, returning each match with its time.
- **Citations:** one source reference for every kind:
  - "report.pdf, page 3"
  - "lecture.mp4, 12:40"
  - "photo 2026-12-20, image text"
- **Charts from data:** a CSV or table becomes a bar, line or pie series with labels, reusing 9.8's chart drawing (SVG on Windows/Web, Compose Canvas on Android).
- **Model fit:** which vision or speech model fits this device (RAM, storage, GPU), with the same answers on every platform.

### 3.2 Images (photo, screenshot, scanned PDF)
- **Windows:**
  - **OCR for scanned PDFs and images** (D2); the scanned-PDF refusal becomes "Read with OCR?" behind a new consent switch;
  - paste a screenshot (Ctrl+V) or drop an image into the vision panel and Chat;
  - the vision models join the model catalog and the hardware advisor ("fits / too big for this PC"); the IMAGE task is routed to them; the vision trait is fixed;
  - **"Save"** for an answer or the read text: to a note, a notebook or Knowledge, with the image's name as the source.
- **Android:**
  - "Share to Abhify" from the gallery or the screenshot preview. This is an incoming share, not a new permission;
  - OCR gains Hindi text (Devanagari, D4);
  - photo questions: OCR text plus the chat model today; a true vision model only if the owner approves D3;
  - a camera photo through the system camera app (no CAMERA permission needed) (D5).
- **Web:** stays text-only for images unless D6 adds in-browser OCR.
- **Charts and tables in images:** on Windows, through granite3.2-vision with a "Read this chart as a table" prompt whose output feeds the shared chart rule; on Android, through OCR's line layout as a best-effort table.

### 3.3 Audio and voice
- **Transcript library** (Windows first, D7). A finished transcription can be **saved**. This keeps the text and timed segments, never the audio. Each transcript offers:
  - a local summary and sections;
  - search with jump-to-time;
  - `.srt` / `.vtt` / `.md` export;
  - "Add to Knowledge", with timestamp citations.
- **Android and Web:** import `.srt` / `.vtt` / `.txt` transcripts into the same library. Their own recording or transcription of files is listed under D8.
- **Language:**
  - a language choice (English, Hindi, auto) on Windows and the Web;
  - the Web Study mic follows it instead of the fixed `en-US`;
  - Hinglish (Hindi spoken, Latin letters written) is offered where the engine supports it, with measured results, not promised.
- **Voice conversation mode:** one switch on each platform for the hands-free loop (listen → answer → listen again, stop on "stop" or silence), built from the existing pieces after the dev.1 check.
- **Speaker labels:** not in 9.9 (they need a large extra model); listed as a known limit.

### 3.4 Video (Windows)
- **The transcript part:** saved through the transcript library (3.3).
- **Scenes:** keyframes are taken with PyAV, which is already installed. A new scene starts when the picture changes strongly. Each scene gets its time, and an optional one-line description from the vision model (off by default, because it is slow).
- **Questions about a video:** answered from the transcript and the scene descriptions, citing times ("at 12:40").
- **Subtitles:** a `.srt` / `.vtt` next to the video is imported instead of transcribing.
- **Android and Web:** subtitle import only.

### 3.5 One multimodal knowledge search
- **New source kinds:** `transcript`, `image_text` (OCR or a saved vision answer) and `video_scene`. They join semantic search, the Knowledge Graph and research notebooks on Windows, Library and search on Android, and word search on the Web.
- **Consent:** each kind has its own consent switch, **off by default**, like the existing kinds.
- **Citations:** every answer that uses them cites the source with page or time, and the shared citation rule checks that each cited time exists in the transcript.

### 3.6 Hardware-aware routing
- **One "fits this device" answer** per model across chat, vision, speech and OCR, from the shared rule (3.1) and each platform's own hardware probe.
- **Recommendations:**
  - a model that does not fit is never recommended; it is shown as "too big" with the reason;
  - nothing downloads without the existing confirmation with size;
  - the Web uses only what the browser supports and never a Windows server.
- **Android:** vision and OCR run only when the chat model is unloaded or memory allows (the existing OCR guard).

---

## 4. Step by step
- **9.9.0-dev.1, shared rules and checks:**
  - the shared media core and cases (segments, `.srt`/`.vtt`, sections, transcript search, citations, chart series, model fit);
  - the new consent switches (off by default);
  - the voice conversation check;
  - Windows vision models in the catalog and advisor, and the IMAGE routing and trait fix.
- **9.9.0-dev.2, images:**
  - Windows OCR and scanned PDFs, paste or drop screenshots, and "Save" from the vision panel;
  - Android "Share to Abhify", Hindi OCR (D4) and the camera (D5);
  - charts and tables from images.
- **9.9.0-dev.3, audio and video:**
  - the transcript library (Windows), with summary, sections, search, export and Knowledge;
  - transcript import on Android and the Web;
  - language choice;
  - voice conversation mode;
  - video scenes and subtitle import on Windows.
- **9.9.0-dev.4, one knowledge search:** the new kinds in search, the Graph and notebooks, timestamp and page citations, and the citation check.
- **9.9.0-dev.5, charts from your data and release:**
  - "Chart this" for an attached CSV or XLSX and for tables found in images;
  - resource measurements (memory, time per page and per minute of audio);
  - Speed check and the Windows perf comparison;
  - then 9.9.0, with its release folder and readiness document;
  - stop before 10.0.
- **Only with D3 approved, as a separate step (dev.6):** Android on-device vision (llama.cpp multimodal + one small vision model).

## 5. Platform notes
- **Windows:**
  - new modules: `media_core.py`, `ocr_service.py` (D2) and `transcripts.py`;
  - new routes under `/media/*`, `/vision/*` and `/ocr/*`, local only;
  - the service worker's network-only list is extended;
  - data lives in the existing data folder as JSON, and is included in backups.
- **Android:**
  - new code in new files;
  - an incoming share filter for `image/*` and `text/*`;
  - **no new permission** unless D5 picks the in-app camera (it does not: the system camera needs none).
- **Web:** the media core in the browser; subtitle and transcript import; the language choice. In-browser OCR only with D6.

## 6. Data model changes
- **No database schema change** (Android v17, Windows v7).
- **Windows:** new JSON files: `transcripts/` (text and segments only, no audio) and saved image text. Each new semantic-search kind is a new Chroma kind in the existing collection.
- **Android:** saved image text and imported transcripts go into the existing Library documents table as new source kinds. **Additive only:** a new value in an existing column, no new column or table.
- **Web:** new IndexedDB or localStorage entries.
- **Rules kept:** a damaged file is kept aside and never overwritten. Uninstalling keeps the data, as today.

## 7. Privacy impact
- **Nothing new leaves the device.** OCR, vision, transcription, sections, summaries and charts run locally.
- **Every outbound AI request carrying an image, audio, a transcript or image text is blocked by the firewall,** as documents are today. A test checks this on each platform.
- **Audio is never recorded or kept:** transcripts keep only text, and only when you press Save. Background "Hey Abhi" is unchanged and off by default.
- **New consent switches, off by default:**
  - read images with OCR (Windows);
  - keep transcripts;
  - search image text, transcripts and video scenes.
- **The Web voice confirmation** moves into the consent table, so it shows in the Privacy Center. Its behaviour is unchanged.
- **Model downloads** (vision, Whisper, OCR languages) appear in the privacy activity log.

## 8. Performance impact
- **The chat path is unchanged.**
- **Measured and written in the readiness document:**
  - OCR time per page;
  - transcription time per minute of audio;
  - scene detection time per minute of video;
  - peak memory for each.
- **Android:** OCR keeps its 500 MB free-memory guard and unloads the chat model while it runs.
- **Targets:**
  - a 10-page scanned PDF read on the Windows PC in under 30 s;
  - one phone page in under 5 s;
  - measured on the real devices, never on the emulator for phone numbers.

## 9. Testing
- **Shared cases** for the media core (Python, JS, Kotlin).
- **Per-platform tests:**
  - Windows route tests with small sample images, a scanned PDF, a short audio file and a short video, all made in temporary folders;
  - Android unit and screen tests;
  - Node runs of the Web modules.
- **Firewall tests:** media never goes online.
- **Release checks** as in 9.8, plus a Web media check in headless Chrome and the Sandbox steps for OCR and saved transcripts.
- **Real data:** tests use temporary folders only.

## 10. Rollback
- Installing 9.8.0 back over 9.9.0 works: there is no schema change, and the new JSON files and source kinds are ignored by 9.8.0.
- Source: `a99304f` and the backup `D:\Abhify_Backups\source-9.8.0-final-2026-12-23`.

## 11. Decisions for the owner
| # | Decision | Recommended | Alternative |
|---|---|---|---|
| D1 | Start | Now, on `dev/9.9.0` from `a99304f` (9.8.0 is validated) | Wait |
| D2 | Windows OCR engine | **Windows' built-in OCR** (Windows.Media.Ocr: on every Windows 10/11 PC, no model download, English and Hindi language packs from Windows). It needs one small Python package for the Windows API (a new dependency). | RapidOCR (an ONNX model in the installer, about 15 MB, also a new dependency); or only the granite vision model (no new dependency, but slow and a 2 GB download) |
| D3 | Android on-device vision model (true photo questions) | **Not in 9.9.** Photo and screenshot questions use OCR text plus the chat model. A real vision model needs new native code in the llama.cpp bridge and a 1–2 GB download; plan it for 10.0 after measuring. | Add it in 9.9 as dev.6 |
| D4 | Android Hindi OCR | Add ML Kit's Devanagari recognizer (a new library from the same family, bundled; it makes the APK bigger by an amount measured in dev.2) | Latin only, as today |
| D5 | Android camera | Through the system camera app (no new permission) | No camera; or an in-app camera (CAMERA permission + CameraX) |
| D6 | Web OCR | **Not in 9.9** (Tesseract.js and its language data would be a new dependency of several MB). The Web gets transcript import, language choice and charts. | Add Tesseract.js |
| D7 | Saved transcripts | Text and times only, only when you press Save; consent switch off by default; audio never kept | Do not keep transcripts |
| D8 | Transcribing audio files on Android and the Web | **Not in 9.9** (whisper.cpp on Android and Whisper in the browser are new native or WASM dependencies). Both import `.srt`/`.vtt`/`.txt` instead. | Add whisper.cpp on Android |
| D8 (revised 2026-12-23, owner) | Transcribing audio files on Android | **Auto-detect:** on Android 13+ when the phone's **on-device** recognizer accepts an audio file (`createOnDeviceSpeechRecognizer` + `EXTRA_AUDIO_SOURCE`; never the standard, possibly online recognizer), audio decoded with Android's own MediaExtractor/MediaCodec and split at pauses so each piece has an exact time. Checked each time the screen opens, so an Android update or a better phone turns it on with nothing to reinstall. No new permission, library or download. Otherwise import. Video on the phone: sound track only; scenes stay Windows-only. A slot is kept for whisper.cpp on high-memory phones later (separate approval). **Web: import only** (Chrome on-device Web Speech declined for 9.9). | Laptop only |
| D9 | Video scene descriptions by the vision model | Off by default, per video, Windows only | Always on |
| D10 | Speaker labels | Not in 9.9 (a large extra model); a known limit | Add a diarization model |
| D11 | Knowledge search kinds | Transcripts, image text and video scenes, each behind its own consent, off by default | On by default |
| D12 | Name | 9.9.0 | — |
