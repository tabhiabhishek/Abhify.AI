# Abhify.AI 9.7.0: release readiness

**Status: BUILT, waiting for the owner's check.** On 2026-12-22 the owner approved the build. 9.7.0 was built as a local release in `release/Abhify.AI-9.7.0` (not published), signed with the same development key as 9.6.0. Every automated check below passed. **It is not yet validated on the phone or the computer**; that is the owner's physical check, including Speed check on the phone.

## 1. What 9.7.0 contains
- **dev.1, fixes:**
  - a damaged task history is kept aside, never overwritten;
  - the phone's AI-task question is asked only when a step can really go online;
  - the history holds 200 tasks and says when it is full;
  - deleting a task needs a confirmation;
  - a project-agent run waiting for approval survives a restart.
- **dev.1, shared rules:** the workflow rules, shared by Windows, Android and the Web, pinned by 202 shared cases.
- **dev.2:** the workflow engine on all three platforms, with every step going through one gate.
  - **Before anything runs:** you see the plan first.
  - **Your approval:** asked before going online or saving.
  - **Online:** only Research goes online, after the firewall checks the words.
  - **Running:** pause, resume, cancel and retry; resume after a restart.
  - **Limits:** they count running time only.
  - **Results:** honest outcomes.
- **dev.3:** the Agents page (Agents, Active, Approvals, History, Reports) on all three platforms. The phone's project-agent history is shown for the first time.
- **dev.4:**
  - agents read your agenda, goals, study, skills, memories, chats, notes and documents, each behind its existing Privacy Center switch;
  - agents create to-dos, goals, events and notes only after you approve the exact list;
  - chat offers a workflow when you ask for an agent in so many words.
- **dev.5:**
  - search by meaning for agents (Windows, and the phone when its embedding model is installed);
  - the phone Speed check;
  - the Windows speed comparison.

## 2. Owner decisions applied
- **D1–D9 as recommended (2026-12-22):**
  - branch `dev/9.7.0`, local commits only;
  - JSON files, no database change;
  - no tools to delete, change settings, send, upload, spend or run code;
  - limits of 8 steps, 3 delegations, depth 1, 5 minutes per step and 30 minutes per workflow;
  - a history of 200;
  - only Research goes online, asking each time;
  - no Android background service;
  - Coding works as text only.
- **Creating things (2026-12-22):**
  - the exact list first;
  - your yes on the workflow is the permission, so Abhi actions' own switches aren't needed;
  - every item is in Abhi actions with Undo.

## 3. Checks (automated; output in `build/release-checks/9.7.0/`)
| Check | Result |
|---|---|
| Backend + Web tests (incl. Node runs of the Web modules and the 202 shared workflow cases) | **1531 passed, 0 failed**, 3 skipped (two need a live Ollama by choice, one needs the dev.2 installer). In the release run the CHANGELOG still lacked its `[9.7.0]` heading (1 failure); after adding it, the packaging tests pass. |
| Android unit tests | **907, 0 failures** (4 skipped as before) |
| Android lint | **0 errors** |
| Android screen tests | passed, 102 screenshots (incl. the Agents page) |
| Method sizes (ART safety) | largest method 16,230 code units (limit 30,000) |
| APK check vs 9.6.0 | same package and certificate, versionCode 9070099, **no permission added or removed**, all native libraries and kept classes present |
| Windows Sandbox fresh install | **34/34** |
| Windows Sandbox upgrade from 9.6.0 | **42/42** (memories kept) |
| Web update from 9.6.0 | passed: old cache dropped, new files served, opens offline, only its own host contacted, no errors |
| Web layout (360–1920 px, every tab) | passed: no overflow, no console errors or warnings |
| Web Agents page (new `web_agents_check.py`, 390 and 1366 px) | passed: every view renders without overflow or errors, 6 agents (Documents on the other apps), a plan made without the AI waits for Start (nothing ran), and the chat card "Plan this with an agent?" appears |
| Real data folder (`%LOCALAPPDATA%\AbhifyAI`) | unchanged after every step |

## 4. Performance
**Windows (this PC, llama3.2 via Ollama, throw-away data, 3 runs each alternating, medians; `build/perf/windows-9.6.0-final-r*` vs `windows-9.7.0-dev.5-r*`):**

| Measure | 9.6.0 | 9.7.0 (source) | Change |
|---|---|---|---|
| Start-up | 4.59 s | 3.71 s | −19 % |
| Context step before the model, 10 / 50 / 100 messages | 16.2 / 14.1 / 16.6 ms | 14.9 / 13.8 / 12.8 ms | −8 / −2 / −23 % |
| First token, 10 / 50 / 100 messages | 0.32 / 0.33 / 0.34 s | 0.28 / 0.30 / 0.32 s | −13 / −10 / −5 % |
| Prompt size, 10 / 100 messages | 6,492 / 7,738 chars | 6,492 / 7,738 chars | 0 % |
| Process memory | 148 MB | 147 MB | −1 % |

`compare.py` found **no regressions**. The chat prompt is unchanged, so agents add nothing to the chat path. The small gains are within this PC's run-to-run variation; read them as "no slower", not "faster".

**Phone: not measured yet.** The "before" numbers are the owner's 9.6.0 Benchmark (load 4.0 s; first token 890 / 445 / 411 ms; 19.2 / 26.9 / 27.3 tok/s; 2,214 MB while loaded). The "after" numbers come from the owner running **Speed check** on 9.7.0 on the phone, with the same model, context 2048 and 4 threads. The report says itself whether it is within the 9.7 limit (within 10 %, and no rise in memory while loaded). Emulator numbers are never used as phone numbers.

## 5. Privacy
- No new permission, service, dependency or download.
- **No database change:** workflows are a JSON file, and a damaged one is kept aside.
- **What agents can't do:** they can't delete, change settings or privacy, send messages, upload personal data, spend or run code. Such a step is refused and never offered for approval.
- **Reads:** every read is behind its existing Privacy Center switch, checked on each read. A step whose switch is off is skipped and says which switch.
- **Online:** only Research's approved, public-looking search words leave the device. The phone has news search only; the Web app never goes online.
- **Search by meaning:** uses only an embedding model that is already installed or running locally; nothing is downloaded.
- **Creating things:** only the approved items are created, each with Undo.
- **Speed check:** keeps its report on the phone; nothing is sent.

## 6. Rollback
- Android: install the 9.6.0 APK over 9.7.0 (same package and key, same database schema; `workflows.json` and the agent indexes are extra files that 9.6.0 ignores).
- Windows: install 9.6.0 over 9.7.0 (same schema); the data folder is kept.
- Web: serve the 9.6.0 `web/standalone` folder again.
- Source: 9.6.0 is commit `38615c0`; a byte-identical source backup is in `D:\Abhify_Backups\source-9.6.0-validated-2026-12-22` (see item 4 below).

## 7. Open items for the owner
1. ~~OK to build 9.7.0~~: **built (owner's OK, 2026-12-22)**; all checks above passed.
2. Physical check on the phone and the laptop, including **Speed check** on the phone.
3. **Not yet built:**
   - search by meaning in chat's personal context (left as validated in 9.6.0, because of its 0.6-second limit);
   - creating flashcards, and changing a saved item.
4. ~~A perf run left a `backend/__pycache__` folder in the 9.6.0 source backup~~: **removed with the owner's OK (2026-12-22)**. The backup matches commit `38615c0` again (916 files; the two `.bat` files have Windows line endings, as `.gitattributes` asks).
5. Commit the release (version bump, What's new, docs) locally after validation, as with 9.6.0.
6. Stop after 9.7.0, before 9.8, as the roadmap says.
