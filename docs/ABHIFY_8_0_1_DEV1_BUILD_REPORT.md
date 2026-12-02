# Abhify.AI 8.0.1-dev.1: development build report (physical validation)

| Item | Value |
|---|---|
| Date | 2026-12-01 |
| Approved scope | A development build for the owner's physical validation on his Windows laptop and Android phone |
| Not approved | Public release, production signing, commit, tag, push, merge, deployment. None of these were done |

## 1. Build details

| Item | Value |
|---|---|
| Source | The stabilized 8.0.0 workspace: `release/7.0.0` @ `f833603` + uncommitted 7.3.x–8.0.1 changes (209 paths) |
| Version change | 8.0.0 → **8.0.1-dev.1** in `backend/version.py`, `frontend/sw.js` (`CACHE_VERSION abhify-v8.0.1-dev.1`, `SHELL_REV ui80.1`), `frontend/app.js` (`CACHE_HINT`), `android/app/build.gradle.kts` (versionCode **8000101**, versionName **8.0.1-dev.1**); CHANGELOG and README updated; two version-pin tests updated (`test_web_desktop_61/70`) |
| Code changes | None besides the version (the fixes are the reviewed stabilization fixes) |
| Database / permissions | Unchanged: SQLite schema 7, Android ChatDb 17; Android permissions identical to 8.0.0 |
| Signing configuration | Unchanged: Android uses the default debug keystore (`%USERPROFILE%\.android\debug.keystore`, file SHA-256 `6cc847ae…` before and after) |
| Android build | `JAVA_HOME=D:/AndroidDev/jdk17 GRADLE_USER_HOME=D:/AndroidDev/gradle-home; unset ANDROID_USER_HOME; ./gradlew --offline -q testDebugUnitTest --rerun lintDebug assembleDebug` (stale APK packaging outputs cleared first) |
| Windows build | `py -3.11 packaging/windows/build.py` from `requirements.lock` (283 routes; path, package and secrets checks passed) |

## 2. Output locations

| File | Location |
|---|---|
| Android APK | `release/Abhify.AI-8.0.1-dev.1/android/Abhify.AI-8.0.1-dev.1-debug.apk` |
| Windows installer | `release/Abhify.AI-8.0.1-dev.1/windows/installer/Abhify.AI-8.0.1-dev.1-Setup.exe` (+ `INSTALL.html`, `RELEASE_NOTES.md`) |
| Checksums | `release/Abhify.AI-8.0.1-dev.1/android/SHA256SUMS.txt`, `…/windows/SHA256SUMS.txt` |
| Manifest | `release/Abhify.AI-8.0.1-dev.1/manifests/release-manifest.json` |
| Docs | `release/Abhify.AI-8.0.1-dev.1/docs/` |
| Build output (source of the installer) | `dist/windows/8.0.1-dev.1/` |

Not built, per scope: no portable zip and no Web package. The Web app's fixes are in `frontend/` and can be served from the workspace.

## 3. Identifiers, signing and checksums

| | Android APK | Windows installer |
|---|---|---|
| Identity | Package `ai.abhify.android`, versionCode **8000101**, versionName **8.0.1-dev.1** | Product "Abhify.AI", DisplayVersion **8.0.1-dev.1** (per-user install, same uninstall key as 8.0.0) |
| Signing | **Development certificate**, verified with APK Signature Scheme v2. Certificate SHA-256 `1d2d1fdb0b2dc934ca9a9e722fa6c03d9f039f408b0c68b0a4ff3fa22fe6246f`, SHA-1 `af35de7a41dfc10b7814b229e3ff4e25501b6351`; the same certificate as 8.0.0 and all 7.x builds | **Not Authenticode-signed** (`Get-AuthenticodeSignature`: NotSigned). Windows SmartScreen will warn |
| Size | 84,864,398 bytes | 128,559,055 bytes |
| SHA-256 | `3ef4016bb44c5b2f041737e33c21388d05e4a781514a3b41bc72dda8fcb4c837` | `ab4b1ea70fc88b5c4c925dc3645466dfbd7d626cdfe704536326ed4e9f135977` |
| Upgrade compatibility | Higher versionCode (8000101 > 8000099) and the same certificate, so it installs **over** 8.0.0 without losing data | Installs over 8.0.0, keeps data, makes a pre-upgrade backup (verified in the Sandbox) |
| Permissions | Identical to 8.0.0 (`aapt2 dump permissions` diff: none) | — |

## 4. Windows Sandbox results (networking disabled; no Ollama)

