# Abhify.AI 10.3.0-dev.1: readiness and test report (Assistant & Voice Intelligence, P1-P8)

Built 2026-12-29 on the build PC from `dev/10.3.0` (local commit 1f7644f plus uncommitted changes: the owner-validated
10.2.0-dev.2 source plus 10.3). Not committed, tagged, pushed or published. **No database schema change (Windows 7,
Android 17), no new Android permission, no new dependency, no cloud speech recognition, no automatic model download.**
Plan, audit and the owner's four decisions: `ABHIFY_10_3_PLAN.md`. Benchmark method: `VOICE_BENCHMARK.md`; results:
`ABHIFY_10_3_VOICE_BENCHMARK_REPORT.md`.

**Nothing here is a physical validation.** Automated tests, Windows Sandbox and headless browser checks only; the owner's
tests on the Windows PC and the Android phone are still to come.

## What dev.1 changes

| Area | Change | Platforms |
|---|---|---|
| P1 Personal vocabulary | Words/phrases with optional "sounds like" spellings and a language (English, Hindi, Hinglish). Windows: `data/voice_vocab.json` (in backups), Whisper hotwords on the more accurate models, correction after recognition. Android: SharedPreferences (not in the settings backup), biasing strings on Android 13+, correction after recognition. Web: this browser only, correction after recognition. Every change shown, "Use as heard" (Windows/Web); ambiguous sound-alikes and common words are never changed. One shared rule set and case file | all three |
| P2 Push-to-talk | Windows/Web: hold Ctrl+Shift+Space (Ctrl+Alt+Space or Off in Settings → Voice; neither is used by the app or browsers) or press and hold the Chat mic (a tap still toggles). Android: press and hold the composer mic (listening / processing / done, slide away to cancel); Home orb unchanged; composer now uses the chosen recognition language (bug fix) | all three |
| P3 Recognition | Hinglish (experimental) speech language (Whisper: Hindi + romanized Hinglish prompt on small and larger models; browser: en-IN). Android: up to 3 results with confidence, language preference, en-IN ↔ Hindi switching on Android 14+ when both are chosen. Raw text kept; no model replaced (no comparable real-speech measurements exist) | all three (Hinglish option: Windows/Web) |
| P4 Voice benchmark | `packaging/voice/voice_bench.py` (WER, CER, latency, RTF, time to first segment, load time, CPU, RAM, GPU); 36 fixed EN/HI/Hinglish sentences; Settings → Voice → Record benchmark clips (Windows) stores clips with their exact reference in `data/voice-bench` (not backed up, not uploaded). Real-speech dataset: **missing** | Windows (method documented for Android/Web; runners not built) |
| P5 Understanding | One understanding step for typed and spoken requests (`assist_core` / `assist-core.js` / `AssistCore.kt`, 42 shared cases + 12 follow-up cases): categories with confidence; below 0.6 or ambiguous → one short question with choices; "find …" distinguishes your things / an answer / the web; "search the web for …" now triggers a web lookup (real-time rule, Windows and Android, shared cases); wake-word prefixes stripped; honest "can't" for calls, payments, system settings and (Windows/Web) music | all three |
| P6 Transparency | Delete requests: the item is found and opened for you to delete with its own Delete button; **the assistant deletes nothing**. Existing confirmations kept (proposals, Abhi actions, cloud/search asks). No extra confirmation for navigation | all three |
| P7 Follow-ups | For an online model (current message only, 9.1 rule): the follow-up is rewritten on the device and shown with Send / Send as typed (Windows/Web) / Edit / Cancel; unclear references → "Which one do you mean?" with choices. Local models unchanged (they see the chat) | all three |
| P8 Model advice | Best installed model for 8 tasks with reasons, plus the not-installed catalog model that would fit; "Use" only on tap; never switches or downloads; the opt-in adaptive setting unchanged | Windows (`/models/advice`), Android ("Best for…" card) |

New API routes, all this-computer-only: `GET/POST /voice/vocab`, `PUT/DELETE /voice/vocab/{eid}`,
`GET/POST /voice/bench/clips`, `DELETE /voice/bench/clips/{cid}`, `GET /models/advice`.

## Results, kept apart by kind

