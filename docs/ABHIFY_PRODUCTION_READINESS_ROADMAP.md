# Abhify.AI: production readiness roadmap

**Date:** 2026-12-28 · **Based on:** `docs/ABHIFY_PRODUCTION_READINESS_AUDIT.md` (Stage 0) · **Status:** PROPOSED. Nothing below is implemented until the owner approves it.

Order (from the brief): security and recovery first, performance second, UI/UX third, reliability throughout, scalability only when justified. Each stage is one development build (a `-dev.N`) with automated tests, then a release candidate in a new versioned folder. No release folder is overwritten.

## Rules that apply to every stage

- **Platforms stay independent and local-first.** No new sync, cloud service, Redis or Docker requirement, and no external telemetry.
- **Privacy firewall stays mandatory.** No cache, log, metric, retry or fallback may carry personal content outside the device. Every stage adds a test for this.
- **No user data deleted.** Migrations are additive, with a backup before migrating. No forced downgrade.
- **Approval required first** for:
  - new Android permissions, new dependencies, large downloads and paid services;
  - changes to the signing key or package identity;
  - any commit, tag, push, publish or deploy.
- **Reports keep test types apart:** automated, emulator, Sandbox, browser, physical device and real-provider results are listed separately.

## Stage 1: security and recovery (proposed: 10.1)

| Step | Change | Platforms | Risk | Needs approval for |
|---|---|---|---|---|
| 1.1 | **Backups encrypted by default.** Details below the table. | All three | Medium (user-visible change) | Making plaintext opt-in |
| 1.2 | **Backup key strength.** Details below the table. | Android, Web | Low (old files still restore) | — |
| 1.3 | **Restore safety.** Details below the table. | All three | Low | — |
| 1.4 | **Backup retention and an optional schedule on Windows.** Details below the table. | Windows | Low | The default schedule (proposed: off) |
| 1.5 | **Restore tests from older releases.** Details below the table. | All three | None (tests only) | — |
| 1.6 | **Recovery procedure document** (`docs/ABHIFY_RECOVERY_PROCEDURE.md`): back up, verify, restore, roll back a version and recover after a failed migration, for each platform. | Docs | None | — |
| 1.7 | **Companion hardening.** Details below the table. | Windows | Medium (Companion users) | The token-expiry default |
| 1.8 | **Browser hardening.** Details below the table. | Windows/Web | Medium (CSP can break inline handlers; browser checks needed) | — |
| 1.9 | **Rate limits.** Details below the table. | Windows | Low | — |
| 1.10 | **Log redaction.** Details below the table. | Windows, Android | None | — |
| 1.11 | **Structured logging (local).** Details below the table. | Windows | Low | — |
| 1.12 | **Optional app lock** (Windows Hello / Android biometric or device credential). | Windows, Android | Medium | **Product decision.** It may need the `USE_BIOMETRIC` permission, so it requires approval. Not part of 1.1–1.11. |

**1.1 Backups encrypted by default**
- The Windows "Back up" and "Export" buttons make the encrypted `.abx`.
- The legacy zip stays available, marked "not encrypted".
- Android asks for a passphrase by default; plain text becomes an explicit choice with a warning.
- Nothing already saved is changed.

**1.2 Backup key strength**
- Android: 600k PBKDF2 iterations for new files, and an iteration count read from a file must fall in 100k–5M (as on Windows).
- Web: 600k for new files.

**1.3 Restore safety**
- Web: a preview before restore, and localStorage keys restored only from a whitelist (never the Companion token, consent or pairing keys).
- Android: an automatic safety backup before restore.

**1.4 Backup retention and an optional schedule on Windows**
- Keep N backups (default 5, like the phone). Older ones are pruned only after a new backup is verified.
- The legacy zips in `backups/` are never pruned automatically.

**1.5 Restore tests from older releases**
- Fixture backups made by 9.8.0 and 9.9.0 (fake data) are restored on each platform.
- One test driver runs the Sandbox and Web checks too.

**1.7 Companion hardening**
- Owner-device tokens expire (proposed: 90 days, renewable).
- Bulk delete from a paired device needs confirmation on this computer.
- A warning that LAN mode is plain HTTP, recommending Tailscale.
- The Docker compose comment is fixed, and `ALLOW_REMOTE_ADMIN` defaults to false.

**1.8 Browser hardening**
- Response headers: CSP, `frame-ancestors 'none'`, `nosniff`, `Referrer-Policy`.
- Chat messages queued while offline are kept out of plain localStorage, or limited.

**1.9 Rate limits**
- The pairing limit is keyed on the real client address only, and its memory is bounded.
- Per-member limits on `/chat`, `/voice` and uploads.
- Local owner requests are never limited.

**1.10 Log redaction**
- Bare provider-key strings (`sk-…`, `gsk_…`, `AIza…`) are also masked.
- An Android `SafeLog` helper.

