# Abhify.AI 10.3.0-dev.1: Assistant & Voice Intelligence — audit and implementation map

Working copy `D:\Abhify.AI-10.3`, branch `dev/10.3.0` (from 1f7644f plus the validated 10.2.0-dev.2 source, copied
unchanged). `D:\Abhify.AI-10.2` and every release are untouched. Nothing committed.

## Audit findings (2026-12-29)

| Area | Windows | Web | Android |
|---|---|---|---|
| Speech recognition | faster-whisper, local; base (default) / small / medium; fixed hint words; auto or en/hi language | browser Web Speech only (after consent); no biasing | SpeechRecognizer (on-device first) + Vosk small-en-us (wake, background commands); only the assistant's name as a biasing string (API 33+) |
| Personal vocabulary | none | none | none |
| Push-to-talk | none (click toggle; only global shortcut is Ctrl+K) | none | none (composer mic is a toggle; it also ignores the chosen speech language: bug) |
| Voice text routing | voice uses an older 4-word English rule list, then chat; the bilingual command center runs only for typed text | same | voice: volume → music → actions → chat; typed: more steps |
| Intent rules | regex, no confidence, no clarification; "search/look up X" always opens the personal search | same | personal search only for "my/saved/notes…", else the AI |
| Actions | proposal cards (off by default), undo 7 days; no delete via chat; voice never confirms ("check the card") | same | create task/note with Confirm + Undo; delete/clear/export are refused and open Privacy |
| Follow-ups | keyword detection + topic for retrieval; online models get the current message only (9.1 rule) | same | last 24 messages locally |
| Model recommendations | hardware profile; adaptive picks need speed samples; the opt-in "Pick the best model for each question" switches by itself | n/a | installed-only suggestions, never switches |
| Voice benchmark | speed-only tool; **no WER/CER code, no audio clips, no reference transcripts** in the repo | — | — |

Parked patch (`D:\Abhify.AI-parked\10.3-voice`): Whisper gets the user's saved name as a hint (consent-gated), a
confidence value, a one-time "More accurate" offer after unsure clips. Compatible with the current code; reused as the
base of P1 (Windows biasing) and P3 (confidence), extended rather than applied blindly.

## Implementation map

- **P1 Personal vocabulary** — a local list per platform (term, optional "sounds like" hint, language en/hi/Hinglish):
  Windows in the data folder (JSON, no database change), Web in browser storage, Android in app preferences (JSON, no
  database change). Add/edit/delete in Settings → Voice. Used as: Whisper hotwords / prompt (Windows, honest "hint" label);
  Android biasing strings (API 33+, "hint"); everywhere else an explainable post-recognition correction that changes
  only whole words matching a "sounds like" entry exactly, skips ambiguous matches, and shows "corrected: X → Y".
  Not in backups' online paths, never synced, never sent to providers.
- **P2 Push-to-talk** — Windows/Web: hold a configurable key (default Ctrl+Shift+Space; can be changed or turned off;
  conflicts with existing shortcuts refused), release to transcribe; a hold-to-talk mic in the chat composer.
  Android: press-and-hold on the composer mic (tap still toggles), states Listening → Processing → Done; fixes the
  language bug. In-app only: no global OS hotkey, no background recording, no new permission.
- **P3 Recognition** — voice text goes through the same command center as typed text; a Hinglish option (Latin-script
  output requested from Whisper via prompt; Android en-IN + Hindi preference); confidence from Whisper; raw text kept
  next to any correction; no model change without a benchmark; no automatic downloads.
- **P4 Benchmark** — `packaging/voice/voice_bench.py`: WER, CER, latency, real-time factor, CPU, RAM, GPU, model load
  time, per model; a clip folder with exact reference transcripts (`clips/<lang>/<id>.wav` + `.txt` + metadata); a
  documented way to record and add clips; a report. Android: an on-device runner over the same clip format where the
  recognizer accepts audio files.
- **P5 Intent confidence** — one shared classifier (Python reference, JS and Kotlin ports, shared cases) with categories
  (conversation, knowledge question, web search, open page, open app, create note/task, manage personal data, media
  control, system, unsupported), a score, and a short clarification when unsure. "Look up the capital of France" →
  answer; "find my notes on X" → personal search; "latest news on X" → web (still behind consent). Wake-word prefixes
  incl. the custom name and punctuation handled the same for typed and spoken text.
- **P6 Action preview** — one card format: what I understood · what will happen · which item · confirmation needed;
  navigation runs at once with a short "Opening …"; success only after it succeeded; clear failure text.
- **P7 Context** — follow-ups ("which one is faster?") resolved against the previous answer's items locally; ask when
  unclear; local models get the context as today.
- **P8 Model recommendations** — per task (conversation, reasoning, coding, documents, summarization, research,
  Hindi/Hinglish, translation): installed models first, with the reason (fits RAM/VRAM, measured speed, language
  support from catalog data, context size); download suggestions only as "not installed" with size; never switches
  or downloads by itself; per platform.

## Open decisions for the owner (asked before building)
1. The existing opt-in "Pick the best model for each question" (Windows) switches models by itself, which P8's
   "do not automatically switch" contradicts.
2. Benchmark audio: none exists.
3. Deleting personal data by voice/chat: today refused (Android) or not possible.
4. Follow-up questions to online models: today they get the current message only (9.1 privacy rule).

## Owner decisions (2026-12-29)
1. Keep the opt-in "Pick the best model for each question" as it is; new P8 recommendations never switch by themselves.
2. Benchmark: framework plus an in-app "record a benchmark clip" tool with fixed English/Hindi/Hinglish sentences; the
   real-speech dataset is reported as missing; speed/RAM measured now on Windows' synthetic voice, labelled synthetic.
3. Delete by chat/voice: Abhi identifies the exact item, shows the preview and opens it with its own Delete button;
   the assistant deletes nothing.
4. Online follow-ups: the 9.1 rule stays (current message only); a follow-up is rewritten locally into a full question
   and shown to the user to send or edit; it then passes the Privacy Firewall as usual.
