# Abhify.AI 10.1: security and recovery (implementation plan)

**Date:** 2026-12-28 · **Status:** approved scope (owner, 2026-12-28), being implemented · **Branch:** `dev/10.1.0` in the worktree `D:\Abhify.AI-10.1`, made from `dev/10.0.0` at `2d76a1c` (10.0.0-dev.7). The 10.0.0 release work stays separate in `D:\Abhify.AI-10.0`.

**Based on:**
- `docs/ABHIFY_PRODUCTION_READINESS_AUDIT.md` and `docs/ABHIFY_PRODUCTION_READINESS_ROADMAP.md`;
- the owner's decisions of 2026-12-28:
  - Stage 1 approved with changes;
  - backups encrypted by default;
  - a 90-day inactivity expiry for paired devices;
  - app lock deferred;
  - versions 10.1 to 10.4;
  - saved prompts on Windows and the Web in 10.3;
  - the Companion LAN connection: **HTTPS with this PC's own certificate**, plain-HTTP LAN removed.

**Owner review of 10.1.0-dev.1 (2026-12-28): approved, with these decisions** (implemented in `10.1.0-dev.2`, versionCode `10010002`):
1. **Database:** keep v7 and the separate device-key table (`member_tokens`); no v8.
2. **Scheduled Android backups:** keep the existing last-N retention (default 5) and make it clear in the app. This does not authorize any automatic deletion of Windows backups.
3. **Windows safety copies: encrypt them** with Windows-protected local encryption (DPAPI for the signed-in account), with no passphrase for automatic copies, never a silent plaintext fallback, and tested restore and rollback. Implemented in `backend/safety_copy.py` (see the CHANGELOG entry for dev.2 and `tests/test_safety_copies_101.py`).
4. **Old HTTP pairing:** re-pairing over HTTPS is required, with clear instructions; Tailscale unchanged.
5. **Browser certificate:** approved, with clear fingerprint-check steps that never encourage accepting a warning blindly; the microphone and app-install limits are documented.

Not committed: the owner tests 10.1 on the Windows PC and the Android phone before approving a local commit.

**Version:** `10.1.0-dev.1`, Android versionCode `10010001` (then `10.1.0-dev.2` / `10010002` after the review).
- The scheme is major·1,000,000 + minor·10,000 + patch·100 + stage, where dev.N = N and a final build = 99.
- The lineage was checked in `android/app/build.gradle.kts`: 9.9.0 = 9090099 and 10.0.0 = 10000099. 10010001 is higher than both, so the dev build installs over 10.0.0.

**Unchanged:**
- no new Android permission;
- no new dependency (`cryptography` is already in the Windows runtime; the phone uses `javax.crypto` and the Android Keystore);
- no network service;
- no sync.
- ~~The Windows database moves from v7 to v8~~ **Changed during implementation: the schema stays v7.** The token fields live in a new side table `member_tokens`, created when first needed (described in C3). The reason: a v8 database would be refused by 10.0.0 and older, so going back to 10.0.0 after trying 10.1 would need a restore. With the side table, 10.0.0 still opens the database and simply ignores the table. **This is listed in the review for the owner to decide.**

**Why a second worktree:** the owner said to keep the 10.0.0 release build untouched. 10.1 therefore works in `D:\Abhify.AI-10.1`, from the same `dev/10.0.0` commit. Nothing diverges, and the branches can be joined when the owner approves commits.

**Not done in this stage:**
- the app lock (deferred);
- performance work (10.2);
- UI/UX and saved prompts (10.3);
- the rest of reliability (10.4).

The only exceptions are the two the owner listed for 10.1: older chats (E1) and stall detection (E2).

---

## A. Backups on Windows: encrypted by default

**Today:**
- "Backup now" and "Export" write a **plaintext zip** of everything: the database, documents, memories, Study, projects and the vector store.
- The encrypted `.abx` file covers only chats, memories and preferences, so it can't replace the zip.
- No file is checked after it is written.
- Two backups made in the same second overwrite each other.

**A1. A new encrypted full backup, `.abz`** (`backend/backup_crypto.py`, new):
- **Contents:** the same zip as today (the same `BACKUP_INCLUDE`, the same manifest), encrypted in a stream so large backups never need to fit in memory.
- **Key:** PBKDF2-HMAC-SHA256 with 600,000 rounds (as `.abx`). The round count read from a file must be between 100,000 and 5,000,000.
- **Encryption:** AES-256-GCM in 4 MiB chunks.
  - Each chunk's nonce is a random 8-byte prefix plus a 4-byte counter.
  - Each chunk's associated data binds the header hash, the chunk number and a "last chunk" flag.
  - Chunks can't be reordered, cut off or swapped between files.
