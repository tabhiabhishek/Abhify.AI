# Abhify.AI 9.9.0: release readiness

**Status: BUILT, waiting for the owner's check on the phone and the computer.** On 2026-12-23 the owner approved the 9.9 plan (D1–D12 as recommended), and later asked to complete every dev step and build for physical testing. 9.9.0 was built on 2026-12-28 as a local release in `release/Abhify.AI-9.9.0` (not published), signed with the same development key as 9.8.0. Every automated check below passed. **Nothing here has been tested on a real phone or by hand on the computer yet.**

## 1. What 9.9.0 contains
- **dev.1** (`5c7acc9`): the shared media rules (subtitles, transcript sections and search, citations, charts from data, model fit) on all three platforms; Windows image models show their fit and one recommendation.
- **dev.2** (`9325de0`): Windows text in images and scanned PDF pages (Windows' own text recognition); phone Share to Abhify, Hindi text in images, Take a photo.
- **dev.3** (`973bd11`): Transcripts on all three platforms (text and times only); transcription on capable phones; video scenes on Windows; the speech language choice.
- **dev.4** (`f98b99b`): one knowledge search with transcripts, video scenes and image text, each behind its own switch; times in citations and the citation check.
- **dev.5** (`1011b7f`): Chart this on all three platforms; text-in-images timing in the phone's Speed check; a Sandbox step for saved transcripts.

## 2. Owner decisions applied
- **D1–D12 as recommended (2026-12-23):**
  - D2: Windows' own OCR through pywinrt;
  - D3: no phone image model in 9.9;
  - D4: ML Kit Devanagari on the phone;
  - D5: the camera through the camera app (no camera permission);
  - D6: no Web OCR;
  - D7: transcripts keep text and times only, behind a switch that starts undecided;
  - D9: video scenes off by default, Windows only;
  - D10: no speaker labels;
  - D11: each new search kind behind its own switch, off by default;
  - D12: the name 9.9.0.
- **D8 revised by the owner (2026-12-23):**
  - **phone:** auto-detect. A phone transcribes a file only with an on-device recognizer that accepts audio files (Android 13+); others import subtitle files. It is checked again after an Android update.
  - **Web:** import only.
- **Owner's standing OK (2026-12-23):** commit each dev step once its checks pass; build 9.9.0 for physical testing; then plan 10.0 and stop for approval.

## 3. Checks (automated; output in `build/release-checks/9.9.0/`)
| Check | Result |
|---|---|
| Backend and Web tests (incl. Node runs of the Web modules and the 171 shared media cases) | **1,588 passed, 0 failed**, 3 skipped (as before). The release run first stopped at 1 failure, a missing `## [9.9.0]` changelog heading; I added it and that file re-ran clean (11 passed, 1 skipped). |
| Android unit tests | **943, 0 failures** (4 skipped as before) |
| Android lint | **0 errors** |
| Android screen tests | passed, 106 screenshots (incl. Transcripts and Chart this, light and dark) |
| Method sizes (ART safety) | largest method 16,252 code units (limit 30,000) |
| APK check vs 9.8.0 | same package and certificate, versionCode 9090099, **no permission added or removed**, all native libraries and kept classes present; optimized APK **+0.75 MB** (29.8 → 30.5 MB) |
| Windows Sandbox fresh install | **36/36**, incl. `windows_ocr_works` and `transcripts_keep_text_only` (one JSON file, WebVTT export) |
| Windows Sandbox upgrade from 9.8.0 | **44/44** (memories kept; the new switches undecided) |
| Web update from 9.8.0 | passed: old cache dropped, new files served, opens offline, only its own host |
| Web layout (360–1920 px, every tab) | passed: no overflow, no console errors |
| Web Agents (9.7) and Learning & Career (9.8) checks | passed, as before |
| Web media (new `web_media_check.py`, 390 and 1366 px) | passed: the "Keep transcripts?" card while undecided; an .srt added, listed, opened with 2 sections; search finds "01:30 Cooking pasta…"; the search box cites "talk, 01:30"; a bar chart and a 3-slice pie with legend; the speech language choice; no overflow, no errors, one host |
| Charts looked at | rendered in headless Chrome, light and dark. The bars were first flattened by the app's own `.bar` style; that was fixed before the build. |
| Release folder checksums | 15,768 files, 0 problems |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | unchanged after every step |

## 4. Performance and resources
**Chat (this PC, llama3.2 via Ollama, throw-away data, 3 alternating runs each, medians; `build/perf/windows-9.8.0-final-r*` vs `windows-9.9.0-r*`, both from scratch copies of the source):**

| Measure | 9.8.0 | 9.9.0 | Change |
|---|---|---|---|
| Start-up | 4.59 s | 5.08 s | +11 % (noise, see below) |
| Context step before the model, 10 / 50 / 100 messages | 13.4 / 14.7 / 15.4 ms | 13.6 / 15.6 / 16.3 ms | +1 / +6 / +6 % |
| First token, 10 / 50 / 100 messages | 0.304 / 0.324 / 0.342 s | 0.291 / 0.304 / 0.319 s | −4 / −6 / −7 % |
| Prompt size, 10 / 100 messages | 6,492 / 7,738 chars | 6,492 / 7,738 chars | 0 % |
| Process memory | 148.6 MB | 149.4 MB | +1 % |

- `compare.py` found **no regressions**.
- **Start-up:** 9.8.0's own three runs ranged from 4.0 to 6.1 s. Timing only the app import, 5 times each, alternating, gives 2.96 s for 9.8.0 and 2.95 s for 9.9.0 (medians), so the difference is this PC's run-to-run variation.
- **The chat prompt is unchanged:** 9.9 adds nothing to the chat path except a check after an answer that quoted a saved transcript.

**Media (this PC, synthetic inputs, median of 3; `build/perf/media-9.9.0.json`):**

| Work | Time | Memory |
|---|---|---|
| Text in images: a 10-page dense scanned PDF | **0.38 s per page** (3.8 s for 10) | process 160 MB |
| Transcription (Whisper base, CPU): 64 s of speech made with Windows' own voice | **19.4 s of work per minute of audio** (about 3× faster than real time); model load 2.1 s | 294 MB with the model loaded |
| Video scenes: a generated 2-minute video, keyframes every 2 s | **0.2 s per minute of video**; all 8 scenes found | process 183 MB |

**Phone: not measured yet.**
- **Speed check** (Model Hub → In use) now also times text recognition on one page.
- Phone transcription speed depends on the phone's recognizer and is measured only on a real phone.
- Emulator numbers are never used as phone numbers.

## 5. Privacy
- **No new Android permission.** "Transcribe" uses the existing microphone permission, which the recognizer requires; nothing is recorded. The camera is the phone's camera app.
- **New switches, all undecided or off until you choose:** Read text in images; Keep transcripts you save; Search my transcripts; Search text read from images; Search video scenes.
- **Nothing new leaves the device.** OCR is Windows' own or ML Kit on the phone. Phone transcription uses only the on-device recognizer, never the standard one. Charts, sections, search and citations are computed locally.
- **Audio is never kept:** transcripts are text and times. The phone deletes the decoded audio after transcribing, and a camera photo after reading.
- **No database change** (Android v17, Windows v7): transcripts are JSON files on Windows, Library documents of a new kind on the phone, and browser storage on the Web.
- **New dependencies:**
  - Windows: pywinrt (9 packages, about 0.5 MB, MIT, hash-locked);
  - Android: ML Kit's Devanagari text model.
  - No model download.

## 6. Rollback
- Android: install the 9.8.0 APK over 9.9.0 (same package and key, same database schema). Transcript documents stay in the Library as ordinary text.
- Windows: install 9.8.0 over 9.9.0 (same schema); `data/transcripts/` is kept and ignored by 9.8.0.
- Web: serve the 9.8.0 `web/standalone` folder again.
- Source: 9.8.0 is commit `a99304f`; a source backup is in `D:\Abhify_Backups\source-9.8.0-final-2026-12-23`.

## 7. Known items
1. **Phone transcription is unproven on a real phone.** Support differs between phones, and the emulator has no on-device recognizer. Please try "Transcribe a recording or video" in Transcripts. If the phone says it can't, that's the designed fallback; please tell me what it says.
2. **Cosmetic:** on wide desktop windows a chart fills the page width, so its axis text is large. To be capped in the next build.
3. The new Windows and Web pages were checked in headless Chrome, not by hand.
4. **Found after the build (10.0 audit, 2026-12-28): backups miss some data.** Windows backups leave out `data/transcripts/` (new in 9.9) and, from earlier releases, `workflows.json`, `agent_runs.json` and `reminders.json`. Phone backups leave out `study.json` (Study courses), `routines.json`, `workflows.json`, `agent_runs.json`, `task_meta.json`, `task_reminders.json`, `knowledge_updates.json` and the tables `card_reviews`, `quiz_answers`, `interview_views`, `workspace_links`, `memory_dismissed`. The Web app has no backup at all. Nothing is lost today, but a restore from backup would not bring these back. A fix is proposed as 9.9.1, before 10.0.

## 8. Open items for the owner
1. Physical check on the phone and the computer (the main items are listed in the release notes).
2. After validation: commit the release edits (versions, What's new, notes, this document), then the 10.0 audit and plan, which stops for your approval.
