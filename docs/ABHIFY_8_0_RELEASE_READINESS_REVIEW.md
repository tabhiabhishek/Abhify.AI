# Abhify.AI 8.0.0: release-readiness review

| Item | Value |
|---|---|
| Date | 2026-12-01 |
| Scope | Verification of the existing 8.0.0 workspace. No new features, no new version, build or package, no commits |

## 1. Workspace and Git status (checked, not taken from earlier reports)

| Item | Value |
|---|---|
| Branch / commit | `release/7.0.0` @ `f833603` ("Add project banner") |
| Tags | `v1.0.0`, `v7.2.1` (no new tag) |
| Uncommitted paths | 208: the 7.3.x–8.0 work plus this review |
| Version | `backend/version.py` 8.0.0; Android versionCode 8000099 (unchanged) |
| Release folders | 8 (7.2.1 … 8.0.0) |
| Release fingerprints | 82 artifact files: **identical** to the start of the stabilization cycle |
| Builds | `dist/windows` still ends at 8.0.0 (no new build) |
| Android emulator | None on this PC |
| Physical devices | None available |

## 2. Verification of the reported fixes

Each fix was re-checked in the source. Every regression test was also run against the **original 8.0.0 release frontend**, where it must fail, and against the workspace, where it must pass.

| Fix | Source check | Regression test | Fails on 8.0.0 build? | Passes now? |
|---|---|---|---|---|
| Web offline service worker (optional `mock-data.js`) | `sw.js` `OPTIONAL_SHELL`, per-file fetch + put, required files still fail | `test_service_worker_installs_without_desktop_only_files` | Yes | Yes |
| Navigation copy fix (new in this review, see §4) | `sw.js` clones before `return res`, only when `res.ok` | Same test (new assertions) | Yes | Yes |
| Phone More navigation (7.4–8.0 pages) | `renderMore()` "Plan & track" / "Abhi" | `test_phones_reach_every_sidebar_page_from_more` | Yes (9 pages missing) | Yes |
| Navigation labels ≥ 11 px | `styles.css` media rules | Viewport sweep: no longer flagged | (measured) | Yes |
| Desktop Knowledge navigation | LAUNCH `documents` entry | `test_every_sidebar_destination_has_a_live_launcher_entry` | Yes (`documents`) | Yes |
| Honest action-completion notes | `os_core.honest_answer` ×3, applied in `agent._finish`, `deviceChat`, `AppViewModel` | `test_honest_answer_cases_and_agent_finish`; JS/Kotlin shared cases | n/a (feature added in the pass) | Yes |
| Android Auto provider routing | `RoutePolicy` AUTO: the selected ready provider first | `ModelSwitch80Test` (5) | n/a (Kotlin; earlier code had no such ordering) | Yes |
| Long chat clipping | `.msg > .bubble { min-width: 0 }` + max-width | `test_markdown_nested_lists_chat_clipping_and_new_chat_shortcut` (new) + viewport sweep | Yes | Yes |
| Nested Markdown lists | `md()` nesting stack | Same new test (exact HTML for 3 cases) | Yes (flattened) | Yes |
| Home "New chat" shortcut | `os-ui.js` calls `newChat()` + `switchTab('chat')` | Same new test | Yes | Yes |

**Before this review,** three fixes (clipping, nested lists, the shortcut) were covered only by browser runs. They now have a direct test that fails on the 8.0.0 build.

## 3. Historical feature audit summary

`ABHIFY_8_0_COMPLETE_FEATURE_VERIFICATION.md` (matrix, 70+ features and groups, 7.0–8.0) was re-checked against fresh runs:

