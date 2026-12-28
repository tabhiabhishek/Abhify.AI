# Abhify.AI: production readiness audit (Stage 0)

**Date:** 2026-12-28 · **Code audited:** branch `dev/10.0.0` (commit `2d76a1c`, plus the uncommitted 10.0.0 version-number and release-text edits), worktree `D:\Abhify.AI-10.0` · **Mode:** read-only. No application source code was changed for this audit.

This audit checks the 32 items of the production-readiness brief against the real code of the three independent apps:
- **Windows:** FastAPI backend and frontend on this computer.
- **Web:** the frontend running entirely in the browser.
- **Android:** a Kotlin/Compose app.

It also checks the optional `cloud/` service (an online-AI gateway for the phone) and the Docker files where they are relevant. Every claim below comes from file and line evidence. The most important claims were checked again by hand.

**This audit does not declare production readiness.** Automated tests pass, but readiness also needs a security review of the fixes, recovery tests, compatibility tests and validation on real devices (Part 5 of the brief).

---

## 1. Release and Git state (protected)

- **Release folders in `D:\Abhify.AI\release`:**
  - `Abhify.AI-9.0.0`, `9.1.0-dev.1`, `9.2.0-dev.1` to `dev.9`, `9.3.0`, `9.6.0`, `9.7.0`, `9.8.0` and `9.9.0`;
  - `_superseded`.
  - All are left untouched.
  - **There is no 9.5.0 release on this computer.** The brief mentions "the validated 9.5.0 baseline". The latest release the owner has validated is **9.8.0** (2026-12-23). 9.9.0 is built and awaits the owner's check, and 10.0.0 is being built now.
- **Git:**
  - **`main` folder (`D:\Abhify.AI`):** on branch `feature/study-custom-mcq`, clean.
  - **10.0 worktree:** on branch `dev/10.0.0`, with dev.1 to dev.7 and the Study addition committed locally. Nothing is pushed or tagged; the latest tags are `v8.2.0`, `v7.2.1` and `v1.0.0`.
- **Test baseline (automated only, dev.7):**
  - **Backend and Web:** 1,626 passed, 5 skipped, 0 failed.
  - **Android:** 967 unit tests, 0 failures, lint 0 errors.
  - **Other automated checks per release:** screenshot tests, Windows Sandbox install and upgrade, and Web browser checks at several widths.
- **Performance baseline (9.9.0, Windows):** from `docs/ABHIFY_9_9_RELEASE_READINESS.md`.
  - Start-up 5.08 s.
  - Context step 13.6 / 15.6 / 16.3 ms at 10 / 50 / 100 messages.
  - First token 0.29–0.32 s, memory 149 MB.
  - OCR 0.38 s per page; transcription 19.4 s per minute of audio.
  - APK 30.5 MB.
  - **The phone and the Web shell load time have never been measured.**

## 2. Architecture as found (what the brief's rules protect)

- **Independent apps:** each platform has its own data, database and settings. There is no automatic sync between them. The only cross-platform paths are manual:
  - an end-to-end encrypted Google Drive backup;
  - a manual backup file;
  - optional Companion access, where the phone reaches its own PC. It is off by default.
- **Network exposure:**
  - The Windows server listens on `127.0.0.1` only (`start.bat:13`, `desktop/launcher.pyw:118-125`).
  - It listens on `0.0.0.0` only when the owner turns on Companion with local-network access.
- **Request protection:** in `main.py:235-247` and `companion.py`:
  - **Origin and Sec-Fetch-Site check (CSRF):** blocks requests that a website starts from another site in the browser.
  - **Host check (DNS rebinding):** stops a hostile website from reaching the local server under its own domain name.
  - **Bearer-token roles:** `owner_device` limited to REMOTE_ROUTES, `member` to MEMBER_ROUTES.
  - **Owner-only admin routes:** `local_only` on backups, providers, settings, updates and Companion administration.
- **Privacy firewall:** the same rule table in Python, JS and Kotlin, with 51 shared cases.
  - Every online AI request goes through `guard()`.
  - Content-free requests (news feeds, articles, updates, downloads) go through the outbound gate `egress()`, which checks an allowed host for each purpose and keeps a content-free log.
  - Consent cells live in the Privacy Center.
