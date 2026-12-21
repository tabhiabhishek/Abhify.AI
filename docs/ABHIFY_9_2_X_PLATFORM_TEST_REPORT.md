# Abhify.AI 9.2.x: Platform Test Report

Date: 2026-12-15. Build: **9.2.0-dev.2**. Every line says how it was tested. **No physical device was used for dev.2.**

## Android

| Item | How tested | Result |
|---|---|---|
| Package identity | `aapt2 dump badging` | `ai.abhify.android`, versionCode 9020002, versionName 9.2.0-dev.2, compile/target SDK 36 |
| Signing certificate | `apksigner verify --print-certs` | SHA-256 `1d2d1fdb0b2dc934ca9a9e722fa6c03d9f039f408b0c68b0a4ff3fa22fe6246f` (the phone shows it as `b3cad6b8`), the same as 9.0.0 and every later build, so it installs over them |
| Permissions | `aapt2`, and the manifest compared with dev.1 | 9, unchanged. **None added.** The only manifest change besides the version is `<package android:name="com.google.android.youtube"/>` (package visibility, not a permission) |
| Music privacy safeguards | Code unchanged in these areas; 23 music tests | Per-app Allow bound to the signing certificate; no notification callbacks; nothing about songs saved or sent; not in backups; a denied app is never started |
| Unit tests (Robolectric + Kotlin) | Gradle | **774 passed, 0 failed**, 4 skipped (need network, keys or downloads) |
| Lint | Gradle | 0 errors |
| Screen tests (every route and Settings category, dark/light, 360 dp; knowledge graph) | Robolectric + Roborazzi, run alone | **5/5**; 100 screenshots written |
| Screen tests in the long sequential run | Same, after the backend and unit suites | **1 failure** (`ScreensTest`). Its report was deleted by the clean APK build that followed. Not reproduced when run alone. Recorded as OBS-1 |
| Install on the phone, music, voice, wake word, knowledge graph, benchmark, GPU | — | **Not tested** (pending the owner's phone) |
| Tap-to-install | — | Expected to be refused as in dev.1 (BUG-4, open). Use `adb install -r` |

## Windows

| Item | How tested | Result |
|---|---|---|
| Installer build | `packaging/windows/build.py` | Built: 123 MB, sha256 `c2bb9e72…ec4754`, **not signed** (like all development builds). Build checks passed: runtime, no build-machine paths, 322 routes import, no user data or secrets, all DLL dependencies present |
| Fresh install, use, backup, uninstall, reinstall | Windows Sandbox | **34/34** |
| Upgrade from the validated 9.0.0 | Windows Sandbox (9.0.0 installer from its release folder, read-only) | **42/42**: memories, chats, settings, goals, events, documents and projects kept |
| Portable zip | Built and checksummed (15,543 files) | **Not launched** |
| Backend, Windows and Web logic | pytest with Node.js 22 | **1,327 passed, 0 failed**, 3 skipped (2 live Ollama, 1 old installer) |
| Test isolation | Full run with **no** `ABHIFY_DATA_DIR`; sha256 of every file in `%LOCALAPPDATA%\AbhifyAI` before and after the backend run and after all suites | **Unchanged** |
| Owner's laptop | — | **Not tested** |
| Music control | — | Not supported (a Windows music library was not approved) |

## Web

| Item | How tested | Result |
|---|---|---|
| Update from an installed 9.2.0-dev.1 | Headless Chrome, both builds copied from their release folders to temporary folders and served at the same address | Cache `abhify-v9.2.0-dev.1+ui920.1` replaced by `abhify-v9.2.0-dev.2+ui920.1`. The in-browser model cache (`webllm/model`) is kept as designed. New styles and app script served |
| Offline after first load | Network switched off and the server stopped | Opens; platform `web`; Chat, News and More tabs have no horizontal overflow (0 px at 390 px) |
| Hosts contacted | Network capture | Only its own address (`127.0.0.1`) |
| JavaScript errors | Console capture | None |
| Knowledge graph, firewall, shared rules | Node.js harness within the backend suite | Pass |
| In-browser AI model | — | **Not tested** (large download needs approval) |
| Real phone browser | — | **Not tested** |

## Release folder integrity

| Check | Result |
|---|---|
| `release/Abhify.AI-9.2.0-dev.2/` `SHA256SUMS.txt` (Android 1, Windows 15,545, Web 63 files) | All OK |
| 9.0.0, 9.1.0-dev.1, 9.2.0-dev.1 | All OK; nothing overwritten or deleted |

## Notes on the test process (not app defects)

1. The Windows build needs an absolute `--out-dir`. A relative one fails at the installer step with "Can't open output file".
2. A second Sandbox run started while the first was still closing could not clear the results folder. It passed when started after the first had closed.
3. The Web check waits for the app cache to be the only cache, but the in-browser model cache is also present (correct behaviour), so that wait runs to its limit. The result is unaffected; the check script should be relaxed (proposal 3 in the stabilization report).
4. A Web check that was stopped by a time limit left a headless test Chrome running; only that test process was stopped.
