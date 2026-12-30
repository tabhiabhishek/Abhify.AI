# Abhify.AI 10.4.0-dev.3: release report

**Personal Recovery Kit**, built to the approved design `docs/ABHIFY_PERSONAL_RECOVERY_KIT_DESIGN.md` (decisions
D1–D11, refinements R1–R8) after the owner physically validated 10.4.0-dev.2 (2026-12-30).
Release folder: `release\Abhify.AI-10.4.0-dev.3`. Local build: not committed, tagged, pushed or published.

**Status:** all automated, Windows Sandbox, browser and emulator checks pass, except the items under *Not passed, or
open*. The encryption, tamper-detection and isolated-restore tests passed on all three platforms (§ *Security
verification*). Physical PC and phone tests by the owner are still needed. The emulator is not a phone, and the Windows
Sandbox is not the owner's PC.

## Summary by kind of test

| Kind | Result |
|---|---|
| Backend tests (`run_checks`) | **1965 passed**, 3 skipped (as before), 0 failed. Real data folder unchanged at every step. |
| Android unit tests and lint | **1034 tests, 0 failures** (4 skipped as before); lint 0 errors |
| Android screen tests | 17 tests in 7 classes pass (146 screenshots), including the new route |
| Android method sizes | 180,943 methods; largest 16,268 units (limit 30,000): OK |
| APK identity (`apk_check` against dev.2) | Same package `ai.abhify.android`, same certificate `1d2d1fdb…246f`, **permissions: none added, none removed** |
| Windows Sandbox, installer (API) | Fresh install: pass. Upgrade from 10.4.0-dev.2: pass. |
| Windows Sandbox, installed UI | Fresh 32/33, upgrade 32/33. The one item is the known 390 px Home layout shift, unchanged from dev.2 (see below). |
| **Windows Sandbox, Recovery Kit end to end** (new `-Mode kit`) | **22/24**: install, seed, make a kit, uninstall, wipe the Sandbox's app data, reinstall, restore, restart. All data came back. The 2 items are explained below; one led to a fix. |
| Recovery Kit UI check (`recovery_kit_ui_check.py`, headless Chrome, throw-away data) | **32/32** (Windows UI and Web UI; create, type-back, restore into a fresh root/profile) |
| Web checks | update, layout, agents, learning, media, assist, CSP, states (15/15), UI (0 problems): all pass |
| Android emulator (API 35, x86_64, debug APK) | dev.3 installed over dev.2: every table count identical, integrity ok. **Recovery Kit 13/13**: made a kit through the system folder picker, wrong key refused, restore with a safety backup, kit unchanged, no key in the kit's text files or logcat. |

## What dev.3 adds

- **Personal Recovery Kit on all three platforms.** Windows: Settings > System & data. Web: Settings > Privacy &
  Security. Android: More > Personal Recovery Kit. Actions: create, restore, kit details, check a kit, recovery guide.
- **Four files** in a new folder the user picks (D6), never overwriting an existing kit:
  - `AbhifyAI_Encrypted_Backup.abk`, in each platform's existing encrypted format (D1);
  - `AbhifyAI_Backup_Manifest.json`: identifiers, counts and hashes only;
  - `AbhifyAI_Recovery_Guide.txt`: instructions, never a secret;
  - `AbhifyAI_Integrity_Report.txt`.
  The kit is written as `.part`, read back, opened again with the key and compared before its final name. A failure
  removes it.
- **Recovery Key** (D2, D3): made by the operating system's secure random source, 160 bits, shown once in 9 groups.
  The user types back 2 random groups from 1–8 (R4). PBKDF2-HMAC-SHA256 with 600,000 rounds. Only the Key ID is
  remembered, and only for Recovery Key kits (R3). A different key needs "Create a new Recovery Key"; the remembered
  key is never replaced silently. Alternative: the user's own passphrase, at least 12 characters (R8).
- **Never in a kit:** provider keys (D4), phone pairings and companion tokens (D10, stripped from the copy only), the
  Windows search index (D5, rebuilt after a restore).