- **No Redis, no Docker requirement, no external telemetry.** The `Dockerfile`, `docker-compose.yml` and `cloud/` are optional and not used by the three apps.

## 3. The 32 items

Classification:
- **A** = applicable, to implement;
- **V** = already implemented, verified;
- **P** = partial, with a gap;
- **N/A** = not applicable;
- **D** = needs future infrastructure or approval, deferred.

### Phase A: Security

| # | Item | Class | Windows | Web | Android | Evidence and gap |
|---|---|---|---|---|---|---|
| 14 | Password security (Argon2id) | **N/A** for passwords; **P** for passphrase key derivation | No passwords stored | No passwords | No passwords | Details below the table. |
| 15 | API key protection | **V** (small gaps) | DPAPI-encrypted provider keys | No provider keys | Android Keystore AES-GCM | Details below the table. |
| 16 | RBAC | **V** (Windows); **P** (token lifetime) | owner / owner_device / member | N/A | N/A | Details below the table. |
| 17 | SQL injection | **V** | Parameterized; dynamic names whitelisted | IndexedDB (no SQL) | Parameterized; dynamic names whitelisted | Details below the table. |
| 18 | Rate limiting | **P** | Pairing only | N/A | N/A (outbound only) | Details below the table. |
| 19 | Secure cookies | **N/A** (no cookies); **P** (browser hardening) | No cookies or sessions | Token in localStorage | N/A | Details below the table. |

**14. Password security**
- No app password or PIN exists on any platform; there is no app lock.
- Companion invitation codes (128-bit) and device tokens (192-bit) are random. They are stored as SHA-256 hashes and checked in constant time (`membership.py:60,150,185,248`). That is correct for high-entropy secrets, so Argon2id is not needed for them.
- Backup passphrases use PBKDF2-SHA-256 with AES-256-GCM:
  - Windows `.abx`: 600,000 iterations, bounded 100k–5M when read (`vault_crypto.py:25-29`). Good.
  - Web: 310,000 iterations.
  - Android: 210,000 iterations (`Backup.kt:76-92`), below the current OWASP figure of 600k. Restore accepts any iteration count from the file, so a crafted file can make the phone hang (`Backup.kt:88`).
- Argon2id would be a new native dependency on three platforms, so it is not recommended. Raise and bound PBKDF2 instead.
- `cloud/` uses scrypt for its account passwords. That is acceptable.

**15. API key protection**
- **Windows:** provider keys are DPAPI-encrypted for the current user (`providers.py:90-125`) and excluded from backups. The UI shows them masked.
  - Log redaction (`log_redaction.py`) masks Authorization headers, Bearer values and `key=` values.
  - Gap: it does not catch bare key strings (`sk-or-…`, `gsk_…`, `AIza…`) inside free-text error messages.
  - Brave and Tavily keys come only from environment variables.
- **Android:** provider keys are sealed with Android Keystore AES-GCM (`AppGraph.kt:193`, `TokenStore.kt`). `allowBackup=false`, no cleartext traffic.
- **Web:** no provider keys at all.
- **Repo:** no hardcoded keys found; test strings are obvious fakes.

**16. RBAC**
- Windows roles: the owner (requests from this computer), `owner_device` (a paired phone or PC) and `member` (a household member). Checks are enforced in the backend.
- Admin routes are `local_only`.
- Gaps:
  - Owner-device tokens never expire by default (`membership.py:44`).
  - A paired owner device can bulk-delete memories and chats (`DELETE /memory?confirm=true`).
  - Docker compose sets `ALLOW_REMOTE_ADMIN=true` (optional deployment).

**17. SQL injection**
- **Windows:** every value is a `?` parameter. Dynamic column names are checked against `DOC_FIELDS` (`database.py:412-419`). FTS input is quoted (`memory_service.py:400`). `PRAGMA user_version` uses an integer.
- **Android:** values inlined into SQL are Int/Long or Long lists. Table names come from fixed lists or `when` whitelists (`ChatDb.kt:481`, `Backup.kt:236`). Restore filters columns against `PRAGMA table_info`.
- No risky site was found. Add a guard test so it stays that way.

