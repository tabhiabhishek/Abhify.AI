# Abhify.AI 9.6.0: release notes

**Released:** 2026-12-21, as a local release in `release/Abhify.AI-9.6.0` (not published).
**Version:** `9.6.0`, Android versionCode `9060099`.
**Previous release:** `9.3.0` (validated by the owner on the phone before this build).

9.6.0 is the final release of the approved 9.6 plan, built in five steps (dev.1 to dev.5) on the branch `dev/9.6.0`. **Validated by the owner on the phone and the computer on 2026-12-22.**

**Rules kept:**
- Android, Windows and Web stay independent apps; nothing syncs by itself.
- Personal data stays on the device. Everything new that uses your chats, memories, goals or agenda goes into the prompt of the AI **on your device only**. Online answers still get only your current message, after the AI Privacy Firewall. Tests check this on all three platforms.
- Nothing is merged, replaced, deleted or saved for you: memory suggestions, cleanups and backup deletion all ask first.

**Install details:**
- Same Android package (`ai.abhify.android`) and signing key. Installing over 9.3.0 (or any earlier build) keeps your chats, memories and settings; 9.3.0 can be installed back over 9.6.0.
- **No database change** (Android schema v17, Windows v7). New settings are additive.
- **Permissions:** unchanged from 9.3.0 (10). No calendar permission: the agenda uses the app's own events.
- No new dependencies, no downloads.

---

## All platforms

### Abhi uses your personal context (local only)
- **Your earlier chats:** the one or two most relevant question-and-answer pairs from your other chats help an answer. Recent chats and your own words count more. "Remember that…" turns are never reused, so a memory you deleted can't come back through an old chat. On by default; switch: **Use my earlier chats as context** (phone: Personal memory; computer and Web: Memory).
- **Goals, today's agenda, habits, study and focus time** are added only when the question is about them ("what are my goals?", "aaj ka schedule"). A general question like "what is the goal of gradient descent?" doesn't trigger it.
- **A long chat's saved summary** keeps older turns in mind (phone).
- Everything shares one budget, after your documents. It's skipped with an attached file, in project chats and in private chats. A slow read is dropped, never waited for.
- **Shown under each answer:** what was used, and on the phone why each memory was picked (for example "matched: exam").

### Hindi and Hinglish
- Write in Hindi or Hinglish and Abhi answers in the same language, in every answer style.
- Phone document search no longer drops Hindi words.

### Smarter memory
- **"Remember that…" checks first** on every platform: anything that looks sensitive, is already saved or may contradict a saved memory isn't saved silently; the reason is shown.
- **Contradictions in Hindi and Hinglish too** ("main Mumbai mein rehta hoon" vs "Lives in Pune"). A Hindi spelling is never flagged against an English one.
- **Memories that may need a look:** possible contradictions and near-duplicates, with "Keep both" remembered.
- **Optional "never used" review** (off by default; 30–180 days): a suggestion only.
- **"Why it's useful"** under each memory.
- **Corrections:** "no, I meant…", "nahi, mera matlab… tha", "मेरा मतलब… था" are used by the answer at once. If a saved memory still says the old thing, Abhi offers to update it; the memory is never changed by itself.

### New Study course: Generative & Agentic AI Engineer
Fourteen modules: Python for AI, LLM foundations, prompt engineering, RAG, vector databases (FAISS, ChromaDB, Pinecone, Weaviate, Milvus), agentic architectures, agent frameworks (LangChain, LangGraph, CrewAI, AutoGen, Semantic Kernel, LlamaIndex), MCP, LLMOps, cloud AI platforms, observability and evaluation, fine-tuning, an ML/NLP refresher and build projects (chatbot, assistant, enterprise search). Lessons and questions are written by the AI on your device when you open them.

## Android
- **Home your way:** Settings → Appearance → Home: show, hide and move every card. New cards: **Next 7 days** (the app's own calendar events), **Learning progress** and **Recently changed** (memories, documents, projects and study plans of the last 7 days). Each new card is hidden while it has nothing to show.
- **The model that worked last time:** if a model can't start, the model menu offers the one that last loaded, with one tap.
- **Memory pressure:** when Android reports low memory, the app frees its own spare memory before loading a model.
- **Optional idle unload:** Model settings → Memory → unload the model after 5, 15 or 30 idle minutes (Never by default).
- **Interrupted AI tasks:** a task that was running when the app was closed shows in Continue working as "interrupted, can be resumed"; Retry continues from its finished steps.
- **Storage & data:** Projects on their own line.

## Windows (and the Web app on the computer)
- **The model that worked last time:** when a model fails to load, the chat error names the model that last answered here, with a one-tap button. Failures where Ollama simply isn't running don't count.
- **Integrity check at start:** System shows whether the database, settings, privacy choices and memory files are readable. Read-only: it never repairs or deletes.
- **Storage:** System → Storage shows what uses space, two safe cleanups (old app logs, leftover temporary files) with a preview, and every backup with its size, deleted one at a time after you confirm. The privacy activity log, a pending restore and recent chat files are never cleaned.

## Fixes
- Expired memories no longer leak through the search_memory tool or the briefing (Windows).
- Hindi words are no longer split by word matching (all platforms).
- "Remember that…" no longer skips the duplicate and contradiction checks.
- The "previous" text of a Knowledge correction is dropped when the memory is deleted.
- Android: a damaged database is copied aside instead of being deleted.
- Web: `app.js` failed to load in a development build of the language rule; a new test now syntax-checks every Web file.

## Performance (this PC, Windows, llama3.2, 5 runs each, medians)
| | 9.3.0 | 9.6.0 |
|---|---|---|
| Context step before the model, 100 saved messages | 9.3 ms | 14.8 ms |
| First token, 10 messages (the question matched an earlier chat) | 0.26 s | 0.32 s |
| First token, 100 messages | 0.29 s | 0.29 s |
| Process memory | 146 MB | 146 MB |

The extra ~50 ms at 10 messages comes from the earlier-chat context (about 470 characters) and only happens when an earlier chat matches. The plan's limit is +150 ms. Phone timings were not measured on a phone.
