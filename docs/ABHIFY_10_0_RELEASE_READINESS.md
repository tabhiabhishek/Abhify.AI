# Abhify.AI 10.0.0: release readiness

Built 2026-12-28 in the `D:\Abhify.AI-10.0` worktree (branch `dev/10.0.0`, source `2d76a1c` plus the release edits: version, What's new, notes, this document). It is a local release, not published. **It is not yet validated by the owner on the phone and the computer**, and passing automated checks is not a claim of production readiness (see `ABHIFY_PRODUCTION_READINESS_AUDIT.md`).

## 1. What 10.0.0 contains
The approved 10.0 plan, Personal AI OS (dev.1 to dev.7), plus the study addition the owner approved:

- **Backups of everything** on Windows and the phone, with a tested data inventory.
- **One page list**, and Running now on all three platforms.
- **The command center in chat:**
  - opens pages and searches at once;
  - turns AI tasks, projects and study plans into proposals;
  - offers Open buttons for how-do-I questions.
- **One workspace:**
  - the Knowledge hub;
  - Home's review section (now on the phone too);
  - Integrations.
- **Personalization in one place:**
  - high contrast and reduce animations;
  - the Web backup file;
  - the model fallback chain.
- **Privacy:**
  - media sources in the privacy firewall on all three platforms;
  - Whisper and Ollama downloads through the outbound gate and its log.
- **The user guide,** made from the in-app guide.
- **Study (owner addition):**
  - custom courses;
  - the course editor;
  - module tests;
  - the Course MCQs tab.

## 2. Checks (automated; output in `build/release-checks/10.0.0/`)
| Check | Result |
|---|---|
| Backend and Web tests | **1,626 passed, 0 failed**, 5 skipped |
| Android unit tests | **967, 0 failures** (4 skipped) |
| Android lint | **0 errors** |
| Android screen tests | passed, 122 screenshots |
| Method sizes (ART safety) | largest method 16,262 code units (limit 30,000) |
| APK check vs 9.9.0 | same package and certificate, versionCode 10000099, **no permission added or removed**, all native libraries and kept classes present; optimized APK **+0.18 MB** (30.54 → 30.72 MB) |
| Windows installer | 123 MB. The first build was interrupted when a session ended. Its 25 MB partial installer was **set aside, not deleted** (`dist/windows/10.0.0/…exe.truncated-by-interrupted-build`), and the installer was rebuilt from scratch. |
| Windows Sandbox fresh install | **36/36** |
| Windows Sandbox upgrade from 9.9.0 | **44/44** (memories kept) |
| Web update from 9.9.0 | passed: old cache dropped, new files served, opens offline, only its own host |
| Web layout (360–1920 px, every tab) | passed: no overflow, no console errors |
| Web Agents, Learning & Career, media checks | passed |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | unchanged after every step |

## 3. Performance (this PC, llama3.2 via Ollama, throw-away data, 3 alternating runs each, medians)
Both trees were scratch copies of the source (`build/perf/windows-9.9.0-rerun-r*` vs `windows-10.0.0-r*`).

| Measure | 9.9.0 | 10.0.0 | Change |
|---|---|---|---|
| Start-up | 3.48 s | 3.65 s | +5 % |
| Context step before the model, 10 / 50 / 100 messages | 11.4 / 11.2 / 10.8 ms | 13.0 / 11.8 / 11.7 ms | +1.6 / +0.6 / +0.9 ms |
| First token, 10 / 50 / 100 messages | 0.270 / 0.282 / 0.304 s | 0.266 / 0.289 / 0.283 s | −1 / +2 / −7 % |
| Prompt size, 10 / 100 messages | 6,492 / 7,738 chars | same | 0 % |
| Process memory | 148.7 MB | 148.7 MB | 0 % |

- `compare.py` found **no regressions**.
- The differences are within this PC's run-to-run variation; the chat prompt is unchanged.
- **The phone was not measured.** Emulator numbers are never used as phone numbers.

## 4. Privacy
- **No new Android permission**, no new dependency.
- **No database change:** Android v17, Windows v7.
- **Media sources** (transcripts, images, audio) are private sources in the firewall on all three platforms.
- **Model downloads** go through the outbound gate and appear in the log.
- **Nothing new leaves the device without the existing consents.**

## 5. Rollback
- **Android:** install the 9.9.0 APK over 10.0.0 (same package and key, same database schema).
- **Windows:** install 9.9.0 over 10.0.0 (same schema).
- **Web:** serve the 9.9.0 `web/standalone` folder again.
- **Source:** 9.9.0 is commit `34e6691`. 9.8.0 (`a99304f`) is the last owner-validated release, and its release folder is untouched.

## 6. Known items
1. The new pages were checked in headless Chrome and the emulator's screen tests, not by hand. **The physical check on the phone and the computer is still needed.**
2. The verification pass after dev.7 listed items that are partly done or deferred:
   - phone Knowledge search merges;
   - navigation drawn from the registry;
   - the phone Personalization page;
   - transcript summaries;
   - the Related panel.

   They were reported to the owner with the build and do not block testing.
3. **Production gaps** are listed in the production-readiness audit. 10.1 (Security and Recovery) addresses the first group, and it is built separately so this release stays independent.

## 7. Open items for the owner
1. The physical check on the phone and the computer. The main items are in the release notes.
2. After validation: approve committing the release edits (versions, What's new, notes, this document).