**18. Rate limiting**
- **Pairing:** a sliding window limits failed invitations and registrations (`membership.py:102-137`) and returns 429 with Retry-After.
- Gaps:
  - The per-client key includes the spoofable `X-Forwarded-For` header (`main.py:3980`), so an attacker can exhaust the global limit and lock out real pairing.
  - The per-client dict grows without bound.
  - Paired members have no limit on `/chat`, `/voice` or uploads, so they can drive unlimited GPU load.
  - Local owner requests need no limit.

**19. Secure cookies**
- There is no cookie or server session anywhere; authentication is a stateless bearer token. CSRF is covered by the Origin and Sec-Fetch-Site check, and DNS rebinding by the Host check.
- Gaps:
  - No Content-Security-Policy, `frame-ancestors`/X-Frame-Options or `nosniff` headers.
  - The Companion token and up to 200 queued chat messages sit in plain localStorage (`app.js:33,3303`), so any XSS could read them.

### Phase B: Backups and recovery

| # | Item | Class | Findings |
|---|---|---|---|
| 26 | Automated backups | **P** | Details for each platform below the table. |

**Windows encrypted `.abx` (v2), the recommended format**
- PBKDF2 600k with AES-256-GCM. The AAD binds platform, version and time.
- `preview_restore` decrypts and verifies the whole file before anything changes.
- Restore is additive. Replacing a record needs confirmation, and replaced records go to Recently deleted.
- A safety copy of the database is made first (`datasync_service.py:440-620`).
- Since 10.0 dev.1 the backup covers all data, with a data-inventory test.

**Windows legacy zip (`/backup`, `/backup/export`)**
- Not encrypted, and no per-file hash.
- No retention: backups are never pruned automatically.
- Restore is staged, guards against zip-slip and keeps a pre-restore copy.

**Windows: what is missing**
- No scheduled automatic backup.
- No retention policy.

**Android**
- Encryption is optional for local backups. Drive copies must be encrypted.
- A SHA-256 per table is checked on restore.
- Restore shows a preview and runs as one additive transaction.
- Scheduled backups run through WorkManager to a folder you choose, keeping 1–30 copies (default 5).
- Gaps:
  - A plaintext backup is possible when no passphrase is set.
  - No safety backup before restore. This is low risk because restore only adds.

**Web (10.0)**
- Encryption is mandatory (AES-GCM, which also verifies integrity).
- An automatic "before-restore" backup is saved first.
- Gaps:
  - No preview before restore.
  - Restore writes every localStorage key from the file, with no whitelist.
  - No schedule.

**Google Drive**
- Manual only.
- End-to-end encrypted.
- Never on by default.

**Everywhere**
- There is no written recovery procedure.
- There is no test that restores a backup made by an older release, such as 9.8 or 9.9.

### Phase C: Performance

| # | Item | Class | Findings |
|---|---|---|---|
| 1 | Redis caching | **N/A** (local); **D** (hosted) | Details below the table. |
| 2 | Debounce search | **P** | Details below the table. |
| 3 | Lazy-load images | **P** (minor) | Details below the table. |
| 4 | WebP / image optimization | **A** | Details below the table. |
| 5 | API pagination | **P** | Details below the table. |
| 6 | N+1 queries and indexes | **P** | Details below the table. |
| 7 | Brotli compression | **P** → GZip (not Brotli) | Details below the table. |

**1. Redis caching**
- Redis is not used anywhere and is not needed: each app has one process and one user.
- Existing caches:
  - in-process TTL caches for live lookups (`realtime.py:1040`, which also shares identical in-flight requests) and news;
  - `lru_cache` for static data;
  - the service-worker shell cache.
- Gap: hot database reads, such as the search corpus, are not cached. A short in-process TTL cache is enough.
- Redis only makes sense for a future multi-user hosted `cloud/`. It is documented as optional (roadmap).

**2. Debounce search**
- Windows/Web: the palette (250 ms), semantic search (400 ms), Transcripts (200 ms) and the Graph (300 ms) are debounced.
- Windows/Web gaps:
  - `api()` takes no abort signal, so outdated searches keep running on the server.
  - The Model Hub filter re-renders on every key.
- Android: Search everything and the Graph are debounced (250/300 ms).
- Android gap: History, Vault, Documents and Notes query the database on every keystroke without cancelling the previous query (`ManageScreens.kt:86` → `AppViewModel.kt:1909`, `LifeScreens.kt:433`, `V3Screens.kt:194,545`), so results can arrive out of order.