| Area | Result |
|---|---|
| **Windows** functional verification | **42/42 PASS**: chat with a real model tag, history (list, open, delete), identity, memory (create, edit, review, history, delete, excluded from semantic search), semantic and universal search, knowledge (upload, index, open from the sidebar, delete to trash), study (tracks, course, sections), calendar (preview, import, edit, page), focus (start, pause, resume, cancel), goals and habits, projects, task runner, news, Privacy Center, preferences, backup, voice status, models, deep links, no JS errors |
| **Web** functional verification | **13/13 PASS in 3 consecutive runs** (fresh browser profiles): browser-store memory, goals, calendar, study, Privacy Center, deep links, **service worker activated before and after other steps, offline reload**, no other host contacted, no JS errors |
| **Android** | JVM tests 669/0/4 + code review. **No on-device verification** |
| BLOCKED (unchanged) | Android device behaviour, real online-provider keys, image model (needs a download), Google Drive (owner decision) |
| NOT VERIFIED | On-device Web chat (needs a WebGPU model download) |

## 4. The Web offline discrepancy

**Symptom.** The isolated checks activated the service worker, but the integrated Web test reported "redundant" every time.

**Method.** I extended the test harness to subscribe to Chrome's `ServiceWorker` DevTools events (worker errors and version states), then instrumented a copy of `sw.js` in the test folder only, so every failure named the file involved.

**Findings:**
1. **The integrated failure was environmental, not the app.** Chrome reported `InvalidAccessError: Failed to execute 'put' on 'Cache': Entry already exists` on random entries (`./`, `./index.html`, `./styles.css`). Each install failed within about 0.1 s, one worker after another.
   - The test's Chrome profile sat in a deep folder (`…\scratchpad\verify80\chrome_w`). Chrome's Cache Storage files under it exceed Windows' 260-character path limit, and Chrome reports the failed write as "Entry already exists". The longest existing Cache Storage path there was 251 characters, before the entry files.
   - **With a short profile path, the identical test passes 13/13.** This was repeated 3 times; Chrome reported no service-worker errors in any of them.
   - Real browser profiles live in short paths (`…\Google\Chrome\User Data\Default\…`).
   - **Harness fix:** profiles now go in a short temp folder (`v80p-*`). Coverage is unchanged: the same checks, including offline install, activation and offline reload.
2. **A real app defect, found by the same instrumentation and fixed.** On online page loads the service worker copied the response *after* handing it to the page, so the copy threw "Response body is already used" and **the offline copy of the page never refreshed**. It could also have stored an error page as the offline shell.
   - **Fix:** clone before returning, and only for `res.ok`. This uses the same pattern the asset branch already uses.
3. **Install robustness.**
   - Before: `cache.add`, a first-time install aborting on any single failure.
   - Now: fetch (HTTP-cache bypass) → require 200 unless optional → `put`. If a `put` is rejected but the entry is in the cache anyway, that is accepted.
   - Required files still fail the install. This was verified by removing a required file → "redundant".
4. **GitHub Pages compatibility.** Served from a subpath (`/Abhify.AI/`) on a fresh profile, the app's own registration **activated** and an offline reload loaded the app. The `./` paths are relative.

**Dedicated checks** (`scratchpad/sw_check.py`):

| Build | Result |
|---|---|
| The 8.0.0 release build | "redundant" (the original defect) |
| The workspace build | "activated" |
| A required file missing | "redundant" |
| Subpath hosting | "activated" |

## 5. Results by platform

| | Windows | Web | Android |
|---|---|---|---|
| Automated tests | Backend pytest 1,157 / 0 / 3 (includes all JS harnesses) | JS harnesses inside pytest; local engines 33/33 × 3 time zones | JVM 669 / 0 / 4; lint 0 errors |
| Functional (browser + real local models) | 42/42 | 13/13 × 3 | — |
| Responsive (276 page/width/theme combinations) | 0 overflow or clipping, 0 JS errors | Same UI | — |
| Windows Sandbox | Last run on the 8.0.0 installer: 41/41 upgrade + 34/34 fresh. **Not re-run** (no new installer allowed) | — | — |
| Physical device | **Not performed** | **Not performed** (real phone browsers) | **Not performed** |

