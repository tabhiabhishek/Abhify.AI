# Abhify.AI 10.5.0: implementation plan (for owner approval)

Status: **approved by the owner on 2026-12-30 with the recommended answers to P0–P3** (P0 keep the draft; P1 remove the switch; P2 copies removed only on request; P3 size check only). Implemented in 10.5.0-dev.1. Source of truth: `docs/ABHIFY_10_5_TO_10_9_FEATURE_GAP_AUDIT.md`. Baseline: 10.4.0
(`release\Abhify.AI-10.4.0`, source snapshot `source-snapshots\10.4.0`). The owner's decisions 1–7 of 2026-12-30 are
approved and are applied below.

> **Disclosure: draft code already exists.** Before the instruction to plan first arrived, I had already written most of
> Part B and started a 10.5.0-dev.1 build. The build was stopped during its backend tests. No APK, installer or release
> folder was made for 10.5. The draft is saved, unapproved, in `source-snapshots\10.5.0-draft-not-approved\`:
> - `draft.patch`: every change from 10.4.0;
> - `FILES.txt`: the 36 files changed;
> - `README.txt`.
>
> The working tree still contains the draft, and its version is set to `10.5.0-dev.1`. Decision P0 below asks what to do
> with it. Automated results of the draft so far:
> - Android: 1,042 unit tests, 0 failures; lint 0 errors.
> - Backend: 1,973 passed; the 2 failures were documentation pins, since fixed.
> - The new browser check of the notes form passes at 390 and 1366 px.

## 1. Part A (privacy): already shipped in 10.4.0-dev.2; 10.5 re-verifies, and removes one switch

H1–H5 were implemented in **10.4.0-dev.2**, which you physically validated on 2026-12-30. They are in 10.4.0
(CHANGELOG `[10.4.0-dev.2]`). Building them again would duplicate existing code, which the audit's rule forbids. 10.5
therefore does this:

| Item | State in 10.4.0 | 10.5 work |
|---|---|---|
| H1 deleted memories leave the search index, even with semantic search off | Done: a delete always removes the item from the index; turning search off drops the index; the old text-holding index is purged; `secure_delete` is on | Re-run the H1 tests; no code |
| H2 Ollama cloud or remote models count as online (decision 1) | Done: the real endpoint is checked, labelled "online (Ollama cloud)" / "online (another computer)", and goes through the firewall | Re-run; no code |
| H3 media-derived text keeps its classification in chat | Done: transcript or image text never goes to an online model, and is logged "(not sent)" | Re-run; no code |
| H4 Study Discover goes through the outbound check and log | Done, including redirects | Re-run; no code |
| H5 Android privacy wording | Done (wording only) | See A1 |
| Decision 5: remove `update_item` | Done in dev.2 | No code |
| **A1. Decision 2: remove Android's "share memories online" switch** | Still shown; it changes nothing (see below) | **New work** |

**A1 dependency check (done for this plan):**
- The switch is the consent cell `assistant.memories.online` (old preference `online_ai_memories`). It is read in
  `AppGraph.shareMemoriesOnline`, `ConsentPolicy` (label and legacy map), `ChatPromptAssembler` (the `online()` prompt
  and `validateOnline`), `RouteExplain` (ignored since dev.2) and `AppViewModel` (route explanation).
- What is actually sent online is built in `AppViewModel` from the generic instructions, public live results and the
  current question only. It is approved by `PrivacyFirewall.decide`, so the switch has no effect on what is sent. The
  assembler's `online()` prompt is computed but never sent.
- Windows and Web have the same consent cell (`consent.py`, `consent.js`) for compatibility. Their UI shows no such
  switch.

**A1 plan (no data migration):**
- Remove the switch from the Android Privacy Center and Settings.
- `memoriesOnline` is always false in `ChatPromptAssembler`. `validateOnline` keeps refusing any memory text, as a
  defence in depth.
- The stored preference and the consent cell stay readable, so older backups still restore. Their value is ignored and
  never written again; nothing is deleted.
- Backups keep excluding it (unchanged).
- Tests: the switch is gone; with the old preference set to true, no memory text can reach an online prompt; restoring an
  old backup still works.

## 2. Part B (Study and Knowledge)

| Id | What | Platforms | Draft exists? |
|---|---|---|---|
| S1 | **Course from my notes or a file.** The local model drafts an outline from pasted notes or a file. The notes are data, never instructions, and are never saved: only the outline, plus a history line "Outline made from your notes (file)". | Windows: paste, or a PDF, Word, PowerPoint, Excel, CSV or text file read on this PC by the existing chat-files readers. Web and Android: paste, or a .txt/.md file. | Yes |
| S1 rules | Shared, with shared cases (`study_105_cases.json`): tidy the text; at least 80 characters; per-platform budget (Windows 12,000, Web 6,000, Android 3,000 characters), cut at a line end and the user is told; one fixed prompt. Study's local-only model rule applies: an online model choice falls back to the local model. | all 3 | Yes |
| X1 | **Knowledge reads Word, PowerPoint and Excel** (uploads, the watched folder, rebuilds). The files are scanned for passwords and keys like text files. Old `.doc` is refused with a clear message. | Windows | Yes |
| S2 | **Adaptive quiz difficulty.** Each module keeps its last 10 answers. Practice is harder after 8 or more right (with at least 5 answers), easier after 4 or fewer, and the page says why. Module tests stay at medium. One shared whole-number rule. | all 3 | Yes |
| B1 | Deleting a course removes its reviews and tests | all 3 | **Done in 10.4.0-dev.2**: re-verify only |
| S3 | Fewer leftover safety copies after Study imports | all 3 | Yes, **but see decision P2** |
| B-T1 | A test no longer leaves the Whisper download in "error" for later tests (tests only) | backend | Yes |
| B4 follow-up | **Recovery Kit with large Android data.** Measured in 10.4.0: making a kit needs about 12× the data size in memory; about 100 MB of data ran out of a 512 MB heap. Step 1 (safe): estimate the size before starting, and if it's too large for this phone, say so plainly instead of the app closing. Step 2 (needs approval, P3): write the kit as a stream, with the same file format. | Android | No |

**Small data change (no migration):** a module's score record gains an optional `recent` field, for example `"1101"`.
Older versions ignore it. It is added on the next answer and never rewritten in bulk.

**X1 behaviour change to note:** Word, PowerPoint and Excel files already in your watched Knowledge folder will be
indexed after the update (they were skipped as unsupported before). Files that look like they hold a password or key
are skipped.

## 3. What is not in 10.5

- Study sync: `study_sync.py` stays dormant and is not deleted (decision 7).
- Android Learn/Study merge (decision 6).
- Portfolio tracker (decision 4: after 10.9).
- Coding practice: 10.7, review-only, never executed (decision 3).
- No new permission, dependency, paid API, background service or model download.
- No change to backup formats or encryption.

## 4. Tests and release steps (same as 10.4.0)

1. `run_checks.sh 10.5.0-dev.1`: backend, Android unit and screen tests, lint, APKs and the Windows installer, with
   real-data fingerprints.
2. `apk_check` against 10.4.0: same certificate, no new permission.
3. Windows Sandbox: fresh install, upgrade from 10.4.0, and the kit run.
4. Web checks, plus the new `web_study_notes_check.py`.
5. Emulator (labelled as emulator), then `make_release` into a new `release\Abhify.AI-10.5.0-dev.1`, then
   `verify_release`.
6. Report, then **your physical tests**, then 10.5.0 final.

Version: `10.5.0-dev.1`, Android versionCode 10050001. No commit, tag or push.

## 5. Decisions needed from you

- **P0. The draft code already in the working tree:**
  - (a) *Recommended:* keep it. I review it against this plan, apply your answers below, and continue to the build.
  - (b) Set it aside: restore the working tree to exactly 10.4.0 from `source-snapshots\10.4.0` and start 10.5 again
    from the plan. The draft stays saved either way, and nothing else is deleted.
- **P1. A1, removing the "share memories online" switch:** as planned above (*recommended*), or keep it shown and
  disabled with an explanation.
- **P2. S3, leftover safety copies.** Automatic pruning would delete your older safety copies, which your safeguards
  forbid without approval.
  - (a) *Recommended:* nothing is deleted automatically. Study's export and import area shows "N earlier copies (X MB)"
    with a "Remove older copies" button, which keeps the newest 3 and asks first.
  - (b) Keep only the newest 3 automatically (what the draft does).
  - (c) Change nothing.
- **P3. B4 step 2, streaming kit writing on Android:** do it in 10.5 (the format stays the same; it needs a careful
  review), or only do step 1, the size check and plain message, now (*recommended*), and plan streaming later.