**3. Lazy-load images**
- News images use `loading="lazy"`. Brand images are small and above the fold (correctly not lazy).
- Android `RemoteImage` decodes images up to 1,600 px even for small thumbnails and has no disk cache.

**4. WebP / image optimization**
- There are no WebP images and the fonts are TTF.
- Large assets:
  - `logo.svg` 780 KB;
  - `logo.png` 678 KB (apparently unused);
  - Android `abhify_badge.png` 292 KB, shown small;
  - `logo-320.png` 138 KB, precached but shown at 72 px;
  - `Inter.ttf` 877 KB on Windows/Web and Android.
- Users' own files are never re-encoded; that rule stays.

**5. API pagination**
- **Windows bug:** `/conversations` returns only the newest 50 chats, with no offset (`main.py:3645` → `memory_service.py:250`). Older chats can't be reached from the list.
- Unbounded lists: `/memory`, `/transcripts` (parses every file), `/actions/log`, `/graph/items` and others.
- Android History is paged; its search is not bounded.

**6. N+1 queries and indexes**
- N+1: `graph_service.py:51` runs up to 150 queries, one per chat; `study_plus.py:60` runs one query per memory.
- Universal `/search` runs a `LIKE '%q%'` scan over all messages, with no full-text index (Android has `messages_fts`), and reads 500 conversations and every news file on each debounced keystroke.
- No index on `conversations(updated_at)` or `memories(pinned, updated_at)`, although both are sorted on every list.

**7. Brotli compression**
- The backend adds no compression and no Cache-Control for static files. It matters only for Companion (phone to PC); on the same computer it doesn't.
- Starlette `GZipMiddleware` needs no new dependency. Brotli would add one, and its benefit over GZip is small here.

### Phase D: UI/UX

| # | Item | Class | Findings |
|---|---|---|---|
| 8 | Skeleton loaders | **V** | Details below the table. |
| 9 | Optimistic UI | **P** | Details below the table. |
| 10 | Layout shift | **P** (minor) | Details below the table. |
| 11 | Responsive layouts | **V** (Windows/Web), **P** (Android) | Details below the table. |
| 12 | Empty states | **P** (mostly done) | Details below the table. |
| 13 | Page transitions | **V** (Android), **P** (Windows/Web) | Details below the table. |

**8. Skeleton loaders**
- Windows/Web: `.skeleton` and `.skel-line` (`styles.css:460`) are used in about 40 places, with a still version for reduced motion.
- Android: `SkeletonCard` (`PageKit.kt:258`).

**9. Optimistic UI**
- Chat shows your message immediately. Android writes go to the local database, so they are instant.
- Windows/Web pin and delete of memories, projects and tasks wait for the server. These are good candidates for an update with undo.
- AI generation, model loading, file operations and irreversible actions must stay non-optimistic.

**10. Layout shift**
- Brand images have their size set. News images and the vision preview don't.
- Fonts use `font-display: swap` but aren't preloaded, so the text changes font when they arrive.
- Android news images reserve their space.

**11. Responsive layouts**
- Windows/Web: 53 `@media` rules, and `web_layout_check.py` checks 6 widths for overflow and errors.
- Android: the wide layout is chosen by hand at ≥600 dp, without window size classes. It works, but landscape and large-font screenshots are not covered.

**12. Empty states**
- Present with a next action on both platforms: no conversations, no memories, no search results, an empty Graph, and an empty learning dashboard. Android also has no saved prompts and no documents.
- Gaps:
  - Windows/Web have no saved prompts feature, which Android has. That is a feature gap, not an empty-state gap.
  - Integrations has no "nothing connected" message.
  - Android Model Hub has no "no model installed" empty state; it only says so in chat.
  - The Windows "no documents" state is partial.
  - "No provider" is shown as provider cards marked "Not connected", which is acceptable.

**13. Page transitions**
- Android: `PageTransition` (AnimatedContent) together with `LocalReduceMotion`, which follows the system setting and the in-app switch.
- Windows/Web: CSS animations with many `prefers-reduced-motion` blocks, but no page-to-page transition (View Transitions API).

### Phase E: Scalability

