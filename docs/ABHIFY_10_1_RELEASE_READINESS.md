# Abhify.AI 10.1.0-dev.2: readiness and test report (Security and Recovery)

**Date:** 2026-12-28 · **Build:** `10.1.0-dev.2` (Android versionCode 10010002) · **Branch:** `dev/10.1.0` in `D:\Abhify.AI-10.1`. **Nothing is committed, tagged, pushed or published.** · **Kind:** a development candidate for the owner's physical tests on the Windows PC and the Android phone.

> **This is not a production-readiness claim.** The automated, Windows Sandbox and browser checks below pass. **No physical-device test has been done yet**; those are the owner's tests, and they decide whether 10.1 is ready for a local commit.

The plan is `docs/ABHIFY_10_1_IMPLEMENTATION_PLAN.md`. 10.1.0-dev.1 was reviewed by the owner on 2026-12-28 and approved with five decisions. dev.2 implements them. The dev.1 folder (`release/Abhify.AI-10.1.0-dev.1`), with its own report, is kept unchanged.

## The owner's decisions and how dev.2 meets them

| # | Decision | What dev.2 does |
|---|---|---|
| 1 | Keep database v7 and the separate device-key table; no v8 | Unchanged from dev.1: schema v7, table `member_tokens`, created when first needed. 10.0.0 can still open the database. |
| 2 | Keep Android last-N retention (default 5) and make it clear; no automatic deletion of Windows backups | Behaviour unchanged. The scheduled-backup card now says: "Keeps the newest N scheduled backups in each place (default 5)", that older ones are removed only after a new one was saved and checked (deleted from the phone folder, or moved to Drive's trash), that manual backups and other files are never touched, and that the Windows app never deletes backups on its own. The Windows app still deletes no backup automatically. |
| 3 | Encrypt Windows safety copies with Windows-protected local encryption; no passphrase; never a plain fallback; test restore and rollback | Done (below). |
| 4 | Require re-pairing over HTTPS for old HTTP phones, with clear instructions; Tailscale unchanged | Step-by-step section in `docs/MOBILE_INSTALLATION.md` ("Re-pairing a phone that used the old `http://` address"); the PC's Companion page says it too. Tailscale-paired phones need nothing. |
| 5 | Fingerprint-check instructions that never encourage accepting a warning blindly; document microphone and PWA limits | `docs/MOBILE_INSTALLATION.md`: check every group; continue only if they match exactly; if they differ or the browser hides the fingerprint, don't continue (use Tailscale). The PC shows the same rule next to the fingerprint. The microphone and install limits are listed separately. |

### Decision 3 in detail: encrypted safety copies on Windows
- **Which copies:**
  - before an update: `abhify-backup-pre-upgrade-*.abz`, made by the installer through `launcher --backup`;
  - before a database upgrade: `abhify-pre-schema-vN-*.abz`, the database only;
  - before a restore is applied: `abhify-backup-pre-restore-*.abz`;
  - before a Data & Sync restore: `abhify-pre-restore-*.abz`, the database only.
- **How it works:**
  - A random 256-bit key is protected by Windows DPAPI for the signed-in user, the same way API keys and sync secrets already are. There is no new dependency.
  - The key lives in `secrets\safety-copies\<id>.key`. The `secrets` folder is never in a backup.
  - The file is the usual `.abz` format (AES-256-GCM, authenticated chunks), with `"kdf": "windows-user"` and the key id in the header. There is no passphrase.
  - Every copy is written under a temporary name, read back, decrypted in full and compared before it is renamed and counted.
  - A key file is never overwritten, so older copies stay readable. Moving the data folder copies the keys along.
- **No plain fallback.** If DPAPI, the disk or the verification fails:
  - the installer's step writes nothing and returns 1; the installer logs a warning and still only replaces program files;
  - the database is not upgraded, and the app says why;
  - a pending restore is cancelled and the data is unchanged (Backups shows why);
  - a Data & Sync restore changes nothing.
- **Restore and rollback:**
  - Each safety copy in Settings → System & data has **Check & restore…**. The copy is opened with the Windows account, previewed, and restored on the next start.
  - A database-only copy puts back the database alone; documents and other files stay.
  - A restore no longer leaves a plain `pre-restore-<time>` folder. The data it replaces is first saved in an encrypted copy, and the plain files are removed only after everything is in place. If anything fails while moving, everything is put back.
- **Limits** (shown in the app and in `docs/ABHIFY_RECOVERY_PROCEDURE.md`):
  - A safety copy opens only on this PC under the same Windows account. For another PC, use a passphrase backup.
  - Copies made by earlier versions stay as they were, labelled "not encrypted (made by an earlier version)"; nothing is changed or deleted.
  - **The update from 10.0.0 to 10.1 still makes a plain `.zip` pre-upgrade copy**, because the installer runs the old version's code for that step. Every update after 10.1 makes an encrypted copy.

## Results, kept apart by kind

### Automated tests (this PC, temporary data folders only)
| What | Result |
|---|---|
| Windows backend and Web: `pytest backend/tests` | **1,722 passed, 0 failed, 3 skipped** (final run after every change); the real data folder was unchanged |
| …of which new in dev.2: `test_safety_copies_101.py` | 19 tests, all pass. They cover: encrypted and verified; no readable content; key not in backups; no plain fallback; changed file refused; other account refused; key files never overwritten; installer copy encrypted, rolled back and fails closed; database-upgrade copy restores the database only and the upgrade stops if the copy fails; restore cancelled if the copy fails; Data & Sync copy; only listed names; old plain copies untouched; data-folder move keeps copies readable |
| Updated older tests | `test_data_inventory_100` now opens the encrypted copy of the replaced data; `test_lan_https_101` pins the fingerprint and re-pairing guidance |
| Android: `testDebugUnitTest` + `lintDebug` | 976 tests, 0 failures, 4 skipped; lint 0 errors |
| Android screens (Robolectric screenshots) | 122 screenshots, all pass |
| APK check vs 10.0.0 | same package `ai.abhify.android` and signing certificate (`1d2d1fdb…`); **no permission added or removed**; versionCode 10010002; optimized APK 30,732,015 bytes (10.0.0: 30,724,683; dev.1: 30,731,663) |
| Method sizes | 178,759 methods; largest 16,262 units (limit 30,000) |
| Windows installer | `Abhify.AI-Setup-10.1.0-dev.2.exe`, 123 MB, sha256 `0d494f17…`, not signed |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | listed before and after every build step: unchanged |

### Windows Sandbox (a clean, throw-away Windows; not a physical test)
| What | Result |
|---|---|
| Fresh install | **37/37 steps passed**, including the new `backup_command_encrypted`: `launcher --backup` wrote an `.abz` (header `ABHIFY-ABZ1`), no plain file was left, and the copy was opened inside the Sandbox (its Windows account, no passphrase) and holds the expected files |
| Upgrade from 10.0.0 (the owner's real path) | **45/45 steps passed**: data kept (memories, chats, settings, goals, events, documents, projects); the installer's pre-upgrade copy is `abhify-backup-pre-upgrade-*.zip`, as expected for an update from 10.0.0 (made by 10.0.0's code); the dev.2 `--backup` copy afterwards is encrypted |

### Browser (headless Chrome on this PC; not a phone)
| Check | Result |
|---|---|
| Update from 10.0.0's Web copy | ok |
| Layout (6 widths), agents, learning, media | all ok |
| Security headers and CSP (Windows-served and standalone, with a negative control) | ok: headers present; every tab and Settings with no CSP violation, Windows-served and standalone; the injected inline script was caught (negative control works) |

### Emulator
Not run for this candidate. The Android change in dev.2 is wording on the scheduled-backup card, covered by a unit test and the screenshots.

### Physical devices: **not done yet (the owner's step)**
| Device | Status |
|---|---|
| The owner's Windows PC | not tested |
| The owner's Android phone (APK) | not tested |
| A phone browser on the PC's HTTPS address (Companion) | not tested |

## What to test on the real PC and phone

**Windows PC (install `Abhify.AI-Setup-10.1.0-dev.2.exe` over 10.0.0):**
1. After the update, Settings → System & data → backups: the update made `abhify-backup-pre-upgrade-*.zip`, labelled "not encrypted (made by an earlier version)". This is expected for the step from 10.0.0.
2. **Backup now** asks for a passphrase. The result is "saved and checked", and the backup is labelled 🔒 encrypted.
3. Restore that backup (Restore…, passphrase). The preview shows the counts. Restart. Your data is back, and a new `abhify-backup-pre-restore-*.abz` is labelled "safety copy · 🔒 encrypted for this Windows account".
4. **Roll back:** on that pre-restore copy, click **Check & restore…**. It opens with no passphrase and shows the preview. Restore and restart. The data from before step 3 is back.
5. Optional: Restore… an old backup from 9.8, 9.9 or 10.0 (`.zip`); it still restores.
6. History: "Show older" and the title search, if you have more than 50 chats.

**Android phone (install the optimized APK over 10.0.0):**
1. More → Backup & restore: a backup needs a passphrase (8+) unless "Save without encryption" is ticked; ticking it shows a warning.
2. Scheduled backups: the text under "Keep the newest" explains the retention (default 5). A schedule without a passphrase is paused.
3. A backup made by 10.0.0 or 9.x still restores.

**Phone browser to the PC (only if you use Companion):**
1. On the PC: Companion access → Allow local-network access (HTTPS)… → restart → **Pair one of my devices**.
2. On the phone, open the `https://…:8443/#invite=…` address. When the warning appears, compare the fingerprint group by group. Continue only if it matches.
3. Expect that the microphone, and a full app install, may not be available on this certificate. Tailscale doesn't have these limits.
4. A phone paired earlier over `http://` must pair again this way.

## Not in this candidate
- App lock: deferred by the owner.
- Performance work: 10.2. UI/UX and Saved Prompts: 10.3. The rest of reliability: 10.4.
- No commit, tag, push, publish or deploy. No release signing; the Windows installer is not signed.
