# Abhify.AI 10.0.0: Personal AI OS

Built 2026-12-28 as a local release in `release/Abhify.AI-10.0.0`. Not published. **Not yet validated by the owner on a real phone, computer or browser.** Android, Windows and the Web are separate apps; nothing is synced between them.

## What's new

### Your data is safe first (D1)
- **Windows backups** now include transcripts, workflows, AI task history and reminders. Every file the app writes is listed as either backed up or left out (with a reason), and a test fails when a new kind of data is neither.
- **Phone backups** now include study progress, card reviews, quiz answers, interview history, project links, routines, workflows, AI task history and reminders. Restoring re-links project items to the restored records.
- **Web backup (D11):** Settings → Privacy & data → Backup of this browser saves an encrypted file (your passphrase; PBKDF2-SHA-256 310,000 rounds, AES-256-GCM) of everything the app keeps in this browser, except downloaded AI models. Restoring first saves a backup of what is there now.

### One workspace
- **One page list** (`destinations.json`, the same on all three platforms) drives the palette; the sidebar, launcher and phone quick-access are checked against it.
- **Running now:** AI tasks, agents, indexing, downloads, setup, updates and transcription, each with Cancel and Open.
- **Your review on Home** (all three platforms) and the **Knowledge hub** row linking Knowledge, the Knowledge Center and Documents.

### The command center in chat
- "open my calendar" / "calendar kholo" opens a page; "find documents about RAG" searches; "start an AI task to ...", "create a project called ...", "create a learning plan for ..." prepare a proposal you confirm (nothing runs by itself).
- "How do I ...?" answers as before, with an **Open** button for the page (all three platforms).

### Integrations and privacy
- **Integrations:** every outside connection (AI providers, search, news, weather, currency, model downloads, updates, Google Drive), whether it is on, what leaves the device and its switch, with an activity log that records no text, addresses or keys.
- **Outbound gate (D9):** news feeds, article pages, update checks and model downloads (setup, voices, wake word, Whisper) must go to an allowed host for their purpose and are logged; Ollama model downloads are logged.
- **Media is private:** text from transcripts, images and audio is named as private in the privacy firewall on all three platforms.
- **Phone live-information switch (D10):** existing phones keep their setting; new phones are asked.
- **Graph (D6):** Study and research items appear only with the personal-records switch on.

### Personalization and accessibility
- One **Personalization** page on Windows and the Web (Appearance, Answer style, AI personalization).
- **High contrast** on all three platforms (and automatically when the system asks for more contrast); **reduce animations** on the phone.
- Dialogs on Windows and the Web keep the keyboard inside and return focus; emoji icons are silent for TalkBack.

### Study (approved addition)
- Write your own course or edit a copy of one, module tests, and the **Course MCQs** tab (all three platforms).

### Reliability
- **Model fallback (Windows):** when the chosen local model can't load and another local model worked before, that model answers this one message and the chat says so. Online models never stand in.
- **One user guide** (`docs/ABHIFY_USER_GUIDE.md`) made from the in-app guide.

## Compatibility
- Android: same package and development signing key; installs over 9.9.0 and keeps all data. versionCode 10000099. No new permission. Database v17 (unchanged).
- Windows: installs over 9.9.0; data folder unchanged; database v7 (unchanged).
- Web: the update replaces the cached app once; data in the browser is kept.

## Known open items
See `docs/ABHIFY_10_0_RELEASE_READINESS.md` (the parts of the 10.0 plan not done in this release, and the physical checks still needed).
