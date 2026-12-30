# Abhify.AI 10.5.0-dev.1: release report

The first 10.5 build, to the approved plan `docs/ABHIFY_10_5_0_IMPLEMENTATION_PLAN.md` (owner approval 2026-12-30:
decisions 1–7 and P0–P3 as recommended). Built on 10.4.0.
Release folder: `release\Abhify.AI-10.5.0-dev.1`. Local build: not committed, tagged, pushed or published.
Source snapshot: `source-snapshots\10.5.0-dev.1` (base commit 1f7644f plus `tracked.patch` and `untracked.tgz`; reverse check OK).

**Physical validation: none yet.** Nothing in this report was tested on the owner's PC or phone. No emulator run was made
for this build. The Windows Sandbox is not the owner's PC.

## What 10.5.0-dev.1 adds to 10.4.0

All three platforms:
- **Course from my notes (S1).** Study → Custom → "Make a course from my notes": paste notes or read a file (Windows: PDF,
  Word, PowerPoint, Excel, CSV or text; Web and Android: .txt or .md). The local or on-device model drafts the outline.
  The notes are data, never instructions, are never sent online and are never saved: only the outline is kept.
  Each platform reads as much as its model can take (Windows 12,000, Web 6,000, Android 3,000 characters) and says when long notes were cut.
- **Practice that adapts (S2).** Practice questions follow each module's last 10 answers: 8 or more right of the recent
  ones → harder, 4 or fewer → easier, otherwise medium; fewer than 5 answers → medium. The reason is shown in one
  line. Module tests stay medium.
- **Earlier Study copies, removed only when you ask (S3, owner decision P2).** Each import still keeps a copy of the
  current Study data first. Nothing is deleted automatically. The Study data card shows how many copies there are and
  their size. "Remove older copies" asks first and keeps the newest 3.

Windows only:
- **Knowledge reads Word, PowerPoint and Excel files** with the existing chat-file readers, and the secret scan covers them.

Android only:
- **The "share memories online" switch is retired (decision 2 / P1).** It had no effect: since 9.0 an online AI gets
  only the current question. It is no longer shown and always counts as off. The stored value is kept: no migration,
  and older backups restore as before.
- **Recovery Kit size check (B4 step 1, P3).** Before making a kit, the app estimates the data's size. If the memory
  needed (about 12 times the data, measured in 10.4.0) is more than the app can use, it shows a plain message and
  changes nothing, instead of closing. The kit format is unchanged; writing kits as a stream is planned for later.

No new Android permission, no new dependency, no database schema change (Windows 7, Android 17).
New routes on Windows, all limited to this computer: `POST /learn/courses/notes`, `POST /learn/notes/extract`,
`GET /learn/copies`, `POST /learn/copies/remove`.

## Summary by kind of test

| Kind | Result |
|---|---|
| Backend tests (`run_checks`) | **1981 passed, 3 skipped, 0 failed.** Real data folder unchanged at every step. |
| Android unit tests and lint | **1050 tests, 0 failures** (5 skipped); lint 0 errors (213 warnings and 24 hints, the same counts as 10.4.0). New: `Study105Test`, `Privacy105Test`, `RecoveryKitSize105Test`. |
| Android screen tests | 16 tests in 7 classes pass (146 screenshots) |
| Android method sizes | 181,144 methods; largest 16,268 units (limit 30,000): OK |
| APK identity (`apk_check` against 10.4.0) | versionCode 10050001, same certificate `1d2d1fdb…246f`, **permissions: none added, none removed**, no problems |
| Windows Sandbox, installer | Fresh install: **37 PASS, 0 FAIL**. Upgrade from 10.4.0: **45 PASS, 0 FAIL** (memories kept across reinstall). |
| Windows Sandbox, Recovery Kit end to end (`-Mode kit`) | **24/24** |
| Recovery Kit UI check (headless Chrome, throw-away data) | **32/32** |
| Web checks (release Web build) | update, layout, agents, learning, media, assist, CSP, states (15/15) and the new **Study notes check** all pass. UI check: see below. |

**Web UI check.** The first run flagged the same item as 10.4.0's first run, with the identical value: at 768 px the
layout shift on the very first page load was 0.4244, against a guard of 0.4. A second run passed with 0 problems
(768 px: 0.2734). This measurement varies from run to run; both runs are kept (`web_ui_check_run1.json`,
`web_ui_check.json`). Since the value repeats exactly, it is worth a look in 10.6 (first-load layout at 768 px).

## Hashes (SHA-256)

| File | SHA-256 |
|---|---|
| `android/Abhify.AI-10.5.0-dev.1-optimized.apk` | `c678fa1f907af88a75549ed15c534d1d4893f8f1600eefb2a0878489e96b5cd3` |
| `android/Abhify.AI-10.5.0-dev.1-debug.apk` | `16e5c2f66ed662f41be5dae71d50f5734b450f7bcf32caed58547ed9b144379a` |
| `windows/installer/Abhify.AI-10.5.0-dev.1-Setup.exe` | `f89b6782bde9a0a8fd7ffe53959e231f7c5bce453bae6a63ce8dbcf2634764b8` |
| `windows/portable/Abhify.AI-10.5.0-dev.1-Portable.zip` | `24169706a7942905e28deb8732399632f34d108c10ffe2e967db5607ed4f8f9c` |

## What to test on the PC and the phone

Windows (install over 10.4.0):
1. Study → Custom → "Make a course from my notes": paste a few paragraphs, then try a Word or PDF file. Check that the
   text is shown before it is used, that short notes get the "at least 80 characters" message, and that the outline appears.
2. Practise one module 5+ times: the difficulty line should change with your score.
3. Import a Study file twice: the data card shows the copies; "Remove older copies" asks first and keeps 3.
4. Knowledge: upload a .docx, .pptx or .xlsx and ask about it.
5. Make a Recovery Kit and open it again (unchanged from 10.4.0).

Android (install the optimized APK over 10.4.0):
1. The same Study steps (notes from pasted text or a .txt/.md file).
2. Setup, the online AI card and the Privacy Center: no "share memories online" switch; a short note instead.
3. Make a Recovery Kit as before. With normal data it should work as in 10.4.0. The size message appears only for very large data.

Web: the same Study steps in the browser (notes from pasted text or a .txt/.md file).
