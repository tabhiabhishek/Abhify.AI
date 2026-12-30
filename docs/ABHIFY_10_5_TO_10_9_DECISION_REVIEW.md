# Abhify.AI 10.5–10.9: review of the eight owner decisions

Date: 2026-12-30. Source: "Owner decisions needed" in `docs/ABHIFY_10_5_TO_10_9_FEATURE_GAP_AUDIT.md`.
Nothing in this document is implemented unless marked **Decided** or **Implemented in 10.4.0-dev.2**.

**Updated 2026-12-30 with the owner's decisions** on audit #3, #5 and #7, and on the Personal Recovery Kit (D1–D11):
see "Owner decisions recorded 2026-12-30" at the end. The evidence and recommendations below are kept unchanged as the
record of how each decision was reached.

## Numbering map

The latest brief names three decisions as "Decision 1–3". They map to the audit's list like this:

| Brief | Audit | Topic | Status |
|---|---|---|---|
| Decision 1 | #1 | Where the privacy block H1–H5 goes | **Decided by the owner:** 10.4.0-dev.2 |
| Decision 2 | #2 | Remote/cloud Ollama models | **Decided by the owner:** treated as online, through the firewall |
| Decision 3 | #4 | Coding practice | **Decided by the owner:** code review without running code |
| — | #3 | Android "share memories online" switch | **Decided by the owner (2026-12-30):** keep the switch for now; wording fixed in 10.4.0-dev.2; verify its behaviour before any retirement |
| — | #5 | Portfolio tracker | **Decided by the owner (2026-12-30):** deferred until after 10.9 |
| — | #6 | `update_item` in the Knowledge agent | Recommendation below; small and safe, implemented in 10.4.0-dev.2 |
| — | #7 | Android Learn-tab overlaps | **Decided by the owner (2026-12-30):** deferred (not scheduled) |
| — | #8 | `study_sync.py` | Recommendation below; no change |

---

## Audit #1: where the privacy block H1–H5 goes

- **Exact wording (audit):** "Where the privacy and integrity block (H1–H5) goes: at the start of 10.5.0 (recommended), or as 10.4.0-dev.2 before 10.4 is validated."
- **Options:** (a) the start of 10.5.0; (b) 10.4.0-dev.2.
- **Evidence:** H1 deleted text left in the semantic index (`backend/semantic_search.py`, `memory_service._forget_in_search` skipped the delete while search was off); H2 remote Ollama models treated as local; H3 transcript/OCR text in cloud chat; H4 Discover outside the outbound gate; H5 Android wording.
- **Privacy impact:** high. These are leaks or misleading statements in today's build.
- **Decision:** **(b) 10.4.0-dev.2. Decided by the owner.**
- **Needs approval:** already given.

## Audit #2: Ollama cloud/remote models

- **Exact wording:** "Ollama cloud/remote models: treat them as online, through the firewall (recommended), or hide them from the model list entirely."
- **Options:** (a) treat as online and apply the Privacy Firewall; (b) hide them.
- **Evidence:** Ollama's `/api/tags` lists cloud models (`remote_host`/`remote_model` fields, `-cloud` names). `OLLAMA_BASE_URL` can point at another machine. The Windows backend treated every Ollama model as local (`system_service.chat_models`, `providers.is_cloud`).
- **Privacy impact:** high. Personal context could reach a remote machine while the app showed "on this PC".
- **Decision:** **(a). Decided by the owner**, with the rule "never trust a model merely because its API uses Ollama or its endpoint resembles localhost; verify the actual provider endpoint".
- **Needs approval:** already given. Implemented in 10.4.0-dev.2 (see the release report).

## Audit #3: Android "share memories online" switch

