# Abhify.AI 7.3 risk register

**Likelihood (L) and impact (I):** 1 = low, 3 = high. **Score** = L × I.

**Owner:** O = the owner, D = development (me), O+D = shared.

| ID | Risk | L | I | Score | Mitigation | Status | Owner |
|---|---|---|---|---|---|---|---|
| R-01 | A new feature adds a personal-context path that bypasses consent | 2 | 3 | 6 | One enforcement point per platform; access matrix updated with each milestone; prompt-capture and fake-provider tests are release gates; Windows single-online-call-site test | Open (controlled) | D |
| R-02 | Android context assembly is hard to audit, so future edits may leak | 1 | 3 | 3 | **7.3.2:** composition moved to `ChatPromptAssembler` (pure, component-tested), golden prompts, final online validation. Gathering still lives in the view model | Mitigated | D |
| R-03 | Android standard speech recognizer sends audio online without a first-use notice (PRIV-A4) | 1 | 2 | 2 | **7.3.2:** `voice.recognition.online` permission asked before first use; stop otherwise | Mitigated (physical check pending) | D |
| R-18 | New Windows installs must say yes to online AI providers before an online model works (more friction) | 2 | 1 | 2 | A clear error names the Privacy Center switch; existing installs keep 7.2.1 behaviour | Accepted | O |
| R-19 | Existing Android users without on-device recognition are now asked once before speech works (behaviour change) | 3 | 1 | 3 | One clear dialog naming the provider; the choice is remembered | Accepted (privacy requirement) | O |
| R-04 | The 7.3.0-dev.1 consent work was built before the milestone order was defined | 1 | 1 | 1 | The owner approved it as the 7.3.2 foundation; extended, not replaced | Closed | O |
| R-05 | Memory migration (Windows v8 / Android v18) corrupts or loses memories | 1 | 3 | 3 | Additive only; pre-upgrade backup; integrity tool compares content before and after; rollback test; Sandbox upgrade | Planned | D |
| R-06 | Semantic indexing slows low-end phones or drains battery | 2 | 2 | 4 | Index only on charge/idle, bounded batches; benchmark gate AC-734-06 | Planned | D |
| R-07 | Search index keeps deleted items (orphans) | 2 | 2 | 4 | Delete in the same transaction; orphan check; test AC-734-04 | Planned | D |
| R-08 | `av 18.1.0` (yanked, audio decoding bug) bundled by the Windows build | 2 | 2 | 4 | Pin `av>=18.1.1` in the next build; re-run the build checks and the Sandbox | Open | D |
| R-09 | Unsigned packages: SmartScreen warnings; a future production key could break Android upgrades | 3 | 2 | 6 | Signing preparation doc; APK v3 key rotation from the existing debug key; the owner holds all keys | Open | O |
| R-10 | Model quality/latency varies by device, so wrong defaults are chosen | 2 | 2 | 4 | Repeatable benchmarks (benchmark plan); hardware-aware selection already exists | Planned | D |
| R-11 | Piper voices are large downloads with mixed licences | 2 | 2 | 4 | Opt-in download with per-voice licence check; approval before any large download | Planned | O+D |
| R-12 | Plugins become a code-execution or exfiltration vector | 2 | 3 | 6 | Allow-list, manifest permissions, no shell, no unrestricted filesystem/network, audit, subprocess timeout | Design only | D |
| R-13 | AI App Control performs an unintended action | 1 | 3 | 3 | Design only; risk levels; sensitive actions refused; preview + confirmation; rollback | Design only | D |
| R-14 | Drive integration activated before `drive.file` verification | 1 | 3 | 3 | Blocked; code stays hidden; no scope changes | Blocked | O |
| R-15 | Line-ending changes (CRLF) break harnesses or diffs (seen in this cycle) | 2 | 1 | 2 | A `git ls-files --eol` check before tests; patch scripts keep LF | Mitigated | D |
| R-16 | Physical behaviour differs from Sandbox/emulator results | 2 | 2 | 4 | Owner checklists per milestone; never reported as physical without the owner | Open | O |
| R-17 | Users misunderstand what goes online on Android (several switches) | 2 | 2 | 4 | One Privacy Center; consent dialogs name everything sent; 7.3.2 review prompt | Open | D |

## 7.4.0-dev.1 additions