- **Header** (readable without the passphrase): format `abhify-full-backup`, version 1, app version, schema version, created time and salt. No personal content.
- **Minimum passphrase:** 10 characters, as `.abx`.

**A2. Writing safely:**
- The file is written to `<name>.part` and renamed only after it is verified.
- A name that already exists gets `-2`, `-3` and so on. **No file is ever overwritten.**

**A3. Verify before success.** After writing, the file is read back. It is decrypted in full and checked three ways:
- every chunk's tag;
- the SHA-256 of the plain zip, compared with the one computed while writing;
- the zip's own CRCs and manifest.

Only then does the API answer "saved". A failed check removes the `.part` file and reports the error. Nothing is left that looks like a backup.

**A4. API** (`backend/main.py`). Existing routes keep their URLs:
- **`POST /backup`:** body `{passphrase}` → `.abz`.
  - `{plaintext: true, confirm_plaintext: true}` → the old zip, after an explicit choice.
  - **A missing passphrase without that choice is refused (400 `code=passphrase`). It never falls back to plaintext.**
- **`POST /backup/export`:** the same rules; the verified file is downloaded. It replaces the old `GET /backup/export`, which is kept only to answer "410: use the button" so an old page can't silently make a plain zip.
- **`POST /backup/restore/preview`:** takes a `.abz` file (with the passphrase) or a `.zip`. It decrypts and checks the file and returns what it holds without changing anything:
  - app version, date and schema;
  - the number of chats, memories and documents, and the size;
  - whether it is encrypted or legacy.
  - It returns a token that is valid for 15 minutes.
- **`POST /backup/restore`:** applies a previewed token, staged as today. On the next start, the current data moves to `backups/pre-restore-<time>/` (kept, never deleted).
- **`GET /backup`:** lists each file with `encrypted: true/false` and `kind` (`backup` / `safety copy`).

**A5. Automatic safety copies stay as they are.** They are plain copies inside the app's own data folder:
- the installer's `pre-upgrade` zip;
- the `pre-schema` database copy before a migration;
- the `pre-restore` folder;
- the `.abx` `pre-restore` copy.

They run with nobody there to type a passphrase. They sit next to the live data, which is itself unencrypted on this disk, so encrypting them would protect nothing and could make an upgrade unrecoverable.

They are labelled **"safety copy (not encrypted, stays on this computer)"** in Storage. They are never offered by Export, and the docs say so. **This is a design decision for the owner to confirm in review.**

**A6. UI** (System & data sheet):
- "Back up now" and "Export" ask for the passphrase twice.
- **"Save without encryption"** is a separate link. It shows a warning ("Anyone who gets this file can read your chats, memories and documents") and must be confirmed.
- **Restore:** choose a file, enter the passphrase if needed, see the preview, then confirm.
- Success is reported only after verification.

**A7. Forgotten passphrase.**
- The recovery procedure says plainly that **a forgotten `.abz` passphrase can't be recovered by anyone**.
- What still works:
  - the data on this computer;
  - the safety copies;
  - other backups;
  - the `.abx` vault recovery key, which covers only what `.abx` holds.

**Legacy:** every existing zip and `.abx` is kept unchanged and still restores (tests A-T4).

**Tests (A-T):**
1. Round trip.
2. Wrong passphrase.
3. Tampering, truncation, chunk swap and extra data all refused.
4. Legacy zip and `.abx` still restore.
5. Missing passphrase refused, never plaintext.
6. Plaintext only with both flags.
7. A name collision never overwrites.
8. A failed verification leaves no file.
9. Preview changes nothing.
10. The 100k–5M round bounds.
11. No passphrase or key in logs or responses.
12. The data-inventory test passes through `.abz`.
13. The Sandbox pre-upgrade step still works.

Existing tests that open `create_backup()` as a zip keep working: `create_backup` (the internal zip writer used by safety copies and tests) is unchanged, and the encrypted path wraps it.

## B. Backups on Android: encrypted by default

**Today:**
- A manual backup with an empty passphrase is saved as **plain text**.
- A scheduled backup with no stored passphrase is saved as **plain text**.
- "Forget passphrase" makes later runs plain text.
- History is recorded before the file is written.
- Restore takes the round count from the file without a limit, and new files use 210k rounds.

**B1. Manual backup:**
- The passphrase is required (8+ characters, as today).
- **"Save without encryption"** is a separate checkbox with a warning, and it must be ticked to save plain text.

