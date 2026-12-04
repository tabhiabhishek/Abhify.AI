# Abhify.AI 9.0.0: final report before the stable build

**Date:** 2026-12-04 · **Code version:** 9.0.0 (all work since 8.12.0, uncommitted) · **Release:** not yet built. The owner confirms first.
**Physical validation:** 8.12.0 passed on the owner's phone and laptop. Everything below is verified on this development server only (tests, headless Chrome, a fake provider). It still needs the owner's phone and laptop.

This report covers four owner briefs:
1. The pre-release list (instant picker, compact layout, What's new, laptop voice, two-way voice, speed, opening, memory, verification and extras).
2. "Intelligent Model Hub & Hybrid AI Router" (architecture review: `docs/ABHIFY_MODEL_HUB_HYBRID_ROUTER_ARCHITECTURE.md`).
3. "Cross-Platform Privacy Firewall".
4. The owner's decisions taken along the way.

---

## 1. What 9.0 contains (besides 8.12.0)

| Area | Windows / Web | Android |
|---|---|---|
| **AI Privacy Firewall** | Always on; gateway with allow-list and payload inspection; strict online payload; search gated; settings, log and self-test | Same rule; guarded provider client; strict online prompt; search gated; settings card, log and self-test |
| Model picker | Opens instantly (memory cache + saved list) | n/a |
| Two-way voice | Speaks while writing; interrupt while thinking, writing or speaking; first words kept (1.2 s in-memory pre-roll; microphone handed over) | (8.11 behaviour) |
| Speech accuracy | Standard / More accurate / Most accurate; per-model name hints (measured); offer of More accurate when Hindi is heard | Phone recognizer |
| Opening | Full on first launch, shorter afterwards, waits for readiness (≤ 4.5 s / 3 s), skip by click or key, still with reduced motion | Same |
| Memory | Model kept ready while a window is open; Ollama and Whisper models released when none is | Phone model unloaded after 3 min in the background |
| Documents | Background indexing with progress; batches of 64 (16 MB now works); no half-indexed copies | n/a |
| Model Hub (first step) | Discover: search, filters, recommendations with reasons | Not yet (see §4) |
| What's new / layout | Card once after an update | Card once + Compact layout |
| Errors | Ollama problems in plain sentences | (as before) |

---

## 2. AI Privacy Firewall

### 2.1 Audit before implementation: every outbound path

| Platform | Path | User text inside? | Protection in 9.0 |
|---|---|---|---|
| Windows | Cloud chat (OpenRouter, Groq, Gemini, custom endpoint): `agent.stream_cloud` → `providers.stream_chat` | Yes | Strict payload + `guard("ai")` + pass bound to the exact messages; adapter refuses without it |
| Windows | Auto router (`providers.route`) | Decides only | Public questions only; final check in `stream_cloud` |
| Windows | Online fallback (`fallback_cloud`) | Yes | Fresh decision before every fallback; blocked → the local error, explained |
| Windows | Web search (DuckDuckGo, Brave, Tavily), news search, weather, rates (`realtime._lookup_one`) | Query text | `guard(search/news/weather/fx)` in the single lookup path |
| Windows | Model lists, key checks, downloads (Ollama registry, voices, speech models, Vosk), update check, manual encrypted Drive backup, pairing | No | Reviewed list; a test fails for any new module with an HTTP client or provider SDK |
| Android | Personal providers (`ProviderClient`) | Yes | `GuardedHttp`: approved hosts, approved messages only |
| Android | Abhify account server AI (`/api/v1/ai/chat`) | Yes | `HybridAi.server` sends only approved messages |
| Android | Google News search, Open-Meteo, Frankfurter | Query text | Only for public questions |
| Android | Continue (online) and AI tasks (online) | History / user material | Run on the phone |
| Web | Model files (huggingface.co), this site, your own Abhify computer | No (GET only) | Gateway on fetch, XMLHttpRequest and sendBeacon; everything else blocked; external bodies blocked |
| Web | Online AI providers | n/a | **None**: a browser can't keep a key secret |

**Found during the audit:**
- Android could send your name, earlier messages, memories and documents online when those switches were on.
- Windows sent earlier cloud-answered turns and unchecked search queries.
- No platform had one central gateway.

There was **no existing Android firewall**: there were consent switches, but no payload inspection.

### 2.2 Rules (shared by all three platforms)
- **Provenance:** every part of a request is tagged.
  - **Can leave:** `user_message`, `system_generic`, `public_live`, and `approved_setting` (the weather place).
  - **Block the whole request:** `history`, `memory`, `document`, `attachment`, `knowledge`, `project`, `profile`, `system_personal`, `tool`, `note`, `task`.
- **PUBLIC / UNCERTAIN / PRIVATE**, decided by deterministic patterns:
  - **PRIVATE:** email, phone, address and PIN code, key, password and token, card (Luhn), ID, PAN and account numbers, local paths, your name, projects and computer name, first-person health or money.
  - **UNCERTAIN:** "my boss", "my project", "what did I tell you", "remind me"…
- **What happens:**
  - Uncertain and private requests stay local.
  - Mixed requests are blocked whole; nothing is stripped or rewritten.
  - Errors fail closed.
  - Keywords like "today", "latest" or "news" never decide on their own.
- **Online requests carry only the current message** (owner decision: strict).
- **Activity log**, kept locally:
  - **Recorded:** time, platform, destination host, decision, classification, reason codes, consent flag.
  - **Never recorded:** text, keys or identifiers.

### 2.3 API keys

| Platform | Storage |
|---|---|
| Windows | Windows DPAPI in `<data>/secrets/`. Never returned (mask only), never logged, never put in a URL, excluded from backups |
| Android | Android Keystore AES-256-GCM, app-private storage |
| Web | No keys at all |

### 2.4 Settings (all platforms)
**Privacy & data → AI Privacy Firewall** shows:
- Always ON;
- default local;
- online access state ("Not available in the Web app" on the Web);
- the never-sent list;
- recent decisions;
- **Test Privacy Firewall**, which runs the 48 synthetic cases on that device.

### 2.5 Test results

| Check | Result |
|---|---|
| Shared cases (Python reference) | 48/48, including the owner's checks R1–R10 |
| Web rule (Node, `privacy-core.js`) | 48/48 + gateway checks (unknown host, provider with body, model host with body, http downgrade, XMLHttpRequest: all blocked) |
| Android rule (Kotlin) | 48/48 + `GuardedHttp` against a fake network (unknown host, unapproved messages, changed retry: blocked; nothing left) + wiring + permission set unchanged |
| Windows firewall tests (`test_privacy_firewall_90.py`) | 18/18: private and uncertain never reach the provider (fake transport), public carries only the current message, adapter refuses without a matching pass, unknown destinations blocked, log without content, local timeout doesn't bypass, fallback re-checks, search gated, router gated, module audit, no keys in page storage |
| **Network level, Windows** (real backend + fake provider on this computer recording every request) | Email, phone, address, password, health, uncertain and streamed-private: **0 requests**. Public questions arrived with exactly `system` + `user`. A follow-up in a chat with history and a memory carried neither. Log clean. Self-test 48/48 |
| **Network level, Web** (headless Chrome, DevTools capture of all requests) | Only the site itself was contacted; all 5 attempts blocked; no fake secret in any request. **Found and fixed:** the log kept a blocked XMLHttpRequest's query; it now keeps the host only (test added) |

### 2.6 Not tested / limits
- **Not checked on physical devices:**
  - an Android phone (no emulator: BlueStacks is offline);
  - your laptop;
  - real provider accounts (no paid or real calls were made).
- **No checker finds every personal detail.** The rules fail closed on what they can recognise; a personal fact written in ordinary words ("my sister is unwell") is caught only through the patterns ("my sister", health words). Anything unclear stays local, but perfect detection is not claimed.
- **Web:** a compromised browser or a malicious extension can't be protected against by a page.
- **Android:** features other than chat that used online models (AI tasks, Continue) now run on the phone; online use for them would need its own provenance design.
- **Older Android switches** ("Also send my memories…") are shown as never and ignored.

---

## 3. Other verification (owner's list)

| Check | Result |
|---|---|
| Voice interruption (real Whisper + real Ollama, fake microphone) | Speaking and writing: works, full question kept. Thinking at the same instant as send: 3 of 4 runs (a short sentence starting within ~20 ms of the voice). Asking by voice and then interrupting instantly keeps every word |
| Speech accuracy (synthetic voices) | Word errors: Standard 48 %, More accurate 30 %. Hindi: Standard fails, More accurate good |
| Model picker | Opens in 2–6 ms. Background refresh, Ollama down and failed switch tested |
| Browser recognition | Asked before use; always labelled online (Google/Microsoft) |
| UI audit (12 screens, dark/light, desktop/phone) | No unlabelled controls, missing alt text, clipped text or sideways scroll. Focus outline everywhere |
| Reliability | Start about 4 s; backend about 150 MB; 60-turn chat fast; 16.5 MB document indexed in about 5 min; restart keeps data; Ollama down → plain messages |

---

## 4. Model Hub & Hybrid AI Router: done and not done

**Done in 9.0:**
- Router and fallback are behind the firewall (strict payload, fresh check before each fallback).
- Search is gated.
- Windows **Discover models**: search, filters, and recommendation categories with reasons, where publisher traits and estimates are labelled.
- The architecture review is written.
- The owner's decisions are recorded.

**Not in 9.0** (planned as approved; each needs an owner step):
- **Android llama.cpp upgrade + Qwen3.5 / Gemma 4 / Phi-4 (9.3):** a major native dependency that must be validated on the owner's phone.
- **Benchmark downloads on this server:** approved per model; not done yet (2–3 GB each).
- **OpenRouter online search:** charged even on free models; needs the cost warning and a per-request approval dialog (9.1).
- **"Ask before sending" dialog and usage limits for the Auto router (9.1).**
- **Online model discovery** (read-only; 9.2) and **Web OpenRouter (9.4):** Web keys can't be stored safely, so it stays off unless a safe design is approved.

---

## 5. Tests (final counts are in the release report)
- **Backend (pytest, isolated data folders):** **1,292 passed, 0 failed** (3 skipped).
- **Android (unit tests + lint + build):** **717 tests, 0 failures**, lint clean, debug APK built (85.45 MB).
- **Browser and network-level checks:** listed above; all pass.

## 6. Unchanged
- No database schema change, no new Android permission (asserted by a test), no telemetry, no paid API, no signing-key change.
- Previous release folders are untouched; the obsolete `dist/windows/9.0.0` pre-firewall build is not used.

## 7. Next (after the owner's confirmation)
1. Build 9.0.0:
   - a clean APK;
   - the Windows installer into a new folder (`dist/windows/9.0.0-build2`);
   - the portable zip;
   - the Web standalone;
   - Windows Sandbox upgrade and fresh-install tests;
   - `release/Abhify.AI-9.0.0` with checksums.
2. Git: commit on a local branch (the owner asked for a commit). Pushing, tagging and the GitHub release follow the publish flow only on the owner's word.
