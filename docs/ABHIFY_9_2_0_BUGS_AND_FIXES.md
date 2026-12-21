# Abhify.AI 9.2.0: Bugs and Fixes

Date: 2026-12-15. All fixes are in the source only (no new build, nothing committed).

| ID | Priority | Platform | Bug | Status |
|---|---|---|---|---|
| BUG-1 | P1 | Android | Music control ignored natural requests; YouTube unknown; "play" never started anything | **Fixed in source**, needs build + phone retest |
| BUG-2 | P2 | Android | Settings: long categories had to be scrolled to reach a group (e.g. Music) | **Fixed in source** |
| BUG-3 | P1 (data safety, test setup) | Windows tests | Backend tests wrote into the real `%LOCALAPPDATA%\AbhifyAI` when run without `ABHIFY_DATA_DIR` | **Fixed** + regression test; leftover entries need an owner decision |
| BUG-4 | P2 | Android (Xiaomi, India) | Tap-to-install from the file manager says "App not installed" since 9.1.0-dev.1 | **Open**: workaround works; a real fix needs an owner decision |
| OBS-1 | P3 | Tests | 4 backend failures in one run made while the Android build used most of the memory; not repeated in 2 clean full runs | Watch; not reproduced |

## BUG-1: Music control did not work on the owner's phone (P1)

**Seen on the phone (9.2.0-dev.1):** "hay abhi can you open the YouTube prevents and play some music" was answered by the AI model ("as an AI language model, I don't have the capability…").

**Causes found:**
1. A message counted as a music command only when the whole message was one exact phrase. "hay" (as speech recognition writes "hey") and "can you … and …" made it fall through to the AI.
2. "Open X and play some music" (two steps in one sentence) was not understood.
3. "YouTube" meant YouTube Music. The YouTube app itself was not in the named app list, so Abhify could not open it or check its signature (needed for approval).
4. "Play" with no song already playing only replied "start a song there first"; it never asked the app to play.

**Fix (`music/MusicCore.kt`, `music/AndroidMusic.kt`, `AndroidManifest.xml`):**
- Greetings and polite forms accepted (hey/hay/hi/hello/ok, can you/could you/please, "for me", "now").
- New command form: "open/launch/start X and play (some) music/songs/something".
- `com.google.android.youtube` added as the 8th **named** app (same kind of entry as the 7 owner-approved ones; **no new permission**). YouTube and YouTube Music stand in for each other when only one is installed. App names accept "the …" and "… app".
- When the user **names** an app that isn't playing, Abhify sends Android's standard "play from search" request to that app only. It says "Playing on X" only after it sees the app playing (within 4 s). Otherwise it says exactly what was done ("Asked X to start playing, but it hasn't started yet") or, if the app ignores that request, opens it and says so.
- **Rules kept:** a plain "play music" still never opens an app by itself; a denied app is never started; an app that is already open but not allowed still needs Allow; music answers are still never saved or sent to an AI; nothing reads notifications.

