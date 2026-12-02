# Abhify.AI 8.0: model switching investigation

| Item | Value |
|---|---|
| Date | 2026-11-27 |
| Workspace | 8.0.0 (uncommitted), `release/7.0.0` @ `f833603` |
| Version | No version change |
| Report | "Sometimes changing the selected model doesn't take effect" |

## 1. Summary

| Platform | Finding | Fixed |
|---|---|---|
| **Windows** | Not reproduced. In 9 backend scenarios and 3 real-UI switches, the model Ollama reported matched the selection every time | Nothing to fix |
| **Android** | Real routing defects found: mainly Auto mode ignoring the provider you selected, and labels that showed saved settings instead of who would answer | Yes |
| **Web** | No defect found by code review | — |

**Windows.** The selection is sent with every message. The backend checks it against Ollama. The model shown on each answer comes from Ollama's own response (`served_by`), not from the saved preference.

**Web.** The app has one on-device model at a time, chosen in Settings → Where the AI runs; there is no per-chat picker. The answer always comes from that loaded engine.

## 2. Windows: request path (traced and reproduced)

1. **Picker:** `pickChatModel()` (`frontend/app.js`). It checks the model is installed and asks for cloud consent if needed. For an existing chat it calls `PUT /models/conversation/{id}`, which rejects a model Ollama doesn't have and keeps the previous one (`main.set_conversation_model`). Then it calls `setThreadModel()`.
2. **Remembered per conversation:** in the browser (`LS.threadModels`) and in the database (`conversations.model`).
3. **Each message:** carries `model` (`sendChat` → `body.model = state.chatModel`). `_chat_model()` decides the model for the turn, in this order:
   1. the explicit model sent with the message;
   2. the model stored for the conversation;
   3. the default.

   An explicit model that isn't installed returns HTTP 400. A stored model that was removed falls back to the default, with a notice.
4. **Inference:** `run_agent(..., model=model)` → `agent.get_llm(model=…)` → `ChatOllama(model=…)`. `note_chat_model` releases the previous model from Ollama.
5. **Answer label:** `served_by` is read from Ollama's `response_metadata.model`, and shown as the tag "model · tok/s".

**Reproduction** (`scratchpad/repro_model_switch.py`, isolated data, real Ollama, installed llama3.2 and qwen2.5):

| # | Action | Ollama reported |
|---|---|---|
| 1 | Picker llama3.2 | llama3.2:latest ✓ |
| 2 | Picker qwen2.5, same conversation | qwen2.5:latest ✓ |
| 3 | No model sent (stored) | qwen2.5:latest ✓ |
| 4 | `PUT` llama3.2, next answer | llama3.2:latest ✓ |
| 5 | Typed "switch the model to qwen2.5" | app answer + next answer qwen2.5:latest ✓ |
| 7 | Model not installed | HTTP 400, plain message, nothing swapped ✓ |
| 8–9 | Streamed answer, then no model sent | llama3.2:latest ✓ |

**Through the real UI** (`scratchpad/e2e_ui80.py`): picking llama3.2, then qwen2.5, then llama3.2 again gave answer tags "llama3.2:latest · 151 tok/s", "qwen2.5 · 25.6 tok/s" and "llama3.2:latest · 142.2 tok/s".

**Possible user-visible cause on Windows (not a defect).** Picking the model that is also the default stores "follow the default" (`null`). If the default is changed later in Settings, that conversation follows the new default. This is documented in the picker ("This conversation follows the default").

## 3. Android: findings

A read-only trace with file and line references found **no case where the old on-phone model keeps answering**. `ensureModel` compares the loaded file path before every answer, and loads are serialized. The defects are in routing and labels:

| # | Defect | Effect | Status |
|---|---|---|---|
| A1 | Auto mode used the first ready provider in priority order and ignored the provider selected in the picker / AI Providers. The picker's own text promises "Your selected online provider when available" | Choosing Groq while in Auto still got Gemini answers | **Fixed** (`ai/HybridAi.kt` RoutePolicy AUTO: the selected ready provider goes first) |
| A2 | The Auto chip showed just "Auto" | You couldn't see who would answer | **Fixed** (`ModelChoices.chipLabel`: "Auto · Groq", "Auto · <phone model>", or "Auto" when nothing is ready) |
| A3 | Changing a provider's model didn't refresh the chip | A stale label | **Fixed** (`setProviderModel` bumps `modelRev`) |
| A4 | The provider radio in AI Providers changes the Online target, not the mode | In Device mode, picking a provider there doesn't switch to online | By design (the screen says "Online mode uses exactly one"). With A1, Auto now honours it |
| A5 | A synced `ai_mode` updates the preference but not the live state until a restart | Possible "reverts after restart" | Not changed: legacy server sync is hidden/off. Documented |
| A6 | Continue on an older partial answer uses the current model under the old label | Mixed label | Not changed (rare). Documented |
| A7 | Two quick picks clear the spinner early | Cosmetic only | Not changed |

## 4. Correct behaviour after the fixes

- **Windows (unchanged, verified):** validated, saved per conversation, used for the next request, and shown from Ollama's own response. A failure keeps the previous model and says so.
- **Android:**
  - **Device** loads the selected GGUF before answering, or shows an error.
  - **Online** uses exactly the selected provider.
  - **Auto** uses the selected provider first, then (only with "Try other providers") the others, then the phone. Every fallback shows a notice.

## 5. Tests

**Android `ModelSwitch80Test` (5 tests):**
- Auto tries the selected provider first, both with and without fallback.
- Without a selection, priority order applies.
- Device and Online routing are unchanged.
- The Auto chip names who answers first.
- Changing a provider's model refreshes the chip.
- The model-upgrade rule is checked as well.

**Updated expectation:** `ModelPickerTest.emptyAndUnselectedStatesAreHonest` now expects "Auto · Qwen2.5 1.5B Instruct", plus the new "nothing ready → Auto" case.

**Windows:**
- Existing model-switching tests (`test_model_switching.py`) pass.
- Reproduction script results are in section 2.
- The real-UI E2E is in `ABHIFY_8_0_REGRESSION_TEST_REPORT.md`.
