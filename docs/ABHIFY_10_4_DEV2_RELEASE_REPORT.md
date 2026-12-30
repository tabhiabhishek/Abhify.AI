# Abhify.AI 10.4.0-dev.2: release report

Date: 2026-12-30.
Release folder: `release\Abhify.AI-10.4.0-dev.2` (new; nothing was overwritten).
Baseline: 10.4.0-dev.1, which passed the Windows Sandbox, browser and emulator validation
(`ABHIFY_10_4_DEV1_SANDBOX_VALIDATION.md`) and is still waiting for the owner's physical tests.

**Status: every automated, Sandbox, browser and emulator check below passes, except the three items listed under
"Not passed".** This build has **not** been tested on a physical PC or phone. Nothing was committed, tagged, pushed,
merged or published, and no 10.5 work was started.

## Summary by kind of test

| Kind | Result |
|---|---|
| Automated tests (build PC) | **Passed.** Backend 1,890 passed, 3 skipped. Android unit 1,018 passed, 0 failed, 4 skipped. Android lint: 0 errors. Android screen tests: 16 passed (144 screenshots). Method sizes: OK. APK check: OK. |
| Windows Sandbox | **Passed, with one known check failing.** API checks: fresh install 37/37, upgrade from 10.4.0-dev.1 45/45. UI checks with a real browser: fresh 32/33, upgrade 32/33. The one UI failure is the Home layout-shift check at 390 px (see "Not passed"). |
| Browser (Web build, headless Chrome) | **Passed, with one check failing.** Update from 10.4.0-dev.1, layout, agents, learning, media, CSP and assist: all OK. Web states: 15/15. The Web UI check fails its first-start guard (see "Not passed"). |
| Android emulator (API 35, x86_64, debug build) | **Passed.** dev.2 installed over dev.1 with synthetic data: all table counts identical, integrity ok, no crash. The changed texts appear as intended. |
| Physical PC | **Pending (owner).** |
| Physical Android phone | **Pending (owner).** |

## What dev.2 changes

### Privacy and integrity block (owner Decision 1: in 10.4.0-dev.2)

