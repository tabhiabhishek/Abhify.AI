# Abhify.AI 10.4.0: release report (final 10.4 build)

The final 10.4 build: 10.4.0-dev.1 (UI/UX and accessibility), dev.2 (privacy and data-integrity fixes, owner physically
validated 2026-12-30) and dev.3 (Personal Recovery Kit), plus the two fixes found while checking dev.3.
Release folder: `release\Abhify.AI-10.4.0`. Local build: not committed, tagged, pushed or published.

**Physical validation:** the owner tested 10.4.0-dev.2 and 10.4.0-dev.3 on the Windows PC and the Android phone and
reported both working (2026-12-30). **10.4.0 itself has not been physically tested yet.**

**Status:** all automated, Windows Sandbox and browser checks pass. The Recovery Kit's encryption, tamper detection and
isolated restore passed again, and the Sandbox's full reinstall-and-restore test now passes 24 of 24 (dev.3: 22 of 24).
The owner's physical PC and phone tests are still needed: the Windows Sandbox is not the owner's PC.

## What 10.4.0 adds to dev.3

- **A restored kit's Key ID is remembered (Windows, Web, Android).** After a restore on a new install, the next kit offers
  "Use my existing Recovery Key" again. Only the 8-character Key ID is stored, never the key. It is taken from the kit's
  sealed manifest.
- **Android: the whole row selects a Recovery Kit choice** on "What unlocks the kit?" and "Settings", not only the round
  button. TalkBack reads each row as one radio button.

No new Android permission, no new dependency, no database schema change (Windows 7, Android 17).

## Summary by kind of test

| Kind | Result |
|---|---|
| Backend tests (`run_checks`) | 1965 passed, 3 skipped, 1 failed. The failure was the user guide's version line, which wasn't regenerated yet. After `make_user_guide.py` the test passes, so **1966 passed, 0 failed**. Real data folder unchanged at every step. |
| Android unit tests and lint | **1036 tests, 0 failures** (4 skipped as before); lint 0 errors. Includes the new test `theWholeChoiceRowIsTappable`. |
| Android screen tests | 17 tests in 7 classes pass (146 screenshots) |
| Android method sizes | 180,962 methods; largest 16,268 units (limit 30,000): OK |
| APK identity (`apk_check` against dev.3) | Same package `ai.abhify.android`, versionCode 10040099, same certificate `1d2d1fdb…246f`, **permissions: none added, none removed**, no missing libraries or classes |
| Windows Sandbox, installer | Fresh install: pass. Upgrade from 10.4.0-dev.3: pass. |
| **Windows Sandbox, Recovery Kit end to end** (`-Mode kit`) | **24/24**: install, seed, make a kit, uninstall, wipe the Sandbox's app data, reinstall, restore, restart. All data came back with no duplicates. The kit was unchanged by the restore, the search index was rebuilt, the Key ID was remembered but not the key, and no key appeared in the app's logs or settings. |
| Recovery Kit UI check (headless Chrome, throw-away data) | **32/32** |
| Web checks | update, layout, agents, learning, media, assist, CSP and states (15/15) all pass. UI check: see below. |

**Web UI check.** The first run flagged one item: at 768 px the layout shift on the very first page load was 0.4244,
against a guard of 0.4. The Web build differs from dev.3 only in the version string (dev.3 measured 0.3402 there). A
second run passed with 0 problems (768 px: 0.2734). This measurement varies from run to run; both runs are kept
(`web_ui_check_run1.json`, `web_ui_check.json`). The larger first-load shift on wide screens (0.10–0.36) is the known,
pre-existing Home item.

**Not run for 10.4.0:** the Android emulator walk-through. The two Android changes are covered by unit and screen tests,
and the emulator walk-through of the kit passed 13/13 on dev.3.

## The two Windows Sandbox kit items from dev.3 (investigated)

| dev.3 item | Cause | Outcome in 10.4.0 |
|---|---|---|
| "Kit unchanged" failed | "Check a kit" adds its result to the kit's `AbhifyAI_Integrity_Report.txt` by design. The test treated that as a change. The backup, manifest and guide never change. | Test harness fixed: only the integrity report may change. **Pass.** |
| Key ID not remembered after the restore | A real gap: on a new install the restored settings come from before the kit was made, so they don't hold the kit's Key ID. | Fixed on all three platforms: the Key ID is taken from the kit's sealed manifest. **Pass** (`kitafter_key_id_remembered_not_the_key`). |