## 6. Test commands and exact counts

| Command | Result |
|---|---|
| `PATH=/d/AndroidDev/node-v22.23.5-win-x64:$PATH backend/.venv/Scripts/python -m pytest -q -p no:cacheprovider backend/tests` | **1,157 passed, 0 failed, 3 skipped** |
| `cd android; JAVA_HOME=D:/AndroidDev/jdk17 GRADLE_USER_HOME=D:/AndroidDev/gradle-home; unset ANDROID_USER_HOME; ./gradlew --offline -q testDebugUnitTest --rerun lintDebug` | **669 run, 0 failed, 4 skipped; lint 0 errors** |
| `scratchpad/verify80.py` (full) | **Desktop 42/42, Web 13/13** |
| `WEB_ONLY=1 scratchpad/verify80.py` × 2 | **Web 13/13, 13/13**, 0 service-worker errors |
| `scratchpad/viewports80.py` (stabilization cycle; CSS unchanged since) | **276/276 clean** |
| `scratchpad/sw_check.py` | As in §4 |

**Tests added in this review:**
- `test_markdown_nested_lists_chat_clipping_and_new_chat_shortcut`;
- new assertions in `test_service_worker_installs_without_desktop_only_files`.

Nothing was weakened or skipped.

## 7. Model execution verification

| Check | Result | Evidence |
|---|---|---|
| The selected model answers | Picked llama3.2 while the default is qwen2.5 → answer tag "llama3.2:latest" | verify80 (this review) |
| Labels show the real runtime model | The tag comes from Ollama's own response (`served_by`), not the setting | Code + E2E |
| Switching both ways through the UI | llama3.2 → qwen2.5 → llama3.2, each correct | Previous cycle E2E |
| Missing model | HTTP 400 with a plain message, no silent substitute | Reproduction + tests |
| Auto routing (Android) | Selected ready provider first, then priority order; fallbacks show a notice | `ModelSwitch80Test` (JVM) |
| No false success | Honest note when no tool ran | Tests + real llama3.2 |
| Permission / confirmation | No proposal without the permission and the switch; Do it re-checks (403 if revoked) | Tests |
| Home recommendation | This PC (RTX A2000 12 GB): none, correctly | Real check |

**Constraints respected:** no models downloaded, no providers activated.

## 8. UI/UX and responsive verification

- Pages: Home, Chat, Study, News, More and the other 18 pages.
- Sizes: 360, 390, 430, 768, 1280, 1440 px, in dark and light mode.
- Result: no horizontal overflow, no element sticking out without its own scroll area, no JS errors.
- Navigation labels ≥ 11 px. Every page is reachable at phone width via More.
- 0 unlabelled controls on the checked pages. Reduced motion is respected.

## 9. Unverified physical-device scenarios

| Device | Still needs checking |
|---|---|
| **Android phone** | Install over 7.8/8.0 (same certificate); chat with the phone model and providers; Auto routing labels; voice-first; text from an image (ML Kit); habit reminder notifications; Home model card; keyboard and Back behaviour; TalkBack |
| **Windows laptop** | Install or upgrade; real microphone (Whisper); voice-first; image model (after an approved download); window resizing; offline use; overview and recommendation on that laptop's hardware |
| **Phone browser (Web app)** | Offline after one load on real Chrome (Android) / Safari (iOS); on-device model (WebGPU) download and chat; installability |
| **All** | The pending checklists from the 7.4, 7.5, 7.8 and 8.0 reports |

## 10. Known limitations and risks

