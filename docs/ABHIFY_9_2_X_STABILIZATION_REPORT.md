# Abhify.AI 9.2.x: Stabilization Report (Stage 1)

Date: 2026-12-15. Scope: Stage 1 of the owner's plan (9.2.x stabilization). Stage 2 (9.3.x Agent Workspace) and Stage 3 (9.4.x Learning & Career) were **not** started.
Build produced: **9.2.0-dev.2** in `release/Abhify.AI-9.2.0-dev.2/`. Nothing was committed, tagged, pushed, merged, published or deployed.

## 1. Repository and version status

| Item | Status |
|---|---|
| Branch | `dev/9.1.0` |
| Last commit | `98fd0c8` (9.0.0 validated release) |
| Uncommitted work | 33 modified files (+1,410 / −121 lines) and 27 new paths, plus this report set. It contains 9.1.0, 9.2.0 Phases 2 and 3, and the audit fixes. Uncommitted by the owner's choice |
| Version in source | `9.2.0-dev.2`. Android versionCode 9020002. Web cache `abhify-v9.2.0-dev.2`, shell `ui920.1` (unchanged) |
| Released (validated) | 9.0.0 only |
| Development candidates kept | 9.1.0-dev.1, 9.2.0-dev.1, and now 9.2.0-dev.2 |

## 2. 9.2.0 implementation status

| Part | Status |
|---|---|
| Phase 1 (9.1: adaptive AI, music control) | Implemented. Music control **failed on the owner's phone** in dev.1 (BUG-1); fixed in dev.2 and **not yet retested on the phone** |
| Phase 2 (model start guard, benchmark temperature/emulator label, CPU vs GPU, Windows measured speeds) | Implemented; automated and simulated tests pass; **no real-hardware numbers yet** |
| Phase 3 (personal knowledge graph on all three platforms) | Implemented; shared cases pass on Python, JavaScript and Kotlin; **not used on a real phone yet** |
| Phase 4 | Not started (as instructed) |

## 3. Backup verification

