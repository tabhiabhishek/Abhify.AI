# Abhify.AI 7.3.0-dev.1: Privacy Center (unified consent) report

**Date:** 2026-11-26.

**Classification:** development build.
- All automated suites pass.
- **Physical-device validation is pending** (checklist in section 6).
- Not production-signed.
- Not committed and not published: both wait for the owner's approval.

**Scope:** 7.3 M1 (unified consent), approved 2026-11-26 as "Part B only". CI (Part A) was deferred.

**Owner decisions applied:**
- **D4:** existing installs keep using memories as before; new installs are asked.
- **BR-018:** Tasks use only their project's documents or files the user picks.

## 1. What changed for the user

- **Privacy Center** (Settings → Privacy Center on Windows and Web; Settings → Privacy on Android). One screen shows what the Assistant, Study and AI Tasks may use. Each permission explains what it allows; a switch turns it off and the change applies to the next answer.
- **Existing installs: nothing changes.** The first 7.3 start copies the 7.2.1 behaviour, including Android's online switches.
- **New installs are asked once** whether the Assistant may use saved memories. Until then:
  - memories aren't used;
  - answers say so, with a **Choose** button (Windows and Web) or a notice (Android).
- **"Used:" line under answers** lists exactly what was used: each memory (first words), each document, and project or to-do records.
- **If the privacy settings can't be read, nothing personal is used.** The chat still answers and shows a warning with **Reset to safe defaults**.

## 2. Permissions

| Permission | Windows | Android | Web |
|---|---|---|---|
| Assistant · memories | ✓ | ✓ | ✓ |
| Assistant · your name | ✓ | ✓ | ✓ |
| Assistant · documents (Knowledge, project documents) | ✓ | ✓ | — |
| Assistant · projects, to-dos, notes | ✓ | ✓ | — |
| Study · memories ticked per course | ✓ | ✓ | ✓ |
| Study · projects ticked per course | ✓ | ✓ | — |
| Tasks · documents picked for the task | ✓ | ✓ | — |
| Online AI · memories / name / document excerpts / earlier chat messages | never (locked) | ✓ | never |

**Fixed rules:**
- Study progress is never given to the Assistant.
- AI tasks never read documents the user didn't pick.
- The memory switch still wins for memories and Study.
- Per-project memory and per-course ticks still apply.
- On Android, a backup restore can never turn an online permission on.

## 3. How it works

| Platform | Rules | Stored in | Enforced in |
|---|---|---|---|
| Windows | `backend/consent.py` | `config/consent.json`, audit `config/consent_audit.jsonl` | `agent.py` (memories, name, documents, live project/task records, both memory and document tools), `study_plus.py`, `task_runner.py`; API `/privacy/consent*` |
| Web | `frontend/consent.js` | localStorage `abhify_consent_v1` (audit `abhify_consent_audit_v1`) | `app.js` on-device chat (memories, name), `study-local.js` |
| Android | `brain/ConsentPolicy.kt` | preference `consent_v1` (audit `consent_audit_v1`) | `AppViewModel` (local and online prompts), `StudyService` via `BrainSource.allows`, `TaskState`, backup restore |

**Shared behaviour:**
- One shared case file, `backend/tests/data/consent_cases.json`, holds 33 cases: migration, allow, set and parse.
- All three ports pass it.
- Consent is **read on every request**, so a revoke needs no restart.
- **Deny by default:** undecided, missing, unknown, not-offered or unreadable all mean denied.

**Android single source of truth:** the 7.2.1 switches are now views of the consent cells, and their old preferences are still written, so reinstalling 7.2.1 keeps the same choices. The switches are "Share memories with online AI" (`online_ai_memories`), "Knowledge online" (`knowledge_online`) and "Send chat history online" (`online_history`).

**Access:**
- Changing consent on Windows is **local-only**: a paired phone gets 403, and `/privacy` isn't on the phone allow-list.
- The audit log records time, grant/revoke and the permission, never content.

**Schemas:** unchanged (Windows SQLite v7, Android ChatDb v17).

**Rollback:** reinstalling 7.2.1 ignores the new file and keeps the 7.2.1 switches.

## 4. Packages: `release/Abhify.AI-7.3.0-dev.1/`

