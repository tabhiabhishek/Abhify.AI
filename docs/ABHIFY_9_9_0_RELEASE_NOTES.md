# Abhify.AI 9.9.0: release notes

**Built:** 2026-12-28, as a local release in `release/Abhify.AI-9.9.0` (not published).
**Version:** `9.9.0`, Android versionCode `9090099`.
**Previous release:** `9.8.0`, Learning & Career (validated by the owner on the phone and the computer on 2026-12-23).

9.9.0 is the release of the approved 9.9 plan, **Multimodal 2.0**. It was built in five steps (dev.1 to dev.5) on the branch `dev/9.9.0`. **Not yet validated by the owner on a real phone or computer.**

**Rules kept:**
- Android, Windows and Web stay independent apps; nothing syncs by itself.
- **Nothing new leaves the device.** Text recognition, transcription, sections, search, citations and charts run on the device. No audio is ever recorded or kept.
- **Every new use of your data has its own Privacy Center switch, undecided (off) until you choose.**
- **One shared rule set** for subtitles, transcript sections and search, citations with times, tables and charts, and model fit, pinned by 171 shared test cases on all three platforms.

**Install details:**
- Same Android package (`ai.abhify.android`) and signing key. Installing over 9.8.0 keeps everything.
- **No database change** (Android v17, Windows v7). A phone transcript is a Library document of the new kind "Transcript"; Windows keeps transcripts as small JSON files in `data/transcripts/`. **Correction (2026-12-28): this folder is not yet included in Windows backups** (found after the build; fix proposed as 9.9.1). Export a transcript as `.md` to keep a copy meanwhile.
- **Permissions:** no new Android permission. The camera is the phone's own camera app; "Transcribe" uses the microphone permission Abhify already has (the recognizer requires it; nothing is recorded).
- **New dependencies:** Windows: pywinrt (9 small packages, about 0.5 MB, MIT) for Windows' own text recognition. Android: Google ML Kit's Devanagari text model (about 2 MB) for Hindi text. No model is downloaded.

---

## Text in images
- **Windows:** Ask about an image → **Read the text**: Windows' own text recognition reads a photo, screenshot or scan; paste (Ctrl+V) or drop an image. Correct the text, copy it, ask about it in chat, save it to Knowledge or a research notebook, or **Chart this**.
- **Scanned PDFs (Windows):** pages without a text layer are read in Knowledge uploads, Chat attachments and watched folders, cited as "page 3, OCR". Before, such PDFs were refused.
- **Switch:** Privacy Center → Images → **Read text in images** (undecided until you choose). Hindi needs Windows' Hindi language pack; the app explains how.
- **Phone:** Settings → Documents → Text in images: **Hindi and English** (English stays the default). **Take a photo** in Text from an image uses your camera app; the photo is deleted after reading. **Share to Abhify** from the gallery or any app: images and PDFs become a chat attachment, text goes into the chat box (not sent).
- **Speed (this PC):** 10 dense scanned pages in 4.3 s (median of 3).

## Transcripts (text and times only)
- **Switch:** Privacy Center → Audio and video → **Keep transcripts you save** (all three platforms, undecided until you choose).
- **Windows:** "Transcribe audio or video" gains a language choice and **Save to Transcripts**. The **Transcripts** page: sections (pauses and topic changes), search with times, `.srt` / `.vtt` / `.md` export, Ask about it in chat, Add to Knowledge, rename, delete.
- **Video scenes (Windows, off by default):** "also find the scenes" reads only the keyframes (fast) and marks where the picture changes; optionally the image model on this computer describes each scene in one line (slow, at most 40).
- **Web:** Transcripts in this browser from `.srt`, `.vtt`, `.txt` or `.md` files (the Web app doesn't transcribe audio).
- **Phone:** Transcripts: add a subtitle or transcript file; on **Android 13+ phones with an on-device speech recognizer that accepts audio files**, also **Transcribe a recording or video** on the phone. Only the on-device recognizer is used (never the standard one, which may go online). Other phones see why and get the file import; after an Android update the phone is checked again by itself. **Support differs between phones and this needs your phone test.**
- **Language you speak** (Windows and Web, Settings → Voice): Automatic, English or Hindi for every microphone, including Study's (it was fixed to US English).

## One knowledge search
- New switches, all off until you turn them on: **Search my transcripts** (all three), **Search text read from images** and **Search video scenes** (Windows).
- Search finds the line and its time ("talk.mp3, 12:40"); a result opens Transcripts at that time. On Windows, research notebooks can pin them and saved transcripts join the Knowledge Graph.
- **Citations with times:** an answer quoting a saved transcript in Knowledge cites its time, and every time it mentions is checked against that transcript; a time that isn't there gets a note under the answer.

## Chart this (all three platforms)
- A CSV, TSV, text or Excel file (Excel on Windows and the phone), a pasted table, or text read from an image, as a **bar, line or pie** chart on the device. No AI model, nothing stored or sent.
- Dates or months make a line, otherwise bars; a pie when you ask and the numbers allow. Up to 7 pie slices, the rest as "Other".
- Each chart has a one-sentence summary, a legend, a hover value on each mark and a table view; colours are in a fixed order checked for colour-blind separation on light and dark.

## Also
- Windows: image models show whether they fit this computer and one recommendation; the question picks the installed image model.
- The phone's **Speed check** also times text recognition on one page.
- Web: `media-core.js` (shared media rules) is now part of the offline app.

## Known limits
- No speaker labels in transcripts.
- No image model on the phone (photo questions use the text read from the image).
- The Web app does not read text in images or transcribe audio; it imports subtitle and transcript files.
- Phone transcription has not been proven on a real phone yet (the emulator has no on-device recognizer).
