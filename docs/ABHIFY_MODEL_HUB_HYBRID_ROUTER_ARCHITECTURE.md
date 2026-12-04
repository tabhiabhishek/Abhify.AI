# Abhify.AI: Intelligent Model Hub and Hybrid AI Router (architecture review)

**Date:** 2026-12-04 · **Status:** review only. No code changed for this proposal; nothing downloaded or called online.
**Scope:** the owner's brief "Intelligent Model Hub & Hybrid AI Router" (Parts A–I). This document covers step 19 of the brief: inspect the project, document it, and list the decisions needed before implementation.

---

## 0. First: protect the 9.0 candidate

The 9.0 candidate is **not built and not committed**. It exists only as uncommitted changes in the working folder (code version 8.13.0, all tests green). Any new work would be mixed into it. Before starting, one of these is needed (owner's choice):

| Option | What happens | Risk |
|---|---|---|
| **A. Build 9.0.0 first** (recommended) | Release folder `release/Abhify.AI-9.0.0` is built and frozen; the Hub work then continues as 9.1 | None; the release is a fixed copy |
| B. Local Git snapshot | A commit on a new local branch (no push) | Needs Git approval |
| C. Folder copy | The working folder is copied to `D:\Abhify.AI-9.0-snapshot` | Large copy; no history |

---

## 1. What exists today (inspected)

### Windows / Web backend (FastAPI)
- **Cloud providers** (`backend/providers.py`, 7.1): Google Gemini, Groq, **OpenRouter**, plus one custom OpenAI-compatible endpoint.
  - Bring-your-own-key. Keys are encrypted with **Windows DPAPI** in `<data>/secrets/`; backups never include them. A key is never returned, logged or put in a URL.
  - "Connected" only after a real (free) model-list call.
  - OpenRouter offers only `:free` / zero-price models unless "allow charged" is on.
  - A provider failure is reported and is never silently moved to another provider.
- **Auto router** (`providers.route`): opt-in. It sends coding questions to a chosen cloud model, and long research or planning questions to another; everything else stays local. It is blocked when the Privacy Center denies online use.
- **Online fallback** (`agent.fallback_cloud`, 8.9): opt-in (Settings → Adaptive AI). It is used when the local model fails, never for project chats or chats with attached files.
- **What a cloud chat sends today:**
  - the question;
  - earlier turns *of that chat that a cloud model answered* (`cloud_history`);
  - live sources retrieved for it.
  - Never memories, documents or attached files.
- **Live information** (`backend/realtime.py`): weather (Open-Meteo), news feeds, and general web search through `ddgs` (DuckDuckGo; Brave and Tavily optional).
  - **It is on by default** and sends the search query (not the chat) to the search provider.
- **Local models:** Ollama, with the selected model per chat, `/models` (8.13 instant picker) and pull/delete with progress.
- **Catalog and advice:**
  - `backend/model_catalog.json`: 16 Ollama models with manifest and layer SHA-256, download size, memory estimate, minimum and recommended RAM, licence and source.
  - `hardware_advisor.py`: CPU/GPU mode, VRAM and RAM rules, labelled "verified", "estimate" or "unavailable".
- **Hardware facts:** RAM, CPU, NVIDIA GPU and VRAM (via nvidia-smi), free disk in the Ollama folder, Ollama version.

### Android (Kotlin, llama.cpp)
- **Runtime:** llama.cpp **pinned to commit `620d222…` (catalog label v0.7.0)** via JNI (`cpp/abhify_llm.cpp`), with a Vulkan GPU policy (`GpuPolicy.kt`).
- **Catalog** (`assets/model_catalog.json`): **2 models**, Qwen2.5-1.5B and 0.5B Q4_K_M. Each entry has URL, SHA-256, licence, minimum RAM, estimated runtime memory, ABIs and acceleration.
- **Downloader:** resumable (`Downloader.kt`: Done / Interrupted / Failed), SHA-256 check, install self-test (`ModelStore.kt`).
- **Device probe** (`DeviceProbe.kt`): total and available RAM, Vulkan version, ABI, SDK; memory profile LOW / MEDIUM / HIGH.
- **Router** (`HybridAi.RoutePolicy`): modes DEVICE (phone, then the online backup if opted in), ONLINE (exactly the selected provider) and AUTO.
- **Providers** (`providers/Providers.kt`): the same three providers, each key sealed with its own **Android Keystore** AES-256-GCM key.

### Web (standalone PWA)
- **Runtime:** WebLLM (WebGPU) from a vendored URL; 2 models (Qwen2.5-1.5B, Llama-3.2-1B MLC builds). `chooseModel()` uses WebGPU support, `deviceMemory` (rounded and capped by browsers) and the storage quota.
- No cloud providers in the standalone Web app today, and no backend dependency.

**Conclusion:** most of Parts A, C and E already exist in a simpler form. The brief is mainly about **strengthening the privacy rules**, adding **intent-based live-data routing with approval**, and adding a **searchable Model Hub with more models**.

---

## 2. Proposed architecture

### 2.1 Routing (every platform implements the same rules; no shared runtime)

```
user turn
  │
  ├─ 1. Context-origin tracking: which parts of the prompt come from private stores
  │       (memories, notes, tasks, projects, documents, chat files, knowledge, earlier turns)
  │
  ├─ 2. Live-data intent (deterministic): needs current public facts?
  │       weather / news / prices / scores / public events / "latest release of X"
  │       ("today", "latest", "2026" alone never decide)
  │        │ no ───────────────────────────────┐
  │        ▼ yes                               │
  ├─ 3. PRIVACY FIREWALL (deterministic, fail-closed)
  │       blocked or uncertain ─► LOCAL ONLY ("Private request: local only")
  │        ▼ public
  ├─ 4. Gates: Hybrid on? internet? key? model capability? usage limit? approval?
  │       any "no" ─► local (with the reason shown)
  │        ▼
  ├─ 5. Online search / online model, with only the public minimal text
  │       indicator: "Online search" / "Online AI"
  │
  └─ otherwise: LOCAL MODEL (default)
          local error / timeout / "needs current info" ─► firewall again ─► gates ─► online fallback
          (never after a refusal or safety refusal)
```

### 2.2 Privacy firewall (new, shared rule with cross-platform test cases)

The same pattern as the barge-in, wake-word and guide rules: a Python reference, cases in `tests/data/firewall_cases.json`, the same cases run in JavaScript and Kotlin.

- **Context-origin tracking** (structural, not text guessing):
  - every piece of the prompt is built with an origin tag (`user_text`, `memory`, `note`, `document`, `chat_file`, `knowledge`, `history`, `system_personal`);
  - **only `user_text` of the current turn can ever leave the device.**
- **Data classification** of that text (deterministic):
  - credentials (key and token patterns, already partly in `providers.KEYLIKE`), emails, phone numbers, card, Aadhaar and PAN-like numbers, addresses;
  - the user's own name, contact names and project names from local stores;
  - first-person private markers ("my", "I", "remind me", "my document…") together with references to private items.
- **Verdicts:** `public` → may go online; `mixed` → a public reduction is allowed only by template (e.g. "weather in {city}"), never by an LLM rewrite; `private` / `uncertain` → local only.
- **Network request guard:**
  - one function performs every provider or search request;
  - it refuses any payload that doesn't carry a firewall pass token for that exact text;
  - it never logs bodies or keys.
  - Tests assert that no other code path can reach the network.

### 2.3 OpenRouter (extends the existing provider; nothing replaced)
- Key, verify, model choice, test, remove and status already exist on Windows and Android. New:
  - online search;
  - usage display (OpenRouter's key endpoint reports usage and limits);
  - per-day usage limits in Abhify.
- **Search, per current docs:**
  - the `:online` suffix is **deprecated**;
  - the recommended way is the `openrouter:web_search` server tool (beta), or the `web` plugin;
  - native search exists only for some providers (Anthropic, Google, OpenAI, Perplexity, xAI), otherwise Exa;
  - **search costs extra, even with free models.**
  - Abhify would therefore offer "online search" only after the owner accepts that it is charged, and validates the model id and capability first.
- **Web app:** keys in the browser (IndexedDB, encrypted with a non-extractable WebCrypto key). The page will say plainly that this is **weaker than DPAPI or the Keystore** (another script on the same origin could use the key). Keys never go to any Abhify backend.

### 2.4 Model Hub
- **Catalog**, per platform:
  - a curated, signed-off JSON (as today) with a schema extended to the brief's fields: context, languages, modalities, tools, runtime minimum, publisher vs measured figures;
  - plus optional **online discovery** (Ollama library or Hugging Face GGUF on Windows; Hugging Face GGUF on Android; the WebLLM prebuilt list on Web), read-only.
  - Discovery never downloads.
- **Trust:** downloads only from official repos (the Ollama registry, the publisher's own Hugging Face organisation, or well-known converters marked as third party). SHA-256 is always shown; "verified" only when it matches publisher metadata.
- **Recommendations:** extend `hardware_advisor` (Windows) and `ModelSelector` (Android) to the categories in the brief (fastest, reasoning, coding, Hindi, low memory, vision, battery). The reasons are always shown and memory is labelled "estimate" until Abhify has measured it.
- **Install:** temp file → SHA-256 → atomic move → self-test → activate only on the user's tap. The working model stays active until then; removal needs confirmation (all already true on Android, extended to Windows and Web).

---

## 3. Candidate models: what was verified today (web, 2026-12-04)

| Candidate | Status found | Runtime impact |
|---|---|---|
| **Qwen3.5-4B** | Published; many GGUF conversions (Q4_K_M ≈ 2.8 GB); no official Qwen GGUF repo found in the search | Needs a recent llama.cpp (conversions cite b9222) |
| **Gemma 4 E2B** | Official Google GGUF (`google/gemma-4-E2B-it-qat-q4_0-gguf`, `ggml-org/gemma-4-E2B-it-GGUF`); text + image/audio through a separate mmproj | Needs a recent llama.cpp (conversions cite b9128); text-only on Android first |
| **Phi-4-mini 3.8B** | Not checked yet | To check |
| Qwen2.5-1.5B (current) | Installed and validated | Unchanged |

**Android blocker:** the pinned llama.cpp (`620d222`) is far older than these builds.
- Supporting Qwen3.5 or Gemma 4 needs a **llama.cpp upgrade**: a major native dependency change.
- It may change the JNI API, needs the Vulkan GPU policy revalidated on real phones, and makes the APK bigger.
- **This needs owner approval.**

**Windows:** Ollama decides support. Newer models may need a newer Ollama on the laptop, which is the owner's install.

**Web:** depends on WebLLM publishing prebuilt MLC builds; to be checked per model.

---

## 4. Privacy threat model (summary)

| Threat | Today | Proposed control |
|---|---|---|
| Memories or documents sent with a cloud chat | Not sent (tested) | Origin tags; the guard refuses anything not tagged `user_text` |
| **Earlier chat turns sent to a cloud model** | **Sent: earlier cloud-answered turns of that chat** | **Conflict with the brief (never send previous conversation context): needs owner decision** |
| **Search query reveals private info** | **Live web search is on by default; the query goes to DuckDuckGo** | **Conflict: should the firewall gate search queries too? Proposed: yes; ambiguous → no search** |
| Key leaks to logs, backups or exports | Masked, DPAPI / Keystore, excluded from backups | Plus a log scanner test; Web: a clear warning |
| Local error causing silent online use | Opt-in fallback, but no firewall | Firewall + approval before every fallback |
| Refusal treated as "needs online" | Not checked | Refusals never trigger fallback (tested) |
| Classifier misses personal data | n/a | Fail closed on uncertainty; never claim perfect detection |
| Paid usage without consent | Free-only default on OpenRouter | Usage limits; search marked "charged" |

---

## 5. New dependencies, permissions and costs

| Item | Needed? | Approval |
|---|---|---|
| Android llama.cpp upgrade | Yes, for Qwen3.5 / Gemma 4 / Phi-4 | **Yes (major dependency)** |
| New Android permissions | No (internet, network state and storage already in use) | n/a |
| Database migration | No (settings in JSON / prefs; catalog cache in files) | n/a |
| New Python or JS libraries | No (httpx, WebCrypto, existing WebLLM) | n/a |
| Paid API | **OpenRouter search is charged even on free models**; never used in tests (mocks only) | **Yes, before enabling search** |
| Large downloads for benchmarks | Some candidates (2–3 GB each) on this server; phone benchmarks on the owner's phone | **Yes, per model** |

---

## 6. Plan and version proposal

| Phase | Content | Platforms | Version |
|---|---|---|---|
| 1 | Privacy firewall + network guard + shared cases; live-data intent rule; approval dialog; chat routing indicator; usage limits; existing router and fallback put behind the firewall | Windows, Android, Web | **9.1.0** |
| 2 | Model Hub on Windows: search, filters, categories, compare, download / verify / activate, online discovery (read-only) | Windows | 9.2.0 |
| 3 | Android llama.cpp upgrade (if approved) + Hub + new models, benchmarked on the owner's phone | Android | 9.3.0 |
| 4 | Web: OpenRouter with browser key storage + WebLLM catalog extension | Web | 9.4.0 |

Each phase:
- is a new versioned build with the existing test suites plus new tests (privacy tests with mocked providers and fake keys, Hub tests with fake downloads);
- has no paid calls and no large downloads without approval;
- is physically validated by the owner before Git.

---

## 7. Decisions needed from the owner

1. **Protect 9.0 first:** build 9.0.0 (A), a local Git snapshot (B), or a folder copy (C)?
2. **Earlier chat turns to cloud models:** stop sending them (strict, as in the brief), or keep sending earlier *cloud-answered* turns of the same chat (current behaviour)?
3. **Live web search:** put search queries under the same firewall (ambiguous → no search)? It is on by default today.
4. **Android llama.cpp upgrade:** approve it for the newer models (Phase 3)?
5. **OpenRouter search:** offer it, given that OpenRouter charges for search even with free models (off by default; asked before use)?
6. **Order:** start with Phase 1 (privacy firewall, routing and approval), as proposed?

Sources checked today:
- [OpenRouter `:online` variant (deprecated)](https://openrouter.ai/docs/guides/routing/model-variants/online)
- [OpenRouter web search](https://openrouter.ai/docs/guides/features/plugins/web-search)
- [OpenRouter web search server tool](https://openrouter.ai/docs/guides/features/server-tools/web-search)
- [Qwen3.5-4B GGUF (bartowski)](https://huggingface.co/bartowski/Qwen_Qwen3.5-4B-GGUF)
- [Qwen3.5-4B GGUF (unsloth)](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF)
- [Gemma 4 E2B QAT GGUF (Google)](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf)
- [Gemma 4 E2B GGUF (ggml-org)](https://huggingface.co/ggml-org/gemma-4-E2B-it-GGUF)
- [Gemma llama.cpp integration docs](https://ai.google.dev/gemma/docs/integrations/llamacpp)