| Item | Status |
|---|---|
| APK signed with the development certificate; installer not Authenticode-signed | Blocks a public release |
| No physical validation of anything after 7.2.1 | Main risk |
| Online providers tested with mocks only | Risk if used |
| Image questions never tested with a real image model | Limitation |
| Android reminders can arrive up to about 15 minutes late (WorkManager) | Documented |
| The default user name "Abhi" collides with the assistant identity | Approval needed |
| Android A5 (synced mode after restart, legacy hidden) and A6 (Continue label) | Documented |
| 208 uncommitted paths: a disk failure would lose work | **Commit approval recommended** |
| Note for future test writing | Windows path limits affect deep test folders (Chrome profiles, pytest temp folders). The harnesses now use short temp paths |

## 11. Ready for physical validation?

**Yes, once a development build is made.**
- The **installed** 8.0.0 build predates this cycle's fixes: Knowledge navigation, honest notes, Android Auto routing, phone More, Web offline. Testing it would re-find fixed bugs.
- The **workspace** can be tested on this PC directly (Windows app and Web).
- A phone needs a new APK, and a laptop needs a new installer. See §14 (proposal only).

## 12. Suitable for personal/internal use?

**Yes, subject to the physical checks:**
- every automated, functional and responsive check passes;
- the known defects are fixed;
- nothing leaves the device without consent.

Use it on your own devices. Keep backups, and treat device-specific behaviour (voice, OCR, notifications, phone models) as unverified until checked.

## 13. What remains before a production-signed public release

1. **Physical validation** on at least one Android phone, one Windows laptop and phone browsers (§9), with fixes for anything found.
2. **Owner signing:**
   - an Android release keystore (Play App Signing or your own);
   - a Windows code-signing certificate (see `ABHIFY_AI_SIGNING_PREPARATION.md`).

   I never create or handle keys.
3. **Commit and tag** the 7.3.x–8.0 work (approval), then a release build from the committed source.
4. Decisions on the open approval items: default names, image model, provider-key testing, exact-alarm reminders.
5. Public-release extras: privacy policy text, store listing, crash reporting, and a licence decision (the repository has no licence).

**Automated tests passing does not make the app production-ready.** It isn't yet.

## 14. Proposed build plan for physical validation (not done; awaiting approval)

Version naming is your decision; I won't overwrite `8.0.0`. Options:
- **`8.0.1-dev.1`** (Android versionCode 8000101) — recommended, a development build of the fixes; or
- rebuild "8.0.0" into a new folder with a `-build2` suffix, as in 7.5.

**Steps (only after approval):**
1. Run the full regression again.
2. Android `assembleDebug` with the existing development certificate (`1d2d1fdb…`); verify versionCode, certificate and permissions (must equal 8.0.0).
3. Windows `packaging/windows/build.py` from `requirements.lock` into a new `dist/windows/<version>`. Then the Sandbox upgrade from 7.2.1 and a fresh install.
4. Copy the Web standalone build from the workspace (no `mock-data.js`) and verify the service worker activates (`sw_check`).
5. Assemble a **new** `release/Abhify.AI-<version>/` with checksums; never overwrite existing folders.
6. Publishing to GitHub (Web demo on gh-pages) would be a separate approval.

## 15. Files changed in this review

| Area | Files |
|---|---|
| App | `frontend/sw.js` (install: fetch + put with the match fallback; navigation clone fix and `res.ok` guard) |
| Tests | `backend/tests/test_os_js_80.py` (new nested-list/clipping/shortcut test; extended service-worker assertions) |
| Docs | This review |
| Test harness (scratchpad, outside the repo) | `cdplib.py` (records `ServiceWorker` events), `verify80.py` (short profile paths; optional instrumentation env var), `sw_check.py`, `swdiag2.py` |

**Left on disk for you to remove** (test folders I created; the safety check blocked my removal of `C:\v8`): `C:\v8\`, plus temp folders `%TEMP%\v80p-*`, `swp-*`, `ghp-*`, `md-*` and `abhify-verify-*`. None holds user data.

## Recommendation

**Ready for physical validation**, and **ready for personal/internal use subject to physical checks**, once a new development build is approved (§14).

**Not ready for a production-signed public release.** The blockers are physical validation, owner signing and committed source.