| # | Item | Class | Findings |
|---|---|---|---|
| 20 | Horizontal scaling | **N/A** (apps); **D** (`cloud/`) | Each app is one process for one user by design. `cloud/` uses SQLite in one container, so it would need Postgres before running several replicas. |
| 21 | Background job queues | **V** (mostly) / **P** | Details below the table. |
| 22 | Stateless servers | **N/A** (apps); **D** (`cloud/`) | The Windows backend keeps job state in memory: PULLS, UPLOAD_JOBS, `_PENDING` actions, staged restores, the OAuth flow. That is fine for one process; after a restart most work is marked "Interrupted", with Retry. |
| 23 | Load balancing | **N/A** | No multi-instance deployment exists. `/health` and `/ping` exist and would serve as health checks. |
| 24 | Circuit breakers | **P** | Details below the table. |
| 25 | Idempotency keys | **P** | Details below the table. |

**21. Background job queues**
- **Windows:**
  - AI tasks and workflows refuse a duplicate start, can be cancelled, and survive a restart: tasks are marked Interrupted with Retry; workflows pause and resume from the last finished step.
  - Model pulls are deduplicated and can be cancelled.
  - Setup and update downloads resume where they stopped.
  - The folder indexer retries with exponential backoff and keeps the attempts in the database.
  - Running now (10.0) lists all of these.
- **Windows gaps:**
  - Knowledge uploads and transcription can't be cancelled.
  - The Whisper download can't be cancelled.
  - `/updates/download` has no in-flight guard, so two requests at once could both write the same `.part` file.
  - Routines run only while the app is open.
- **Android:** WorkManager unique work with backoff, and a foreground service for downloads. Good.

**24. Circuit breakers**
- Android: a 429 cooldown honours Retry-After, and Auto mode skips a provider while it cools down.
- Windows:
  - Live lookups get one retry, a rate limit and an offline cache.
  - The local model fallback exists (10.0).
  - Gap: no cooldown for online providers after repeated failures or a 429 (`insights._failures` is counted but never used).
- Web: none.

**25. Idempotency keys**
- There are no Idempotency-Key headers. Guards are case by case:
  - upload SHA-256 dedupe;
  - "already running" guards;
  - approving an action uses up the proposal, so a second approve finds nothing;
  - Android unique work.
- Gaps: backup creation and update download (see 21).
- Payment features do not exist.

### Phase F: Reliability and observability

| # | Item | Class | Findings |
|---|---|---|---|
| 27 | Structured logging | **P** | Details below the table. |
| 28 | OpenTelemetry | **D** / alternative | Details below the table. |
| 29 | API timeouts | **P** | Details below the table. |
| 30 | Integration tests | **V** (broad) / **P** | Details below the table. |
| 31 | Automated rollback | **P** | Details below the table. |
| 32 | p95 latency monitoring | **P** | Details below the table. |

**27. Structured logging**
- What exists:
  - Windows writes a rotating plain-text log (`logs/abhify.log`, 2 MB × 3).
  - A redaction filter runs on every handler.
  - Upstream errors log only the exception type.
  - Privacy, egress and tool-call activity go to content-free JSONL logs.
- Gaps:
  - No JSON format.
  - No request ID and no duration.
  - The level is fixed at INFO.
  - Each JSONL log rewrites the whole file on every entry (I/O cost, and not crash-safe).
- Android logs very little.

**28. OpenTelemetry**
- There is no tracing code. Timing that exists instead:
  - model speed (tokens/s, load and prompt time) in `model_speed.json`;
  - `/system/diagnostics` and `/models/speed`;
  - offline perf scripts;
  - Android first-token and tokens-per-second figures.
- An OpenTelemetry SDK with an exporter would be a new dependency and would risk sending data out. A local timing log covers the need (roadmap).

**29. API timeouts**
- Explicit timeouts exist on nearly every outbound call (providers, realtime, news, updates, setup, Drive, OAuth, discovery) and on Android (HttpURLConnection 10–90 s).
- Gaps:
  - The main chat (`ChatOllama`, `agent.py:252`) and embedding (`OllamaEmbeddings`, `knowledge.py:55`) clients use library defaults, with no stall detection.
  - The Web `apiStream` (`app.js:276`) has no stall timeout, so a hung stream waits until you press Stop.
  - Android Drive token revoke sets no timeout.
