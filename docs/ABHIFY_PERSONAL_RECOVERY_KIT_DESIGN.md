# Abhify.AI Personal Recovery Kit: audit and design

Date: 2026-12-30.
Baseline: 10.4.0-dev.2 source (`D:\Abhify.AI`, branch `dev/10.4.0`, uncommitted).

**Status (updated 2026-12-30): implemented and built as 10.4.0-dev.3** (`release\Abhify.AI-10.4.0-dev.3`, report
`docs/ABHIFY_10_4_DEV3_RELEASE_REPORT.md`), after the owner physically validated 10.4.0-dev.2. Approved by the owner
with decisions D1–D11 as recommended (§12) and eight additional security requirements (§13). The checklist (§15) shows
what was done and tested. The encryption, tamper-detection and isolated-restore tests pass. The owner's physical PC and
phone tests of dev.3 are still pending.

History: implementation was gated until the owner reported the physical PC and Android tests of 10.4.0-dev.2
complete (met 2026-12-30). The original design below is kept unchanged as the reviewed record. Refinements found while
preparing the checklist are listed in §15 and take precedence where they differ.

## 1. Summary

Abhify.AI already has most of the security building blocks:

- encrypted backups on all three platforms, using AES-256-GCM with PBKDF2-HMAC-SHA256 at 600,000 rounds;
- read-back verification before a backup counts as saved;
- encrypted safety copies made automatically before a restore on Windows;
- an existing 36-character **Recovery Key** format with a typo check, already implemented identically in Python,
  Kotlin and JavaScript.

What is missing is mainly packaging and process:

- a self-explaining recovery folder that the user keeps outside the app;
- a recovery secret designed to be written down and stored separately;
- an integrity report;
- a guided restore that works on a freshly installed app.

**The recommendation is to build the Recovery Kit on top of the existing formats and code, not a second
encryption system:**

- each platform's encrypted backup goes inside the kit unchanged;
- the existing Recovery Key format is reused as the recovery secret;
- the kit adds a TXT guide, a JSON manifest and an integrity report.

The audit also found **four gaps** that matter for recovery. The design closes them:

1. **Windows safety copies can't be opened after Windows is reinstalled.** Their key is protected by the Windows
   account (DPAPI). Today a user with only safety copies would lose their data after a Windows reset.
2. **The Web restore silently replaces records with the same id**, and it overwrites restorable settings without
   asking.
3. **The Windows full backup includes the paired-phone token hashes** (in `config/settings.json`). Restoring it on a
   new PC re-enables old phone pairings.
4. **The Windows search index (Chroma) is copied as a live folder.** Its SQLite file is copied safely, but its index
   files are not. They can be rebuilt, so the kit should leave them out.

## 2. Existing security architecture (audit)

### 2.1 Windows (FastAPI backend + local web UI)