- **Exact wording:** "Android 'share memories online' switch: retire it (recommended; it changes nothing today) or relabel it."
- **Options:** (a) retire the switch; (b) relabel it so it says what it really does; (c) keep it and fix only the surrounding wording.
- **Evidence:** the Android online prompt is always generic, plus public live data, plus the question. That holds for both the Server and Personal routes (`AppViewModel.kt` ~1352–1363). `g.shareMemoriesOnline` (`AppGraph.kt:188`) is read in four places:
  - `AppViewModel.kt:1413`: hides the "memories used" line;
  - `:1758`: the route explanation;
  - `:1789`: the "Ask online instead" list of what is sent;
  - `:1836`: an online prompt builder that is no longer called.
  None of them adds memories to an online request today. The labels claim more is sent than really is: `HomeScreens.kt:438-452`, `RouteExplain.kt:22-33`, `ConsentPolicy.kt:55-58`, `AppViewModel.kt:1785-1797`.
- **Privacy impact:** no leak (less is sent than the labels say). The risk is a misleading statement: users may keep chat online off for fear of something that doesn't happen, or trust a switch that does nothing.
- **Recommendation:** (c) now, then (a) later if the owner agrees. The brief allows wording fixes only, with no behaviour change, so 10.4.0-dev.2 makes every label say what is really sent. Removing the switch itself changes a settings screen and a stored preference, so it needs approval.
- **Needs approval:** yes, for retiring the switch. The wording fix is implemented in 10.4.0-dev.2 (P1, approved by the brief).

## Audit #4: coding practice (brief's Decision 3)

- **Exact wording:** "Coding practice: reasoning-only review with no code execution (recommended), or reconsider the Pyodide runner that was declined in 7.2."
- **Options:** (a) review the code without running it; (b) a Pyodide (in-browser Python) runner.
- **Evidence:** "The Pyodide code runner was not approved" (`CHANGELOG.md:1690`, 7.2.0-dev.2).
- **Privacy/security impact:** (a) none new; the code is reviewed by the model the user chose, under the existing firewall. (b) would add a large dependency and an execution environment.
- **Decision:** **(a). Decided by the owner.** Planned for 10.7 (see the roadmap).
- **Needs approval:** already given.

## Audit #5: portfolio tracker

- **Exact wording:** "Portfolio tracker: in 10.7, or later."
- **Options:** (a) 10.7; (b) 10.9 or later; (c) not at all.
- **Evidence:** today there are only course capstones (audit §"Portfolio tracking"). A tracker needs a new local store on three platforms, and that store would have to be added to backup and restore on each.
- **Privacy impact:** low (local only), but more personal data to keep inside backups.
- **Recommendation:** (b) after 10.9. 10.7 already has résumé analysis, code review and a light career profile. The new store and three backup paths are the largest risk in that release, for the least-requested feature.
- **Needs approval:** yes. The roadmap lists it as "after 10.9, if approved".

## Audit #6: `update_item` in the Knowledge agent

- **Exact wording:** "`update_item`: remove it from the Knowledge agent (recommended, smaller), or implement it with an exact-change approval."
- **Options:** (a) remove it from the agent's steps and description; (b) implement an exact-change approval step.
- **Evidence:** `backend/agents.json` (Knowledge agent): the steps include `update_item`, and the description says "Updates an item only after you approve the exact change". No template uses the step and no executor implements it. The three `agents.json` copies are identical. `workflow_cases.json:1941` lists it only in the risk table.
- **Privacy/security impact:** none from (a). It removes a promise the agent can't keep. (b) would add a new write capability.
- **Recommendation:** (a). It makes the agent description true and changes no behaviour (the step never ran).
- **Needs approval:** no. Implemented in 10.4.0-dev.2. The risk-table entry stays, so an approval is still required if a future version adds the step.

## Audit #7: Android Learn-tab overlaps

- **Exact wording:** "Android Learn-tab overlaps (Quiz/MCQs/Questions/Cards/Plans vs Study): a later UI consolidation, not part of 10.5."
- **Options:** (a) a later, separate UI consolidation; (b) fold into 10.5.
- **Evidence:** `HomeScreens.kt:600-622`, LEARN_SECTIONS: 9 sections, several of which overlap with Study (Quiz, MCQs, Questions, Cards, Plans).
- **Privacy impact:** none.
- **Recommendation:** (a). Moving screens changes where users find things. It deserves its own plan and screenshots, not a side change inside a feature release.
- **Needs approval:** yes. Not scheduled in 10.5–10.9 unless approved.

