# Abhify.AI 8.0.0: final stabilization report

| Item | Value |
|---|---|
| Date | 2026-12-01 |
| Cycle type | Verification, bug fixing and UI/UX polish only. No new features, no new version, build or package, no commits |

## 1. Baseline and workspace state

| Item | Value |
|---|---|
| Branch / commit | `release/7.0.0` @ `f833603`; tags `v1.0.0`, `v7.2.1` |
| Version | 8.0.0 (Android 8000099), unchanged |
| Uncommitted paths | 203 at the start, 207 at the end (the 4 new reports here; the previous cycle's files are included in both) |
| Release folders | 8: 7.2.1, 7.3.0-dev.1, 7.3.2-dev.1, 7.4.0-dev.1, 7.5.0-dev.1 (+ superseded build1), 7.8.0-dev.1, 8.0.0 |
| Release fingerprints | 82 files fingerprinted at the start and at the end: **identical** |
| Starting point | Backend 1,154 / 0 / 3 and Android 669 / 0 / 4 from the previous cycle; known issues per `ABHIFY_8_0_FINAL_IMPLEMENTATION_REPORT.md` |
| Emulator | No Android emulator image on this PC |

## 2. Historical feature audit and matrix

`ABHIFY_8_0_COMPLETE_FEATURE_VERIFICATION.md` covers every 7.0–8.0 changelog feature, navigation and offline behaviour, each with a status and evidence.

| Result | Features |
|---|---|
| **PASS** | Chat, history, model picker and switching, identity, Markdown, honest notes, memory (create, edit, review, history, delete, excluded from search), semantic and universal search, knowledge (upload, index, delete, sidebar), study (tracks, courses, sections, browser store), calendar, focus, goals and habits, projects, task runner, news, Privacy Center, preferences, backups, voice status, Model Library, recommendation, Abhi actions, plans, AI suggestions on Windows, deep links, Web independence |
| **PARTIAL** | Online providers (real keys never tested) |
| **Fixed this cycle** | Web offline (FAIL → PASS); phone access via More (INACCESSIBLE → PASS); navigation label size |
| **Re-verified fixes from the previous cycle** | Knowledge sidebar (REGRESSION → PASS), false "done" claims, Android Auto routing, chat clipping, nested lists |
| **BLOCKED** | All Android on-device behaviour (no phone or emulator), real provider keys, image model (needs a download), Google Drive (owner decision) |
| **NOT VERIFIED** | On-device Web chat (needs a model download); the service worker inside the full harness flow (it passes in dedicated checks) |

## 3. Bugs

| ID | Bug | Status | Files |
|---|---|---|---|
| S1 | Web package's offline service worker never installed (at least since 7.2.1) | **Fixed** | `frontend/sw.js` |
| S2 | 7.4–8.0 pages not reachable from More at phone width | **Fixed** | `frontend/app.js` (`renderMore`) |
| S3 | 10.5–10.9 px navigation labels | **Fixed** | `frontend/styles.css` |
| — | Default user name "Abhi" collides with the assistant's identity; Android A5/A6 quirks | **Not fixed** (approval / legacy, documented) | — |

**Tests:**
- New: `test_service_worker_installs_without_desktop_only_files`, `test_phones_reach_every_sidebar_page_from_more` (in `backend/tests/test_os_js_80.py`).
- Changed or weakened: none.

## 4. UI/UX changes by platform

| Platform | Changes |
|---|---|
| **Windows / Web** | More gains "Plan & track" and "Abhi"; navigation labels ≥ 11 px; offline Web restored |
| **Android** | No code change this cycle. Reviewed: keyboard insets, Back, More rows, wrapping dialog buttons |
| **Measured** | 276 page/width/theme combinations with 0 overflow, 0 clipping, 0 JS errors (360, 390, 430, 768, 1280, 1440 px; dark + light) |

Details: `ABHIFY_8_0_CROSS_PLATFORM_UI_UX_AUDIT.md`.

## 5. Model selection and execution

| Platform | Result |
|---|---|
| Windows | The chosen model really answers (llama3.2 picked while the default is qwen2.5 → tag "llama3.2:latest · 35.4 tok/s"). Switching through the UI was verified last cycle (3/3). Missing models are refused, never swapped |
| Android | Routing fixed last cycle; JVM-verified |
| Web | One loaded on-device model |

- **Home recommendation:** on this PC, correctly none.
- **Cross-platform:** model settings are stored separately per platform and can't interfere.
- Details: `ABHIFY_8_0_MODEL_AND_TOOL_RELIABILITY_REPORT.md`.

## 6. Command and tool execution

Actions run only after the permission checks, the action type's switch, strict validation, a preview and Do it. The rules verified:
- false success claims get an honest note;
- denial stops execution;
- invalid arguments are rejected;
- failures are logged as failed.

Small models aren't trusted with tool calling.

## 7. Platform independence

| Platform | Result |
|---|---|
| Web | Ran without a backend and contacted **no other host** |
| Windows | Backend on 127.0.0.1; new routes local-only |
| Android | Own app storage, no PC needed |

No automatic sync anywhere.

## 8. Test commands and exact counts

| Suite | Result |
|---|---|
| Backend pytest (with Node; all JS harnesses) | **1,156 passed / 0 failed / 3 skipped** |
| Android `testDebugUnitTest` | **669 / 0 / 4** |
| Android `lintDebug` | **0 errors** |
| Functional verification | **Desktop 42/42; Web 11/12** |
| Viewport sweep | **276/276 clean** |
| Service-worker checks | Release build "redundant"; fixed build "activated"; a missing required file still fails |

## 9. Performance

| Measure | Result |
|---|---|
| Page ready | 360 ms |
| Home render | 14 ms |
| 500 messages render | 405 ms |
| Scrolling a long chat | 17.4 ms per frame |

These were measured on 2026-11-27 with the same code paths. This cycle's changes are a CSS size rule, More entries and the service-worker install loop, none of which affects rendering hot paths. A real local suggestion took 3.1 s once the model was loaded.

## 10. Accessibility

- 0 unlabelled controls on the checked pages.
- Focus is visible; status regions are announced.
- Reduced motion is respected.
- Navigation labels are ≥ 11 px.
- Every page is reachable at phone width (S2).

## 11. Physical-device validation

**Not performed in this cycle.**
- No Android phone or emulator.
- No second laptop.
- No Windows Sandbox run, because it needs an installer, which this cycle forbids.

To test on devices, a new development build is required. **Approval is needed.**

## 12. Remaining risks and approval-required items

1. A development build for device testing (APK + installer).
2. The default names: the assistant "Abhify" → "Abhi", and the user default "Abhi".
3. Chat-model tool calling (architecture).
4. Sidebar regrouping / Android navigation restructuring.
5. Exact-alarm reminders (a new permission).
6. Downloading an image model to verify vision.
7. Real provider keys for online testing.

## 13. Files changed in this cycle

| Area | Files |
|---|---|
| Code | `frontend/sw.js`, `frontend/app.js`, `frontend/styles.css` |
| Tests | `backend/tests/test_os_js_80.py` (2 new tests) |
| Docs | The 5 reports listed at the top of this document; `ABHIFY_AI_COMPLETE_DOCUMENTATION.md` §37 |

## 14. Confirmations

- Historical release artifacts are **unchanged** (82/82 fingerprints identical).
- **No** new version, installer, APK, portable zip or release package was created. `backend/version.py` stays 8.0.0 and Android 8000099.
- **No** Git commit, tag, push, merge or deployment.
- No user data, models, keys or signing settings were touched.
- No features were removed or disabled; navigation was only added to.
