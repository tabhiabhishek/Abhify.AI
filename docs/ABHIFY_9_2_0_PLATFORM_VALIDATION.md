# Abhify.AI 9.2.0: Platform Validation

Date: 2026-12-15. Each line says **how** it was tested: automated, simulated, emulator, Sandbox, headless browser or physical.

## Android

| Item | How tested | Result |
|---|---|---|
| Install over 9.0.0 keeping data | **Physical** (owner's Redmi K50i, HyperOS 2.0.3, Android 14), `adb install -r` | **Pass**: "Retain data", app updated to 9.2.0-dev.1 |
| Tap-to-install from the file manager | **Physical** | **Fails** ("App not installed"); see BUG-4 |
| Local chat with a phone model | **Physical** (owner's screenshot: Qwen2.5 1.5B, 13.1 tokens/s) | Pass |
| Music control | **Physical** | **Failed** in 9.2.0-dev.1; fixed in source (simulated: 23/23) |
| Knowledge graph, Model Hub compare, benchmark, CPU vs GPU, start guard | Simulated (Robolectric) | Pass; **physical not done** |
| Voice, wake word, microphone | Simulated | Logic pass; **physical not done** |
| Every screen, dark/light, 360 dp | Screenshot tests (82 screens) | Pass |
| Tablet layout | Screen tests at phone width only in this audit | **Not tested** this audit |
| Permissions | APK inspection: the same 9 permissions as 9.0.0 and 9.1.0-dev.1; none added by the fixes (a named `<package>` entry is not a permission) | Pass |
| Offline | Simulated | Pass |

## Windows desktop

| Item | How tested | Result |
|---|---|---|
| Installer, fresh install | **Windows Sandbox**, 34/34 (at the 9.2.0-dev.1 build) | Pass |
| Upgrade from the validated 9.0.0 | **Windows Sandbox**, 42/42: memories, chats, settings, goals, events, documents, projects kept | Pass |
| Portable zip | Built and checksummed; not launched in this audit | **Not tested** this audit |
| Local models, adaptive routing, Model Hub measured speeds | Automated (fake Ollama) | Pass; real Ollama runs **not done** |
| Voice and transcription | Automated (fake speech model) | Logic pass; **physical not done** |
| Every page and Settings category, both themes, two widths | Headless Chrome against a live local backend | Pass (108 views, 0 errors) |
| Restart and persistence | Automated + Sandbox upgrade | Pass |
| Owner's laptop | — | **Not done** |
| Music control | — | Not supported (Windows music library not approved) |
| Data safety of the test setup | Real data folder compared file by file before/after a full run | Pass after the BUG-3 fix |

## Web

| Item | How tested | Result |
|---|---|---|
| Works without Windows or Android | Standalone build served alone; headless Chrome | Pass |
| Update from 9.1.0-dev.1, offline after first load, only its own address contacted | Headless Chrome with network capture (at the 9.2.0-dev.1 build) | Pass |
| Knowledge graph | Headless Chrome (hidden links carried over, confirm, map, related-to, 390 px) | Pass |
| Privacy firewall | Shared cases in Node.js | Pass |
| In-browser AI model | Needs a large download (approval) | **Not tested** |
| Phone and desktop layouts | Headless Chrome 390 px and 1280 px | Pass |
| Real phone browser | — | **Not done** |

## Physical testing still required

1. ~~Build 9.2.0-dev.2 (needs approval)~~ **Built 2026-12-15** (see below). Install by USB (`adb install -r`).
2. Music: allow YouTube (or a music app); say "hey Abhi open YouTube and play some music", "pause", "next", "what's playing"; Revoke and confirm it stops working; Deny another app.
3. Settings → Assistant & voice → "Jump to: Music"; a music answer's "Open Music settings" button.
4. Knowledge graph on the phone: search, filters, Map, Related to, Confirm, Hide, Link two items.
5. Benchmark, Model Hub → Compare, Test GPU (watch temperature).
6. Voice and wake word with the real microphone.
7. Laptop: install over 9.0.0, Connections page, Model Hub measured speeds after a few chats.

## Update: 9.2.0-dev.2 build checks (2026-12-15)

| Platform | Item | How tested | Result |
|---|---|---|---|
| Android | Package, version, signature | `aapt2`, `apksigner` | `ai.abhify.android` 9020002 / 9.2.0-dev.2; certificate `1d2d1fdb…6246f` (same as all earlier builds) |
| Android | Permissions | APK inspection and manifest diff against dev.1 | The same 9; the only change is the `com.google.android.youtube` visibility entry (not a permission) |
| Android | Every screen | Screenshot tests, run alone | 5/5; 100 screenshots written (80 routes, 16 Settings categories, 4 knowledge graph) |
| Windows | Fresh install | Windows Sandbox | 34/34 |
| Windows | Upgrade from 9.0.0 | Windows Sandbox | 42/42, data kept |
| Windows | Portable zip | Built and checksummed | **Not launched** |
| Web | Update from 9.2.0-dev.1, offline, own host only | Headless Chrome, network capture | Pass (see `ABHIFY_9_2_X_PLATFORM_TEST_REPORT.md`) |
| All | Physical devices | — | **Not done yet**: the checklist above applies to dev.2 |