## Audit #8: `study_sync.py`

- **Exact wording:** "`study_sync.py`: keep dormant (recommended) or delete."
- **Options:** (a) keep it dormant; (b) delete it.
- **Evidence:** the file says "PREPARED, NOT CONNECTED (7.2.0-dev.2)". Only `tests/test_study_plus.py:176-203` imports it. No route, task or UI calls it.
- **Privacy impact:** none while it isn't connected. The "no sync" rule means it must never be connected without a new decision.
- **Recommendation:** (a). Deleting tested code is a destructive change with no user benefit. The file stays disconnected.
- **Needs approval:** no change is made.

---

## Owner decisions recorded 2026-12-30

### 10.5–10.9 audit decisions

| Audit | Decision | What it means |
|---|---|---|
| #1 | 10.4.0-dev.2 | Done: H1–H5 are in 10.4.0-dev.2. |
| #2 | Ollama cloud/remote models are online | Done in 10.4.0-dev.2. |
| #3 | **Keep the Android "share memories online" switch for now.** | Its explanation was corrected in 10.4.0-dev.2 to say what is really sent. Before retirement is considered again, its actual behaviour is verified on the phone (see below). Retiring it stays a separate decision. |
| #4 | Code review without running code | Planned for 10.7. No code execution anywhere. |
| #5 | **Portfolio tracker deferred until after 10.9.** | Not in 10.5–10.9. |
| #6 | Remove `update_item` from the Knowledge agent | Done in 10.4.0-dev.2. |
| #7 | **Android Learn-tab reorganisation deferred.** | Not scheduled. It needs its own plan and screenshots if it comes back. |
| #8 | Keep `study_sync.py` dormant | No change. It must never be connected without a new decision (no-sync rule). |

**Verifying the memories switch (#3), before any retirement decision.** This is a check, not a code change:

1. On the emulator, with synthetic memories and a fake online endpoint (no real provider, no personal content): send
   the same question with the switch on and off. Record the exact request body.
   - Expected: identical bodies containing only the generic prompt, public live data and the question.
2. Confirm the four places that read `shareMemoriesOnline` (`AppViewModel.kt` route explanation, "Ask online instead"
   list, the "memories used" line, the unused prompt builder) change only text, never what is sent.
3. Physical phone: you check that the Settings and Privacy texts match what step 1 showed.

If step 1 ever shows memories in an online request, that is a privacy bug and is reported at once, whatever the switch
says.

### Personal Recovery Kit (design `ABHIFY_PERSONAL_RECOVERY_KIT_DESIGN.md`)

The owner approved the design in principle with these decisions. Implementation is **gated** (see the release gate
below).

| # | Decision |
|---|---|
| D1 | Reuse each platform's existing encrypted backup format. |
| D2 | A generated 36-character Recovery Key by default; the user's own passphrase of at least 12 characters as an alternative. |
| D3 | Keep PBKDF2-HMAC-SHA256 with 600,000 rounds, for compatibility. |
| D4 | Leave online provider API keys out; reconnect them after a restore. |
| D5 | Leave the Windows search index out; rebuild it after a restore. |
| D6 | The user chooses the external drive or folder for the kit. |
| D7 | No selective category restore on Windows in the first version. |
| D8 | Web conflicts: keep the browser's version by default; the user can choose the kit's version per category. |
| D9 | No cross-platform restore in the first version. |
| D10 | Leave phone pairings out; pair again after a restore. |
| D11 | Target release 10.4.0-dev.3. |

### Release gate

- **10.4.0-dev.2** passed the automated, Windows Sandbox, browser and Android emulator checks.
- **Physical PC and physical Android validation are pending.** 10.4.0-dev.2 is not called validated until the owner
  reports those tests complete.
- **10.4.0-dev.3 (Personal Recovery Kit) does not start** until that physical validation gate is met.