**Tests:** `MusicFix92Test` (8 new, built from the owner's sentence) + `MusicControl91Test` (15, one pin updated from 7 to 8 named apps): **23/23 pass**.

**Still needed:** a new build and a phone test with YouTube and one music app. Whether the YouTube app accepts "play from search" can only be seen on the phone; if not, it is opened and the reply says to pick something.

## BUG-2: Settings needed scrolling to reach a section (P2, owner request)

**Fix (`ui/ManageScreens.kt`, `ui/HomeScreens.kt`, `ui/AppViewModel.kt`):** every Settings category with several groups shows a **"Jump to:"** row (Assistant & voice: *Name · Voice · Music*; AI & answers: *AI · Answer style · Custom instructions · Home suggestions*; Documents; Live & briefing; App). Tapping one slides the page to that group. Music answers in Chat that point to Settings show **"Open Music settings"**, which opens Settings right at Music. No group was moved or removed.

**Tests:** Android unit suite and screen tests (see the functional results).

## BUG-3: Tests could write into the real data folder (P1, data safety)

**Found:** one backend run started without `ABHIFY_DATA_DIR` (an operator slip during this audit) let tests that don't use the `data_root` fixture write into `C:\Users\Administrator\AppData\Local\AbhifyAI` on this development PC:
- `data\model_speed.json` was **created** with test values only (models "llama3.2:latest" and "m").
- `logs\privacy_activity.jsonl` got **21 test lines** (timestamps 2026-12-15 05:01).

Nothing else in that folder changed. The 294 lines dated 2026-12-04 16:xx in the same log look like an earlier test run of the same kind.

**Fix (`backend/tests/conftest.py`):** every test session now sets its own throw-away data folder before any backend module is imported, whatever the caller does. **Regression test:** `backend/tests/test_isolation_92.py`. **Proof:** a full run deliberately started without the variable: 1,327 passed, and a file-by-file comparison of the real folder before and after showed **no change**.

**Left for the owner:** removing the test entries was blocked by the safety system (the privacy activity log is an audit record), so both files are unchanged. Options: keep them, or delete `data\model_speed.json` and the 21 lines at 05:01 yourself. This is a development PC, not the owner's laptop.

## BUG-4: "App not installed" when updating by tapping the APK (P2)

**Facts:** the APK is valid (same signing key `1d2d1fdb…`, shown on the phone as `b3cad6b8`; higher version; intact file; 83 GB free; one user). `adb install -r` from the owner's laptop **succeeded and kept all data**.

**Most likely cause:** Google Play Protect's enhanced fraud protection (used in India) blocks file-manager installs of apps that declare a notification listener. Music control (9.1.0-dev.1) added one; 9.0.0 had none and installed normally.

**Options (owner decision):** install with `adb install -r`; or turn off "Scan apps with Play Protect" only while installing; or replace the notification listener with Android's plain media buttons (loses "what's playing" and per-app approval; changes the approved design).

## OBS-1: Failures only under heavy load (P3)

| Run | Result | Note |
|---|---|---|
| 1 | 1,254 passed, 74 skipped | Node.js missing from PATH, so the Web/JavaScript tests were skipped: **not valid** |
| 2 | 1,321 passed, **4 failed** | Ran while the Android test build was using most of the memory (the Android screen run crashed with out-of-memory at the same time). The failing test names were not captured |
| 3 | 1 failed (`test_wake_vosk_811`) | Passed when run alone; this run also wrote into the real data folder (BUG-3) |
| 4 (final) | **1,327 passed, 0 failed** | Clean, isolated, nothing else running |

Treat as possible load-dependent flakiness; if it appears again, record the test names.

## Not a bug

- The phone's update log said "lost permission to set exact alarms". Abhify.AI does not request that permission (it isn't in the manifest), so this does not affect it. (Correction: earlier advice in chat to check *Alarms & reminders* is not needed.)

## Update: status in the 9.2.0-dev.2 build (2026-12-15)

| ID | Status |
|---|---|
| BUG-1 | **In the dev.2 build.** 23/23 tests; **phone retest pending** |
| BUG-2 | **In the dev.2 build.** Screen tests pass; phone check pending |
| BUG-3 | **Fixed and proven for dev.2** (full runs with no `ABHIFY_DATA_DIR` left the real folder byte-identical). Leftover data: the privacy log is **preserved** and a sidecar `logs\privacy_activity.annotations.jsonl` marks lines 337–357 as test-generated, with no line edited. `data\model_speed.json` is entirely fake test data (models `llama3.2:latest` and `m`). It is **unchanged**; a cleanup procedure awaiting approval is in `ABHIFY_9_2_X_STABILIZATION_REPORT.md` §5 |
| BUG-4 | **Open, unchanged** (owner decision). Play Protect, Android security settings and the music permission model were not touched |
| OBS-1 | **Seen again**: 1 `ScreensTest` failure in a long sequential run; 5/5 when run alone. Its details were lost to the clean build that followed. Proposal: save the test results before any clean build |
| New, build script | Windows `build.py` fails with "Can't open output file" when `--out-dir` is relative (the installer compiler runs in another folder). Worked with an absolute path. Not an app defect; P3 |