| ID | Risk | L | I | Score | Mitigation | Status | Owner |
|---|---|---|---|---|---|---|---|
| R-19 | The semantic index keeps text from an item the user deleted or no longer permits | 2 | 3 | 6 | Delete hooks (`_forget_in_search`), re-sync removes missing items, results re-filtered against current items and permissions at query time; tests on all platforms | Mitigated | D |
| R-20 | Indexing a large history is slow on low-end hardware (Ollama embeddings / on-device embedder) | 2 | 2 | 4 | Only changed items are re-embedded (fingerprint), Android caps 40 chats × 30 messages, opt-in only | Accepted (measure on owner's devices) | O+D |
| R-21 | `.ics` files from some calendar apps use rules that aren't supported (BYSETPOS, EXDATE, RDATE, changed occurrences) | 3 | 1 | 3 | Unsupported parts are reported in the preview, never silently guessed; series still imported | Accepted | D |
| R-22 | Time zone without a VTIMEZONE in the file (Windows Python lacks tzdata) | 2 | 1 | 2 | Flagged "time zone not in the file"; times shown as written | Accepted | D |
| R-23 | Focus history file grows forever | 1 | 1 | 1 | Capped at 2000 sessions | Mitigated | D |
| R-24 | Windows Assistant no longer saves a memory unless asked explicitly (behaviour change, owner-approved) | 2 | 1 | 2 | The refusal tells the model why; the user can still say "remember …" | Accepted (owner decision) | O |
| R-25 | Habits can reveal health-adjacent routines (exercise, medication, sleep) | 2 | 2 | 4 | Stay on the device in goals/habits files only; never logged, never sent, not read by the Assistant chat in 7.5; deletable per habit | Mitigated | D |
| R-26 | Today with Abhi shows goals, habits and the day's agenda on Home, visible on a shared or projected screen | 2 | 1 | 2 | Shows titles only (no event descriptions or memory text); goal memories appear only in the briefing and only with `assistant.memories.local` | Accepted (a "hide details" switch is a possible follow-up) | O |
| R-27 | A user changes time zone or the clock: today's habits and agenda shift by a day | 2 | 1 | 2 | Check-ins are local dates; the agenda and "today" use the device's current UTC offset on every request; shared cases cover offsets | Accepted | D |
| R-28 | A phrase is read as an action the user didn't mean | 2 | 1 | 2 | Fixed patterns only (never the AI model); off until the permission and the action's switch are on; preview + explicit Do it; undo for 7 days | Mitigated | D |
| R-29 | The permission is revoked between the preview and Do it | 1 | 2 | 2 | Permission and switch re-checked on Do it; the action is refused and nothing changes | Mitigated | D |
| R-30 | A research brief states something the pinned sources don't support | 3 | 2 | 6 | Local model, pinned sources only; every claim must cite [S#]; uncited and invalid citations shown; never presented as verified | Accepted (inherent to AI text) | O |
| R-31 | Skill scores are read as a judgement of the person | 2 | 1 | 2 | Scores come only from recorded practice, show their evidence level and stay on the device | Accepted | O |

## 8.0.0 additions

| ID | Risk | Likelihood | Impact | Score | Mitigation | Status | Owner |
|---|---|---|---|---|---|---|---|
| R-32 | The local model suggests the wrong action (a wrong date, time or title) | 3 | 2 | 6 | Off by default (own permission); strict validation (switched-on types only, title from the user's words, real dates today or later); always a preview, Do it and Undo; never memories; labelled "Suggested by the AI" | Accepted | O |
| R-33 | An image question sends private images somewhere | 1 | 3 | 3 | Local Ollama only (online providers are never used for images); nothing stored; the model downloads only on Download | Mitigated | O |
| R-34 | Voice-first mode keeps the microphone on longer than expected | 2 | 2 | 4 | A visible banner or panel; "stop"/"goodbye" and the End button; two silent turns end it (Windows/Web); the app going to the background ends it (Android, as before) | Mitigated | O |
| R-35 | Habit reminders arrive late on Android | 3 | 1 | 3 | WorkManager runs every 15 minutes and Android may delay it; this is stated in the reminder dialog; reminders are a nudge, not an alarm | Accepted | O |
| R-36 | 8.0.0 is used in production before physical checks and owner signing | 3 | 3 | 9 | The report and README say: development-signed APK, unsigned installer, physical checklist pending; signing preparation documented | Open (owner) | Owner |