- **Restore, same platform only (D9):**
  - **Windows** (D7): full restore after "I understand" and an encrypted safety copy. On a new install that holds no
    data yet, no safety copy is needed (B2).
  - **Android**: additive, after a safety backup locked with the same key.
  - **Web** (D8, R5): new items added; items that differ keep this browser's version unless "Use the kit's version"
    is ticked. A safety backup is downloaded first, and everything is written in one IndexedDB transaction.
- **Web ordinary backups**: 10-character minimum, the same keep-this-browser's-version rule, one transaction.
- Previews are deleted on cancel and at start-up (R6). The kit folder can't be inside the app's data, the app or
  Windows folders (R7).

Fixed before the build, found by the new checks:
- **Web:** choosing the kit's files did nothing in Chrome. Clearing the file input emptied the live FileList before it
  was read. The files are now copied first, with a regression test.
- **Android:** the new menu row now uses the key icon (vector icon rule), and three route-list tests were updated for
  the appended route.

## Security verification

| # | Owner requirement | Test evidence | Result |
|---|---|---|---|
| 1 | Key from a secure random source | `test_req1_…` (Windows), `RecoveryKit104Test` (Android), Web tests (`crypto.getRandomValues`) | Pass |
| 2 | Sufficient entropy | `test_req2_key_has_160_random_bits` | Pass |
| 3 | Typo check doesn't weaken the key | `test_req3_…` | Pass |
| 4 | Recovery after reinstalling Windows, without the account keys | `test_req4_…` (temporary root, no `secrets/`, safety copy forced to fail); **Sandbox kit run**: uninstall, wipe the Sandbox's app data, reinstall, restore: all seeded data back, no duplicates | Pass |
| 5 | Tampering detected | `test_req5_…`: every byte region, edited manifest fields, a changed guide; Web and Android equivalents | Pass |
| 6 | The key never in logs, files, errors or requests | `test_req6_…` (logs, responses, kit files, settings; network blocked); Sandbox: no key in app logs or settings; emulator: no key in the kit's text files or logcat; UI check: no key leak in either browser run | Pass |
| 7 | Verified before success is reported | `test_req7_…` (each failure stage leaves nothing behind); UI check: "ready" only after read-back | Pass |
| 8 | A failed restore can't corrupt data | `test_req8_…` (failed safety copy restores nothing; a failure while moving puts everything back); Web one-transaction tests | Pass |

The wrong key is refused with a plain message on all three platforms. A kit from another platform or a newer app is
refused, and nothing changes. All tests used synthetic data in temporary folders, a throw-away browser profile, the
Windows Sandbox or the emulator. The owner's real data folder was fingerprinted before and after every step and never
changed. No real Recovery Key was made or shown outside these throw-away environments.

## Not passed, or open

1. **The Key ID was forgotten after restoring a kit on a new install (found by the Sandbox kit run; fixed in source
   after the build, not in this release).** The kit's saved settings are taken just before the app remembers the new
   Key ID. A restore after a reinstall therefore brought back settings without it. Effect: the next kit doesn't offer
   "Use my existing Recovery Key", and the warning about a different key isn't shown. No data is lost and the kit
   opens normally. Fixed in source on all three platforms: the Key ID from the kit's sealed manifest is remembered
   after its own restore (`local_file_service.apply_pending_restore`, `recovery-kit.js restoreKit`, Android
   `RecoveryKitState.restore`), with tests. It goes into the next build, because a version is never rebuilt with
   different content.
2. **"Kit unchanged" in the Sandbox run:** by design, *Check a kit* adds its result to the Integrity Report. The
   backup, manifest and guide never change. The harness now compares those three files. The emulator and backend tests
   confirm the backup and guide hashes are unchanged after a restore.
3. **Home layout shift at 390 px on a returning start (0.1128, limit 0.1)** in the Sandbox UI runs. Identical to
   dev.2, so it is not a regression of dev.3; it remains on the 10.4 list.
4. **B4, large Android kits:** the emulator kit with the test data was 37 KB (backup 31.8 KB). A measurement with
   thousands of long synthetic documents was not made. The Android backup is still held in memory while it is
   encrypted (existing behaviour; streaming would be a format change and needs approval).