**1.11 Structured logging (local)**
- JSON lines with time, level, component, operation, request ID, duration and error category.
- No message text, memories, documents or keys.
- The JSONL activity logs append instead of rewriting the whole file.

**Not proposed:**
- **Argon2id:** the app stores no passwords. Random tokens are correctly SHA-256-hashed, and PBKDF2 at 600k bounded matches OWASP for passphrases. Argon2id would add a native dependency on three platforms for little gain.
- **Cookies:** not applicable; there are no sessions.
- **RBAC:** it already exists on Windows. Android and the Web have no users to separate.

## Stage 2: performance (proposed: 10.2)

| Step | Change | Platforms | Measured by |
|---|---|---|---|
| 2.1 | **Chat list paging.** Details below the table. | Windows/Web | API test; 1,000-chat fixture |
| 2.2 | **Indexes** (additive migration with a backup first). Details below the table. | Windows | Query plans; migration test v7→v8 |
| 2.3 | **Fast universal search.** Details below the table. | Windows/Web | Fixture with 10k messages: p95 per keystroke before and after |
| 2.4 | **N+1 fixes:** `graph_service.py:51` (one query for all chats) and `study_plus.py:60`. | Windows | Query count test |
| 2.5 | **Phone search debounce.** Details below the table. | Android | Unit test |
| 2.6 | **Bounded lists:** `limit`/`offset` with a maximum page size on `/memory`, `/transcripts` (index file instead of parsing every file), `/actions/log` and `/graph/items`. Defaults keep today's behaviour for existing clients. | Windows | API tests |
| 2.7 | **Compression and caching headers.** Details below the table. | Windows | Response sizes over Companion |
| 2.8 | **Assets.** Details below the table. | All three | Asset sizes; APK size |
| 2.9 | **Phone image loading.** Details below the table. | Android | Unit test |
| 2.10 | **Measure what was never measured:** phone start-up and first token (emulator and the owner's phone, reported separately), Web shell load time and bundle size. | All three | New perf scripts |

**2.1 Chat list paging**
- `/conversations?limit=&offset=` (or a cursor), with a maximum of 200.
- "Load more" in the chat list.
- Today the list stops at 50 chats.

**2.2 Indexes**
- `conversations(updated_at)` and `memories(pinned, updated_at)`.

**2.3 Fast universal search**
- An FTS5 full-text index for messages, like the phone's `messages_fts`, built by an additive migration.
- A short TTL cache of the search corpus.
- An abort signal through `api()`, so an outdated search stops.

**2.5 Phone search debounce**
- History, Vault, Documents and Notes wait 250 ms and cancel the previous query, so results can't arrive out of order.

**2.7 Compression and caching headers**
- `GZipMiddleware` (part of Starlette, no new dependency) for text responses of 1 KB or more. Streams and media are excluded.
- Cache-Control for the versioned shell.
- Brotli is not proposed: it would be a new dependency for little gain over GZip on a local connection.

**2.8 Assets**
- Resize `logo-320.png` to its real display size.
- WebP for the Android badge and logo PNGs.
- WOFF2 for Inter on Windows/Web.
- Remove the unused 678 KB `logo.png` from the shell after checking it is unused.
- Preload the main font.
- Users' files are never touched.

**2.9 Phone image loading**
- `RemoteImage` decodes images at the size they are shown, keeps a small disk cache, and loads an image once even when two cards ask for it.

**Not proposed:**
- **Redis:** there is one process and one user. It is documented as optional for a future hosted multi-user `cloud/`.

## Stage 3: UI/UX (proposed: 10.3)

| Step | Change | Platforms |
|---|---|---|
| 3.1 | **Optimistic updates with undo**, only where success is predictable: pin or unpin a memory, mark a task done, archive a project. Each rolls back with a notice when the request fails. Never for AI answers, model loading, files or irreversible actions. | Windows/Web |
| 3.2 | **Empty states:** Integrations "nothing connected yet" with next actions; Android Model Hub "no model installed" with Download; the Windows "no documents" state with an Add button. | All three |
| 3.3 | **Layout stability:** sizes or `aspect-ratio` for news images and the vision preview; space kept for the streaming answer; no jumps during model loading. Checked with the browser layout-shift measure in `web_layout_check.py`. | Windows/Web |
| 3.4 | **Page transitions:** a subtle cross-fade between pages using the View Transitions API where the browser supports it. Nothing when "reduce motion" is on, and focus is kept. No framework change. | Windows/Web |
| 3.5 | **Responsive checks:** Android screenshots at large font scale and in landscape; Web checks at 200% zoom. | All three |
| 3.6 | **Saved prompts on Windows/Web** (Android already has them). This is a new feature, not a fix. | Windows/Web (**needs approval as a feature**) |

## Stage 4: reliability (proposed: 10.4, with parts going into each stage)

| Step | Change | Platforms |
|---|---|---|
| 4.1 | **Timeouts.** Details below the table. | All three |
| 4.2 | **Circuit breaker for online providers.** Details below the table. | Windows, Web |
| 4.3 | **Duplicate-safe operations.** Details below the table. | Windows |
| 4.4 | **Cancellable jobs.** Details below the table. | Windows |
| 4.5 | **Local latency metrics.** Details below the table. | Windows (Android: first token and tokens/s already exist; add them to Speed check history) |
| 4.6 | **Rollback.** Details below the table. | All three |
| 4.7 | **Integration tests**, added in every stage. Details below the table. | All three |

**4.1 Timeouts**
- A *stall* timeout for local chat and embeddings: stop when no token arrives for N seconds, never a hard cap on long answers.
- A stall timeout on the Web chat stream.
- A timeout on the Android Drive token revoke.

**4.2 Circuit breaker for online providers**
- After a 429 or repeated failures, a provider rests for a cooldown (honouring Retry-After), like Android does today.
- Auto mode skips it, and the user sees why.
- Fallback never bypasses the privacy firewall or consent, and never moves personal content to another provider without the same consent.

**4.3 Duplicate-safe operations**
- An in-flight guard on `/updates/download`.
- One backup at a time.
- An optional `Idempotency-Key` header on backup creation and on task/agent start, so a retried request returns the first result.

**4.4 Cancellable jobs**
- Knowledge uploads, transcription and the Whisper download can be cancelled from Running now.

**4.5 Local latency metrics**
- p50/p95/p99 per route, error and timeout rates, time to first token and model load time.
- Kept in memory and in a small local file, shown in Diagnostics.
- Route names only: no text, no IDs.

**4.6 Rollback**
- **Windows:** "Reinstall the previous version" from the archived installer. If the database was migrated by the newer version, it says so and offers the pre-migration backup. It never downgrades data automatically.
- **Android:** an `onDowngrade` that refuses clearly instead of crashing.

**4.7 Integration tests**
- Backup and restore across versions.
- Firewall and egress for every new path.
- Provider mocks for the breaker.
- Migration tests for each new index.

**Not proposed:**
- **OpenTelemetry SDK:** it is a new dependency with an export path. Local timing (4.5) covers the need. OpenTelemetry can be revisited for a hosted `cloud/`, with a local-only collector.

## Stage 5: scalability (only when justified)

These items are **not applicable** to the three apps: each is one user on their own device.
- **20. Horizontal scaling, 22. stateless servers, 23. load balancing**
  - These apply only to the optional `cloud/` service, and only if it ever serves many users.
  - Prerequisites: SQLite → Postgres; process-memory state (OAuth flows, rate limits) moved to the database; health checks (`/health` exists); then replicas behind a load balancer.
  - This needs infrastructure and cost approval, so it is **deferred**.
- **21. Background jobs**
  - The local job model (task_runner, workflow_runner, WorkManager) is sufficient.
  - Improvements are in 4.3 and 4.4. A separate queue system is not proposed.

## High-risk changes (need extra care)

1. **Encrypted-by-default backups (1.1).** Users who lose the passphrase can't restore.
   - Mitigation: a clear warning, the Windows vault recovery key, and plain text still available as an explicit choice.
2. **CSP (1.8).** It may block inline scripts or handlers and break pages.
   - Mitigation: report-only mode first in a dev build, then the full Web/Windows browser checks.
3. **Token expiry (1.7).** Paired phones must re-pair.
   - Mitigation: a long default, renewal on use, and a clear message.
4. **Database migrations for FTS5 and indexes (2.2, 2.3).**
   - Mitigation: additive only, a backup before migrating, a migration test from v7, and a newer schema refused as today.
5. **Optimistic UI (3.1).** It must never show a false success.
   - Mitigation: only the listed operations, with rollback tests.

## Recommended sequence

1. **Approve Stage 1 as 10.1:**
   - steps 1.1–1.11; 1.12 (app lock) is a separate decision;
   - **then validate on the phone and the PC;**
   - 10.0.0 should be validated by the owner first.
2. **Stage 2 as 10.2**, with before-and-after measurements.
3. **Stage 3 as 10.3.**
4. **Stage 4 parts** go into each stage (timeouts and the provider breaker can come with 10.1 if preferred), and the rest as 10.4.
5. **Stage 5** only when there is a hosted multi-user plan.

## Decisions needed from the owner

1. **Approve Stage 1?** As listed, or with changes.
2. **Backups encrypted by default (1.1)?** Recommended: yes, with plain text as an explicit choice.
3. **Owner-device token expiry (1.7)?** Recommended: 90 days, renewed on use.
4. **App lock (1.12)?** Not recommended now. It needs a permission and is a product change.
5. **Version numbers:** 10.1–10.4 as proposed?
6. **Saved prompts on Windows/Web (3.6)?** It is a feature addition.
