# Abhify.AI 8.10.0 "Fast & polished": release report and physical validation checklist

**Build date:** 2026-12-03 · **Base:** 8.9.0 · **Status:** built and tested on the build PC and an Android emulator (BlueStacks, Android 16); **not yet validated on a physical device**.

A UI/UX and performance cycle. No feature was removed, and no behaviour, API, data model or permission changed. Platforms stay independent.

## What changed

| Area | Change | Platforms |
|---|---|---|
| **App size** | An optional "optimized" build type (shrunk, arm64 only, 29 MB) exists and was verified on the emulator, but **the release ships the original full-size APK (85 MB) with every feature**, as the owner asked. | Android |
| **Tablets and landscape** | Navigation rail on the left for wide screens (600 dp and up); phones keep the bottom bar | Android |
| **Calmer Home** | After your first chat, a compact hero (small orb beside the greeting, or no tagline), so Today, Top 3 and the check-in are visible without scrolling. First-time users keep the full welcome. | Android, Windows, Web |
| **Microphone** | The voice-conversation button moved **into the Chat composer** (next to dictation, image and Send). It no longer floats over every page. Voice stays one tap away via the Home orb and Voice-first mode. | Windows, Web |
| **Typography** | Balanced headings, paragraph rhythm and a 1.65 line height in answers, styled quotes and links, tables with a sticky header and zebra rows | Windows, Web |
| **States** | Loading shows a spinner (it showed the empty "∅" sign); new success state (✓); softer empty and error boxes | Windows, Web |
| **Feedback** | Consistent hover and press on buttons, chips and rows; clear focus on inputs; disabled controls look disabled | Windows, Web |
| **Thinking** | Android: animated thinking dots (text with "Remove animations"). Windows/Web: the dots are announced to screen readers. | all |
| **Small phones** | 320–380 px: three Home shortcuts per row, 12 px labels that don't break mid-word (they showed "Knowledg / e") | Windows, Web |

Motion stays short and consistent, and stops with "reduce motion". No blur, no new images, no new fonts (the bundled Inter, Space Grotesk and JetBrains Mono).

## Tests run on the build PC

| Check | Result |
|---|---|
| Backend + JS harnesses | **1205 passed, 0 failed** |
| Android unit tests + lint | **697 passed, 0 failed**; lint 0 errors |
| Responsive audit (Windows/Web) | 12 widths (320, 360, 375, 390, 430, 600, 768, 900, 1024, 1280, 1440, 1920 px) × 9 pages (Home, Chat, Study, News, More, Abhi overview, AI tasks, Knowledge, Settings) × dark and light = **216 views: no horizontal overflow, no JS errors, microphone only in Chat** |
| Optimized APK on the emulator | every main screen opened; a real on-device chat answered ("2 plus 3 equals 5") through the shrunk native code; no crashes or missing classes |
| Navigation rail and compact hero | seen working on the emulator (wide window and phone window) |
| APK | 8.10.0 / 8100099, the same 9 permissions and development certificate as before (full size, arm64 + x86_64) |

Not covered: physical devices, battery measurement on a real phone, Android light theme screenshots (dark only).

## Physical validation checklist (owner)

**Android: install `Abhify.AI-8.10.0-debug.apk` over 8.9.0**
- [ ] It installs over the old version and keeps your chats, memories and settings.
- [ ] All tabs open; chat with the phone model answers; Documents opens a PDF; Text from an image reads a photo (these use the shrunk native code).
- [ ] After one chat, Home shows the compact greeting and Today is visible without scrolling.
- [ ] Turn the phone sideways (or use a tablet): the tabs move to a left rail.
- [ ] Thinking dots animate while Abhi answers.

**Windows / Web**
- [ ] No floating microphone on Home, News and other pages; in Chat the round mic next to Send starts a voice conversation.
- [ ] The Home orb still starts talking; Voice-first mode still works.
- [ ] Loading shows a spinner; long answers with tables and code are easy to read.
- [ ] On a narrow window or phone browser, nothing is cut off sideways.

## Deferred (owner agreed or pending)

- **Splitting the three large code files** (app.js, main.py, AppViewModel.kt): postponed to its own cycle, to keep this one free of structural change.
- Commit, tag and push still need your approval and a GitHub sign-in (work since 8.2.0 is uncommitted).
- Google Drive needs your Google Cloud setup ([docs/GOOGLE_CLOUD_OAUTH_SETUP.md](GOOGLE_CLOUD_OAUTH_SETUP.md)).
