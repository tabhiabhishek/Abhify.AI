# Abhify.AI 8.2.0: Final Build Report (UI audit fixes A–E)

Date: 2026-12-01.

**Where this comes from.** The owner asked for every page, button and tab to be inspected, then approved all five groups of recommendations: A (mistakes), B (names), C (Home), D (duplicate buttons), E (new conveniences).

**Scope.**
- **Removed:** no page or feature. Only names, repeated entry points and repeated cards changed.
- **Unchanged:** database schemas, APIs and Android permissions.

**Signing:** the APK is development-signed and the installer is not signed, as before.

## 1. What changed

### A. Mistakes fixed

| Where | Before | Now |
|---|---|---|
| Web System page | "Models & setup" ran the setup wizard | "Run setup again" |
| Android Documents | Said semantic search wasn't available | Points to Knowledge Center, where it can be turned on |
| Android chat chip | "Memory on" looked like a switch but opened a page | "Memory (on) ›" |
| Android Settings | A second "Performance" group (the OCR profile) | "Document processing" |

**Checked, not a bug.** The review reported that a Web Study chip labelled "MCQs" opened the Question Bank. Checked in the code, the chips are correct ("Question Bank" → Question Bank, "MCQs" → MCQs), so nothing was changed there.

### B. One name per thing (all platforms)

| Now called | Old names |
|---|---|
| **Chat** | Assistant / AI Assistant |
| **AI tasks** | AI Task Runner / Tasks / Agent |
| **Knowledge** | Knowledge folder / Documents & Knowledge / Knowledge & collections |
| **AI models** | AI Models / Models / Model Library / AI models & setup |
| **Memory** | Memory & history / Personal memory |
| **Projects** | Workspaces / Workspace |

"Personal memory" stays only as the backup category stored inside backup files. Old backups therefore keep restoring.

### C. A calmer Home