| Item | Where | Protection | Notes |
|---|---|---|---|
| User data | `%LOCALAPPDATA%\AbhifyAI\`: `data/abhify.db` (SQLite, WAL), `data/chroma`, `data/documents`, `data/memory`, `data/transcripts`, about 20 JSON stores (`study.json`, `projects.json`, `tasks.json`, `voice_vocab.json` …), `config/` | **Not encrypted at rest.** Protected by the Windows account (and BitLocker if the user has it). | The full inventory is `local_file_service.BACKUP_INCLUDE`/`BACKUP_EXCLUDED`. `tests/test_data_inventory_100.py` fails if a data writer is in neither list. |
| Full backup `.abz` | `backup_crypto.py` | User passphrase (at least 10 characters) → PBKDF2-HMAC-SHA256, 600,000 rounds, 16-byte random salt → AES-256-GCM in 4 MiB chunks. The nonce is an 8-byte random prefix plus the chunk number. Each chunk's associated data is SHA-256(header) + chunk number + last-chunk flag. | Changing the header, reordering, cutting off or adding chunks is detected. The file is written as `.part`, read back, fully decrypted and compared (SHA-256) before it is renamed. An existing file is never overwritten. No secret is logged. |
| Restore | `local_file_service.stage_restore` / `apply_pending_restore` | Preview first, then explicit confirmation. Applied at the next start, before the databases open. | An **encrypted safety copy of the current data is made and verified first**; without it, nothing is applied. Items are moved, not deleted. Any failure moves everything back. **Full replace only** (no category choice). |
| Safety copies | `safety_copy.py` | A random 256-bit key per copy, protected by **DPAPI for this Windows user**, in `secrets/safety-copies/<id>.key`. Same `.abz` format, with `"kdf": "windows-user"`. | **Only this Windows account on this PC can open them.** They are lost after a Windows reinstall, a new user profile or a new PC (gap 1). |
| Portable category backup `.abx` v2 | `vault_crypto.seal_backup`, `datasync_service.create_backup` | User passphrase or Recovery Key → PBKDF2, 600,000 rounds → AES-256-GCM. The associated data binds the platform, version, time and KDF settings. The content is gzip JSON with a manifest and per-kind counts. | Covers conversations, messages, memories and preferences, as records. Restore shows a **new/same/different plan** and never replaces silently. Byte-exact Kotlin and JavaScript ports exist (`VaultCrypto.kt`, `vault.js`) with shared test vectors. Built for the 7.2 manual Drive sync. |
| Recovery Key | `vault_crypto.new_recovery_key` | 20 random bytes (160 bits) in Crockford base32 plus a 4-character SHA-256 check: 36 characters, shown as 9 groups of 4. `normalize_recovery_key` catches typos (O/0, I/1, L/1). | Used today for the sync vault (7.2). |
| Provider API keys | `secrets/provider_keys.json` | DPAPI (this Windows user) | Never in any backup. Can't be decrypted on another PC. |
| Google Drive refresh token, vault keys, OAuth client | `secrets/datasync.json` (`secure_store.py`) | DPAPI | Never in any backup. The vault keys can be recovered from Drive with the Recovery Key. |
| Phone pairing | `config/settings.json` | Only the **SHA-256 hash** of each token is stored. | The `config` folder is in the full backup, so the hashes travel with it (gap 3). |
| HTTPS for the phone (LAN) | `secrets/companion-tls/key.pem` | File permissions only | Per-PC; never in a backup; regenerated on a new PC. |
| Logs | `logs/` | `log_redaction.py` removes secrets; never backed up | |
| Signing keys | Android debug keystore in the repo root (developer only); the Windows installer is not code-signed | | Never part of the app or a backup. |

### 2.2 Android (Kotlin, `ai.abhify.android`)

| Item | Where | Protection | Notes |
|---|---|---|---|
| User data | App sandbox: `abhify.db` (SQLite, schema 17, `secure_delete` on) plus JSON app files (`study.json`, `routines.json` …, list in `AppFiles.NAMES`) | **Not encrypted at rest** (Android sandbox + device encryption) | Documents are kept as extracted text in `library_docs.text`. The original files stay where the user picked them. |
| Backup | `backup/Backup.kt` | Optional passphrase → PBKDF2WithHmacSHA256, 600,000 rounds (a round count outside 100,000–5,000,000 is refused) → AES-256-GCM over the whole JSON. | JSON with one array per table, grouped into 10 user-choosable categories, plus **SHA-256 per table**. Only a whitelist of non-secret settings. Online-privacy switches are never restored. `Backup100Test` fails if a table or app file is in neither the backup nor the excluded list. |
| Restore | `BackupRestore.preview/restore` | Preview (new/existing per table), then the chosen tables in **one database transaction**. | Additive: an existing identical row is skipped, never overwritten. Ids are remapped and orphan children skipped. A failure rolls the whole transaction back. **No safety copy is made first**, which is acceptable because nothing is overwritten. Restored settings do replace current values. |
| Scheduled backups | `BackupWork.kt` | Always encrypted. The passphrase is sealed with an Android Keystore key (`abhify_backup_schedule_v1`). | Written to a folder the user chose with the system picker (no storage permission). Read back and checked. |
| Provider keys, cloud session | `KeystoreBox("abhify_provider_keys_v1")`, `KeystoreBox("abhify_session_v1")` | **Android Keystore (hardware-backed where available, non-exportable)** | Can't be exported by design; never in a backup. |
| Recovery Key / vault | `vault/VaultCrypto.kt` | Port of the Python format | Same key format and test vectors. |

### 2.3 Web (standalone browser app)

| Item | Where | Protection | Notes |
|---|---|---|---|
| User data | `localStorage` (settings, Study `abhify.study.v1`, vocabulary …) and IndexedDB (in-browser AI chats and memories) | Not encrypted (browser profile) | |
| Backup | `web-backup.js` | Passphrase (**at least 8 characters**, while Windows and Android need 10) → PBKDF2-SHA-256, 600,000 rounds (310,000 still opens) → AES-256-GCM (Web Crypto) | Read back before download. Never contains the PC address or pairing token, consents or privacy logs. |
| Restore | `importBackup` | First **downloads a backup of the current browser data**, then writes the settings and `put()`s every chat and memory row | **A row with the same id is silently replaced**, and restorable settings are overwritten (gap 2). |
| Secrets | none kept | | The Web app has no provider keys (no online AI). |

### 2.4 What protects user data, and what must stay where it is

| Secret | Protects | Recoverable through the kit? |
|---|---|---|
| The user's recovery secret (Recovery Key or passphrase) | The kit's encrypted backup | **Held only by the user.** Never stored by the app, never in the kit, never logged. |
| Windows safety-copy keys (DPAPI) | Automatic safety copies on that PC | **No.** Bound to the Windows account on purpose. The kit is what survives a Windows reset. |
| Provider API keys (DPAPI / Keystore) | Online providers | **No (default).** The user re-enters them after a restore. A separate export would need its own approval (§12 D4). |
| Google refresh token, cloud session tokens | Accounts | **No.** Sign in again. |
| Phone pairing token hashes | Phone access to the PC | **No.** Removed from the kit, so phones pair again (gap 3). |
| LAN HTTPS key | The local connection | **No.** Regenerated per PC. |
| Sync vault keys | Drive sync files | Not needed. The sync vault has its own Recovery Key. |
| Android signing key, developer keystores | App identity | **Never** (developer material; not on users' machines). |

## 3. Design goals

1. **The user holds everything needed:**
   - the recovery folder, kept on a USB drive or an external disk;
   - the recovery secret, written down or printed and stored apart from the folder.

   No online service, account or original installation is needed.
2. **Reuse, don't replace:**
   - the existing encrypted formats and their tested code;
   - the existing Recovery Key format;
   - the existing restore safety rules.
3. **A failed or interrupted operation never damages existing data** or leaves a half-written kit that looks
   complete.
4. **Platforms stay independent.** A Windows kit restores into Windows, an Android kit into Android and a Web kit
   into Web. Nothing is synced or uploaded.

## 4. The recovery secret and key hierarchy

```
Recovery Key (36 characters, 160 random bits)      ← created by the app, shown once, kept by the user (paper / password manager)
   or a passphrase the user chooses (at least 12 characters, strength hint) — optional (D2)
        │  PBKDF2-HMAC-SHA256, 600,000 rounds, 16-byte random salt per kit (the platform's existing KDF, D3)
        ▼
   256-bit content key (never stored, never written; derived only in memory)
        │  AES-256-GCM (existing per-platform container)
        ▼
   AbhifyAI_Encrypted_Backup.abk
```

- **Default: a Recovery Key generated by the app** with the existing `new_recovery_key` (Python, Kotlin and
  JavaScript have the same code and test vectors).
  - It has 160 bits of entropy, so the security doesn't depend on a memorable passphrase.
  - It is shown on a dedicated screen in 9 groups of 4 characters, with **Copy** and **Print**. Print opens the system
    print dialog for a page with only the key, the kit's Key ID and instructions.
  - Before the kit is written, the user must type two of the groups back, which proves it was written down. §15 R4:
    two groups chosen at random, never the last group, because the last group is the typo check.
- **Key ID.** The manifest and the TXT guide carry a **Key ID**: the first 8 hex characters of
  SHA-256("abhify-recovery-key-id|" + canonical key).
  - It lets the user match the right printed key to the right kit.
  - It reveals nothing usable: the key has 160 bits of entropy, and the Key ID is not a password hash that could be
    attacked with guesses.
  - For a passphrase kit there is no Key ID, because a hash of a passphrase *could* be attacked with guesses. The guide
    then says "your passphrase".
- **Never silently replaced.** The app never stores the key.
  - When the user makes another kit, they choose: **"Use my existing Recovery Key"** (typed in, and checked against the
    Key ID remembered from the last kit) or **"Create a new Recovery Key"**.
  - Creating a new key shows a warning: "older kits still need their own key".
  - The remembered Key ID is only an identifier, never the key.
- **Losing the key means the backup can't be opened.** The app, the guide and the create screen all say so plainly.
  There is no back door and no online recovery.

## 5. Recovery folder and file formats

The user picks a destination (D6). The app creates a **new** folder and never writes into or over an existing kit:

```
AbhifyAI_Personal_Recovery_<platform>_<yyyy-mm-dd_hhmm>/
  AbhifyAI_Recovery_Guide.txt
  AbhifyAI_Backup_Manifest.json
  AbhifyAI_Encrypted_Backup.abk
  AbhifyAI_Integrity_Report.txt
```

### 5.1 `AbhifyAI_Encrypted_Backup.abk`

`.abk` is the kit's file name. Inside, it is **the platform's existing, already-tested encrypted container**:

| Platform | Container inside `.abk` | Plain content |
|---|---|---|
| Windows | `.abz` (`ABHIFY-ABZ1` magic, chunked AES-256-GCM) | The existing full-backup zip (`BACKUP_INCLUDE`) **without `data/chroma`** (rebuilt after restore, D5) and **with the phone pairing hashes removed** from `config/settings.json`, plus `kit/manifest.json` (the inner manifest, §5.2) |
| Android | `abhify-backup-encrypted` v1 JSON | All 10 categories (the existing `Backup.encode` with every category), plus `kit_manifest` |
| Web | `abhify-web-backup-encrypted` v1 JSON | The existing `collect()` output, plus `kit_manifest` |

The app recognises the container by its header, so restore also accepts a plain `.abz` / Android / Web backup made
earlier.

### 5.2 `AbhifyAI_Backup_Manifest.json` (plain, no personal content)

```json
{
  "kit_format": "abhify-recovery-kit", "kit_version": 1,
  "backup_id": "rk-7f3a9c2e1b04d6a8",                 // random, not derived from any content
  "created": "2026-12-30T14:05:11+05:30",
  "app": "Abhify.AI", "app_version": "10.4.0-dev.3", "platform": "windows", "data_schema": 7,
  "container": "abz-v1", "cipher": "AES-256-GCM", "kdf": "PBKDF2-HMAC-SHA256", "kdf_rounds": 600000,
  "secret": "recovery-key", "key_id": "3F9A12C0",       // "passphrase" and no key_id for a passphrase kit
  "categories_included": ["Memories", "Conversations", "Projects", "Study", "..."],
  "categories_excluded": [{"name": "AI models", "why": "large downloads; download again"}, "..."],
  "files": [{"name": "AbhifyAI_Encrypted_Backup.abk", "bytes": 48213117, "sha256": "…"},
            {"name": "AbhifyAI_Recovery_Guide.txt", "bytes": 6120, "sha256": "…"}]
}
```

- **No counts and no titles** in the plain manifest: the number of chats or memories is itself personal. Counts appear
  only in the preview, after the key has opened the backup.
- **Authenticating the manifest without new cryptography.** The same manifest (minus the `files` list) is stored
  **inside** the encrypted container.
  - On verify or restore, the app decrypts the container (which authenticates it) and compares the inner manifest
    with the outer one.
  - Any edit to the outer manifest (category list, version, Key ID) is reported as "changed".
  - The outer manifest's file SHA-256 values detect a damaged or swapped file before the slow decryption starts.

### 5.3 `AbhifyAI_Recovery_Guide.txt`

Plain text, readable without the app, in English. **It never contains the Recovery Key, a passphrase, API keys,
tokens or personal content.** Sections:

1. What this folder is, and which three things you need: this folder, your Recovery Key (stored separately), and
   Abhify.AI on the same platform.
2. Backup details:
   - app version, platform, backup format version;
   - created date and time, Backup ID, Key ID;
   - included and excluded categories, each with the reason it was excluded.
3. How it is protected, in plain words: AES-256-GCM, a key made from your Recovery Key, and no copy of the key
   anywhere else.
4. Step-by-step restore:
   - install Abhify.AI (the version or newer);
   - Settings → Privacy & Security → Restore Personal Recovery Kit;
   - choose this folder or the `.abk` file;
   - type the Recovery Key and check the preview;
   - confirm.
5. After the restore:
   - re-enter online provider keys;
   - pair your phone again;
   - sign in to Google Drive again if you used it;
   - download your AI models again;
   - on Windows, rebuild semantic search (Settings → Search).
6. Compatibility: the same platform only; this version or newer; an older app can't open a newer kit.
7. Warnings:
   - losing the Recovery Key makes the backup unrecoverable;
   - keep the key and the folder apart;
   - anyone with both can read your data;
   - never send the key to anyone, including "support".
8. Troubleshooting:
   - "key is wrong" vs "file changed or damaged";
   - checking the SHA-256 by hand (PowerShell `Get-FileHash`, `certutil`);
   - what to do if the integrity report shows a mismatch.

### 5.4 `AbhifyAI_Integrity_Report.txt`

Written after the kit was **read back from the destination and fully decrypted with the key the user just entered**
(the existing verify-before-success rule). It records:

- the SHA-256 of each file;
- the plain content's SHA-256 (proving the decryption matched what was encrypted);
- the container check (every chunk authenticated);
- the inner and outer manifest match;
- the database check (`PRAGMA integrity_check` on the copied database, on Windows and Android);
- the time and app version.

A later **Verify Backup Integrity** run (§7) appends a dated section to the report if the folder is writable, or shows
it on screen.

### 5.5 Consistent copies

- **Windows:** the existing `create_backup` path already copies SQLite with the SQLite backup API (a consistent
  snapshot, even with WAL). JSON stores are written atomically by their services and copied as files. `data/chroma` is
  left out (D5). The copy runs while the app holds no write lock for long. The integrity check runs on the copy.
- **Android:** rows are read inside one read transaction (the existing `backupTables`). App files are copied after it.
- **Web:** `localStorage` and one IndexedDB read per store (the existing `collect`).

### 5.6 Interrupted creation

- Everything is written into `<folder>.part/` and renamed to the final folder name **only after** the read-back
  verification passes.
- On any error the `.part` folder is removed. If the app or PC stops mid-way, the leftover `.part` folder is clearly
  incomplete and is never offered as a kit.
- No plain (unencrypted) zip is ever written to the destination. On Windows the plain zip lives only in the app's own
  cache folder for the duration of the build and is removed in every case, as today.

## 6. Restore strategy

### 6.1 Common steps (all platforms)

1. **Choose:** the folder, or the `.abk` file directly.
2. **Validate without the key:**
   - the files are present;
   - the SHA-256 values match the manifest;
   - the container header is valid;
   - the platform matches this app;
   - the version is not newer than this app.

   Each failure gives a precise message: "file missing", "file changed or damaged", "made for Android", "made by a newer
   version".
3. **Unlock:**
   - the user types the Recovery Key, which is checked for typos locally first, then the Key ID is compared;
   - the container is decrypted fully into the app's own private cache (Windows) or memory (Android, Web), never to the
     destination;
   - the inner manifest is compared with the outer one.
4. **Preview:**
   - the categories, with the counts per category;
   - the app version and date;
   - what **will not** come back (keys, pairings, models);
   - on Android and Web, a **new / already here / different** plan per category (the existing plan code).
5. **Warning and confirmation:** a dialog that says exactly what changes. Nothing is changed without this explicit
   confirmation.
6. **Safety backup of the current data first:**
   - Windows: the existing encrypted safety copy, before anything is applied. If it fails, nothing is applied.
   - Android and Web: a new encrypted safety backup **with the same Recovery Key**, written next to the kit or to a
     folder the user picks. Without it, nothing is applied.
7. **Apply.**
8. **Verify:**
   - the database integrity check;
   - the restored counts compared with the preview;
   - a summary screen with any skipped or unsupported items.
9. **The kit is never modified or deleted.**

### 6.2 Windows

- **Full restore** through the existing, tested path (`stage_restore` → applied at the next start →
  `apply_pending_restore`): a verified encrypted safety copy first, items moved and not deleted, and everything moved
  back on any failure.
- After the restart, the app rebuilds the semantic search index from the restored data, if semantic search is on and
  an embedding model is installed. Otherwise keyword search works, and Settings says how to rebuild.
- Phone pairings start empty. Provider keys stay as they were on this PC: they are not in the kit and are not touched.
- **Selective categories on Windows (D7):** recommended for a later version. The Windows data lives in one database
  plus files, so a per-category restore is new code with real risk. The first version restores everything, with the
  safety copy as the way back.
- **A rollback path that survives a Windows reset:** the kit itself. The pre-restore safety copy covers "the restore
  went wrong on this PC".

### 6.3 Android

- The existing additive restore, in one transaction: rows already present are skipped, never overwritten, and ids are
  remapped. A failure rolls the whole transaction back.
- **New:** the encrypted safety backup before applying (§6.1 step 6).
- **New:** restored settings are shown in the preview, and the user chooses to keep the current settings or use the
  kit's. Today they replace the current values without being shown.
- Categories can be chosen (existing).

### 6.4 Web

- **Changed (gap 2):** rows are compared by id and content: **new** rows are added; **identical** rows are skipped;
  rows that are **different** but share an id are shown. The default is "keep what's in this browser", with an option
  "use the kit's version" per category.
- Settings work the same way: keep or replace, chosen in the preview.
- The existing "download a backup of this browser first" becomes the encrypted safety backup with the same Recovery
  Key.
- The Web minimum passphrase becomes 10 characters (as on Windows and Android) for new kits. Existing files still
  open.

### 6.5 Duplicates

- Nothing is merged silently. Identical items are skipped and counted.
- On Android and Web, items that share an identity but differ are listed and never replaced without the user's choice.
- On Windows, a full restore replaces the data (that is what a full restore means). The preview says so, and the
  safety copy keeps the previous state.

### 6.6 "Recovery after reinstall"

The kit depends only on the platform's app being installed and the user's key. Nothing from the old installation
(DPAPI, Keystore, browser profile) is needed.

## 7. User interface

Location:
- **Windows and Web:** Settings → **Privacy & Security** → Personal Recovery Kit (a new card next to the existing
  backup items).
- **Android:** Settings → Settings & privacy → **Personal Recovery Kit** (a new row next to "Backup & restore").

The card shows:

- **Last kit:** date, location (as the user chose it), size, Key ID, and verification status ("Verified 30 Dec
  14:06", or "Not verified since …").
- Buttons:
  - **Create Personal Backup**: destination → Recovery Key (create new, or use existing) → confirm the key →
    progress → result.
  - **Restore Personal Backup** (§6).
  - **View Backup Information**: reads the manifest; no key needed.
  - **Verify Backup Integrity**: file hashes without the key; a full decryption check with the key.
  - **Export Recovery Guide**: writes or prints the TXT guide again; it never contains secrets.
- A fixed **"Three different things"** explainer:
  - **The backup file** (`.abk`): your data, locked. Useless without the key.
  - **Your Recovery Key**: the only way to unlock it. Write it down, print it or save it in a password manager.
    **Keep it apart from the backup.** Abhify.AI can't show it again or recover it.
  - **The Recovery Guide** (`.txt`): instructions. Safe to read; contains no secrets.

Accessibility:
- 24 px (Windows/Web) and 48 dp (Android) targets;
- the key is shown in a monospace font with groups announced by screen readers;
- the Copy and Print buttons are labelled;
- no colour-only status;
- the existing `stateHtml` and Android state components.

Copy:
- On Windows, the key goes through the system clipboard only when the user presses Copy. A note says to clear the
  clipboard after pasting.
- On Android 13 and later, Copy marks the clip as sensitive (`ClipDescription.EXTRA_IS_SENSITIVE`), so it isn't shown in the
  keyboard's clipboard preview. No new permission is needed.

## 8. Platform compatibility

| From → To | Supported | Why |
|---|---|---|
| Windows → Windows (same or newer app, any PC or Windows install) | Yes | The kit holds everything needed except the key, which the user holds. |
| Android → Android (any phone, same or newer app) | Yes | |
| Web → Web (any browser, same or newer app) | Yes | |
| Across platforms | **No, in the first version (D9)** | Different databases and data models. A Windows full backup can't become an Android database. The existing portable `.abx` format (conversations, messages, memories, preferences) could be added later as an optional, clearly labelled extra. |
| Newer kit → older app | No | A clear "update the app first" message, as today. |

## 9. Threat model and mitigations

| Threat | Mitigation |
|---|---|
| Someone gets the recovery folder (lost USB) | AES-256-GCM with a key from a 160-bit Recovery Key; brute force is infeasible. With a passphrase kit, PBKDF2 at 600,000 rounds and a 12-character minimum with a strength hint. No personal content and no counts in the plain files. |
| Someone gets the folder **and** the key | They can read the data; that is unavoidable by design. The guide and the UI say to keep them apart. |
| The file is changed, cut off, chunks are reordered or swapped from another kit | The GCM tag per chunk, the header hash and chunk index in the associated data, and a last-chunk flag (Windows). A single GCM tag over the whole content (Android, Web). The file SHA-256 in the manifest. The inner/outer manifest comparison. |
| The outer manifest is edited (for example to claim different categories) | The inner manifest comparison after decryption; reported as "changed". |
| A wrong key | A typo check before any work. A wrong key fails the first tag check: "key is wrong", reported separately from "file damaged" where the format allows. |
| A crafted file makes the app work for hours | The KDF round count must be within 100,000–5,000,000 (existing); header size limits (existing). |
| The key leaks through logs, crash reports, telemetry or the TXT | The key is never passed to any logger (existing redaction plus new tests that grep every log and every kit file for the key). No telemetry exists. The key is held only in memory for the operation and the UI field is cleared after. |
| The key reaches an online service | The kit code makes no network calls (tests assert no outbound request). The Privacy Firewall is unchanged. |
| A restore corrupts current data | Windows: the verified encrypted safety copy plus moves with rollback (existing). Android: one transaction plus a new safety backup. Web: a safety backup plus keep-by-default. |
| An interrupted create leaves a "kit" that is incomplete | The `.part` folder is renamed only after verification. |
| An old phone pairing works on the restored PC | Pairing hashes are removed from the kit; phones pair again. |
| The clipboard keeps the key | Copy only on request, a sensitive flag on Android, and a note to clear the clipboard. |
| A malicious zip path inside a restored backup | The existing check: only `config/` and `data/` paths are accepted (`validate_backup`). |
| Weak KDF compared with Argon2id | PBKDF2 at 600,000 rounds matches current OWASP guidance for PBKDF2-SHA256. The default secret is a random 160-bit key, where the KDF's strength doesn't matter. Argon2id would need a new library on all three platforms (§12 D3). |

## 10. Files and modules that will change (after approval)

| Platform | New | Changed |
|---|---|---|
| Windows | `backend/recovery_kit.py`: create, verify, preview, guide, manifest, report | `local_file_service.py` (an `exclude`/`strip_pairing` option for `create_backup`; nothing else changes); `backup_crypto.py` (accept an `.abk` name; no format change); `main.py` (routes `/recovery-kit/*`, local only); `semantic_search.py` (rebuild after restore, existing `sync`); `frontend/app.js`, `index.html`, `styles.css` (the card and dialogs) |
| Android | `backup/RecoveryKit.kt` (folder through the system picker, `OpenDocumentTree`, no permission) | `Backup.kt` (inner manifest field); `BackupRestore` (settings keep/replace; safety backup first); Settings screen (new row); `VaultCrypto.kt` used as is for the key |
| Web | `frontend/recovery-kit.js` | `web-backup.js` (compare-before-replace restore, 10-character minimum for new files); `app.js` UI; the Web download of four files (or a folder via the File System Access API where available, with downloads as the fallback) |
| Shared | `backend/tests/data/recovery_kit_cases.json` (shared cases: Key ID, manifest, guide rules) | `CHANGELOG.md`, `README.md`, the user guide and `app-guide.md` |

No new dependency, permission, background service, network call or database schema change.

## 11. Test plan

All tests use temp folders and synthetic data. **No test reads, writes or restores the real
`%LOCALAPPDATA%\AbhifyAI`, the phone or the browser profile in use.** `run_checks.sh` already fingerprints the real
data folder before and after every step.

| Area | Tests (all three platforms unless noted) |
|---|---|
| Creation | Folder with exactly four files; `.part` renamed only after verification; never overwrites an existing kit (a second kit in the same minute gets a new name); sizes and hashes in the manifest match the files. |
| Encryption | Round trip with a Recovery Key and with a passphrase; a different salt and nonce every time (two kits of the same data differ); the round count stored and enforced. |
| Keys | The correct key opens; a wrong key, a key with a typo, the key of another kit (Key ID mismatch) and an empty key are all refused with the right message. A new Recovery Key never replaces the remembered Key ID without the user's choice. |
| Tampering | A flipped byte in the header, in a chunk and in the last chunk; a truncated file; extra bytes appended; chunks reordered; an edited outer manifest; a guide hash mismatch. All are reported and nothing is restored. |
| Missing files | Each of the four files missing. Only the `.abk` (restore still works, with a note); only the guide (restore refused: no backup). |
| Interruptions | Creation stopped at every stage (a simulated failure), with no complete-looking kit left behind. A Windows restore stopped mid-move puts everything back (existing test, extended). An Android restore failure rolls the transaction back. A Web restore failure leaves the safety backup and keeps the data. |
| Existing data | Restore into a temp environment with existing synthetic data. A safety backup is made first, and its failure stops the restore. Android and Web keep differing rows by default. |
| Duplicates | Identical items skipped and counted; differing items listed, never replaced silently. |
| Database integrity | `PRAGMA integrity_check` on the copied database before encryption and after restore. Counts after restore match the preview. |
| Compatibility | Older backups (`.abz` from 10.1, Android v1, Web 310,000 rounds) still open. A newer kit is refused by an older app. A kit for another platform is refused with a clear message. |
| Reinstall | Windows: create a kit, then a **new empty data root** (as after a reinstall, with no DPAPI keys or `secrets/`), then restore, and all categories return. The same in the Windows Sandbox: install, seed, create a kit, uninstall, delete the data in the Sandbox, reinstall, restore. Android (Robolectric): a fresh database and a fresh Keystore. Web: a fresh storage. |
| Secrets | The key and passphrase never appear in any log, the TXT, the manifest, the integrity report, the HTTP responses or the error messages (tests grep every output for the key). No outbound network request during create, verify or restore. Provider keys and pairing hashes are absent from the decrypted content. |
| Platform isolation | No shared file or database; no sync triggered; the Privacy Firewall tests unchanged; `apk_check` shows no new permission. |
| UI | Windows/Web: the headless-browser checks (states, 24 px targets, keyboard path, a screen reader label for the key). Android: Robolectric screen tests (48 dp, TalkBack descriptions). Sandbox UI: create and restore end to end. |

Regression: the full backend suite, Android unit, lint and screen tests, the Web checks, the Sandbox fresh and
upgrade runs, and the emulator upgrade, as for every release.

## 12. Decisions (approved by the owner 2026-12-30)

All eleven were approved as recommended, with one addition: D2's own-passphrase option needs **at least 12
characters**. The table below is the original proposal, kept as the record.

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D1 | Encryption container | (a) Reuse each platform's existing encrypted format inside the kit, named `.abk`. (b) A new single `.abk` format for all platforms. | **(a)**. Tested code, no second crypto system. (b) changes the architecture and needs its own review. |
| D2 | Recovery secret | (a) A generated Recovery Key by default, with "use my own passphrase" as an option. (b) Recovery Key only. (c) Passphrase only (as today). | **(a)**. The key is strong by construction; the passphrase option is for users who prefer something memorable (12-character minimum). |
| D3 | Key derivation | (a) Keep PBKDF2-HMAC-SHA256, 600,000 rounds. (b) scrypt on Windows only. (c) Argon2id everywhere. | **(a)**. It works on all three platforms with no new dependency, and with a 160-bit Recovery Key the KDF strength doesn't matter. (c) needs a new library on Windows, Android and Web. |
| D4 | Provider API keys | (a) Never in the kit: re-enter after a restore. (b) An optional, separately encrypted export. | **(a)**. (b) needs its own security review. |
| D5 | Windows search index | (a) Leave it out and rebuild after restore. (b) Include it as today. | **(a)**. Smaller, nothing copied while live, and no stale index. |
| D6 | Windows destination | (a) The app writes the folder directly to a drive or folder you choose (removable drives listed first). (b) The browser downloads one zip that holds the four files. | **(a)**. A real folder, as the brief describes. |
| D7 | Selective restore on Windows | (a) Full restore only in the first version. (b) Per-category restore now. | **(a)**, then (b) in a later version with its own tests. |
| D8 | Web restore of differing items | (a) Keep this browser's version by default, with "use the kit's version" per category. (b) Always ask item by item. | **(a)**. |
| D9 | Cross-platform | (a) Not in the first version. (b) Add the portable `.abx` part (conversations, messages, memories, preferences) as an optional extra. | **(a)**. It keeps the platforms independent; (b) can come later on request. |
| D10 | Phone pairings | (a) Removed from the kit: phones pair again. (b) Kept. | **(a)**. |
| D11 | Release | (a) `10.4.0-dev.3`, built on dev.2 after your review of dev.2. (b) A separate `10.4.1-dev.1`. | **(a)**. It keeps one line under physical test. |

**Not claimed:** this design is not "secure" or "production-ready" until it is implemented and the encryption,
tamper-detection and isolated restore tests (§11) have passed.

---

## 13. The owner's eight security requirements: confirmation against the code

Checked on 2026-12-30 by reading the source; **no key was generated or displayed**. "Existing" means the code is already
in 10.4.0-dev.2. "dev.3" means the implementation must add it, and the checklist (§15) has a test for it.

| # | Requirement | Status | Evidence and what dev.3 must add |
|---|---|---|---|
| 1 | The Recovery Key comes from a cryptographically secure random generator | **Confirmed (existing)** | Windows: `vault_crypto.new_recovery_key(rnd=os.urandom)` uses the operating system's generator. Android: `VaultCrypto.newRecoveryKey(rnd = secureRandom)`, where `secureRandom` is `java.security.SecureRandom`. Web: `vault.js newRecoveryKey(rnd = randomBytes)`, where `randomBytes` is `crypto.getRandomValues`. The `rnd` parameter exists only so tests can pin known vectors. **dev.3:** the kit code must call these functions without passing `rnd`, and a test asserts the default source. |
| 2 | Its entropy is sufficient | **Confirmed** | 20 random bytes = **160 bits**, as 32 Crockford base32 characters (5 bits each). Breaking a 160-bit key by search is far beyond any feasible attacker, even with fast hardware and no KDF at all. The 128-bit level usually required for long-term secrets is exceeded. |
| 3 | The typo check doesn't reduce security | **Confirmed** | The last 4 characters are the first 20 bits of SHA-256(the 20 random bytes). They are computed **from** the key, so they add no information an attacker doesn't already need the key for, and the 160 random bits are unchanged. They do let anyone holding a candidate key check it without the backup, but with 2^160 candidates that offers no practical shortcut. The check runs only on the user's device, before any decryption, and is never sent anywhere. |
| 4 | Recovery works after reinstalling Windows, without the Windows account keys | **Confirmed by code path; dev.3 proves it by test** | A kit uses the passphrase path of `.abz` (`"kdf": "PBKDF2-HMAC-SHA256"`). `backup_crypto.decrypt_stream` only opens the DPAPI-protected safety-copy keys for `"kdf": "windows-user"` files, which are never written into a kit. The restore's own safety copy (`apply_pending_restore`) is made on the new PC with a new key created there, which works on any Windows account. **dev.3:** the reinstall test (§11) creates a kit, then a brand-new data root **with no `secrets/` folder**, then restores, plus the same in the Windows Sandbox (install, seed, create kit, uninstall, delete data, reinstall, restore). **Edge case to handle:** if DPAPI is not available on the new PC, today's rule refuses the restore (no unencrypted safety copy). On a brand-new install there is no data worth keeping, so dev.3 skips the safety copy only when the current data is the empty first-start state (checked by content, not assumed), and says so. |
| 5 | The backup and its authenticated manifest can't be tampered with undetected | **Confirmed for the container (existing); the manifest needs dev.3** | Windows `.abz`: each 4 MiB chunk has a GCM tag, and the header line's SHA-256, the chunk number and a last-chunk flag are bound in as associated data. Editing the header, dropping, reordering or cutting chunks, adding bytes or swapping chunks from another file are all detected (`test_backup_crypto_101::test_wrong_passphrase_and_every_kind_of_tampering_are_refused`). Android and Web: one GCM tag over the whole content. Their header fields (salt, IV, rounds) are not associated data, but any change to them changes the key or nonce, so the tag check fails. A changed `version`/`format` field changes nothing that is decrypted. **dev.3:** the inner manifest is compared with the outer `AbhifyAI_Backup_Manifest.json` field by field after decryption. Any difference means "changed", and nothing is restored. Tests edit every outer field. |
| 6 | The Recovery Key never appears in logs, plain-text files, error messages or online requests | **Partly existing; dev.3 must add tests** | Existing: `test_backup_crypto_101::test_passphrase_never_reaches_the_log`; `log_redaction.py` removes `key=`/`password=`/`secret=` values; `vault_crypto` never puts a key in an error; the Recovery Kit makes no network calls. **dev.3:** tests that create, verify, preview and fail-restore a kit with a known **test-only** key, then search every log file, every kit file, every API response, every error message and the captured network traffic for the key in all forms (canonical, grouped with dashes, lower case). Any hit fails. The key is never a URL or query parameter, only a request body to the local backend (`local_only`), and the field is cleared in the UI after use. |
| 7 | Backup integrity is verified before success is reported | **Confirmed (existing); extended in dev.3** | Windows `seal()`: written to `.part`, fsync, read back, decrypted in full, SHA-256 compared, only then renamed. Android `Backup.check(written, made, passphrase)`; Web `encryptChecked`. **dev.3:** the kit is verified **from the destination drive** (after the copy to the USB drive or folder), including the manifest hashes and the inner/outer manifest match. The kit folder is renamed from `.part` only after that, and only then is success shown and the integrity report written. |
| 8 | A failed restore can't corrupt existing data | **Windows and Android confirmed (existing); Web needs dev.3** | Windows: an encrypted, verified safety copy first (no copy means no restore). Items are moved, not deleted, and any failure moves everything back (`apply_pending_restore`). Android: one database transaction, rolled back on any failure; additive only. **Web today is not atomic:** `importBackup` writes settings first, then one IndexedDB transaction per store, so a failure in the middle leaves a partial restore. **dev.3:** the Web restore writes all IndexedDB stores in **one** read-write transaction, applies settings only after it commits, and makes the encrypted safety backup first. Tests interrupt every stage. |

## 14. Why PBKDF2 is kept (D3): security rationale and compatibility

**Security.**
- With the default **Recovery Key**, the key-derivation function doesn't decide security. The input already has 160
  random bits, so no attacker can guess it whatever the KDF. PBKDF2 then just turns the key into an AES key.
- With the **own-passphrase** option, the KDF matters. PBKDF2-HMAC-SHA256 at 600,000 rounds is the current OWASP
  recommendation for PBKDF2-SHA256.
  - Its weakness compared with Argon2id or scrypt is that it isn't memory-hard, so GPUs test guesses faster.
  - The mitigations: a 12-character minimum for kits (above the 10 used for ordinary backups); a strength hint that
    warns against common or short phrases; and the Recovery Key as the recommended default.
  - The UI says plainly that the Recovery Key is the stronger choice.

**Compatibility.**
- PBKDF2-SHA256 is built into all three platforms with no library: Python `cryptography` (already used), Android
  `javax.crypto` and the browser's Web Crypto.
- Argon2id has no built-in implementation on Android or in Web Crypto. scrypt isn't in Android or Web Crypto. Either
  would need a new library on at least two platforms, which the owner's rules forbid without approval, and a second
  KDF path in each format.
- Keeping PBKDF2 means every existing backup keeps opening: 10.1 `.abz`, Android v1, Web 310,000 and 600,000 rounds.
  The kit formats are the same files, so the existing round-count limits (100,000–5,000,000) protect against crafted
  files.

**If a stronger KDF is wanted later**, it is a format change (a new `kdf` value in each header, old values still
accepted) and needs its own approval, as the owner's rules require.

## 15. 10.4.0-dev.3 implementation checklist

**Gate:** start only after the owner confirms the physical PC and Android tests of 10.4.0-dev.2. Work in
`D:\Abhify.AI`, snapshot the source first (`source-snapshots\10.4.0-dev.3\`), no commits.

### Refinements found while preparing this checklist (they don't change any approved decision)

| # | Refinement | Why |
|---|---|---|
| R1 | Windows: put the inner kit manifest in the existing `backup-manifest.json` inside the zip, as extra fields, instead of a new `kit/manifest.json`. | `local_file_service.validate_backup` accepts only `config/`, `data/` and `backup-manifest.json` paths. Using the existing file needs no validator change and no format change (D1). |
| R2 | The Recovery Key is always normalised to its 36-character canonical form (no dashes, upper case, O→0, I/L→1) before it goes into PBKDF2, on all three platforms. | The same printed key must open the kit however it is typed. The existing `normalize_recovery_key` functions do this identically. |
| R3 | A passphrase kit stores no Key ID. A Recovery Key kit stores Key ID = the first 8 hex characters of SHA-256("abhify-recovery-key-id\|" + canonical key). | A hash of a guessable passphrase could be attacked; a hash of a 160-bit key can't. |
| R4 | The "type it back" check asks for two groups chosen at random from groups 1–8, never group 9. | Group 9 is mostly the typo check; asking for it proves less. |
| R5 | The Web restore uses one IndexedDB transaction and applies settings after it commits (§13 #8). | Today's per-store transactions can leave a partial restore. |
| R6 | Windows preview: the decrypted zip already waits in the app's cache for 15 minutes under a one-time token, then is deleted (`backup_crypto.preview`, `PREVIEW_TTL`). dev.3 also deletes it at once when the user cancels, and at the next start if the app stopped mid-preview. | Plain data should stay in the private cache for as short a time as possible. |
| R7 | Windows destination (D6): the backend writes only to a folder the user picks. Removable drives are listed with the Windows API through `ctypes` (no new dependency). Rejected destinations: the app's own data root, the Windows and Program Files folders, and a path that doesn't exist. | A local, owner-only route must not become a general file writer. |
| R8 | The own-passphrase minimum of 12 characters is checked by the kit code. The existing 10-character minimum for ordinary backups is unchanged. | No format change (D1); ordinary backups keep working as they are. |

### Checklist

**Windows**
- [x] `backend/recovery_kit.py`:
  - create, using `lfs.create_backup` with `data/chroma` left out and the pairing hashes removed from the copied
    `config/settings.json`, then `backup_crypto.seal` under the `.abk` name;
  - write the guide, manifest and integrity report, and verify from the destination before the `.part` rename;
  - verify an existing kit (hashes only, or a full decryption with the key);
  - preview (validate, unlock, inner/outer manifest check, counts);
  - restore through the existing `stage_restore` / `apply_pending_restore`, then rebuild the search index after the
    restart.
- [x] `local_file_service.create_backup`: optional `exclude` and `strip_pairing` parameters (default off, so existing
      backups are unchanged).
- [x] `main.py`: `/recovery-kit/drives`, `/create`, `/info`, `/verify`, `/preview`, `/restore`, `/guide` (all
      `local_only`; the key only in request bodies; responses never echo it).
- [x] Key ID remembered in `config/settings.json` (identifier only); "use existing key" checks it.
- [x] UI (`app.js`, `index.html`, `styles.css`):
  - the card in Settings → Privacy & Security;
  - create wizard: destination, key (new or existing, or own passphrase), show the key, Copy and Print, type two
    groups back, progress, result;
  - restore wizard; information; verify; export guide;
  - the "three different things" explainer;
  - 24 px targets, keyboard path, screen reader labels.

**Android**
- [x] `backup/RecoveryKit.kt`:
  - the folder through `OpenDocumentTree` (system picker, no permission);
  - all categories through `Backup.encode` + `Backup.encrypt` (kit fields inside the JSON);
  - verify from the folder; guide, manifest and report.
- [x] Restore: the existing preview and additive transaction; an encrypted safety backup first (same key) to a
      folder the user picks; settings keep or replace chosen in the preview.
- [x] Settings row "Personal Recovery Kit" and screens; Copy marks the clip as sensitive on Android 13+; 48 dp
      targets; TalkBack labels.
- [x] `apk_check`: no new permission.

**Web**
- [x] `frontend/recovery-kit.js`: create (`collect` + `encryptChecked`, kit fields); four files through the File
      System Access folder picker where the browser has it, otherwise four downloads; verify by reading them back.
- [x] `web-backup.js`: restore with new/same/different per category, keep this browser's version by default, "use the
      kit's version" per category (D8); one IndexedDB transaction (R5); 10-character minimum for new ordinary backups,
      12 for kits.

**Shared**
- [x] `backend/tests/data/recovery_kit_cases.json`: Key ID vectors, canonical forms, manifest field rules, guide
      must-contain and must-not-contain lists, used by the Python, Kotlin and JavaScript tests.
- [x] Guide text reviewed for no secrets and no personal content; user guide, `app-guide.md`, CHANGELOG, README.

**Tests (all on synthetic data in temp folders; §11 plus these)**
- [x] The eight security requirements in §13, one named test each, on every platform where it applies.
- [x] Windows reinstall test without `secrets/` (§13 #4), plus the Windows Sandbox end-to-end run (create, uninstall,
      wipe the Sandbox data, reinstall, restore). Done: `run-sandbox-ui.ps1 -Mode kit` (22/24; the two items are
      explained in the dev.3 report, one fixed in source after the build).
- [x] The real data folder fingerprint stays unchanged (`run_checks.sh`).
- [x] Full regression: backend, Android unit, lint and screens, Web checks, Sandbox fresh and upgrade from
      10.4.0-dev.2, emulator upgrade.

**Release**
- [x] `set_version.py 10.4.0-dev.3 --code 10040003`; new `release\Abhify.AI-10.4.0-dev.3` (stop if it exists);
      `apk_check` against dev.2; SHA-256; `verify_release`; release report; no commit.

## 16. Remaining blockers and open points

| # | Item | Type | Status |
|---|---|---|---|
| B1 | Physical validation of 10.4.0-dev.2 on the PC and phone | **Release gate (owner)** | Met 2026-12-30. dev.3 built. Physical tests of dev.3 pending. |
| B2 | Windows restore when DPAPI isn't available on the new PC | Technical | Done: `is_first_start_state()`; tested by `test_req4_restore_after_reinstall_without_windows_account_keys`. |
| B3 | Web: the File System Access folder picker exists only in Chromium browsers | Technical | The fallback is four downloads into the browser's download folder. The guide says to move them to the USB drive together. No blocker. |
| B4 | Android: the backup is one encrypted JSON block, so a very large backup (thousands of long documents) is held in memory while it is encrypted | Technical | Existing behaviour, unchanged by D1. Emulator kit with the test data: 37 KB. The large-data measurement was not made yet. Streaming would be a format change and needs approval. |
| B5 | Android and Web can't tell "wrong key" from "file damaged" | Usability | One GCM tag covers everything. The file hashes in the manifest are checked first, so a damaged file is reported as damaged before the key is tried; a remaining failure is reported as "the key is wrong, or the file was changed". |
| B6 | Plain data in the Windows cache during preview | Residual risk | Existing 15-minute limit; R6 shortens it. The cache is in the user's own profile. |

No blocker requires a new dependency, permission, database migration or format change. **None of the requirements in
§13 is met by the design alone. They count only after the dev.3 tests pass, so the kit is not called secure or
production-ready before then.**

**Post-build finding (10.4.0-dev.3, fixed in source for the next build):** after restoring a kit on a new install, the
restored settings predate the kit's Key ID, so it was forgotten. Each platform now remembers the Key ID from the kit's
sealed manifest after its own restore (identifier only, never the key).