| File | Bytes | SHA-256 | Signing |
|---|---|---|---|
| `windows/installer/Abhify.AI-7.3.0-dev.1-Setup.exe` | 127,726,121 | `cb4650f872840dbd129702a68432bdcf20e6d9023fcb994d6f2ab4edd70c636c` | Not signed |
| `windows/portable/Abhify.AI-7.3.0-dev.1-Portable.zip` | — | `c7fe2e7b6b4d286fa30ca4cf28480efd5143a635ce4bdd5ba0c0c5a3cf5fa152` | Not signed |
| `android/Abhify.AI-7.3.0-dev.1-debug.apk` | 83,716,542 | `300145b02f92b3877626ba0b2ef311248e7b620667b2e2b5d8f59fd5c3b43bf6` | Development certificate `1d2d1fdb…` (same as 7.2.1, so it installs over it) |
| `web/standalone/` | 41 files | per file in `web/SHA256SUMS.txt` | — |

**APK details:**
- versionCode **7030001**, versionName `7.3.0-dev.1`.
- Permissions identical to 7.2.1.
- No permission added.

## 5. Verification (final code and packages)

| Suite | Result |
|---|---|
| Backend (pytest, with the Node JS harnesses) | **950 passed, 0 failed, 3 skipped** (the same expected skips as 7.2.1) |
| New Windows consent tests (`test_consent_73.py`) | 50/50: shared cases, first start (existing/new/setup completed), revoke without restart, tools, name, records, documents, unreadable file, used labels, Study, Tasks, API, paired-phone refusal, backup |
| Web consent harness (`consent_harness.js`) | 57/57: shared cases, browser store, audit without content, unreadable state, Web Study revoke with prompt capture |
| Android unit tests | **579, 0 failures**, 4 skipped. 12 new tests in `ConsentPolicyTest`, including the real `StudyService` |
| Android lint | 0 errors (125 warnings, 16 hints) |
| Browser E2E: Privacy Center, desktop (real backend) and Web | 23/23: server file changes on revoke, audit, reload, corrupt file shows Reset, new browser asked, upgraded browser not asked, 390 px and 1366 px, light and dark, no outgoing requests |
| Released Web build smoke | 7/7 |
| Windows Sandbox: upgrade **7.2.1 → 7.3.0-dev.1** with a leftover process | **36/36**: 37 s, memory kept, pre-upgrade backup, upgraded install has nothing undecided |
| Windows Sandbox: fresh install | **29/29**: new install asked about memories |
| 7.2.1 release checksums | 15,535 files, 0 problems (unchanged) |

**Test changes:**
- Six older Android tests check exact source lines. They were updated to the new lines, which add the consent check. Each still checks the same rule: personal records never online, knowledge online only with its switch, the online history rule.
- Two backend pins were updated for the new version.
- During the work, one patch turned 16 files into Windows line endings (CRLF). That broke a JS harness, which found it. All 16 were restored to the repository's LF.

**Build note:** the Windows build installed `av 18.1.0`, which PyPI has marked as yanked (an audio decoding bug with custom channel layouts). Recommended for the next build: pin `av>=18.1.1`. It was not changed here, to stay within scope.

## 6. Owner checklist (physical devices)

**Laptop** (install `Abhify.AI-7.3.0-dev.1-Setup.exe` over 7.2.1):
- **P1.** The upgrade finishes, and your chats and memories are there.
- **P2.** Settings → Privacy Center shows 7 permissions, all on, and nothing "not decided".
- **P3.** Ask "what do you remember about me?". The answer uses your memories, and the line under it says "Used: Memory: …".
- **P4.** Turn off "Your saved memories", ask again: no memories are used, with no restart.
- **P5.** Turn it back on.

**Phone** (install the APK over the app; don't uninstall):
- **P6.** Settings → Privacy shows the Privacy Center. The online switches match what you had before.
- **P7.** Turn off "Your projects, to-dos and notes", then ask about a project: its status isn't used.
- **P8.** Turn it back on. Your study reminder and widget still work.

## 7. Not done (later milestones)

- M2: memory review on Windows and Web.
- M3: unified local search.
- M4: hardening.
- CI (deferred by the owner).

## 8. Git and publishing (not run; need approval)

1. Commit the 7.3.0-dev.1 changes on `release/7.0.0`, with no attribution. Optionally tag it `v7.3.0-dev.1`.
2. GitHub, following the agreed publish flow (Web only; Windows and Android stay private):
   - push the source;
   - update the live Web app to 7.3.0-dev.1, or keep it at the stable 7.2.1 until 7.3.0 final (recommended);
   - optionally publish a pre-release.