**B2. Verify before success:**
- After the file is saved (SAF), it is read back through the ContentResolver.
- It is decoded with the passphrase and every table checksum is checked.
- Only then is it recorded in History and shown as "Saved and checked". A failure says so and records nothing.

**B3. Scheduled backups:**
- The schedule needs a stored passphrase. `Schedule.problem()` now refuses "no passphrase", and the UI says so.
- `BackupWork` **never writes plain text**:
  - without a passphrase it stops with a notice ("Scheduled backup paused: set a passphrase");
  - it verifies the written file.
- "Forget passphrase" pauses the schedule.
- Existing plain-text auto backups are kept.

**B4. Key strength:**
- New files use 600,000 rounds.
- Reading accepts 100,000–5,000,000, and also 210,000 for older files. Anything outside the bounds is refused before any work, so a crafted file can no longer hang the phone.
- Files from 9.x still restore.

**B5. Existing retention is unchanged.** Scheduled backups keep N, 1–30, default 5. This was approved and shipped earlier and is already shown in the UI. The owner asked that no *new* automatic deletion be added, and none is. **It is listed in the review for the owner to confirm.**

**B6. Memory screen.** "Export JSON / Markdown" is an export, not a backup. It gets a one-line warning that the file is readable by anyone.

**Tests (B-T):**
1. Empty passphrase refused, unless plain text was chosen explicitly.
2. A scheduled run without a passphrase writes nothing.
3. Verify-before-success.
4. Round bounds.
5. 210k files from 9.x restore.
6. A plain-text v1 file from 9.x restores.

Older tests that pinned "local may be unencrypted" (`V35Test:137`, the source checks in `V72DriveBackupPolicyTest`) change to the new rule.

## C. Companion: paired devices and the LAN connection

