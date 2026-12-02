# Abhify.AI 7.3.2: unified Privacy Center and consent completion (implementation and test report)

**Date:** 2026-11-26.

**Status:** implemented; all automated tests pass (§9).
- Not committed, tagged, pushed or published.
- No packages built for release.
- **No physical-device testing has been done.**

## 0. Source-control safety

| Item | Value |
|---|---|
| Branch | `release/7.0.0` |
| HEAD | `f833603` |
| Stable tag | `v7.2.1` → `dd8d754` |

**Ancestry:** `v7.2.1` is an ancestor of HEAD; the branch **contains the stable release and has not diverged**.

**History since the tag** (`2826bdf`, `0ddf540`, `bd429f4`, `f833603`): README, docs and images only.
- `0ddf540` merges GitHub's one-line placeholder README; its content was not kept.
- `git diff v7.2.1 HEAD`, excluding docs and README, is empty.

**Working tree:** all 7.3 work is uncommitted (7.3.0-dev.1 consent, 7.3.1 fixes, 7.3.2). It was preserved: no branch switch, no history change.

## 1. Privacy Center components reused (not rebuilt)

**One store per platform, extended:**
- Windows: `backend/consent.py`, `config/consent.json`, audit `consent_audit.jsonl`.
- Web: `frontend/consent.js`, localStorage `abhify_consent_v1`.
- Android: `brain/ConsentPolicy.kt` + `ConsentStore`, preference `consent_v1`.

**Reused unchanged:** the shared case file, migration, deny-by-default, the per-request reads, the audit log, backup/restore, and the Privacy Center screens. **No second store, permission system or Privacy Center was added.**

**Extended in 7.3.2:**

| Area | Change |
|---|---|
| Cells | `providers.access.online` (Windows, Android), `voice.recognition.online` (Android), `backup.cloud.online` (Android) |
| Store upgrades | `extend()`: an existing store gains the new cells with upgrade rules; earlier choices are untouched (audit event `extend`) |
| Review data | `sensitive()`, provenance (`set_by`, `changed_at`), recent changes |
| Information rows | features with no switch: local semantic search (7.3.4), backups, speech |
| Shared cases | 33 → **58** (extend and sensitivity added). All three ports pass |

**Existing settings preserved:**
- The Android 7.2.1 switches "Allow online AI", "Share memories online", "Knowledge online" and "Send chat history online" are views of their cells. Their legacy preferences are still written, so a reinstall of 7.2.1 keeps the choices.
- Existing Windows installs keep online models usable (`providers.access.online` = true).

## 2. A4: Android online speech recognition (resolved)

| Requirement | Implementation |
|---|---|
| On-device default | `Voice` uses the on-device recognizer when the phone has a working one |
| Standard recognizer off by default | `voice.recognition.online` starts **undecided** (denied) for every install |
| Explain and identify the provider | Opt-in dialog: "audio may leave the phone…", with the provider from Android's `voice_recognition_service` setting where readable ("Google (Android's speech service)"), otherwise "Android's default speech service (on most phones, Google)". Separate from online AI |
| Explicit opt-in before first use | `Voice.listen` returns `NEEDS_ONLINE_CONSENT` before creating any standard recognizer; the view model shows the dialog and retries only after Allow |
| Independent revocation | Switch in Settings → Voice and in the Privacy Center (same cell) |
| Revocation applies next request | The cell is read inside `Voice.listen` on every request |
| Absent, expired or unreadable means stop | Undecided asks; refused shows a message; unreadable shows "settings couldn't be read" and stops |
| Active method shown | `Voice.activeMethod` in Settings → Voice and the permission review ("On this phone (no internet)" / "Android's standard recognizer: Google… Audio may leave the phone" / "Not available…") |
| Not confused with online AI | Own cell (not memory-gated, independent of `providers.access.online`) and its own dialog (`PrivacyAsk`), not the AI consent dialog |
| All recognizers covered | Only `Voice.kt` creates recognizers (checked), so tap-to-talk and wake listening both pass the gate |

**Tests (automated, `Consent732Test` + `PrivacyHardening731Test`):** the full decision table. Each scenario from your brief:

| Scenario | Result |
|---|---|
| On-device present | stays on the phone |
| No on-device recognizer | asks / refuses / uses only on a yes |
| Denied | stop |
| Revoked after a failure | stop |
| Unreadable | stop even if granted |
| Network unavailable | message only |
| Recognizer unavailable | "no recognizer" |
| Online recognizer failure | reported, nothing else tried |

Provider labelling and separation from online AI are tested as well. **No silent fallback in any scenario.**

