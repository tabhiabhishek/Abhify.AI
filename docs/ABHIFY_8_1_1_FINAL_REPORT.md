# Abhify.AI 8.1.1: Final Build Report

Date: 2026-12-01.

**Why this build.** It follows the owner's phone test of 8.1.0, where the screens still had the old layout and "change the model" was refused.

**Scope.** Every change below was approved by the owner ("overall fix which you recommend"). Nothing was removed or hidden. Navigation, APIs, database schemas and Android permissions are unchanged.

**Packaging and signing.** The APK is development-signed and the Windows installer is not signed, as before.

## 1. What changed

| Owner saw on the phone | 8.1.1 |
|---|---|
| A big solid-blue hero card | A calm glass hero, as in the preview. It holds the halo orb (88 dp), the greeting with the date and state, one Ask box and the model chip. It adds three quick chips: **Summarise my day** (new chat), **Start a focus** (Focus), **Quiz me** (Study). |
| A long "Today with Abhi" | One line per section (**Agenda, Focus, Goals, Habits**), each with its action (Import, Start, Add). Up to 3 agenda items, goal progress bars and habit check chips are kept. |
| 3 rows of buttons under every answer | One quiet row: **Copy · 🔊 Read · 👍 · 👎 · ⋯**. The ⋯ sheet holds **Actions, Share, Save to Knowledge, Save as a note, Regenerate, Correct**. **Continue**, **Retry** (after a failure) and **Open AI Providers** stay visible. |
| The "Voice-first" chip broke into "Voice-firs / t" | The model chip, Talk and Voice-first sit on one scrollable line. Chip labels never wrap, including the context chips. |
| "hai abhi can you change the model" got "I'm sorry, but I can't assist with that." | The app answers it, not the model. See below. |

**How "change the model" works now:**
- **Android and the Web app (no backend):** the app replies "Opening the model picker…" and the picker opens.
- **Desktop:** the app lists the installed models and opens the model menu.
- **Still unchanged:** "switch to <name>" switches directly. Questions about models ("what is a model?", "which model is best for coding") still go to the AI.
- **Where it lives:** Android `chat/ModelSwitchIntent.kt`; desktop `model_switch.py` (new kind `pick`); Web `app.js` `isModelPick`.

**Web/Windows.** The Home and chat layouts already matched the preview. The chat avatar is now the small blue and green A-mark.

## 2. Verification (automated, on this PC)

| Check | Result |
|---|---|
| Backend + JS harness | **1169 passed, 1 failed, 3 skipped** on the full run. The one failure was `test_version_is_consistent`, which ran before the 8.1.1 changelog entry existed; re-run after: passed. |
| Android unit tests | **674 passed, 0 failed, 4 skipped**; lint **0 errors**. New: `Ui811Test`. |
| Web UI sweep: 13 screens × phone/laptop × dark/light (52 screenshots) | No overflow, no JS errors |
| APK | 8.1.1 / **8010199**; same development certificate `1d2d1fdb…` (installs over 8.1.0); **permissions identical** |
| Windows build | 283 routes; DLL, path, package and secrets checks passed |
| Sandbox: upgrade from 8.1.0 | **42/42** (user data kept) |
| Sandbox: fresh install | **34/34** |
| Standalone Web | Service worker activates; offline reload works |

**Android screens: not checked visually by me.** There is no Android emulator image on this PC, so I couldn't screenshot the Android screens. The layout code is covered by unit tests, but **you are the first to see it on a phone.**

## 3. Release: `release/Abhify.AI-8.1.1/`

| Artifact | SHA-256 |
|---|---|
| `android/Abhify.AI-8.1.1-debug.apk` (84,887,974 B) | `a4a65498cce5bd8f13c5df5a98b55b210d078704ee3abf50bacec9b45ce8d815` |
| `windows/installer/Abhify.AI-8.1.1-Setup.exe` (128,564,731 B, NotSigned) | `9231ce2ee530e12b021a4934245f607c13f274b4a3b0069e554edf21e412e34b` |
| `windows/portable/Abhify.AI-8.1.1-Portable.zip` (15,523 files) | `103e280016c4826e038d139549e34dadc44f0d8ab7b76e85bedb4200b42e3107` |
| `web/standalone/` (56 files) | listed in `web/SHA256SUMS.txt` |

## 4. Your phone checklist (install over 8.1.0)

1. Your chats and settings are still there.
2. **Home:**
   - the centred orb, the greeting, the Ask box and 3 chips; no solid blue card;
   - "Today with Abhi" has one line per section.
3. **Chat:**
   - under an answer there is one row (Copy · Read · 👍 · 👎 · ⋯);
   - ⋯ opens Share, Save, Note, Regenerate, Correct and Actions.
4. **Composer:** "Voice-first" is on one line; swipe the chip row sideways.
5. **Model command:** type "hai abhi can you change the model". The app replies and the model picker opens.
6. **Light mode:** the hero and the text are easy to read.

## 5. Not done (needs your decision)

- **Git:** no commit, tag or push.
- **GitHub:** the GitHub release and the gh-pages Web demo were not refreshed.
- **Signing:** no production signing.
