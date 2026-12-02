# Abhify.AI 8.2.0: Stable Baseline

Status: **stable development baseline**, as of 2026-12-02.

## 1. Stable version

| Item | Value |
|---|---|
| Version | **8.2.0** |
| Android | `ai.abhify.android` · versionName 8.2.0 · versionCode **8020099** |
| Windows / Web | backend 8.2.0 · service worker `abhify-v8.2.0` · SHELL_REV `ui82.0` |
| Database schemas | Windows schema 7 · Android DB schema 17 (unchanged since 8.0.0) |
| Git | Tag **`v8.2.0`** (annotated, `b648683`) → commit **`440919cb6df66e46ce4531313ec1935fc01d5c4f`**, pushed to `origin/main` and verified (`git ls-remote`). |
| Physical validation | **Passed, as reported by the owner** (2026-12-02) on their Android phone and Windows laptop. I did not observe these checks myself. |

## 2. Release folder and artifacts

Location: `D:\Abhify.AI\release\Abhify.AI-8.2.0\`. It is git-ignored; packages are not stored in Git.

| Artifact | Size | SHA-256 |
|---|---|---|
| `android/Abhify.AI-8.2.0-debug.apk` | 84,903,634 B | `ebf7c8ec5aba8c6c79b8d7e3c3b044ed5699267ef36604142629c733ece0500a` |
| `windows/installer/Abhify.AI-8.2.0-Setup.exe` | 128,551,569 B | `4e94a1d9113fc499ec5c0ec7c98dbe1c180b3285de33537815429dd74cab7f36` |
| `windows/portable/Abhify.AI-8.2.0-Portable.zip` | 15,523 files inside | `cfbdd9a1edaee8852ad20c04326c9a152a51d287ec038a0aa7ee198d7fd04e87` |
| `web/standalone/` | 56 files | per file in `web/SHA256SUMS.txt` |

The folder also holds `manifests/release-manifest.json`, per-folder `SHA256SUMS.txt` files and `docs/` (final report, changelog, README, complete documentation, privacy access matrix). All checksums were re-verified on 2026-12-02: 1 + 15,525 + 56 entries, no mismatch.

**Signing:**
- **Android:** development (debug) certificate, SHA-256 `1d2d1fdb0b2dc934ca9a9e722fa6c03d9f039f408b0c68b0a4ff3fa22fe6246f`. It is the same certificate as every 7.x and 8.x build, so updates install in place.
- **Windows:** the installer is **not Authenticode-signed**.
- **Neither package is production-signed.**

## 3. Major changes up to 8.2.0 (from 7.2.1)

| Version | Changes |
|---|---|
| 7.3–7.4 | Unified consent (Privacy Center), memory review, semantic search, Calendar (.ics), Focus |
| 7.5–7.8 | Today with Abhi, goals & habits, skills & jobs, research notebooks, Abhi actions (preview, confirm, undo) |
| 7.9–8.0 | Image questions (Windows local model, optional) and text from images (Android); Abhi overview and monthly review; voice-first mode; multi-step plans; AI-suggested actions (off by default); habit reminders |
| 8.0.1 | Stabilization: Web offline cache fixed, every page reachable on phones, honest-action notes |
| 8.1.0 | The Abhify logo look: logo palette, particle-halo orb with the A-mark, background and motion |
| 8.1.1 | Calm Android Home, compact answer actions, "change the model" opens the model picker on all platforms |
| 8.2.0 | UI audit: one name per thing, calmer Home with pinnable shortcuts, launcher lists every page once, Knowledge as one home (Android), recent items first in search, first-run tour |

Details: `CHANGELOG.md` and `docs/ABHIFY_8_2_0_FINAL_REPORT.md`.

## 4. Test results and validation

| Check | 8.2.0 build (2026-12-01) | Stable re-run (2026-12-02) |
|---|---|---|
| Backend + JS harness | 1174 passed / 0 failed / 3 skipped | see the completion report |
| Android unit tests | 678 / 0 / 4 | see the completion report |
| Android lint | 0 errors | see the completion report |
| Web screenshot sweep | 52 shots, no overflow, no JS errors | see the completion report |
| Windows Sandbox | upgrade from 8.1.1 42/42 · fresh 34/34 | see the completion report |
| Physical validation | — | Owner-reported pass (Android phone, Windows laptop) |

## 5. Known limitations

- **Signing:** packages are not production-signed (see section 2). Windows SmartScreen will warn when you install.
- **Models:**
  - The real image model (Windows) was not tested end to end; downloading it was never approved.
  - Small phone models (0.5B) give weak answers. Use a larger phone model or an optional online provider.
- **Web:** needs WebGPU for on-device AI; image questions are not offered.
- **Android screens:** verified by unit tests and the owner's phone only (no emulator on the build PC).
- **Google Drive sync/backup:** code exists but is hidden (`DATASYNC_VISIBLE=false`) and not connected.
- **Default user name:** it is "Abhi", the same as the assistant's name. This is still open and needs a decision.

## 6. Platform independence (unchanged rule)

- Android, Windows and Web are **separate installations**. Each has its own local data, models, memory, settings and runtime.
- There is no shared backend and no automatic synchronization; nothing makes one platform depend on another.
- Each platform chooses its AI model from its own hardware.

## 7. Local-first AI and privacy

- **Local by default:** AI runs on the device (Ollama on Windows, llama.cpp on Android, WebLLM in the browser) and works offline.
- **Online providers** (Gemini, Groq, OpenRouter, custom) are optional. They use the user's own keys, are off until set up, and every online request discloses what is sent.
- **Default-deny consent:** the Privacy Center holds every cell. New capabilities start off or undecided. AI-suggested actions need their own permission.
- **No telemetry.** Keys never go into backups.
- **Abhi actions:** consequential actions are always previewed, confirmed and undoable.

## 8. Installation and upgrade

| Platform | How | Data |
|---|---|---|
| Android | Sideload `Abhify.AI-8.2.0-debug.apk`. It installs over any 7.x/8.x build (same certificate, higher versionCode). | Kept |
| Windows | Run `Abhify.AI-8.2.0-Setup.exe` (per user, no admin), or unzip the portable build and run `Start Abhify.AI.vbs`. | Kept, with a pre-upgrade backup (Sandbox-verified from 8.1.1 and earlier versions) |
| Web | Serve `web/standalone/` over HTTPS or localhost. | Stays in that browser |

## 9. Git references

- **Tag:** `v8.2.0` (annotated, message "Abhify.AI 8.2.0: stable baseline").
- **Remote:** `https://github.com/tabhiabhishek/Abhify.AI` (branch `main`).
- **Commit:** `440919cb6df66e46ce4531313ec1935fc01d5c4f` (pushed to `origin/main` and verified). GitHub release `v8.2.0` = Latest (Web zip only), and the live demo was refreshed. Details: `docs/ABHIFY_8_2_0_STABLE_RELEASE_COMPLETION_REPORT.md`.
- **Previous tags:** `v7.2.1` (stable) and `v1.0.0` (original baseline). Neither was moved.

## 10. Rules for future development

All work starts from this baseline. The mandatory rules are in **`docs/ABHIFY_DEVELOPMENT_BASELINE.md`**. The proposed next milestones are in **`docs/ABHIFY_POST_8_2_0_ROADMAP.md`** (proposal only, nothing implemented).