**Behaviour change:** existing users on phones without on-device recognition are now asked once before speech works (risk R-19, accepted as the privacy requirement).

## 3. X2: disclosure of multiple providers (resolved, both readings)

1. **Fallback online AI providers** (the original X2). `onlineDestinations()` lists every online route in the order tried (`RoutePolicy.plan`), and `Disclosure.onlineProviders` names all of them, e.g. "Gemini…; if it fails, then Groq…; then your Abhify server (fallback providers are on…)". Used by every online consent dialog.
2. **Backups to external services.**
   - Windows and Web never send backups externally (local zip / file export). The Privacy Center says so.
   - On Android, the only external destination is the existing user-started, encrypted Google Drive upload. It is not activated or changed (no OAuth or scope change, no sync change). **A gate was added in front of it:**
     - `Disclosure.backup` names every destination with its account, what is sent (size, categories, encrypted) and the operation, and asks once (the cell `backup.cloud.online`).
     - Unknown account, missing passphrase, refused or unreadable consent: **blocked**.
     - Enforced at `DriveState.enqueue` (the only queue entry) and in the upload worker, so a revoke stops already-queued uploads (kept, not deleted).
     - Existing installs keep their state (granted if Drive was connected); new installs start off.

**Tests:**
- Disclosure with **two fake backup destinations** (both named; a third with no account blocks the whole operation).
- Refusal, plaintext, unreadable and empty-destination blocks.
- **Payload inspection:** a real `Backup.encode` → `encrypt` produces uploaded bytes without the planted markers, and decrypts back.
- Three fake AI providers are named in order.
- Queue and worker gates.

## 4. Prompt refactoring and equivalence

**Before the refactor:**
- The exact 7.3.1 composition from `AppViewModel.answer` was copied into `PromptEquivalenceTest.legacy`.
- **20 representative fixtures** were defined: all granted, all online denied, name/memories/history local-only, no memories, selected docs consented / not consented / no match, knowledge no match, workspace consented / not consented / parts only, project memory off, attachment consented / not consented, evidence local + online, evidence + docs, voice turn + stale warning, empty history.
- Their local and online prompts were **recorded to `src/test/resources/prompt_fixtures_732.json` before the view model changed.**

**Refactor:** `chat/ChatPromptAssembler.kt` (pure) with these components:

| Component | Role |
|---|---|
| `projectMemories` | project memory rule |
| `instructions` | user instructions, focus, voice style, project instructions |
| `companion` | conversation history and companion layer, with or without history |
| `ragDoc` | document, workspace and knowledge context |
| `withEvidence` | public evidence placement |
| `localDocument` / `onlineDocument` | online filtering of private material |
| `local` / `online` | final prompts |
| `validateOnline` | **final prompt validation:** denied name, memories, history, documents or attachment found = refuse online |

The view model only gathers (memories, retrieval, evidence, consent reads) and calls `assemble()`. If `validateOnline` ever finds a problem, nothing is sent online: the phone answers, and the event is logged without content.

**Results (`PromptEquivalenceTest`, 10/10):**
- **Byte-identical local and online prompts for all 20 fixtures** against the golden file and the legacy copy.
- Denied content absent in every fixture.
- Permitted content and system-instruction order preserved.
- Per-component tests.
- The validator catches planted name/memory/history/document leaks.

Study and Career contexts are separate code paths: Study is phone-only (`StudyService`), Career uses `aiTask` with consent, so they were not moved.

**Source-assertion tests updated:** eight older tests checked exact source lines that moved into the assembler. Each was updated to check the same rule at its new location:
- V40, V49, V54, V56b and V60 (the prompt rules);
- Realtime (private documents online only after consent);
- V711 (the voice decision function);
- V431, which found that the new dialog's buttons didn't wrap. The **dialog** was fixed (`FlowRow`); the test wasn't changed.

## 5. Consent implementation

| Control (brief §6) | Windows | Android | Web |
|---|---|---|---|
| Personal memory | `assistant.memories.local` | same | same |
| Study context | `study.memories.local`, `study.projects.local` | same | `study.memories.local` |
| Task context | `tasks.documents.local` | same | — (no tasks) |
| Documents and knowledge | `assistant.documents.local` | `.local` + `.online` | — |
| Local semantic search | information row: not available yet (7.3.4) | same | same |
| Online AI provider access | `providers.access.online` (refuse = zero requests; Auto router stays local) | `providers.access.online` + memories/name/documents/history `.online` | none (no online AI) |
| Online speech recognition | information row (Whisper on this computer) | `voice.recognition.online` | information row (browser recognition, notice) |
| Backup provider access | information row (local only) | `backup.cloud.online` | information row (export file) |