### Automated tests (this PC, temporary data folders only)
| What | dev.2 baseline | dev.1 |
|---|---|---|
| Backend + Windows/Web JS (pytest) | 1,760 passed, 3 skipped | **1,835 passed, 0 failed, 5 skipped** (skips: 2 opt-in live Ollama tests, 3 installer-in-checkout tests) |
| Android unit tests | 990, 0 failures, 4 skipped | **1,005, 0 failures, 4 skipped** |
| Android lint | 0 errors, 206 warnings | **0 errors, 207 warnings** (style warnings, no new error class) |
| Android screenshots | 126 | **132** (6 new: vocabulary settings, composer listening/processing, dark + light) |
| Shared cases | - | assist 42 + follow-ups 12 + vocabulary 9 + validation 6, identical results in Python, JavaScript and Kotlin; real-time cases +3 (Python and Kotlin) |
| Voice metrics | - | 53 tests (WER/CER normalization for English, Devanagari and Hinglish) |

Tests updated on purpose (pins of lines 10.3 changed): `test_intel_78`, `test_workspace_ui_97` (the chat hooks now skip
when a request was already routed), `test_web_desktop_61/70` (Web cache revision `ui1030.1`), `test_packaging`
(the packaged `voice_sentences.json`), `test_ui_813` (Whisper hint call), `test_voice_103_parked` (copied from the parked
patch). Real data folder fingerprint unchanged by every check.

### Release integrity
| What | Result |
|---|---|
| APK check vs 10.2.0-dev.2 | package `ai.abhify.android`, version 10.3.0-dev.1 / 10030001, certificate `1d2d1fdb…246f` (unchanged), permissions: none added, none removed, no problems |
| Windows Sandbox, fresh install | **37/37** |
| Windows Sandbox, upgrade from 10.2.0-dev.2 | **45/45** |
| Web checks (released Web copy, headless Chrome, 390 and 1366 px) | update from 10.2.0-dev.2, layout, agents, learning, media, CSP: all OK (`web_media_check` now expects the Hinglish option: an intended change). New `web_assist_check`: OK, no console errors, one host: "find transformers" asks with 3 choices; "delete my note about milk" opens the search with "milk" and says Abhi deletes nothing; "call mom" gets an honest answer; a word added in My words corrects a transcript, the change is shown, Use as heard restores it; Ctrl+Shift+Space starts voice input (the consent question; no microphone opened); Hinglish and the shortcut choices present; the benchmark recorder hidden on the Web; no horizontal overflow |

### Privacy and permissions
- No new Android permission (apk_check); no `<queries>` or manifest change.
- Microphone: only on a key press/hold, a mic press, the Record button, or the wake word you turned on; nothing records in the background.
- Vocabulary, follow-up context and recordings never leave the device; online models still get the current message only (the rewritten follow-up is shown first and passes the AI Privacy Firewall).
- No cloud ASR by default, no paid API, no telemetry, no automatic download.

## Known limitations
- **No real-speech accuracy result:** no recorded English/Hindi/Hinglish clips exist yet. Synthetic English (Windows voices) only: base 5.6 % WER / small 3.0 % WER, not representative. No Hindi synthetic voice is installed.
- Hinglish is experimental: Whisper may still write Devanagari; on the base model there is no Hinglish prompt.
- Web: the browser's recognizer takes no vocabulary hints (correction only); no benchmark recorder on the Web.
- Notes and reminders by voice on Windows/Web are handled by the existing paths (Abhi actions when turned on), not by a new preview card.
- Follow-up rewriting for online models applies when a cloud model is chosen for the chat; Auto routing that sends a single question online is not rewritten.
- Android: en-IN ↔ Hindi switching only on Android 14+; the benchmark runners for Android/Web are documented but not built.
- The system `HF_HOME` on this PC points at an empty folder of another program; the benchmark found the models in the default user cache. Not changed.

## Owner validation still needed
Windows PC: vocabulary add/edit/delete and a corrected transcript, push-to-talk (keys and hold), Hinglish, a clarify
question, a delete request (opens the item, deletes nothing), an online follow-up card, the "Best installed model" list,
recording one benchmark clip. Phone: the same, plus hold-to-talk in the composer and Android 13+ hints.
