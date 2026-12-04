# Abhify.AI 8.12.0: final report (8.11.0 → 8.11.1 → 8.12.0)

**Date:** 2026-12-03 · **Branch:** release/7.0.0 at b523113; all work since 8.2.1 is uncommitted. **No Git operation, publishing or deployment was done.**
**Physical validation:** Android 8.11.0 passed on the owner's phone. Windows 8.11.1 and all of 8.12.0 still need the owner's check.

## 1. What each version contains

### 8.11.0: conversational intelligence (validated on Android)
- Files in Chat: PDF/DOCX/TXT/MD/CSV/XLSX/PPTX, automatic summary, references, local only.
- Model switching by voice or text, for configured providers only.
- Interrupting Abhi by speaking on all platforms.
- Vosk wake word on Windows, with sound-alike names (Abhi → "abby").
- Weather answered from Open-Meteo data, without the model or links.
- Ollama address `127.0.0.1`: model switching is 2–3× faster.

### 8.11.1: laptop fixes from physical validation
- **Bluetooth microphone that sends no sound:**
  - digital silence is detected in a few seconds;
  - the app retries without voice processing, then tries other microphones, and tells you which one it used;
  - if nothing works, the message gives Bluetooth advice.
- **Natural-voice downloads failing:**
  - downloads use the Windows proxy, retry and resume;
  - errors name the host and the reason;
  - **Import downloaded files…**, accepted only if the SHA-256 matches.

### 8.12.0: premium look and feel (owner brief + pending items)

| Area | Windows / Web | Android |
|---|---|---|
| Home "Today with Abhi" | Top 3 joins the cards; icons per card; animated progress | **Tiles** (2 per row): icon, value, progress, one action; press feedback; skeleton while loading |
| Settings | **Categories** + **Search settings**; "Test connection" moved next to the connection settings | **Category chips**; the same groups inside |
| Appearance | Theme in Settings, **6 accent colours**, **Comfortable/Compact**, **text size**, **Reduce animations**, Customize Home | Theme, **6 accent colours**, text size (existing), **Home card on/off** |
| Notifications | Toasts with kind (success/error/warning/info), icon, colour, countdown | New sliding **notice** (success/error/info) |
| Sidebar (desktop) | Workspace grouped (Plan · Learn & grow · Assistant · Library); icon tiles; accent highlight; still collapsible | (bottom bar / tablet rail as before) |
| Assistant name | **Abhify · Abhi · Custom…** | **Abhify · Abhi · Custom…** |
| Voices | **Starred voices** (☆, Show all), online note once; replaces the style buttons | **Starred voices**, online note once |
| Natural voice | **Calm UK male (Jarvis-like style)**, on request, SHA-256 checked | (Android uses the phone's voices) |
| Micro-interactions | Press scale, card hover lift, animated progress, answer typography | Press scale on tiles, skeleton, notices |
| **Opening** | New brand opening (below) | New brand opening (below) |

### Opening (brand identity)
**Direction:** "from thought to achievement". The official logo's blue→green gradient becomes the story of the fixed tagline.
- The halo's dots gather around the real mark. One soft light brightens once.
- "Abhify.AI" is revealed left to right (Space Grotesk; ".AI" in the accent colour).
- **Think. Learn. Create. Achieve.** appears word by word, each word one colour stop of the logo gradient: logo blue → azure → teal → logo green, with darker stops in light theme for contrast.
- About 1.3 s, tap/click to skip, nothing waits for it.
- With reduced motion it is a still lockup for 0.3 s. Found while testing: Windows' "reduce motion" switched off the old fade, so the opening now leaves on a timer.
- Once per cold start (Android) or per session (Windows/Web).
- The Android tagline constant changed from "Learn AI. Think Deeper. Build the Future" to the fixed text.

## 2. Tests (kept separate)

| Kind | Result |
|---|---|
| Backend (pytest, isolated data folder) | **1,248 passed, 0 failed**, 3 skipped |
| Android (unit tests + lint + assemble) | **709 tests, 0 failures**; lint clean |
| Browser (headless Chrome) | Wake word, files in Chat, barge-in, microphone recovery, blocked-download screen; settings categories, appearance (accent, light/dark), toasts, voice list, sidebar; opening frames (dark/light, normal and reduced motion). No page errors |
| Windows Sandbox | 8.11.1: upgrade 42/42, fresh 34/34 · 8.12.0 (final build2): upgrade from 8.11.1 **42/42**, fresh **34/34** |
| Emulator | **Not done**: BlueStacks has been offline to ADB since an `adb reboot` (the owner needs to restart it) |
| Physical | Android 8.11.0 ✅ (owner). Windows 8.11.1 and all of 8.12.0: **pending** |

## 3. Release folders (new; nothing overwritten)
- `release/Abhify.AI-8.11.1`: APK f6c62e82…, installer e74b4186…
- `release/Abhify.AI-8.12.0`:
  - APK `2c932647e91f5f2dd4c09a959f1f655f775ea69c6830a7e5078ec6c849abc8be` (85.35 MB). Rewritten fresh: an incremental build had left 8.6 MB of empty space in the file.
  - Installer `876975d1f9f57e9aa4372fb91f3ce9429a90505f82bf0860a97ac82245dde7a1` (from `dist/windows/8.12.0-build2`).
  - Portable zip `ec62e0d8…`.
  - Web standalone: 59 files.
  - All checksums verify.

## 4. Safeguards
- No commit, tag, push, merge, publish or deploy. No database schema change. No new Android permission.
- No paid API, no telemetry, no Drive or sync. No signing-key change.
- Downloads: only the owner-approved verification of the new voice (63 MB, temp folder).
- Previous releases untouched; their checksums still verify.

## 5. What the owner should check (physical)
1. **Windows laptop (8.12.0 includes the 8.11.1 fixes):**
   - voice input with the Bluetooth earbuds;
   - natural-voice download, or Import if blocked;
   - the opening;
   - Settings categories and Appearance (accent, text size, compact);
   - starred voices;
   - Calm UK male voice.
2. **Android:**
   - the opening;
   - Home tiles;
   - Settings categories and accent colours;
   - starred voices and the online note;
   - name chips;
   - Home card switches.
3. Then approve Git (commit + push of 8.11.1 and 8.12.0, per the publish flow).

## 6. Suggestions for later (not done)
- Model listing still makes several Ollama calls (0.3–0.7 s); caching it would make the model picker instant.
- Android: an optional compact density, like the Web's.
- A short "What's new in 8.12" card once after the update.