5. **Android usability note:** on "What unlocks the kit?", only the round button selects an option, not its title
   text. TalkBack reads both. Making the whole row selectable is a small UI change for the next build.
6. The first Sandbox kit run failed because the test harness didn't create its "USB" folder (the app correctly refused
   a folder that doesn't exist). The run is kept as `build\sandbox-ui\10.4.0-dev.3-kit-attempt1-harness-bug`.

## Build and identity

| Item | Value |
|---|---|
| Version | 10.4.0-dev.3, Android versionCode 10040003 |
| Package and signing | `ai.abhify.android`, same certificate as dev.2 (`apk_check`: OK) |
| Android permissions | unchanged vs 10.4.0-dev.2 (none added, none removed); the folder picker is the system's |
| New dependencies, background services, telemetry, schema changes, second encryption system | none (Windows schema 7, Android 17) |
| Optimized APK (for the phone) | `fb670351cb1f143d47b94b1c777b44608a8b5aba78cc2bf200c7e04b41fb87d8` |
| Debug APK (emulator/fallback) | `740eaf9980a52b36a364d5e2c0f152835786606f4565ea80df7dcf546cb47e2b` |
| Windows installer | `384c680dde2ab9f485a8cd281a9503fafa17a7191c7c2172281a343243438475` (not code-signed, as before) |
| Windows portable zip | `201b8d0e89eeb46dad998d627fa73ca94bfe0231ac1da0e0cb948cb78946e881` |
| Web standalone | 91 files, checksums in `web\SHA256SUMS.txt` |
| Source snapshot | `source-snapshots\10.4.0-dev.3\` (patch against `1f7644f` + untracked files + SHA-256; includes the post-build Key ID fix, see `BASE.txt`) |

## What the owner should test on the physical devices

**PC (Windows), with a USB drive:**
1. Install over 10.4.0-dev.2. Your data is still there.
2. Settings > System & data > Personal Recovery Kit > Create: choose the USB drive, write the key down, type the two
   groups back. The result says *ready* with a Key ID.
3. Open the kit folder on the USB drive. Read the guide and the manifest: no key, no personal content.
4. *Check a kit* without the key, then with it. Try a wrong key: it is refused.
5. Optional, only if you want to: *Restore from a kit* shows what it holds. Stop at "I understand" unless you want to
   replace this PC's data (an encrypted safety copy is made first).

**Phone (Android):**
1. Install the optimized APK over dev.2. Your data is still there.
2. More > Personal Recovery Kit > Create Personal Backup. Pick a folder (an SD card or USB drive if you have one).
   Write the key down, type two groups back.
3. *Verify Backup Integrity* with and without the key.
4. *Restore Personal Backup* from the kit: it shows "already here (kept)", then saves a safety backup where you choose
   before it adds anything.

**Web:** Settings > Privacy & Security > Personal Recovery Kit > Create (Chrome or Edge offers a folder; other
browsers download four files). Then restore in another browser profile.

Keep the Recovery Keys made during testing apart from the kits, or delete those test kits afterwards.

## Documents

- `docs\ABHIFY_10_4_DEV3_RELEASE_REPORT.md` (this file)
- `docs\ABHIFY_PERSONAL_RECOVERY_KIT_DESIGN.md` (design, decisions, checklist status)
- `docs\ABHIFY_RECOVERY_PROCEDURE.md` (section 5: the kit, for users)
- `docs\ABHIFY_USER_GUIDE.md`, `CHANGELOG.md`, `README.md`
- Check results in the release `docs\` folder: `apk_check.json`, `dex_methods.json`, `sandbox_fresh.log`,
  `sandbox_upgrade.log`, `sandbox_ui_fresh.json`, `sandbox_ui_upgrade.json`, `sandbox_ui_kit.json`, the `web_*.json`
  files, `recovery_kit_ui_check.json`, `emulator_dev3_checks.json`
- Screenshots: `build\sandbox-ui\10.4.0-dev.3-*\`, `build\emulator-ui\10.4.0-dev.3\`,
  `build\release-checks\10.4.0-dev.3\`