## Android memory with large backups (B4): measured, with a limit found

Measured with `RecoveryKitMemoryMeasure.kt`, an opt-in test run only with `ABHIFY_MEASURE=1`. It builds a kit from
synthetic data, opens it again, and checks the row counts. **Where it ran:** the PC's Java test runtime with a 512 MB
heap. **Not on a phone or the emulator.** The numbers show the memory the kit code itself needs; heap use is sampled, so
the values are approximate. Results: `recovery-kit-memory.json`.

| Synthetic data | Data (JSON) | Kit backup file | Peak heap, making the kit | Peak heap, opening it |
|---|---|---|---|---|
| 1,000 memories, 2,000 messages | 1.3 MB | 1.7 MB | 71 MB | 28 MB |
| 5,000 memories, 10,000 messages | 7.3 MB | 9.7 MB | 109 MB | 71 MB |
| 10,000 memories, 25,000 messages | 17.3 MB | 23.1 MB | 207 MB | 184 MB |
| 20,000 memories, 50,000 messages | 34.7 MB | 46.2 MB | 413 MB | 307 MB |
| 50,000 memories, 160,000 messages (first run) | about 100 MB | — | **out of memory** (512 MB heap) | — |

**What this means.** Making a kit needs roughly 12 times the data's size in memory. The whole backup is held as text,
compressed and encrypted in memory, as the existing backup does. The app asks Android for a large heap
(`android:largeHeap="true"`), which is usually 512 MB on current phones but varies by device.
- Typical phone data (a few MB): well within limits.
- About 30–35 MB of chats and memories: close to the limit on many phones.
- Larger data: can run out of memory. The app would then close while making the kit. The kit is written as `.part`
  files, so no finished-looking kit is left, and the app's own data is not touched. But there is no friendly message yet.

**Not fixed in 10.4.0.** Making the kit stream instead of holding everything in memory would change how the backup is
written, which needs your approval (the format must stay the same). It is proposed for 10.5 in the plan. A small, safe
step is also proposed: check the data size before starting, and say so plainly if it is too large for this phone.

## Open items carried forward

- B4 (above): large Android backups can run out of memory; proposed for 10.5.
- The 390 px Home layout shift in the installed Windows app (Sandbox UI), unchanged since dev.2.

## Build and identity

| File | SHA-256 |
|---|---|
| `android/Abhify.AI-10.4.0-optimized.apk` (for the phone) | `254eb281787c57885a47f2e4c5566b69f1c6df079a1526de6b0dd34cf9e2766d` |
| `android/Abhify.AI-10.4.0-debug.apk` | `3a9d50b261a7d9ce93ecbf3127337db003e2674c4c410796724fbf994e10bce3` |
| `windows/installer/Abhify.AI-10.4.0-Setup.exe` (unsigned) | `4e2db91f58aba2e19efd5b006bbc467f4a9e949c1f4aae429fa43b95b58deb3b` |
| `windows/portable/Abhify.AI-10.4.0-Portable.zip` | `9d3dda6d95ec9c0e123b0663a807245aba0adb17b0df4941a915f5c956e14f0a` |
| `web/standalone` | 91 files (see `web/SHA256SUMS.txt`) |

Source snapshot: `source-snapshots\10.4.0` (tracked.patch, untracked.tgz, BASE.txt, SHA256SUMS), taken before any 10.5
change.

## What the owner should test on the physical devices

1. **PC:** install `Abhify.AI-10.4.0-Setup.exe` over dev.3. Then go to Settings → System & data → Personal Recovery Kit:
   - Create a kit onto a USB drive.
   - Check the kit with the key, and again without it.
   - Try a wrong key; it must be refused.
2. **Phone:** install the optimized APK over dev.3. Then go to More → Personal Recovery Kit:
   - Tap the text of each choice under "What unlocks the kit?"; the choice must change.
   - Create a kit, verify it, then restore it. The restore saves a safety copy first and only adds data.
3. **Web:** Settings → Privacy & Security → Personal Recovery Kit (the same steps as on the PC).
