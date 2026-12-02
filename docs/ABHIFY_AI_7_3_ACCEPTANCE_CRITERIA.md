# Abhify.AI 7.3: acceptance criteria

## How to read this

- **One ID per requirement.**
- **A feature is complete only when all of its IDs pass.**
- **"Physical" means the owner's real laptop or phone.** Sandbox, emulator and automated runs are never counted as physical.

**Status values:**
- **Pass:** passed in an automated run on 2026-11-26.
- **Pending:** not yet run, or the feature isn't built.
- **Owner:** needs the owner's physical check.

**Platforms:** W = Windows, A = Android, B = Web (browser).

## 7.3.1 Privacy foundation (this milestone)

| ID | Requirement | Platforms | Test | Status |
|---|---|---|---|---|
| AC-731-01 | Personal context is denied by default (undecided, missing, unknown or unreadable all mean denied) | W A B | shared `consent_cases.json` (33 cases) in `test_consent_73`, `consent_harness.js`, `ConsentPolicyTest` | Pass |
| AC-731-02 | Permissions are enforced in the service layer, not only in screens | W A B | prompt captures in `test_consent_73` (agent/study/task), Android wiring tests, JS harness Study prompt capture | Pass |
| AC-731-03 | Local AI context and online-provider context are separate: granting every local permission adds nothing to an online payload | W | `test_privacy_731::test_every_local_permission_granted_still_sends_nothing_personal_online` (fake provider) | Pass |
| AC-731-04 | Memories, name, project data, local answers and documents never reach an online provider on Windows/Web | W B | `test_privacy_721` F1/F1b, `test_privacy_731` | Pass |
| AC-731-05 | A revoke affects the next request (no restart) | W A B | `test_revoking_memories_applies_to_the_next_answer_without_restart`, JS store test, `newPhoneIsAskedAboutMemoriesAndRevokeAppliesAtOnce` | Pass |
| AC-731-06 | No silent fallback to a less restrictive option | W A | unreadable consent never widens (`test_unreadable_consent_never_falls_back_to_a_wider_permission`); voice fallback opt-in (PRIV-A1); online routes come before the phone (route-order test) | Pass |
| AC-731-07 | Context use is disclosed: "Used:" items, web queries sent, consent dialogs name everything sent | W A B | `test_finish_reports_used_labels_and_consent_status`, `test_sent_web_queries_are_disclosed_under_the_answer`, PRIV-A3 test | Pass |
| AC-731-08 | A model-written web query can't carry personal text to a search service (PRIV-W1) | W | `test_web_search_refuses_personal_queries_and_records_the_rest` | Pass |
| AC-731-09 | Android voice never switches silently from on-device to the standard recognizer (PRIV-A1) | A | `PrivacyHardening731Test` | Pass (automated). **Owner** check on the phone |
| AC-731-10 | Career learning-project suggestions ask before resume-derived data goes online (PRIV-A2) | A | `PrivacyHardening731Test` | Pass |
| AC-731-11 | Windows has exactly one online call site | W | `test_only_one_code_path_reaches_an_online_provider` | Pass |
| AC-731-12 | Existing 7.2.1 behaviour is preserved for upgraded installs | W A B | Sandbox upgrade from 7.2.1 (36/36, 7.3.0-dev.1 build); migration cases | Pass (Sandbox). **Owner** P1–P8 |
| AC-731-13 | Full regressions pass: backend, Android unit and lint, JS harnesses | W A B | full suites | Pass (7.3.2 run): backend 992/0 (3 expected skips), Android 609/0 (4 skipped), lint 0 errors |

## 7.3.2 Unified consent completion (next; not started beyond the 7.3.0-dev.1 core)

| ID | Requirement | Status |
|---|---|---|
| AC-732-01 | One Privacy Center per platform lists every permission, each with what it allows, where the data stays and how to revoke it; 7.3.2 adds provenance (set by / when), sensitivity and info rows | Pass (automated + browser E2E 27/27). **Owner** review pending |
| AC-732-02 | No implicit consent: new installs have memories undecided; nothing undecided is used | Pass (Sandbox fresh 29/29, harness) |
| AC-732-03 | Android `voice.recognition.online`, asked once at first use (PRIV-A4); independent switch; a revoke applies to the next request; unreadable = stop; active method shown | Pass (automated). **Owner** check on the phone |
| AC-732-04 | Permission review: enabled/disabled, sensitive, recent changes; opened by the user, with no prompts | Pass (W/B browser E2E; A source tests) |
| AC-732-05 | Android prompt assembly extracted (`ChatPromptAssembler`); byte-identical to the 7.3.1 composition for 20 captured fixtures; final online validation | Pass (`PromptEquivalenceTest` 10/10) |
| AC-732-08 | Every online provider and every backup destination is named before data is sent; unknown destinations block (PRIV-X2) | Pass (`Consent732Test`) |
| AC-732-09 | Online AI provider access is one switch (Windows and Android); refused = zero requests; the Auto router stays local | Pass (`test_consent_732`, fake provider) |
| AC-732-10 | New permissions join the existing store without changing earlier choices (`extend`) | Pass (shared cases on 3 platforms) |
| AC-732-06 | Consent survives restart and backup/restore; a restore never enables online sending | Pass (W backup, A `restoreFrom`) |
| AC-732-07 | No cross-platform consent sync and no shared runtime | Pass (by design; no sync code path) |

## 7.3.3 Memory review

| ID | Requirement | Status |
|---|---|---|
| AC-733-01 | Additive migration: every existing memory stays active with unchanged content (Windows v8, Android v18, Web IndexedDB bump) | Pending |
| AC-733-02 | Rollback: the previous release opens migrated data | Pending |
| AC-733-03 | Weekly "What Abhify learned about me" card, at most once per 7 days | Pending |
| AC-733-04 | Edit, delete, retention ("keep until") and recategorise per memory; delete removes it from retrieval immediately | Pending |
| AC-733-05 | Source and purpose shown for each memory | Pending |
| AC-733-06 | Inferred memories are `proposed` and never used until approved | Pending (Android partly exists) |
| AC-733-07 | Access history (time, module, destination), with no content, kept 90 days and clearable | Pending |
| AC-733-08 | Secrets are refused as memories; sensitive items need confirmation | Pending |
| AC-733-09 | Web gets a memory viewer | Pending |

## 7.3.4 Local semantic search

| ID | Requirement | Status |
|---|---|---|
| AC-734-01 | Local embeddings only; nothing leaves the device (payload and network capture) | Pending |
| AC-734-02 | Results are permission-aware: denied sources never appear, and the filter runs before ranking | Pending |
| AC-734-03 | Every hit carries a source reference | Pending |
| AC-734-04 | Deleting an item removes it from results immediately; an orphan check re-indexes | Pending |
| AC-734-05 | Search covers conversations, documents, lessons, STAR stories and personal knowledge (each behind its cell) | Pending |
| AC-734-06 | Performance: p95 query latency and index time measured on the owner's laptop and phone (benchmark plan) | Pending |

## 7.4 and later

**Defined when each milestone is scoped.**

**Placeholders:**
- AC-74x for calendar and Focus;
- AC-AAC for AI App Control (design only);
- AC-REL for reliability;
- AC-VOX for Piper;
- AC-PLG for plugins.

**Drive (AC-DRV):** blocked.