**Web:**
- **One row of shortcuts.** The header chips (Tasks, Projects) and the hero chips (Chat, New AI task, Practise MCQs, Today's news) repeated it, so they no longer show.
- **Customize Home:**
  - can now hide whole sections: Shortcuts, Today with Abhi, Cards, Your briefing;
  - can pin any of 18 pages as shortcuts (8 by default).
- **Cards hidden by default.** The Quiz, Your documents and Interview practice cards repeated a shortcut. They start hidden on a fresh Home and can be shown again in Customize. A layout you already saved is kept exactly.
- The project to-do card is now called "Today's plan".

**Android:**
- **One "Your spaces" grid of 8 tiles:** Chat, Study (with the quiz score), Documents, Knowledge (with corrections to review), Memory, Projects, AI tasks, Career.
- **Cards it replaces:** Active projects, Learning, Knowledge, AI Task Runner, Recent chats, Quiz score, Saved prompts and Google Drive. Each is still reachable from the grid, More or the launcher.
- **Kept as they were:** saved news and the Phone AI card (now one line).
- **Shortcuts have an "Edit" button**, so you can pin any of 14 pages.

### D. Fewer duplicate buttons

**Launcher (both apps): now lists every page, once each.**
- **Web:** adds Study and the 7.4–8.0 pages. Question Bank and MCQs sit under "Study practice".
- **Android:** adds Career, a "Plan & Abhi" group (Overview, Calendar, Focus, Goals & habits, My skills, Research, Abhi actions, Text from an image) and AI providers. Removes the duplicate "System (in Settings)" and "Performance (in AI models)".

**Other duplicates removed:**
- **Web:** the sidebar "Tools" button (it only reopened the launcher) and the chat "Agent" button (it repeated AI tasks) are gone.
- **Android chat:**
  - Talk is the one voice chip; Voice-first is now a **"Keep listening after each answer"** switch inside the Talk panel. It is still in Abhi overview.
  - The empty chat shows one provider prompt instead of three.

### E. New conveniences

- **Knowledge is one home (Android):** Saved, Projects and Documents sections, with Knowledge Center one tap away.
- **Recent items first in Search:**
  - **Web (Ctrl+K):** your last 5 chats and projects.
  - **Android search page:** recent chats and projects.
- **Pin to Home:** see C.
- **First-run tour:** three short cards (the orb, Today, the model chip) on both apps.
  - Shown once.
  - On Windows, never during first-run setup.
  - Never in automated test browsers.

### Deliberately not changed

- **Android Career:** still opens the Question Bank and MCQ screens. They are the same screens Study uses, by design, and existing tests pin it.
- **Web Abhi overview:** keeps its short Today summary next to the monthly review.

## 2. Verification (automated, on this PC)

| Check | Result |
|---|---|
| Backend + JS harness (pytest) | **1174 passed, 0 failed, 3 skipped** (new: `test_ui_82.py`) |
| Android unit tests | **678 passed, 0 failed, 4 skipped**; lint **0 errors** (new: `Ui82Test`) |
| Web UI sweep: 13 screens × phone/laptop × dark/light | 52 screenshots, no overflow, no JS errors |
| APK | 8.2.0 / **8020099**; same development certificate `1d2d1fdb…`; **permissions identical** to 8.1.1 |
| Windows build | 283 routes; DLL, path, package and secrets checks passed |
| Sandbox: upgrade from 8.1.1 | **42/42** (user data kept) |
| Sandbox: fresh install | **34/34** |
| Standalone Web | Service worker activates; offline reload works |

**Test pins updated to the approved design:**
- tab label "Chat";
- sidebar order without "Tools";
- palette "AI tasks";
- the launcher's Settings item appears once;
- the Recent chats card is replaced by Continue working;
- the voice chip;
- the Settings group "Document processing";
- the route-name regex now accepts `IMAGE_TEXT`.

No safety, privacy or contrast test was weakened.

**Not checked visually:** there's no Android emulator here, so the Android screens are verified by unit tests only. You'll be the first to see them on the phone.

## 3. Release: `release/Abhify.AI-8.2.0/`

| Artifact | SHA-256 |
|---|---|
| `android/Abhify.AI-8.2.0-debug.apk` (84,903,634 B) | `ebf7c8ec5aba8c6c79b8d7e3c3b044ed5699267ef36604142629c733ece0500a` |
| `windows/installer/Abhify.AI-8.2.0-Setup.exe` (128,551,569 B, NotSigned) | `4e94a1d9113fc499ec5c0ec7c98dbe1c180b3285de33537815429dd74cab7f36` |
| `windows/portable/Abhify.AI-8.2.0-Portable.zip` (15,523 files) | `cfbdd9a1edaee8852ad20c04326c9a152a51d287ec038a0aa7ee198d7fd04e87` |
| `web/standalone/` (56 files) | listed in `web/SHA256SUMS.txt` |

## 4. Your checklist

**Phone (install over 8.1.1):**
1. Data is kept.
2. The tour shows once; Skip works.
3. The bottom bar says **Chat**.
4. **Home:**
   - the 8 space tiles;
   - Shortcuts → **Edit**: pin Focus, and it appears on Home.
5. **Launcher** (tap the logo): Career and "Plan & Abhi" are there, and nothing is listed twice.
6. **Knowledge tab:** the Saved, Projects and Documents sections, and the Knowledge Center link.
7. **Chat → Talk:** the "Keep listening" switch is in the voice panel.
8. **Search:** with nothing typed, your recent chats are shown.

**Laptop (install over 8.1.1):**
1. **Home:**
   - one shortcut row;
   - Customize can hide sections and pin pages.
2. The sidebar has no "Tools" button.
3. The launcher lists every page.
4. Ctrl+K shows recent chats first.
5. "Change the model" still opens the model menu.

## 5. Not done (needs your decision)

- **Git:** no commit, tag or push.
- **GitHub:** the GitHub release and the gh-pages demo were not refreshed.
- **Signing:** no production signing.