**C1. HTTPS on the local network** (the owner's choice):
- When LAN access is on, the app serves the network **only over HTTPS**, on its own port (default 8443, the next free one if taken). The certificate is made by this PC.
- The desktop window and the launcher keep plain HTTP on `127.0.0.1` only. That traffic never leaves the computer.
- **Plain HTTP on the LAN is removed.**
- **The certificate:**
  - It is made on this PC with `cryptography`: an ECDSA P-256 key, valid 2 years.
  - Its subject alternative names are this PC's LAN addresses, its name and `localhost`.
  - It is stored in `<data>/secrets/companion-tls/`. `secrets/` is never in backups.
  - It is made again when the PC's addresses change, or by "Make a new certificate".
- **The fingerprint:** a SHA-256 of the certificate, shown in groups as `AB12 CD34 …`. It appears in the PC's Companion settings and on a small page the phone can open before pairing.
- **What the phone user sees:**
  - The browser warns once ("not private"). The user compares the fingerprint shown on the PC with the one in the browser's certificate details, then continues.
  - Browsers don't fully trust a certificate the PC made itself, so **installing the page as an app and the microphone may be refused**; chat and everything else works. This will be checked on a real phone, and the docs say so.
  - **Tailscale Serve** stays the recommended no-warning option.
- **Compatibility:**
  - Phones paired over the old `http://` address must pair again once, because the page's address changes to `https://…:8443`.
  - The PC shows this in Companion settings.
  - Tailscale users are not affected.
- **Checks kept:**
  - the Origin/Host check (CSRF and DNS rebinding);
  - "local = loopback with a loopback Host header and no forwarding headers".

  A request to `https://127.0.0.1:8443` still counts as this computer.

**C2. Pairing without long-lived tokens in links:**
- "Turn on Companion" and "Pair a device" now make a **one-time pairing code** (owner-device role, valid 15 minutes, single use, stored as a hash).
- The device's real token is given only in the redeem response over the connection. It never appears in a link.
- Existing `#pair=<token>` links and pasted tokens still work, so nothing breaks.

**C3. Expiry after 90 days without use, and renewal** (as built: schema stays v7, see above):
- **The database change (additive):**
  - ~~New columns on `members`~~ As built: a side table `member_tokens(member_id, token_issued_at, prev_token_sha256, prev_token_until, stop_reason)`, created when first needed. No existing table or row is changed except `last_seen_at` below.
  - Every active device without a `last_seen_at` gets the migration time. That gives each existing device a full 90 days, and none is cut off by the update.
- **The rules:**
  - A device that hasn't connected for **90 days** is refused with "This device wasn't used for 90 days. Pair it again from the computer."
  - Members' existing fixed end dates still apply.
  - `last_seen_at` is still saved at most once a minute.
- **Renewal** (`POST /companion/token/renew`, for the device itself):
  - When the token is more than 7 days old, the page swaps it for a new one.
  - The old token stays valid for 5 minutes (other open tabs), then stops.
  - If an old token is used after that, the device is **revoked** as a likely theft, and the PC shows why.
  - Renewal never extends the members' fixed end date.

**C4. The device list:**
- Active devices show "last used" and "expires after inactivity on …".
- A new section, "Expired or revoked", says why each one stopped (no use for 90 days / revoked by you / old token reused / pairing ended) and offers "Pair again".
- Revoke per device as today.

**C5. Rate limits:**
- **Pairing:**
  - The per-client key is the real peer address.
  - A forwarded-for address is used only when the peer is this computer (Tailscale Serve).
  - The table is limited to 10,000 entries (oldest removed).
- **Per-device limits for paired devices:**
  - chat 30 a minute;
  - voice 20 a minute;
  - uploads 10 a minute;
  - a 429 with a plain message and Retry-After.
- **Requests from this computer are never limited.**

**C5b. Least privilege for paired devices (RBAC, owner's message of 2026-12-28):**
- The existing roles stay: the owner on this computer, paired devices (owner_device) and household members.
- One change: **deleting all chats or all memories** (`DELETE /conversations`, `DELETE /memory`) is moved to this computer only. A paired device can still delete one item.
- Every route stays checked in the backend (`companion.check`, `local_only`). A test lists the routes each role can reach.

**C5c. SQL injection regression guard:**
- No risky query was found (audit item 17).
- A test now scans the backend for `execute(` calls built with f-strings, `%` or `+`, and fails unless each one is on a reviewed list of safe ones (fixed names or a checked whitelist).
- A test sends injection strings (quotes, `--`, `;`, FTS operators) through search, titles and filters, and checks the data is unchanged.

**C6. Never exposed:**
- Tokens and pairing codes don't appear in logs, URLs (after reading), error messages or `/companion/status`.
- Log redaction also masks bare provider keys (`sk-…`, `gsk_…`, `AIza…`) in free text.

**Tests (C-T):**
1. The certificate has the right SANs and fingerprint, and its key stays in `secrets/`.
2. The LAN server uses TLS and HTTP is not served on the LAN.
3. Loopback stays local.
4. The pairing code is single use and expires.
5. Adopting existing devices (as built, no v8 migration): existing devices keep access, a device without `last_seen_at` is handled, and the schema version stays 7.
6. Refused after 90 days.
7. Renewal: the grace period, and reuse revokes.
8. The expired list.
9. The XFF spoofing fix and the table bound.
10. Per-device limits, with the owner exempt.
11. Bare keys redacted.
12. Older tests that pinned "owner devices never expire" change to the new rule.

## D. Web security headers and the Web backup

**D1. Headers on everything the Windows app serves** (a middleware):
- **CSP:**
  - `default-src 'self'`
  - `script-src 'self' 'sha256-…'`: the two small inline start-up scripts of `index.html`, hashed when the app starts.
  - `style-src 'self' 'unsafe-inline'`: the pages set styles from code.
  - `img-src 'self' data: blob: https:`: news pictures.
  - `connect-src 'self'`
  - `font-src 'self' data:`
  - `media-src 'self' blob: data:`
  - `worker-src 'self' blob:`
  - `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`
- **Other headers:**
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: no-referrer`
  - `X-Frame-Options: DENY`
  - `Permissions-Policy: camera=(), geolocation=(), microphone=(self)`
- The one inline `onerror` handler (news pictures) becomes an event listener.
- **Checked in a real browser:**
  - every page is opened through the Windows server with CDP;
  - the check fails on any CSP violation or console error;
  - the vendor libraries (`mermaid` and others) are covered.
- If a vendor library needs `unsafe-eval`, it is documented and limited, never added silently.

**D2. The standalone Web app:**
- A `<meta>` CSP is written only into the `web/standalone` copy: the same policy plus `'wasm-unsafe-eval'` and the in-browser AI's download hosts (`huggingface.co`, `raw.githubusercontent.com`).
- `frame-ancestors` can't be set from a meta tag. The release README says which headers to set on the host.
- The Web checks verify there are no violations.

**D3. Web backup:**
- **Restore:** a preview (date, version, number of settings, chats and memories) before anything changes.
- **Settings restored only from a whitelist.** Never restored: the Companion token and PC address, consent and online switches, the privacy log, and device state.
- **New files:** 600,000 rounds. A file's round count must be between 100k and 5M.
- **Export:** the file is decrypted once in memory before download, so a broken file is never offered.
- Older 310k files still restore.

**D4. Storage of the token (PWA):** it stays in this browser's storage. With HTTPS and a CSP, a script injected through a page or another site can't read it. Fully hardening storage on a phone browser is not possible without an app lock (deferred).

**Tests (D-T):**
1. The headers are present on HTML and static files.
2. The hashes match the inline scripts.
3. A browser run with no violations, on Windows-served pages and the standalone Web.
4. The Web restore whitelist.
5. The preview.
6. Round bounds.

## E. Owner additions in 10.1

**E1. Older chats on Windows:**
- **API:** `GET /conversations?limit=&offset=&q=`.
  - The default is still 50, so older clients are unchanged; the maximum is 200.
  - Results are ordered by `updated_at DESC, id DESC`, which stays stable when times are equal.
  - It returns `total` and `next_offset`.
  - `q` filters titles.
- **History:**
  - a "Show older" button and a title search;
  - the palette asks for 200.
- **No conversation is changed.**

**E2. Stall detection for the local model:**
- **Chat** (`ChatOllama`) and **embeddings** (`OllamaEmbeddings`) get httpx timeouts by operation:
  - connect 10 s;
  - **read = the longest wait between two pieces of the answer**: 300 s for chat (model loading included), 600 s for embeddings.
  - There is no total cap, so a long answer that keeps arriving is never cut.
- **Web/Windows chat stream:** if no event arrives for 330 s, the stream stops with "The model stopped responding. Try again or choose another model." (The server sends nothing while it waits for a first token.)
- **History is safe:** the answer is saved only when complete (`_finish`). The message is kept for Try again.

**Tests (E-T):**
1. Paging, ordering, total, `q`, and more than 50 chats reachable.
2. A fake stalled model gives a plain error with nothing half-saved, and a slow but steady model is not cut.

## F. Recovery and older backups

**F1. `docs/ABHIFY_RECOVERY_PROCEDURE.md`**, per platform:
- making and checking a backup;
- where files are;
- restoring (preview, confirm);
- the safety copies;
- recovering from a failed update or migration;
- moving to a new PC or phone;
- a forgotten passphrase (what is possible and what isn't);
- the vault recovery key;
- Google Drive.

**F2. Restoring backups made by older releases:**
- **Windows:** a fixture zip and `.abx` made by **actually running the 9.8.0 and 9.9.0 backend code** (from their git commits, with fake data in a temp folder) are kept in `backend/tests/data/legacy_backups/`. A test restores each one.
- **Android:** fixtures in the v1 plain and v1 encrypted (210k) formats of 9.8/9.9 (the format is unchanged since then, checked against `git show` of `Backup.kt`), restored by a unit test.
- **Web:** a fixture of the 10.0 Web backup format (310k).
- The report states how each fixture was made.

## G. Docs

- `MOBILE_INSTALLATION.md`: HTTPS LAN, the fingerprint and re-pairing; fix the wrong "restart makes it listen" step.
- `WINDOWS_INSTALLATION.md`, `AUTOMATIC_UPDATES.md`, `RELEASE_PROCESS.md`, `INSTALL.md`: encrypted backups and safety copies.
- Two missing docs that the code refers to: `MOBILE_SETUP.md` (pointer) and `MEMBERSHIP_AND_REGISTRATION.md`.
- The CHANGELOG, the user guide (in-app guide) and the API documentation for new routes.

## Order of work and checks

1. **A + F2 (Windows):** encrypted backups and legacy restore.
2. **B (Android):** backups.
3. **D3 (Web backup).**
4. **C3 + C4 + C5 + C6:** tokens, migration, limits, redaction.
5. **C1 + C2:** HTTPS LAN and pairing codes.
6. **D1 + D2:** headers and CSP, with a browser check.
7. **E1 + E2:** chat list and stall detection.
8. **F1 + G:** docs.
9. **Version `10.1.0-dev.1` and the full suites:**
   - backend and Web;
   - Android unit tests, lint and screenshots;
   - APKs and the APK check;
   - the Windows build and the Sandbox (fresh install, and an upgrade from 10.0.0, or from 9.9.0 if 10.0.0 isn't assembled);
   - the Web checks, including the new CSP check;
   - a new folder `release/Abhify.AI-10.1.0-dev.1`.
10. **Report:** automated, Sandbox, browser, emulator and physical results kept apart. Physical phone tests, including HTTPS LAN on a real phone, are for the owner.

**No commit, tag, push, publish or deploy** without the owner's explicit approval (owner, 2026-12-28).
