# Abhify.AI 9.2.x: Release Readiness

Date: 2026-12-15. Candidate: **9.2.0-dev.2**.

## Verdict

**Ready for physical testing. Not ready for release.**

- All automated suites pass, the APK identity and signature are correct, and the Windows Sandbox install and upgrade pass. The Web update and offline checks pass. Previous releases are intact.
- **Nothing in 9.2.0 has been physically validated.** That includes music control, voice, wake word, the knowledge graph and the hardware benchmarks. They work in automated and simulated tests only.
- A 9.2.0 release needs your phone and laptop results first, then a separate approval.

## Build

Folder: `D:\Abhify.AI\release\Abhify.AI-9.2.0-dev.2\`

| Package | File | sha256 |
|---|---|---|
| Android | `android/Abhify.AI-9.2.0-dev.2-debug.apk` (85.9 MB) | `915f79541d4c469da53937cb22e4143ec4f1bdc24414ecebc0038b937d5ce3fb` |
| Windows installer | `windows/installer/Abhify.AI-Setup-9.2.0-dev.2.exe` (123 MB, unsigned) | `c2bb9e720cfa34bc580893b1ad40eb24f19043ee1cbb95c17dab948a70ec4754` |
| Windows portable | `windows/portable/` zip (15,543 files) | `509f7b78c2f21b50bd9992c8d81609a294347ae0d1e52342d7653636658a9a54` |
| Web standalone | `web/standalone/` (63 files) | per-file in `web/SHA256SUMS.txt` |
| Manifest | `manifests/release-manifest.json` | — |

APK facts:
- package `ai.abhify.android`, versionCode **9020002**, versionName **9.2.0-dev.2**;
- certificate SHA-256 `1d2d1fdb0b2dc934ca9a9e722fa6c03d9f039f408b0c68b0a4ff3fa22fe6246f`, the same as 9.0.0, 9.1.0-dev.1 and 9.2.0-dev.1, so it installs over them and keeps data;
- permissions are the same 9 as dev.1: INTERNET, ACCESS_NETWORK_STATE, FOREGROUND_SERVICE, FOREGROUND_SERVICE_DATA_SYNC, POST_NOTIFICATIONS, RECORD_AUDIO, WAKE_LOCK, RECEIVE_BOOT_COMPLETED and the app's own DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION;
- **no permission was added**. The only manifest change besides the version is one `<package>` visibility entry for `com.google.android.youtube`, which is not a permission;
- music privacy safeguards are unchanged: per-app Allow bound to the signing certificate, no notification content read, nothing about songs saved or sent, not included in backups.

## What is ready and what is not

| Area | Automated | Physical |
|---|---|---|
| Android music control | 23/23 | **Not tested** |
| Settings "Jump to" and "Open Music settings" | Screen + unit tests | **Not tested** |
| Voice and wake word | Logic tests | **Not tested** |
| Knowledge graph | Shared cases on 3 platforms; Chrome | **Not tested** |
| Benchmark, CPU vs GPU, start guard | Simulated | **Not tested** |
| Windows install/upgrade | Sandbox 34/34, 42/42 | **Not tested on the owner's laptop** |
| Windows portable | Built and checksummed | **Not launched** |
| Web | Cache update, offline, own host only | **Not tested on a real phone browser** |

## Physical checklist

### Phone (Redmi K50i)
1. Install over USB: `adb install -r Abhify.AI-9.2.0-dev.2-debug.apk`. Expect "Success" and that your chats are still there. (Tapping the APK in the file manager is expected to fail; see BUG-4.)
2. The app's version line (Settings → App) shows **9.2.0-dev.2**.
3. Music: Settings → Assistant & voice → **Jump to: Music** should slide straight to Music. Turn on music access if you want "what's playing" and control. Doing this is your choice; Abhify does not change it for you.
4. In Chat, say or type **"hay abhi can you open the YouTube and play some music"**. Expected: YouTube opens. If it starts playing, the reply says "Playing on YouTube". If not, the reply says exactly what happened. It never claims to be playing when it isn't.
5. With music playing in an allowed app: "pause", "next", "what's playing". Then Revoke the app and confirm the commands stop working. Deny a second app and confirm it is never started.
6. A music reply that mentions Settings shows **Open Music settings**, which opens Settings at Music.
7. Knowledge graph: search, filters, Map, Related to, Confirm, Hide, link two items.
8. Model Hub: Benchmark, Compare, Test GPU (watch the temperature).
9. Voice and the wake word with the real microphone.

### Laptop
1. Install `Abhify.AI-Setup-9.2.0-dev.2.exe` over 9.0.0 (SmartScreen will warn because it's unsigned). Expect your data to be kept.
2. The app's version line shows 9.2.0-dev.2.
3. Connections page (knowledge graph). Model Hub measured speeds after a few chats. Voice and wake word.

Please report back: pass/fail per step, a screenshot of any failure, and the exact sentence you used for music.

## Open decisions before a final 9.2.0

1. BUG-4 (install method versus the music design).
2. Removal of the fake `model_speed.json` on the development PC (procedure in the stabilization report).
3. Release signing (separate approval).
4. Commit, tag, push, publish (separate approval).

## Update: 9.2.0-dev.3 (2026-12-15, owner approved)

**Ready for physical testing. Not validated on devices.**

| Package | File | sha256 |
|---|---|---|
| Android | `release/Abhify.AI-9.2.0-dev.3/android/Abhify.AI-9.2.0-dev.3-debug.apk` | `b884c70be003e1c268821fd58322f2bde3a36e8aeacbf8cd5c0ddfb1c04a8196` |
| Windows installer | `windows/installer/Abhify.AI-Setup-9.2.0-dev.3.exe` (unsigned) | `7bd984aa2cb7abb3a62bc58c07ff46708ac7dd9072ed90aff393f8784bfb8f8e` |
| Windows portable | `windows/portable/` zip | `5c51dbe3a0c91ee8243a89ff74ce03e43426dd87586aada2b43fa678c9496448` |
| Web standalone | `web/standalone/` (63 files) | `web/SHA256SUMS.txt` |

Results: backend 1,381 passed; Android 786 passed, lint 0 errors; screens 5/5; APK 9020003, same certificate and permissions, manifest = dev.2 except the version; Sandbox fresh 34/34, upgrade from 9.0.0 42/42; Web update dev.2 → dev.3 offline and own-host only; earlier releases intact.

### Phone checklist (dev.3)
1. `adb install -r Abhify.AI-9.2.0-dev.3-debug.apk` (keeps your data).
2. Music access, if still off: `adb shell cmd notification allow_listener ai.abhify.android/ai.abhify.android.music.MediaSessionListener`.
3. Settings → Assistant & voice → Music: **Allow** YouTube ReVanced (the package is shown under it).
4. Say or type: "open youtube revanced" (ReVanced must open, not YouTube), "open youtube", "open intertune", "open jiosaavn", "open music player".
5. With ReVanced playing: "pause the music", "resume playing", "play the next track", "what's playing".
6. Settings → Music shows "Last result: …" after each command.

### Laptop checklist (dev.3)
1. Install over your current version (data kept).
2. Settings → Live information: "Online search" (your laptop keeps Automatic; choose Ask every time to try the prompt), "Services DuckDuckGo search may ask".
3. Ask a current question ("latest Python release"): the answer shows "Sources verified · N s".
4. With Ask every time: the prompt lists the services and the exact words; Cancel answers locally.

## Update: 9.2.0-dev.4 (2026-12-16, owner approved)

**Ready for physical testing. Not validated on devices.**

| Package | File | sha256 |
|---|---|---|
| Android | `release/Abhify.AI-9.2.0-dev.4/android/Abhify.AI-9.2.0-dev.4-debug.apk` | `6056df984eb82e32ccfbf0798ac3a39313a9fe58e6e606815982ae9d4213cc58` |
| Windows installer | `windows/installer/Abhify.AI-9.2.0-dev.4-Setup.exe` (unsigned) | `eb89a33686bc0e78c2278f6c2e4e6a705cbc4fcb2ac138320171b0caa31bdd74` |
| Windows portable | `windows/portable/Abhify.AI-9.2.0-dev.4-Portable.zip` | `e9e5dd1941ad8b81dd25938f8b571fb7be5dc5d5cffe770e58068108fb36dabd` |
| Web standalone | `web/standalone/` (63 files) | `web/SHA256SUMS.txt` |

Results: backend 1,381 passed (3 skipped); Android 788 passed (4 skipped), lint 0 errors; screens 5/5 (100 screenshots); APK 9020004, same certificate `1d2d1fdb…6246f` and the same 9 permissions, manifest = dev.3 except the version; Sandbox fresh 34/34, upgrade from 9.0.0 42/42; Web update dev.3 → dev.4 (`abhify-v9.2.0-dev.4+ui920.3`) offline and own-host only; earlier releases intact; real data folder unchanged.

### Phone checklist (dev.4)
1. `adb install -r Abhify.AI-9.2.0-dev.4-debug.apk` (keeps your data).
2. Say "Hai Abhi, open YouTube ReVanced": ReVanced opens (also when speech recognition hears "revengeance" or "vance").
3. Say "Open music app and play some music": the Music player opens; the reply says "Playing" only when it is.
4. Home shows the "What's new in 9.2" card; **Got it** hides it; "Music settings" opens Settings → Music.

### Laptop checklist (dev.4)
1. Install over your current version (data kept).
2. Home shows the "What's new in 9.2" card; "Search settings" opens Settings → Live information.

## Update: 9.2.0-dev.5 (2026-12-16, owner approved)

**Ready for physical testing. Not validated on devices.** Android-only features; Windows and Web differ from dev.4 only in the version.

| Package | File | sha256 |
|---|---|---|
| Android | `release/Abhify.AI-9.2.0-dev.5/android/Abhify.AI-9.2.0-dev.5-debug.apk` | `e069b330d2e3ffa70a8aad3091777a11e3842eda5e56102df9a75287fc066861` |
| Windows installer | `windows/installer/Abhify.AI-9.2.0-dev.5-Setup.exe` (unsigned) | `0373745f91f86b3846089e92169db43cf82bb5f898afc029681e9eaa59ccda71` |
| Windows portable | `windows/portable/Abhify.AI-9.2.0-dev.5-Portable.zip` | `adf0aef1d2e93e05852dc7612896c7e4d4d418f09734f7aa6b309a7dca9d22d4` |
| Web standalone | `web/standalone/` (63 files) | `web/SHA256SUMS.txt` |

Results:
- Tests: backend 1,381 passed, 0 failed (3 skipped). Android 795 passed (4 skipped), lint 0 errors. Screens 5/5 (100 screenshots).
- APK 9020005: same certificate `1d2d1fdb…6246f`, so `adb install -r` keeps your data. **10 permissions: the dev.4 nine + `FOREGROUND_SERVICE_MICROPHONE`.** `.voice.BackgroundWakeService` is not exported and has foreground service type microphone.
- Sandbox: fresh 34/34, upgrade from 9.0.0 42/42.
- Web: update dev.4 → dev.5 (`abhify-v9.2.0-dev.5+ui920.3`) opens offline, contacts its own host only, no overflow at 390 px.
- Real data folder unchanged.

### Phone checklist (dev.5)
1. `adb install -r Abhify.AI-9.2.0-dev.5-debug.apk` (keeps your data).
2. Turn on the background switch:
   - Settings → Assistant & voice: turn on the wake word, and install the offline wake word if needed.
   - Turn on **Also listen in other apps**. Allow notifications when asked.
   - A notification "Abhi is listening for "Hey Abhi"" with **Stop** appears.
3. Open YouTube (or ReVanced) and say:
   - "Hey Abhi", wait for the beep, then "play Kesariya on YouTube". YouTube searches for or plays it, and Abhi answers aloud.
   - "Hey Abhi" … "volume down": Android's volume bar moves.
   - "Hey Abhi" … "pause the music" / "next song": works for an app you allowed.
   - "Hey Abhi" … "what's the weather": a notification "Ask Abhi"; tapping it opens Abhify with the words in the chat box, not sent.
4. Open Abhify: the notification says "Paused while Abhify is open"; the in-app wake word works as before.
5. Tap **Stop** in the notification: it disappears, and the switch in Settings is off.
6. Battery: leave it on for about 30 minutes while using other apps, then check Android Settings → Battery → Abhify.AI.
7. In the chat, typed: "volume up", "play songs by Arijit Singh" (needs an approved or preferred music app), "play a game with me" (must go to the AI).

### Known limits (dev.5)
- Not with the screen off.
- Say the command after the beep, not in the same breath as "Hey Abhi".
- The small English Vosk model may mishear Hindi song names.

### Laptop checklist (dev.5)
1. Install over your current version (data kept). Nothing new to test on Windows/Web besides the version number.

## Update: 9.2.0-dev.6 (2026-12-16, owner approved)

**What it is:** a development candidate, `release/Abhify.AI-9.2.0-dev.6`. It contains:
- Everything in dev.5.
- The owner-approved UI audit of every page (by abhify-ai-08).
- Android **Settings → App → Storage & data**.
- Two Android packages.
- The release scripts, now in `packaging/release/`.

It adds no permissions and changes no database. It is not validated on devices.

### Android packages

| Package | Size (bytes) | SHA-256 | Role |
|---|---|---|---|
| `Abhify.AI-9.2.0-dev.6-optimized.apk` | 29,240,059 | `41759751b1a407115d6226a6e567b197442ca6bbb399ef29bb8c7bbba71b0556` | Primary candidate: R8-shrunk, arm64-v8a only. **Not validated until tested on the phone.** |
| `Abhify.AI-9.2.0-dev.6-debug.apk` | 86,190,810 | `96b00d98ee8515a5dfe89ea4a92ce251b44038a468295b3bf4d83130b7437de4` | Fallback: debug build, arm64-v8a and x86_64 |

Both APKs were compared with the dev.5 APK on the phone using `packaging/release/apk_check.py`:
- Same package `ai.abhify.android`, versionCode 9020006, versionName 9.2.0-dev.6.
- Same development certificate SHA-256 `1d2d1fdb0b2dc934…`, so either installs over dev.5 with `adb install -r` and keeps data.
- The same 10 permissions; none added or removed.
- All 17 arm64-v8a native libraries in both: llama.cpp with its CPU variants, Vosk with JNA, ML Kit OCR, libomp, libc++_shared.
- The classes that must survive shrinking are present: Vosk, JNA, LlmEngine, StorageCore.
- The optimized APK is not debuggable. That doesn't affect installing over the debug build, but `adb shell run-as` no longer works on it.

### Storage & data: what it shows and does
- **Sizes:** every file in the app's folders, measured and put in exactly one type:
  - AI models (each one listed), speech engine, unfinished downloads
  - the database, with the approximate stored text of conversations, memories, documents, document sections and search vectors
  - saved files, Google Drive files, search index, temporary cache, exports, logs, settings
  - "managed by Android" and "not classified"
- **Android's own figures** (StorageStatsManager for the app's own uid; no permission) are shown beside them: installed app, data and cache. The part Android counts but the app can't see file by file is shown as "not classified".
- **Cleanups:** each one is separate and shows a preview first: what goes, what stays, the space, that it can't be undone, and the consequence. Afterwards it measures again and shows the space really freed.
  - Temporary cache only (the default)
  - Unfinished downloads (not while a download is running)
  - Rebuild search indexes
  - Logs (the last crash report is kept unless ticked)
  - Selected exports
  - One model at a time (never the model in use, and not while a download or a model start is running)
  - Semantic search model, speech engine
- **Protected types:** never deleted by any cleanup, enforced in `storage/StorageCore.kt` and tested with forged plans.
  - Database, saved files, Drive files, settings, models, speech engine, Android-managed files, unrecognised files.
  - Saved content (conversations, memories, documents, projects, goals) is managed only on its own pages.
- **Rebuilding the indexes** removes the semantic index file and the vectors in the `chunk_vectors` table. Document text and sections are kept. The database file doesn't shrink (SQLite reuses the room), and the page says so.
- The old "Clear temporary cache" emptied the whole cache folder, including shared exports and a speech-engine download in progress. It now uses the same safe rules.

### Splash screen (unchanged on purpose)
- **Now:** the app waits for the model before showing the ready screen. The first answer is ready when the page appears.
- **Possible change:** open at once and load the model in the background. The app would look ready sooner, but a message sent before the model is loaded must wait or say so, and a model that fails to load needs a visible state.
- **Decision:** wait for start-up timings measured on the phone.

### Test results (dev.6)
| Suite | Result |
|---|---|
| Backend (pytest) | 1381 passed, 0 failed, 3 skipped (2 opt-in live Ollama tests, 1 dev.2 installer not in checkout) |
| Android unit tests | 807, 0 failures, 4 skipped. This includes `StorageManager92Test` (12 tests: measuring, cleanup keeps saved content, forged plans refused, logs, leftovers, exports, index, partial failures, wiring) |
| Android lint | 0 errors |
| Android screen tests | 5/5 passed, 100 screenshots in 2 min 34 s (light and dark, every tab and route, including Storage & data). Two earlier runs hung in the main tabs test (stuck in `InfiniteTransition.onFrame`), so that test now renders with Android's "remove animations" setting, the app's own reduced-motion path (test change only; the app is unchanged) |
| Windows Sandbox | Fresh install 34/34 PASS; upgrade from 9.0.0 42/42 PASS |
| Web update/offline (`web_update_check.py`, dev.5 → dev.6) | ok: only `abhify-v9.2.0-dev.6+ui920.4` cache left, new index/app/styles served, opens offline, 0 overflow, only its own host, 0 errors |
| Web layout (`web_layout_check.py`) | ok: 5 tabs × 6 widths (360–1920 px), 0 overflow, 0 console errors |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | Unchanged after every step |

### Phone checklist (dev.6)
1. `adb install -r Abhify.AI-9.2.0-dev.6-optimized.apk` (keep the debug APK ready as the fallback). Never uninstall, never clear storage.
2. The app opens, and your chats, memories, documents and models are all there.
3. Model: send a question; it loads and answers. Switch models if you have two.
4. Speech: the "Hey Abhi" wake word in the app; "Also listen in other apps" with the notification and Stop.
5. A file picker (attach a PDF or image in Chat), OCR on an image, music control and volume by voice, Knowledge graph.
6. Settings → App → Storage & data:
   - Note the total and the breakdown, and compare with Android Settings → Apps → Abhify.AI → Storage.
   - Clear temporary cache only, then check that chats, memories and documents are untouched.
7. If anything fails with the optimized APK, install the debug APK with `adb install -r` and report what failed.

### Known limits (dev.6)
- The 1.8 GB on the phone has not been measured from this PC (no phone connected). The Storage page shows the real breakdown on the phone.
- The models alone can explain most of it: Qwen 2.5 1.5B is 1,066 MB, Qwen 2.5 0.5B is 469 MB, the semantic search model 35 MB and the Vosk speech engine about 39 MB, plus the installed app.
- abhify-ai-08's UI review found small issues for dev.7: missing fades on some chip rows, the Text size bar, a non-breaking space in sizes and dates, and the Web toast width at phone size.

### Laptop checklist (dev.6)
- Install `Abhify.AI-9.2.0-dev.6-Setup.exe` over the installed version and check that chats, memories and settings are kept.
- Check the "What's new" badge in dark mode and the shorter "Where the AI runs" labels.

## Update: 9.2.0-dev.7 (2026-12-16, owner approved)

**What it is:** a development candidate, `release/Abhify.AI-9.2.0-dev.7`: everything in dev.6 plus five small UI fixes from a regression check of dev.6 (by abhify-ai-08). No new features, permissions or settings; databases unchanged. **Not validated on devices.**

### What changed
- **Android:**
  - Rows that scroll sideways fade at the edge where there is more: the Settings categories and "Jump to", choice rows (e.g. Answer style), the Search filters and projects, and the History folders. Before, they ended in a cut-off word ("Memor", "Wake wor").
  - Appearance → Text size: all four sizes fit ("Largest" was half faded).
  - Storage & data: a size never breaks between number and unit ("345 KB", "0 B").
  - Privacy: "Set by … · Dec 16, 2026, 2:36 PM" no longer breaks inside the date.
- **Windows and Web:**
  - At phone width a notice such as "Limited mode: …" uses the screen width. At 500 px it measured 250 px wide and 101 px tall in dev.6, and 468 px wide and 64 px tall in dev.7.
  - The web cache is now `abhify-v9.2.0-dev.7+ui920.5`, so open pages update once.

### Packages
| Package | Size (bytes) | SHA-256 |
|---|---|---|
| `android/Abhify.AI-9.2.0-dev.7-optimized.apk` (primary candidate, R8, arm64-v8a) | 29,240,323 | `dee423ec7c981e11e770be7100e8f182cbf1f856b91cb56f9efa411b701eee94` |
| `android/Abhify.AI-9.2.0-dev.7-debug.apk` (fallback) | 86,191,126 | `2a4104562737bda2c379d9d5da4b16ecbce8dc73902b7bbfae57f937a91062a6` |
| `windows/installer/Abhify.AI-9.2.0-dev.7-Setup.exe` (unsigned) | about 123 MB | `11373386ef6b3d31e9a9e32963fb1be8137ec78d999176f0b0bdb3c3fd1e9467` |
| `windows/portable/…-Portable.zip`, `web/standalone/` | | see the `SHA256SUMS.txt` files |

### Test results (dev.7)
| Suite | Result |
|---|---|
| Backend (pytest) | 1381 passed, 0 failed, 3 skipped |
| Android unit tests | 807, 0 failures, 4 skipped |
| Android lint | 0 errors |
| Android screen tests | 5/5, 100 screenshots |
| APK check (`apk_check.py`, reference: the dev.6 optimized APK) | versionCode 9020007, same certificate `1d2d1fdb…`, the same 10 permissions (none added or removed), all native libraries and kept classes present |
| Windows Sandbox | Fresh install 34/34; upgrade from 9.0.0 42/42 |
| Web update/offline (dev.6 → dev.7) | ok: only `abhify-v9.2.0-dev.7+ui920.5` left, opens offline, only its own host, 0 errors |
| Web layout | ok: 5 tabs × 6 widths, 0 overflow, 0 console errors |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | Unchanged after every step |

### Phone checklist (dev.7)
1. `adb install -r Abhify.AI-9.2.0-dev.7-optimized.apk` (keeps your data; the debug APK is the fallback). Never uninstall or clear storage.
2. Settings: the category row and "Jump to" fade at the right edge and scroll; Appearance → Text size shows all four sizes.
3. Search and History: the filter and folder rows fade at the edge and scroll.
4. Settings → App → Storage & data: sizes stay on one line.
5. Privacy: the "Set by" dates stay on one line.
6. Everything in the dev.6 checklist still applies (model, speech, music, OCR, Storage cleanups).

### Laptop and Web checklist (dev.7)
- Install `Abhify.AI-9.2.0-dev.7-Setup.exe` over the installed version: chats, memories and settings kept.
- Make the window narrow (phone width): a notice spreads across the width instead of covering the Ask box.
- Web (`web/standalone/`): an open copy updates once to dev.7 and still opens offline.

## Update: 9.2.0-dev.8 (2026-12-16, owner approved)

**What it is:** a development candidate, `release/Abhify.AI-9.2.0-dev.8`. It is dev.7 plus the owner's decisions of 2026-12-16 and fixes from an emulator run of dev.7 (by abhify-ai-82, Android 15 x86_64 emulator; emulator only). Android only; Windows and Web differ from dev.7 only in the version (web shell still `ui920.5`). No new permissions; databases unchanged. **Not validated on devices.**

### What changed
- **Switching to a phone model by name** (typed or spoken), checked against the installed models:
  - "switch to qwen 1.5b", "use the 0.5b model": switches to that model.
  - Several matches: Abhi asks which one. Not installed: Abhi says so, with the size.
  - "Fastest" / "best": the smallest / largest installed model.
- **Cloud help for current information** (Settings → AI providers), off by default:
  - Abhi asks before sending one question to your provider. It asks when the phone can't look up current information, or when the phone's model fails, gives nothing or only declines.
  - The AI Privacy Firewall still blocks anything personal.
  - The next message is answered on the phone again.
- **Storage & data → Where the space goes:** what the models use, which model isn't in use and what removing it frees, and a link to the manual encrypted Drive backup.
- **Emulator fixes:**
  - the Saved prompts / Storage preview crash;
  - a model pick during an answer did nothing (the picker now says why, with Stop answer);
  - a second pick while a model is starting now waits;
  - the memory choice on a new install (setup, and the first saved memory), with the "weren't used" note shown once;
  - "No AI model yet" on Home and an Open Model Hub button in the chat;
  - a page-marker instruction is no longer given for documents without markers;
  - wording;
  - the download notification updates at most twice a second.

### Packages
| Package | Size (bytes) | SHA-256 |
|---|---|---|
| `android/Abhify.AI-9.2.0-dev.8-optimized.apk` (primary candidate) | 29,288,135 | `6474c52067bd6dc00d8191381b6167f7bd202c9b5cefb4cc39cf7b2073a9a30e` |
| `android/Abhify.AI-9.2.0-dev.8-debug.apk` (fallback) | 86,322,326 | `455e3caea772c220c93ebbd10447b58812163ecf31632caf829ca881a6feb4c2` |
| `windows/installer/Abhify.AI-9.2.0-dev.8-Setup.exe` (unsigned) | about 123 MB | `5819b369654b8c750d0bc95fb4e24a46eccc62e1431ed60c61d74ad67f2ece6a` |

### Test results (dev.8)
| Suite | Result |
|---|---|
| Backend (pytest) | 1381 passed, 0 failed, 3 skipped |
| Android unit tests | 817, 0 failures, 4 skipped. Includes `Dev8Decisions92Test`: names, refusals, cloud-help wiring, storage tips, emulator fixes |
| Android lint | 0 errors |
| Android screen tests | 5/5, 100 screenshots |
| APK check (reference: the dev.7 optimized APK) | versionCode 9020008, same certificate `1d2d1fdb…`, the same 10 permissions (none added or removed), no problems |
| Windows Sandbox | Fresh install 34/34; upgrade from 9.0.0 42/42 |
| Web update/offline (dev.7 → dev.8) | ok: only `abhify-v9.2.0-dev.8+ui920.5` left, opens offline, only its own host, 0 errors |
| Web layout | ok: 5 tabs × 6 widths, 0 overflow, 0 console errors |
| Real data folder | Unchanged after every step |

### Phone checklist (dev.8)
1. `adb install -r Abhify.AI-9.2.0-dev.8-optimized.apk` (keeps your data; the debug APK is the fallback).
2. **Model switching** (with 0.5B and 1.5B installed):
   - Type or say "switch to qwen 1.5b", then ask something: the answer's label says Qwen2.5 1.5B.
   - "use 0.5b": switches back. "switch to qwen": Abhi asks which one. "switch to gemma": "isn't on this phone yet".
   - "switch to the best model": the 1.5B model.
   - Open the model picker while an answer is being written: it says why the models can't be picked yet, with Stop answer.
3. **Cloud help** (needs your provider key):
   - Turn on Settings → AI providers → "Cloud help for current information". Choose "On this phone" mode.
   - Ask "what is the score of today's India match?": a dialog "Ask <provider>?" appears.
     - Send: the answer is labelled "☁ <provider> answered this one question".
     - Your next question is answered on the phone again.
   - Ask something personal ("what is my bank PIN reminder?"): no dialog (the firewall keeps it on the phone).
4. **Storage & data:** "Where the space goes" shows the models' share and, if you have two models, which one isn't in use.
5. **Saved prompts** (More) opens without a crash. The Storage cleanup preview opens without a crash.

### Laptop and Web checklist (dev.8)
- Nothing new on Windows or Web apart from the version. Install over dev.7 and check that chats, memories and settings are kept.

## Update: 9.2.0-dev.9 (2026-12-18, owner approved R1–R5)

**What it is:** a development candidate, `release/Abhify.AI-9.2.0-dev.9`: dev.8 plus fixes for the five problems an emulator run of dev.8 found (abhify-ai-82, Android 15 x86_64 emulator; **emulator only**). Android only; Windows and Web differ from dev.8 only in the version (web shell still `ui920.5`). No new permissions, dependencies or schema changes. **Not validated on devices.**

**Baseline note:** the newest validated release on this PC is **9.0.0** (`release/Abhify.AI-9.0.0`, commit `98fd0c8`). No 9.5.0 release, tag, branch or backup exists on this PC (searched the repo, `release/`, `D:\Abhify_Backups`, `D:\Abhify-archive`), so nothing 9.5.0 could be touched; the 9.2 line here is the dev/9.1.0 branch on top of 9.0.0. Before the work, a backup of the uncommitted dev.8 source went to `D:\Abhify_Backups\source-9.2.0-dev.8-before-dev.9-2026-12-18` (new folder).

### R1–R5: changes and the tests that prove them
| # | Problem (emulator, dev.8) | Change | Tests |
|---|---|---|---|
| R1 | Home orb's TalkBack label said "Ready" with no model | `orbStatusText`/`orbStatusOf` (Aurora.kt) give one status for the Home line and the orb's label: No AI model yet · Downloading an AI model · Starting the phone model · Ready · the phone model starts on your first question · Ready · Needs attention: the phone model couldn't start | `Dev9Reliability92Test.r1OrbStatusFollowsTheRealModelState`, `r1VisibleTextAndSpokenLabelAreTheSameString` |
| R2 | 0.5B repeated a Hinglish question; counted as an answer | `CloudHelp.echo` (no new content words except pronoun swaps, same order, question-shaped; repeat/translate/quote/correct requests, code, short answers, clarifying questions excluded). Cloud help on: the existing ask dialog, now showing the exact message, plus a Privacy Firewall recheck of the exact payload before sending. Otherwise a larger installed model is suggested ("switch to qwen 1.5b"). Marked "No answer: the model only repeated your question." Never switches, downloads or sends by itself | `r2EchoesAreRecognised` (English, Hindi, Hinglish, transliteration, prefix), `r2RealAnswersAreNotEchoes` (15 cases), `r2RecoveryAsksFirstRechecksTheFirewallAndOnlySuggests` |
| R3 | A stopped answer in the history made the next answer fail | `Continuation.modelContext`: stopped, failed, empty and repeat-only answers (and the question they left unanswered) aren't given to the model; used for stored chats, private chats and Continue. The visible chat and database are unchanged | `r3StoppedFailedEmptyAndEchoAnswersAreNotGivenToTheModel`, `r3StopThenAskAgainGivesACleanHistory` |
| R4 | After Stop the reply vanished | Stop before any text stores and shows "Stopped before answering."; a stopped partial answer keeps its text, "Stopped: partial answer (you stopped it)."; stored once | `r4StopKeepsTheAnswerVisibleAndStoredOnce` |
| R5 | "switch to the best model" on the best said "Switched to…" | "Already using the best installed model (…)", no reload; a better model not installed is named only; a by-name or fastest/best switch that can't start is said in the chat | `r5AlreadyOnTheBestModelSaysSoAndChangesNothing` |

Five older source-text pins were updated to the new code with the same intent: AuroraDesignTest, SynapseIdentityTest (the orb's label), CitationTest (the checked text is what's stored), Ui811Test (hero orb), V711VoiceTest (Stop is rethrown before the generic catch). Three Dev8Decisions92Test pins were also updated.

### Packages
| Package | Size (bytes) | SHA-256 |
|---|---|---|
| `android/Abhify.AI-9.2.0-dev.9-optimized.apk` (primary candidate) | 29,331,479 | `93b563de3538960bcad6f7d57ae280352a9f0ad783bee1d1d2ba21aec952eb3e` |
| `android/Abhify.AI-9.2.0-dev.9-debug.apk` (fallback) | 86,402,890 | `d9fbc02b32d995c1002982772a9dc6a7e39583872204b92486c30064051367ad` |
| `windows/installer/Abhify.AI-9.2.0-dev.9-Setup.exe` (unsigned) | 128,859,670 | `69a329552cf6b3090fc8e6a4797a69cc3c36ecf33b4b3d1b906e2450cf4b5123` |

### Test results (dev.9)
| Suite | Result |
|---|---|
| Backend (pytest) | 1381 passed, 0 failed, 3 skipped |
| Android unit tests | 826, 0 failures, 4 skipped. Includes `Dev9Reliability92Test` (9 tests) |
| Android lint | 0 errors |
| Android screen tests | 5/5, 100 screenshots |
| APK check (reference: the dev.8 optimized APK) | see `docs/apk_check.json`: same package and signing certificate, no permission changes |
| Windows Sandbox | see the results below |
| Web update/offline (dev.8 → dev.9) and layout | see `docs/web_update_check.json`, `docs/web_layout_check.json` |
| Real data folder | Unchanged after every step |

Emulator vs. phone: none of the above ran on a physical phone. abhify-ai-82 re-tests on the emulator next; the owner's phone test is the validation.

### Phone checklist (dev.9)
1. `adb install -r Abhify.AI-9.2.0-dev.9-optimized.apk` (keeps your data; the debug APK is the fallback).
2. **R1:** with TalkBack on, touch the Home orb: it says the same as the line under the greeting. With no model: "No AI model yet".
3. **R2:** on the 0.5B model ask a Hinglish question such as "Python kaise seekhein jaldi se". If it only repeats the question:
   - with cloud help on, the "Ask <provider>?" dialog shows the exact message;
   - otherwise the answer is marked "No answer…" and suggests "switch to qwen 1.5b".
4. **R3/R4:** ask a long question, tap Stop:
   - early: "Stopped before answering.";
   - mid-answer: the partial text with "Stopped: partial answer".
   Then ask another question in the same chat: it answers normally. Close and reopen the chat: the stopped reply is still there.
5. **R5:** on the largest model, say "switch to the best model": "Already using the best installed model (…)". Nothing reloads.

### Laptop and Web checklist (dev.9)
- Nothing new on Windows or Web apart from the version. Install over dev.8 and check that chats, memories and settings are kept.

## Release: 9.3.0 (final, 2026-12-18)

**What it is:** the final release of the 9.1/9.2 line, `release/Abhify.AI-9.3.0`.
- **Owner decision 2026-12-18** (relayed by abhify-ai-82): name it 9.3.0, versionCode 9030099, after the owner validated 9.2.0-dev.9 (debug APK) on the phone and the desktop. Stop worked on the phone.
- It is 9.2.0-dev.9 plus: the fixes from the emulator re-test of dev.9, the music fix from the owner's phone, and the 9.3 What's new label.
- Same package and signing key; 10 permissions (unchanged since 9.2.0-dev.5); no new dependencies; no schema change.
- The full feature list since 9.0.0 is in `docs/ABHIFY_9_3_0_RELEASE_NOTES.md`.
- **Rebuilt 2026-12-18 (owner approved, relayed by abhify-ai-82)** with the stopped-reply save fix below. The first 9.3.0 build is kept unchanged in `release/_superseded/Abhify.AI-9.3.0-build1` (optimized `a21f4aa6…`, debug `2beea1e0…`); its check outputs are in `build/release-checks/9.3.0-build1` and its installer in `dist/windows/9.3.0-build1`.
- **Rebuilt again 2026-12-18 (owner approved, relayed by abhify-ai-82)** with the early-Stop crash fix below. The emulator passed a test build of it (`build/emulator-test/precheck`, d59f9d1f…). The second build (optimized `318690c1…`, debug `5567e20f…`) is kept unchanged in `release/_superseded/Abhify.AI-9.3.0-build2`, `build/release-checks/9.3.0-build2` and `dist/windows/9.3.0-build2`.
- **Owner validation of 9.3.0 itself is pending.**

### Changes after 9.2.0-dev.9, with the tests that prove them
| Problem | Found by | Change | Tests |
|---|---|---|---|
| Every Stop left the app on "Thinking" (no reply stored, nothing more could be asked) | emulator, dev.9 debug | The end of an answer is a separate, non-suspending `finishAnswer` (shows, stores once, frees the chat); `stop()` has a 3 s watchdog that finishes it if needed; only that answer's own streaming bubble is touched, and `generating` is cleared only for the current answer | `Dev9Reliability92Test.stopAlwaysFreesTheChatAndFinishesOnce` |
| A question with no stored reply made the next answer a refusal | emulator, dev.9 | `Continuation.modelContext(…, keepTrailingQuestion = false)` for new questions (stored and private chats); Continue keeps its own question; regenerate no longer repeats the question | `aNewQuestionNeverFollowsAnUnansweredOne` |
| "switch to the best model" in Auto said "Switched…" and moved the picker | emulator, dev.9 | "Already using…" when the phone would answer anyway; Auto stays Auto | `r1NoReadyBeforeAnyModelOnSplashAndWelcomeAndAutoStaysAuto`, `r5AlreadyOnTheBestModelSaysSoAndChangesNothing` |
| Opening and welcome screens said "Ready" with no model | emulator, dev.9 | Same status text as Home | `r1NoReadyBeforeAnyModelOnSplashAndWelcomeAndAutoStaysAuto` |
| Stopped replies were shown but not saved: reopening the chat showed the questions with nothing under them | emulator, first 9.3.0 build | `answer()` gives the conversation id to the Stop watchdog as soon as the conversation exists (before, only in `finally`, which didn't run, so the watchdog had -1) | `stopAlwaysFreesTheChatAndFinishesOnce` (pins `end.conv = c` right after the conversation is created) |
| The app crashed (SIGABRT in ART) about 3 s after a Stop before the first word; earlier builds hung on "Thinking" instead | emulator, second 9.3.0 build (debug APK) | The answer's work is a local suspend lambda (`body`); `answer()`'s own try only calls it. In the debug build the one coroutine method was 76,318 code units with 394 registers, and the two catch clauses were copied onto every suspension point (about 49,000 units). ART's interpreter aborted delivering the Stop there. Now: 2,868 units (64 registers) + 14,486 units (135 registers). No behaviour change; the optimized APK (largest method 31,434 units) was never affected | `stopAlwaysFreesTheChatAndFinishesOnce` (pins `try { body() }` and no `return@launch`), `V710FinalTest` (`return@body`) |
| "Next track" kept asking for "Allow restricted settings" and didn't change the track | owner's phone, dev.9 | Without Notification access, next/previous/pause/play are sent as a media button (`AudioManager.dispatchMediaKeyEvent`, no permission); the reply says "sent", not "changed"; the help gives both Android steps | `MusicMediaKey93Test` (4 tests) |

Other test edits:
- Source-text pins moved with the code, same intent: CitationTest, V48 (BrandLauncher), V49 (PrivateChatCrash), V54 (VoiceCompanion), and `test_ui_813.py` (desktop What's new 9.3).
- `MusicControl91Test.FakePlatform` is now `open`, so the media-button test can extend it.

### Packages
| Package | Size (bytes) | SHA-256 |
|---|---|---|
| `android/Abhify.AI-9.3.0-optimized.apk` (primary) | 29,270,423 | `38a44ef2d8701483c52cd01a909464ebfd7000ce86571bb084000d37c49d6d75` |
| `android/Abhify.AI-9.3.0-debug.apk` (fallback; dev.9 was validated with its debug APK) | 86,117,354 | `973b67d9be474c8a4957d4789656fbedd7f5dd3f396fa6fa5628f96957badc95` |
| `windows/installer/Abhify.AI-9.3.0-Setup.exe` (unsigned) | 128,857,324 | `f88b0914f2538190205f320d2f9a7d129d4e6fb1c5f1062c7340c201d4120101` |

### Test results (9.3.0)
| Suite | Result |
|---|---|
| Backend (pytest) | 1381 passed, 0 failed, 3 skipped |
| Android unit tests | 833, 0 failures, 4 skipped (Dev9Reliability92Test 12/12, V710FinalTest 10/10, MusicMediaKey93Test 4/4) |
| Android lint | 0 errors |
| Android screen tests | 5/5, 100 screenshots |
| APK check (reference: the 9.2.0-dev.9 optimized APK) | `docs/apk_check.json`: same package and certificate, permissions unchanged |
| Windows Sandbox | fresh install 34/34, upgrade from 9.0.0 42/42 |
| Web update/offline (dev.9 → 9.3.0) and layout | `docs/web_update_check.json`, `docs/web_layout_check.json` |
| Real data folder | Unchanged after every step |

### Phone checklist (9.3.0)
1. `adb install -r Abhify.AI-9.3.0-optimized.apk` keeps your data. If the optimized build misbehaves, use the debug APK (the kind you validated as dev.9).
2. **Stop:**
   - Ask for a long story and tap Stop early, mid-answer, and twice quickly. The chat is free within 3 s, the reply says "Stopped…", and you can ask again.
   - Reopen the chat: the stopped reply is still there, once.
3. **Same chat after a Stop:** ask "Python kaise seekhein jaldi se". You should get a normal answer, not "I'm sorry, but I can't assist".
4. **Music without Notification access:**
   - Play something in your music app, then say or type "next track", "previous", "pause" and "play".
   - The track changes, and the reply says it was sent like a headset button. No trip to Android settings.
5. **Auto mode:** "switch to the best model" gives "Already using the best installed model (…)", and the picker still says Auto.
6. **Fresh install (optional):** the opening screen says "No AI model yet", not "Ready".

### Laptop and Web checklist (9.3.0)
- Install over 9.2.0-dev.9 (or 9.0.0). Chats, memories and settings are kept, and the What's new card says 9.3.