| Backup | Check | Result |
|---|---|---|
| `D:\Abhify_Backups\2026-12-15-audit-9.2.0\` | Patch applied to a clean extract of `98fd0c8` plus the untracked archive (22 files), giving the 9.2.0-dev.1 source | **Verified** |
| `D:\Abhify_Backups\2026-12-15-pre-9.2.0-dev.2\` | New backup before the dev.2 bump: `uncommitted.patch` (sha256 `4e7f84df…`), `untracked.tar` (28 files, sha256 `75dc74b2…`), `SHA256SUMS.txt` | **Created and checksummed** |
| Previous releases (9.0.0, 9.1.0-dev.1, 9.2.0-dev.1) | `sha256sum -c` on every `SHA256SUMS.txt`: Android 1 + Web 63 + Windows 15,545 files each | **All OK, 0 mismatches**; nothing changed |
| Keystores | `C:\Users\Administrator\.android\debug.keystore` and `D:\Abhify.AI\abhify-debug-signing-key.keystore` | Not touched; the APK carries the same certificate `1d2d1fdb…` |

## 4. Defects: fixed and remaining

| ID | Priority | Status in 9.2.0-dev.2 |
|---|---|---|
| BUG-1 Music control ignored natural requests; YouTube unknown; "play" never started a named app | P1 | **Fixed in the build.** 23/23 music tests pass. **Phone retest pending** |
| BUG-2 Settings needed scrolling to reach a group | P2 | **Fixed in the build** ("Jump to" row, "Open Music settings" button). Screen tests pass. **Phone check pending** |
| BUG-3 Tests could write into the real `%LOCALAPPDATA%\AbhifyAI` | P1 (data safety) | **Fixed.** Proven again for dev.2: a full backend run with no `ABHIFY_DATA_DIR` set left every file of the real folder byte-identical (sha256 before/after), and so did the Android suites |
| BUG-4 Tap-to-install from the file manager refused ("App not installed") | P2 | **Open; owner decision.** Not changed: Play Protect and the music permission model were left as they are, as instructed. USB install (`adb install -r`) works |
| OBS-1 Occasional failures only under load | P3 | Seen again (see §6). Not reproduced when the suite runs alone |
| Leftover test data on this development PC | — | Annotated (privacy log) / inspected (speed file); see §5. No removal without approval |

## 5. Accidental test data on this development PC

### Privacy activity log (preserved, annotated)
- `%LOCALAPPDATA%\AbhifyAI\logs\privacy_activity.jsonl` is **unchanged**: 357 lines, sha256 `b8db98aa…`.
- A separate annotation file, `logs\privacy_activity.annotations.jsonl`, was added next to it. It records the log's sha256, that **lines 337–357 (21 lines, 2026-12-15 05:01)** were written by the test suite (BUG-3), how that was established, and when the note was made. No existing line was edited, removed or reordered.
- The 294 lines dated 2026-12-04 16:xx look like an earlier test run of the same kind. This is **not confirmed**, so they were not annotated.

### `model_speed.json`: inspected, not changed
`%LOCALAPPDATA%\AbhifyAI\data\model_speed.json` (236 bytes, sha256 `3103f03e…`). Every entry is fake test data:

| Entry | Values | Why it is test data |
|---|---|---|
| `llama3.2:latest` | 32 answers, 40.0 tokens/s, first token 0.5 s, last at 04:58:35 | Written during the 2026-12-15 04:58–05:01 backend run without isolation; the numbers are the fake Ollama's fixed values |
| `m` | 29 answers, 10.0 tokens/s, first token 2.5 s, last at 05:01:46 | "m" is the model name used by `backend/tests/test_stability_milestone.py:273` (`record_inference({... eval_count 10, eval_duration 1e9 ...}, "m")`), which gives exactly 10 tokens/s |

The file did not exist before that run. No real chat has been recorded in it.

**Safe cleanup procedure (only after your approval):**
1. Close Abhify.AI on this PC (tray icon → Quit), so it is not writing the file.
2. Copy `%LOCALAPPDATA%\AbhifyAI\data\model_speed.json` to a backup folder, e.g. `D:\Abhify_Backups\2026-12-15-model-speed\`, and note its sha256 (`3103f03e…`).
3. Delete only `data\model_speed.json`. Do not touch any other file in that folder.
4. Start Abhify.AI. The file is created again from your own chats. Until then, Model Hub shows catalog estimates, labelled as estimates.
5. To undo, copy the backup back.

## 6. What was done in Stage 1

| Step | Result |
|---|---|
| Version bump to 9.2.0-dev.2 (backend, Web cache, Android, test pins, CHANGELOG, README) | Done |
| Backend suite (pytest, Node.js 22 on PATH, **no** `ABHIFY_DATA_DIR`, to prove isolation) | **1,327 passed, 0 failed**, 3 skipped (2 need a live Ollama, 1 an old installer) |
| Android unit tests + lint | **774 passed, 0 failed**, 4 skipped; lint 0 errors; music 15 + 8 = 23 pass |
| Android screen tests | First run (after the other suites, 1 h 53 min): **1 failure in `ScreensTest`**. Its details were lost because the clean APK build that followed deleted the test-result folder. **Rerun alone: 5/5 passed.** This is recorded as an occurrence of OBS-1, not as a pass of the first run |
| Real data folder | Byte-identical before and after all suites |
| APK built from clean | `ai.abhify.android`, 9020002 / 9.2.0-dev.2, certificate `1d2d1fdb…6246f`, same 9 permissions as dev.1; manifest differs only by version and the `com.google.android.youtube` visibility entry |
| Windows installer | Built (123 MB, unsigned like every development build). The first attempt failed because the output path was relative; it succeeded with an absolute path |
| Windows Sandbox | Fresh install **34/34**; upgrade from the validated 9.0.0 **42/42** (data kept) |
| Web | Installed 9.2.0-dev.1 copy updated to `abhify-v9.2.0-dev.2+ui920.1`; the old app cache was removed; it opens offline with no overflow and contacts only its own address (details in the platform test report) |
| Release folder | `release/Abhify.AI-9.2.0-dev.2/` created; all its `SHA256SUMS.txt` verify |

## 7. Proposed safe fixes (not done; need approval)

| # | Proposal | Scope | Risk |
|---|---|---|---|
| 1 | Remove the fake `model_speed.json` (procedure in §5) | 1 file on this PC | Very low; reversible with the backup |
| 2 | Keep the Android test-results folder out of the clean build in the test script (copy results first), so a failure is never lost again | Test script only | None for the app |
| 3 | Make the Web cache check accept the separate in-browser model cache (`webllm/model`), so it doesn't wait for its time limit | Test script only | None for the app |
| 4 | BUG-4: choose how the phone app is installed (USB as now, or Play Protect scan off only while installing, or a design change to music control) | Owner decision | A design change would weaken "what's playing" and per-app approval; not proposed without approval |

## 8. Estimated remaining scope for 9.2.x

- **Physical validation** (owner): phone and laptop checklists in `ABHIFY_9_2_X_RELEASE_READINESS.md`, roughly 1–2 hours.
- **Fixes from physical findings:** unknown until tested. Each would come as a new development build (9.2.0-dev.3) after approval.
- **Final 9.2.0:** a separate approval, then build, Sandbox, Web check and reports, as for 9.0.0.

## 9. Risks that need your decision

1. **BUG-4** (install method versus the music design).
2. Whether to delete the fake `model_speed.json` (§5).
3. Whether to annotate the 2026-12-04 16:xx lines once confirmed as test lines (needs evidence first).
4. **Release signing:** dev.2 uses the development certificate like every earlier build. Real release signing is a separate, approval-gated step.
5. **Committing:** about 60 files of uncommitted work. A backup exists, but the only versioned copy of 9.1–9.2 is the backup patch until you decide to commit.