**Rules applied:**
- Default-deny for sensitive context.
- Explicit choices: undecided = asked, nothing implicit.
- Remembered until revoked.
- Enforced in services, not just the screens (Windows agent/providers/study/tasks; Android `Voice`, `DriveState`, `DriveUploadWorker`, `RoutePolicy`, `ChatPromptAssembler`; Web chat/study).
- **No cross-platform synchronisation:** each store is local.

## 6. Permission review

Opened by the user only (no prompts). It shows:
- the counts on, off and not decided;
- **sensitive permissions that are on**;
- for each permission, its purpose and "Set by: you / kept from the previous version / new install default / added in this version" with the time;
- **recent changes (30 days)**;
- information rows;
- on Android, the active speech method.

Changes apply immediately (next request) and are audited without content.

## 7. Platform-specific results

| Platform | Result |
|---|---|
| Windows | Consent extended with the provider switch; information rows; review in the desktop UI. Tests: `test_consent_732` (fake provider: refuse = 0 calls, revoke next request, router), `test_consent_73`, `test_privacy_731`/`721` |
| Web | `consent.js` extended (extend, sensitive, provenance, information rows); review in the shared UI. Harness 90/90 |
| Android | A4, X2, `ChatPromptAssembler`, three new cells, review UI. Tests: `PromptEquivalenceTest` 10, `Consent732Test` 14, `ConsentPolicyTest`, `PrivacyHardening731Test`. **Permissions identical to 7.2.1** (manifest unchanged) |
| Independence | Each platform has its own store, data, runtime and consent; no sync and no PC dependency |

## 8. Remaining risks

- **Physical validation is pending** for A4 (a phone with and without on-device recognition), Drive disclosure, and the Privacy Center on the laptop and phone.
- **R-18:** new Windows installs must allow online providers explicitly.
- **R-19:** the one-time speech question for affected Android users.
- **Gathering still in the view model:** context gathering (retrieval, evidence) still lives in `AppViewModel` (R-02, now low).
- **Provider label:** the Android speech provider can't always be identified (Android may hide the setting); a generic label is then shown.
- **Unchanged from earlier:** `av 18.1.0` pin (R-08), unsigned packages (R-09).

## 9. Tests executed

| Kind | Suite | Result |
|---|---|---|
| Automated | Backend (pytest + Node harnesses) | **992 passed, 0 failed, 3 skipped** (the same expected skips) |
| Automated | Android unit tests | **609, 0 failures, 4 skipped** |
| Automated | Android lint | **0 errors** (124 warnings, 16 hints) |
| Automated | Windows privacy (`test_consent_73`, `test_consent_732`, `test_privacy_721`, `test_privacy_731`) | **116 passed** in the focused run |
| Automated | Web consent harness | **90/90** |
| Automated | Fake online-provider payloads | included above (refuse = 0 requests; markers never sent) |
| Automated | Fake multi-provider backup and AI disclosure | `Consent732Test` |
| Automated | Prompt equivalence | **10/10, 20 fixtures byte-identical** |
| Automated | Revocation | Windows (provider, memories), Web (store), Android (store, speech, backup) |
| Simulated (real browser, real backend, throwaway data) | Privacy Center desktop + Web E2E | **27/27** |
| Physical | — | **None performed** |

**Fix found by the full run:** `consent.allows` read the memory switch for every cell, which failed in a test without a database. It now reads it only for memory cells (`test_providers_71`).

## 10. Build and package status

- **APK** (debug) builds with versionName `7.3.0-dev.1`; the version was not bumped for 7.3.2. Permissions are unchanged.
- **Windows:** no installer built for 7.3.2.
- **Recommendation:** when you approve, build a combined test package `7.3.2-dev.1` (versionCode 7030201), with the Sandbox upgrade from 7.2.1 and a fresh install, for your physical checks.

**Owner physical checks:**
- **Phone:**
  - with on-device recognition, nothing is asked;
  - turn on airplane mode and remove the offline language (or use a phone without on-device recognition): the question appears, naming the provider; Don't allow stops;
  - revoke the switch, then the next tap stops;
  - "Upload to Drive" asks once, naming the account; turning it off blocks the next upload.
- **Laptop:**
  - Privacy Center review shows 8 permissions;
  - turn off "Use online AI providers" and pick an online model: it's refused.

## 11. Recommended next milestone

**7.3.3 memory review**, only after your review of 7.3.2 and the physical checks above. Memory review and semantic search were **not** started.
