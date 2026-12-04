# Abhify.AI 8.9.0 "Abhi, your companion": release report, quality checklist and physical validation

**Build date:** 2026-12-02 · **Base:** 8.8.1 · **Status:** built and tested on the build PC and on an Android emulator (BlueStacks, Android 16); **not yet validated on a physical device**.

Every change is additive. All earlier features are intact, including the six 8.x areas: Personal Intelligence Hub, Learning & Career, Knowledge Graph (Connections), Automation (Routines), Multimodal and Adaptive AI. Database schemas (Windows 7, Android 17) and Android permissions (the same 9) are unchanged.

## What's new

| Feature | Windows | Web | Android |
|---|---|---|---|
| **Natural voice** (Piper, on the computer; downloaded on request; Hindi and English, female and male) | ✓ | n/a | phone voices (unchanged) |
| **Friend mode** (warm companion; replies in Hindi, English or Hinglish) | ✓ Settings → Answer style → Personality | n/a | ✓ Settings → Answer style → Friend |
| **App guide** (Abhi answers questions about the app) | ✓ (plus live settings for local models) | ✓ | ✓ |
| **Online fallback / backup** (off by default) | ✓ Adaptive AI → Fall back to online | n/a | ✓ AI providers → Online backup |
| **Daily check-in** on Home | ✓ | ✓ | ✓ |
| **Smoother streaming** (repaint at most every 60 ms) | already | already | ✓ |
| **Hide a Connections link** | ✓ | ✓ | ✓ |

## Owner quality checklist (A–D): how it is covered

| Item | Status | Evidence |
|---|---|---|
| **A. Recommendation relevance** | Partly | Connections need at least two distinctive shared words, and each link says why. The learning path gives a reason per step. Relevance isn't scored over time yet (proposed: count hides against opens). |
| A. No duplicate suggestions | ✓ | Connections pairs are unique by construction; the learning path lists each skill once (shared tests). |
| A. Show why | ✓ | "Both mention …" (Connections), a reason per learning step, "⚡ Quick question: …" (Adaptive AI), and fallback notes. |
| A. Dismiss, correct, feedback | ✓ new | Connections "Hide this link" (remembered); Home suggestions already had dismiss; 👍/👎 on answers already existed. |
| **B. Benchmark models on the device** | ✓ | Speed by model (Windows Performance, Android AI models); natural voice measured at 0.26 s for 6.5 s of speech once loaded. |
| B. Latency and resource use | ✓ | Performance page: CPU, RAM, GPU/VRAM, loaded models, time to first token. |
| B. Model failures and incompatible capabilities | ✓ | The adaptive choice only uses installed chat models with measured speed. The fallback notes say why. The voice refuses files that fail their checksum. |
| B. Explain Adaptive AI choices | ✓ | Each adaptive answer shows which model answered and why. |
| **C. Long conversations** | ✓ new test | 3,000-message chat: the prompt stays at the history window (≤ 80k characters) and is built in under 5 s. |
| C. Large documents | ✓ new test | A 500k pasted text is capped at the task limit; Connections over 600 items stays fast and capped; uploads over the size limit get a clear 413. |
| C. Offline recovery | ✓ | The existing offline suite (network blocked) passes; the fallback is tested with an unreachable local model. |
| C. Model switching during sessions | ✓ | The existing per-chat model and switching tests pass; the adaptive choice never changes a model you picked. |
| C. Database integrity and upgrade | ✓ new test | Running migrations twice is a no-op; `integrity_check` is ok; no foreign-key errors. Windows Sandbox upgrade from 8.2.0 keeps chats, settings, goals, events, documents and memories. |
| **D. Which features see memories and documents** | ✓ | Privacy Center switches gate memories, documents and projects in chat, search, Connections (fixed in 8.8.1) and Study. |
| D. Connections and recommendations stay local | ✓ new test | Connections, learning path and weekly progress work with every non-local connection blocked. |
| D. Understandable access controls | ✓ | Privacy Center; each new feature states what it reads; the voice shows each licence before downloading. |
| D. Consistent deletion | ✓ fixed | "Delete all conversations", expired history and project delete now also clear the semantic index at once (single deletes already did). Searches never showed deleted items. |

## Tests run on the build PC

| Check | Result |
|---|---|
| Backend + JS harnesses | **1205 passed, 0 failed**, 3 skipped |
| Android unit tests + lint | **697 passed, 0 failed**, 4 skipped; lint 0 errors |
| Shared rules (Python = JS = Kotlin) | the app guide (17 cases) plus all earlier shared cases |
| Natural voice, real run | all four voices downloaded, verified and spoken (into a temporary test folder) |
| Live Windows/Web check (desktop and phone width) | check-in, Personality, fallback switch (off), voice list, guide; no overflow, no JS errors, no external requests |
| Android emulator | 8.9.0 installed; check-in card and Friend chip seen working |
| APK | 8.9.0 / 8090099; the same 9 permissions and development certificate (installs over 8.2.x / 8.8.x) |

## Physical validation checklist (owner)

**Windows**
- [ ] Settings → Voice & speech → Natural voice: download "English (UK) · female". Turn on "Use the natural voice" and press Test: it sounds natural. Then try a Hindi voice with a Hindi answer.
- [ ] Settings → Answer style → Personality → Friend. Chat in Hinglish ("aaj thoda thaka hua hoon"); it replies warmly in the same mix.
- [ ] Ask "how do I set up a routine?" and "where is the OCR setting?"; the answers point to the right places.
- [ ] Turn on "Fall back to online", connect a provider and stop Ollama, then ask something: the answer comes from the provider with a note.
- [ ] Home: the check-in appears; Good / Okay / A bit low starts a friendly chat; "Not now" hides it until tomorrow.
- [ ] Abhi overview → Connections → ✕ hides a link, and it stays hidden after Refresh.

**Android**
- [ ] Settings → Answer style → Friend; chat in Hindi or Hinglish.
- [ ] Ask about the app ("Abhify me memory kaise band kare?").
- [ ] AI providers → "Online backup for On this phone": with a provider set up, answers continue online when the phone model can't answer.
- [ ] The check-in on Home; long answers stream smoothly.
- [ ] Everything from the 8.8.1 checklist still works.

## Not done / needs your decision

- **Natural voice on Android** (Piper through a native library, about 60 MB per voice) is a separate step that needs your approval.
- **Talking over Abhi to interrupt** (without tapping) needs echo cancellation; tapping already interrupts on every platform.
- **Relevance scoring over time** for recommendations (A, first item).
- Commit, tag and push need your approval and a GitHub sign-in.