| ID | Platform | Change | Tests |
|---|---|---|---|
| H1 (P0) | Windows | Deleting a memory or a chat now always removes it from semantic search on disk. Before, nothing was removed while search consent was off. Revoking search consent, turning search off or turning memory off drops the index. The index (`abhify_personal_v2`) stores only numbers and ids, never text or titles. The old `v1` index, which stored text, is purged at start-up and the file compacted. An interrupted purge finishes at the next start. The main database uses `secure_delete`, with a WAL checkpoint after deletes. | `test_semantic_purge_104.py` (12). They read the raw bytes on disk and fail if deleted text is still there. |
| H2 | Windows | Ollama cloud models and an Ollama on another computer count as online (owner Decision 2). The endpoint is resolved, and every address must be this computer: a "localhost-like" name is not trusted. These models go through the AI Privacy Firewall and get the current question only, and only with online consent. Project chats, Study, Career MCQs, document/memory indexing and image questions refuse them. Model lists say "online (Ollama cloud)" or "online (another computer)". | `test_ollama_remote_104.py` (14) |
| H3 | Windows | Text from a transcript or an image is never sent to an online model. The app explains why and offers to answer on this computer. The server blocks it too, records "(not sent)", and makes no web search for that message. | `test_media_privacy_104.py` (7) |
| H4 | Windows | Study Discover (MIT Learn, OpenStax) goes through the firewall's outbound check, including redirects, and is logged without the topic text. A topic with personal details is not looked up. Discover and Ollama online appear in Connections. | `test_discover_firewall_104.py` (4) |
| H5 | Android + guides | Wording only: the online destination line, the memories switch, the route explanation, the consent labels, the diagnostics and the guides now say "online AI gets only your current question". The switch itself is kept (retiring it needs approval, audit #3). | `V511Test` (RoutingTransparencyTest), emulator check |

### Other fixes

| Fix | Platforms | Tests |
|---|---|---|
| Deleting a course removes its Due today questions and interviews. Leftovers from earlier versions are hidden, never deleted on their own. | Windows, Web, Android | `test_study_delete_104.py`, `study_local_harness.js` (4 new checks), `StudyServiceTest.deletingACourseRemovesItsDueQuestions` |
| Career MCQs with an online model choice use the model on this computer. | Windows | `test_study_delete_104.py` (2 cases) |
| The Web app uses only the relevant memories (all of them up to 8; otherwise the pinned ones plus the 4 best matches, the Windows rule), not the last 20. | Web | `test_web_memory_104.py` |
| Web personal search finds Hindi and other non-Latin words. | Web | `test_web_memory_104.py` |
| The `update_item` step, which never ran, was removed from the Knowledge agent (audit #6). | all 3 | existing agent tests |
| Android Study note says Study is included in backups. HEIC/GIF images get "save it as JPG or PNG"; JPG/PNG keep the OCR message. | Android | `DocumentsTest`, emulator check |
| dev.1 validation bugs: Memory error state with Try again (#1); one-line banner placeholder (#2, partly fixed); "Get a key" links at least 24 px (#3); no ".." in messages (#4); "is similar to" (#5). | Windows, Web, Android | Sandbox UI run, `web_states_check` |

Test changes needed by the fixes:

- `test_review_98.py` and `Review98Test` now create the course they seed reviews for, because reviews of a deleted
  course are hidden.
- `DocumentsTest` gained HEIC/PNG cases.
- `web61_harness.js` now also reads CRLF files: the git checkout uses `autocrlf`.

## Security verification (the brief's list)

| Requirement | How it was verified | Result |
|---|---|---|
| Private content can't reach remote models | Personal questions, transcript text and image text against a cloud Ollama model, an Ollama on another computer and online providers: blocked, and the fake endpoint receives nothing. Indexing and image questions refuse remote models. | Pass |
| Deleted content isn't searchable | Raw bytes of the Chroma files and `abhify.db` after deletes, with search on and off, plus revoke and an interrupted purge. On the Android emulator, deleted memories keep no text (`sum(length(content)) = 0`) and `secure_delete` is on. | Pass |
| Local requests stay local | `test_a_model_on_this_computer_is_unchanged`; the existing firewall and router suites (`test_privacy_firewall_90`, `test_hybrid_router_90`, `test_egress_100`) | Pass |
| Blocked requests are really blocked | Blocked calls raise before any network call, and the tests assert the fake transport was never called. Discover with a personal topic and redirects to another host are refused. | Pass |
| No sensitive data in logs | The Privacy activity log records the purpose, destination and decision only; the Discover test asserts the topic text is absent. Media blocks are logged as "(not sent)". | Pass |
| Interrupted deletion or restore doesn't corrupt data | Interrupted purge resumes; start-up cleanup never raises. The Sandbox upgrade and restart verify data preserved with no duplicates. The emulator upgrade kept every table count and integrity ok. The existing 10.1 restore tests pass. | Pass |
| No real user data touched | `run_checks` fingerprints `%LOCALAPPDATA%\AbhifyAI` after each step: "REAL DATA FOLDER UNCHANGED" every time. All tests use temp folders and synthetic data. No personal content was sent online. | Pass |

## Not passed, or only partly fixed

1. **Home layout shift at 390 px (Sandbox UI check `home_layout_stable_all_widths`).**
   - dev.1: 0.121. dev.2: 0.113. The target is 0.1.
   - The one-line banner placeholder helped, but this check still fails in both Sandbox runs.
   - In the upgrade run, the 600 and 768 px resize values are 0.29 and 0.27, the same range as dev.1's 0.25.
   - Not critical. Recommended as a small follow-up before 10.4.0 final.
2. **Web first-start layout guard (`web_ui_check`).** This is the very first start, when no Home shape is saved yet.
   - On this PC today, **dev.1 fails the same guard** (5 widths).
   - dev.2 compared with dev.1 on the same run:

     | Width | dev.2 | dev.1 |
     |---|---|---|
     | 768 px | 0.42 | 0.27 |
     | 1024 px | 0.34 | 0.36 |
     | 1920 px | 0.11 | 0.15 |
     | other widths | equal | equal |

   - The same elements move in both builds (the Home dashboard and the header actions); only the timing differs.
   - Every returning start stays ≤ 0.011, and every tab switch ≤ 0.017. This is the known first-start limitation from
     dev.1.
3. **First Sandbox UI attempt interrupted.** The Sandbox window closed after the install step. The run was repeated
   from the start and passed as above. The partial attempt is kept in
   `build\sandbox-ui\10.4.0-dev.2-fresh-attempt1-interrupted`.

## Build and identity

| Item | Value |
|---|---|
| Version | 10.4.0-dev.2, Android versionCode 10040002 |
| Package and signing | `ai.abhify.android`, same certificate as dev.1 (`apk_check`: OK) |
| Android permissions | unchanged vs 10.4.0-dev.1 (none added, none removed) |
| New dependencies, background services, telemetry, schema changes | none |
| Optimized APK (for the phone) | `e3f331dc3b73f3f313bb22819c881347198830602a56556d8750ccadfd748087` |
| Debug APK (emulator/fallback) | `a3e7c009266ee7340f9dea7c9d60672b554c3a22964c157f8efd3e1b5ea0ac0a` |
| Windows installer | `92b3b1f4dd7406c9020ea0a0323e2124d3a9d935c1ee3b87a7a592f5eb292403` (not code-signed, as before) |
| Windows portable zip | `10659d728f49e4fef382a4f03003d9afe7e483723420106fd4cb4f71f5adf4bb` |
| Web standalone | 89 files, checksums in `web\SHA256SUMS.txt` |
| Source snapshot | `source-snapshots\10.4.0-dev.2\` (patch against `1f7644f` + untracked files + SHA-256) |

The installer was built in the first `run_checks` pass. The second pass, after two Android-only fixes, refused to
rebuild it because a version is never rebuilt with different content. No Windows or Web file changed after the
installer was built (checked by file time).

## What the owner should test on the physical devices

- **PC:**
  1. Install over 10.4.0-dev.1 and check that chats, memories, Study and projects are all there.
  2. Delete a memory and search for its words.
  3. If you use Ollama cloud models, check that they are labelled "online (Ollama cloud)" and that Study refuses them.
  4. Choose an online model, then use "Ask about this" from a transcript: the explanation should appear.
  5. Delete a course and check Due today.
- **Phone:**
  1. Install the optimized APK over 10.4.0-dev.1.
  2. Read the online privacy texts in Settings → Privacy & data deletion.
  3. Open the Study page note.
  4. Delete a course and check Due today.

## Documents

- `ABHIFY_10_4_DEV1_SANDBOX_VALIDATION.md`: Phase 1. Bug #2 is now marked as partly fixed.
- `ABHIFY_10_5_TO_10_9_DECISION_REVIEW.md`: Phase 2.
- `ABHIFY_10_5_TO_10_9_ROADMAP.md`: Phase 7.
- this report: Phase 8.

Evidence is in `build\release-checks\10.4.0-dev.2\`, `build\sandbox-ui\10.4.0-dev.2-*\` and
`build\emulator-ui\10.4.0-dev.2\`.