| Run | Result | Notes |
|---|---|---|
| **A. Upgrade from 8.0.0** (the real 8.0.0 installer, app running during the upgrade, a stray runtime process present) | **42/42** | `upgrade_installs_new_version` 8.0.0 → 8.0.1-dev.1 in 40 s; pre-upgrade backup created; `upgrade_preserves_memory`; **`upgrade_preserves_user_data`**: conversation 1→1, setting kept (`answer_detail=concise`), goal kept, calendar event kept, document file kept; consent state carried over unchanged |
| **B. Fresh install** | **34/34** | First launch, setup state, health, Privacy Center new-install questions, goals/habits, jobs/research/actions, 8.0 features, backup, uninstall keeps data, reinstall keeps memory |
| Extra: upgrade from 7.2.1 | **42/42** | Data kept for the features 7.2.1 had (conversation, setting, document; goals and calendar didn't exist yet); consent keeps 7.2.1 behaviour |

**Sandbox script additions in this build (test coverage only):**
1. `upgrade_preserves_user_data` seeds a conversation, a setting, a goal, a calendar event and a document in the previous version and checks them after the upgrade.
2. The consent upgrade check now expects "unchanged" when upgrading from a version that already had the Privacy Center (7.3+). From 7.2.1 the old expectation still applies.

**Not checkable in the Sandbox:** models. Ollama isn't installed there, and the installer never touches Ollama's model folder. Check models on the laptop.

## 5. Automated test counts (on the build source)

| Suite | Result |
|---|---|
| Backend pytest (with Node; all JS harnesses) | **1,157 passed, 0 failed, 3 skipped** |
| Android JVM tests | **669 run, 0 failed, 4 skipped** |
| Android lint | **0 errors** |
| Packaging tests after the build (`test_packaging*.py`, `test_privacy_721.py`) | 47 passed, 1 skipped; then 16 passed, 1 skipped (after the Sandbox script change) |
| Functional browser verification (readiness review, same code apart from the version) | Desktop 42/42, Web 13/13 × 3 |

## 6. Preserved artifacts

- **All 82 existing release files** (7.2.1 … 8.0.0) are byte-identical to the fingerprints taken at the start of the stabilization cycle.
- The 8.0.0 installer in `dist/windows/8.0.0/` is unchanged (`69260789…`).
- No existing folder was overwritten. The assembly script refuses an existing `release/Abhify.AI-8.0.1-dev.1`, and `build.py` refuses an existing `dist` version folder.
- **Not done:**
  - no Git commit, tag, push, merge or deployment (`git log` still at `f833603`; tags `v1.0.0`, `v7.2.1`);
  - no changes to signing keys or configuration;
  - no models downloaded, no user data touched.

## 7. Physical validation checklists (for you; nothing below has been done on a real device)

**Before you start:**
- **Windows:** make a backup (System & data → Backup). The installer also makes one automatically.
- **Android:** use Backup in Settings if you want a copy. **Don't uninstall the old app**; install the APK over it.

### 7.1 Windows laptop (`Abhify.AI-8.0.1-dev.1-Setup.exe`)

| # | Area | Steps | Expected | Result |
|---|---|---|---|---|
| W1 | Upgrade | Run the installer over 8.0.0 (or 7.x) with the app open | Installs; the app restarts; About/health shows 8.0.1-dev.1; your chats, memories, goals and documents are still there | |
| W2 | First launch / offline launch | Restart Windows; start the app with Wi-Fi off | Opens; local chat works (Ollama running); News says it's offline | |
| W3 | Local model | Chat with your default model | The answer shows "qwen2.5 · N tok/s" (the real model) | |
| W4 | Model switching | Model chip → llama3.2 → ask; switch back → ask | Each answer is tagged with the chosen model; Settings' default unchanged | |
| W5 | Chat & history | New chat, rename via history, delete one, search history | Works; the deleted chat is gone after a restart | |
| W6 | Honest answers | "Create a task called buy milk" (Abhi actions off) | The answer ends with the note "nothing was actually created…" | |
| W7 | Memory | Memory & history: add, edit (keep days, purpose), weekly review, delete | Changes persist after a restart; the deleted memory is not used or found | |
| W8 | Semantic search | Privacy Center: allow local search + memories; search by meaning | Finds your items; a deleted memory is not listed | |
| W9 | Documents | Sidebar **Knowledge** (fixed) → upload a PDF/TXT → ask about it | Opens; indexed; the answer cites the document; delete moves it to trash | |
| W10 | Study | Choose a course, open a lesson, answer MCQs | Lesson written by the local model; progress saved | |
| W11 | Tasks & goals | Projects / AI Task Runner; Goals & habits; set a habit reminder 2 min ahead | Saved; the reminder toast appears once while the app is open | |
| W12 | Calendar | Import a real `.ics`; edit an event | Events shown; edits persist | |
| W13 | Focus | Start 1 min, pause, resume; let it finish | Counted in today's minutes | |
| W14 | News | Open News online; categories; Read in app | Headlines with source and time | |
| W15 | Privacy Center | Open; toggle one switch; restart | The choice persists | |
| W16 | Settings | Change answer style and theme; restart | Persist | |
| W17 | Navigation / layout | Resize the window from full screen to narrow; use Ctrl+K; More at narrow width | No cut-off text; More lists Calendar, Focus, Goals, Skills, Research, Abhi actions, Overview, Voice-first, Image | |
| W18 | Abhi overview & actions | Overview page; allow Abhi actions + goals; "add goal Test" → Do it → Undo | Works; Undo removes it | |
| W19 | Error handling | Stop Ollama, ask something | A clear message; nothing crashes | |
| W20 | Data after restart | Restart the app and Windows | Everything from W5–W18 still there | |
| W-P1 | **Microphone (pending hardware)** | Voice input / voice-first mode | Transcribes; "stop" ends voice-first | |
| W-P2 | **Image answers (pending a model)** | Only after you approve and download an image model | — | |

### 7.2 Android phone (`Abhify.AI-8.0.1-dev.1-debug.apk`)

| # | Area | Steps | Expected | Result |
|---|---|---|---|---|
| A1 | Upgrade | Install the APK over the installed app (allow the install from your file manager) | "Update", not "conflict"; your chats, memories, goals and documents are still there | |
| A2 | First launch / offline | Airplane mode; open the app | Opens; on-phone chat works if a model is installed | |
| A3 | Model selection | Model chip: pick the phone model; ask | The answer comes from the phone model (label) | |
| A4 | Auto routing | If you use online providers: choose a provider in AI Providers, set Auto | The chip shows "Auto · <that provider>"; the answer comes from it | |
| A5 | Chat & history | New chat, history, delete | Works; persists | |
| A6 | Honest answers | "Create a task called buy milk" | The answer has the "nothing was actually created" note | |
| A7 | Memory | Add, edit, weekly review, delete | Persists; deleted ones not used | |
| A8 | Semantic search | Knowledge Center search | Finds your items | |
| A9 | Documents | Documents: import a PDF; ask about it | Indexed; cited | |
| A10 | Study / Career | Course, lesson, MCQs | Works offline with the phone model | |
| A11 | Tasks & goals | Projects to-dos; Goals & habits | Saved | |
| A12 | Calendar | Import an `.ics` from Files | Events shown | |
| A13 | Focus | Start / pause / finish | Counted | |
| A14 | News | Online | Headlines with sources | |
| A15 | Privacy | Privacy Center switches | Persist | |
| A16 | Settings | Theme, answer style | Persist | |
| A17 | Navigation / layout | Every bottom tab and More row; keyboard open in chat; Back | Nothing hidden behind the keyboard; Back closes dialogs first | |
| A18 | Overview & model card | More → Abhi overview; Home | Overview loads; a model card only if a better model fits your phone | |
| A19 | Data after restart | Restart the phone | Everything still there | |
| A-P1 | **Microphone (pending)** | Talk / Voice-first chip | Works; "goodbye" ends voice-first | |
| A-P2 | **Notifications (pending)** | Habit reminder 15 min ahead | One notification (can be up to about 15 min late) | |
| A-P3 | **Image OCR (pending)** | More → Text from an image | Text recognised (asks first) | |

Report the result column back, and I'll fix anything that fails in the workspace.

## 8. Known limitations and risks

- **Development signing only:** the APK uses the debug certificate and the installer is unsigned. Not suitable for public distribution.
- **No physical validation yet:** voice, OCR, notifications, phone models, providers and real laptop hardware are all untested on devices.
- **Online providers:** tested with mocks only.
- **Image questions:** need an image model download (not approved).
- **Android reminders:** may be up to about 15 minutes late.
- **Default user name:** "Abhi" (collides with the assistant identity; approval item).
- **Uncommitted source:** the 7.3.x–8.0.1 work (209 paths) is not committed. A commit is recommended once you're satisfied with physical testing (needs approval).
- **Low disk space on C:** about 7.9 GB free. Large model downloads or Sandbox runs need more room.