- Long local inference must not get a hard cap. Use a stall timeout instead, where no token arrives for N seconds.

**30. Integration tests**
- **Windows:** 155 test files, 69 of which test through the real HTTP API (TestClient). The database migration tests cover fresh, idempotent, upgrade, newer-refused and rollback-on-failure.
- **Android:** 135 unit tests, Roborazzi screenshot tests, and instrumented tests including `DbMigrationTest`.
- **Other:**
  - Windows Sandbox fresh install and upgrade;
  - Web browser checks with CDP;
  - an emulator for the debug APK.
- Missing:
  - restore of backups made by older releases;
  - a single driver that also runs the Sandbox and Web checks.
- Kept separate in reports: unit, integration, emulator, Sandbox, browser, physical phone and real-provider tests.

**31. Automated rollback**
- **Updates:** signed Ed25519 manifest with SHA-256 and Authenticode, and the installer is archived for a manual reinstall.
- **Ollama model updates** keep a backup copy that is restored automatically if checks fail.
- **Windows database migrations** are forward-only, with a backup before migrating and a transaction per step; a newer schema is refused.
- **Android:** `onDowngrade` is not overridden. Android blocks downgrades by versionCode, so the risk is low.
- **Web:** cache versioning.
- **Release folders:** SHA256SUMS files and a manifest, checked by `verify_release.py`.
- Gaps:
  - No one-click "go back to the previous version" on Windows.
  - The Windows installer is not Authenticode-signed (this needs a certificate, so it needs approval).

**32. p95 latency monitoring**
- What exists: per-model speed, CPU, RAM and GPU readouts, and offline medians in the perf scripts.
- Missing: p50/p95/p99 per API route, error and timeout rates, and a local diagnostics view of them.

## 4. Security findings, ranked

1. **High: LAN Companion mode sends the token and chats over plain HTTP.**
   - LAN Companion mode is off by default, but when it is on, the bearer token and your chats travel over the network unencrypted.
   - Owner-device tokens never expire, and they allow bulk deletion.
   - Mitigations: Tailscale (documented), token expiry, and confirming bulk deletes on this computer.
2. **High: unencrypted legacy zip backups.**
   - The Windows legacy zip backup holds the whole database, documents and memories, unencrypted and without hashes, and is never pruned.
   - The encrypted `.abx` exists and should become the default.
3. **Medium: Android backups can be saved as plain text.** This happens when no passphrase is set.
4. **Medium: no CSP or frame headers.** Meanwhile the Companion token and queued chat text sit in localStorage.
5. **Medium: Docker admin exposure (optional deployment).** Docker compose sets `ALLOW_REMOTE_ADMIN=true`, and a comment there invites exposing the server on the local network.
6. **Medium: pairing rate limit.** It can be bypassed with `X-Forwarded-For`, which allows a global lockout. Members' chat and voice have no limit.
7. **Low–Medium: no app lock on any platform.** Anyone with your unlocked device has full access. The brief says not to add passwords unless needed; an optional OS-level lock (Windows Hello / Android biometric) is a product decision.
8. **Low: log redaction misses bare provider-key strings.**
9. **Low: Android backup key derivation.** It reads an unbounded iteration count from the file (a crafted file can hang the phone), and 210k iterations is weaker than Windows.
10. **Low: Web restore writes any localStorage key.** It has no whitelist.

## 5. Privacy firewall verification

- **Online AI:** every online AI request uses `guard()`.
- **Shared cases:** 51 shared cases run on all three platforms, including the 10.0 media cases.
- **Outbound gate:** content-free outbound requests pass `egress()` with a purpose and a log.
- **What the audit found:**
  - No external telemetry, analytics or error reporting.
  - No path for logs or backups to leave the device without a manual action.
  - Model fallback never uses an online model.
- **Rule for every change in the roadmap:** a cache, log, metric or retry must never send or store personal content. Each stage's tests must prove this.

## 6. What this audit did not do

- **Not done:** no application source code was changed and nothing was installed or downloaded.
- **Not measured:**
  - the phone;
  - the Web shell's load time;
  - p95 latency.
- **Not penetration-tested:**
  - Companion mode;
  - the Docker deployment;
  - the Docker 403 behaviour, which was read from code but not run.
