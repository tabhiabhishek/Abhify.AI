# Abhify.AI 8.0.0: model and tool reliability (stabilization cycle)

| Item | Value |
|---|---|
| Date | 2026-12-01 |
| Version | No version change |
| Downloads | No models downloaded |
| Catalog | No catalog change |
| Detailed reports from the previous cycle (still valid) | `ABHIFY_8_0_MODEL_SWITCHING_BUG_REPORT.md`, `ABHIFY_8_0_COMMAND_EXECUTION_BUG_REPORT.md`, `ABHIFY_8_0_MODEL_COMPATIBILITY_REPORT.md` |

## 1. Model lifecycle: selection → persistence → router → runtime → answer → label

| Step | Windows | Android | Web |
|---|---|---|---|
| Selection | Chat model picker (per conversation), Settings default | Model chip / AI models / AI Providers | Settings → Where the AI runs (one on-device model) |
| Persistence | `conversations.model` + browser `threadModels`; default in preferences | `state.json` active model, `ai_mode`, `online_target` | Browser storage |
| Router | `_chat_model()`: message model > stored > default; a missing model returns 400 | `RoutePolicy.plan` (Device / Online / Auto) | The loaded engine |
| Runtime | `ChatOllama(model=…)`, previous model released | `ensureModel` compares the loaded file before every answer | WebLLM |
| Label | `served_by` from Ollama's own response | `Source` of the route that answered | Model name of the loaded engine |
| Verified | **Real UI:** llama3.2 → qwen2.5 → llama3.2, every tag correct. **This cycle:** "llama3.2:latest · 35.4 tok/s" after picking llama3.2 while the default is qwen2.5 | JVM tests | Harness |
| Silent fallback? | **No.** An explicit model that is missing returns 400. A removed stored model falls back to the default with a notice | Auto fallbacks show a notice. Auto now tries the selected provider first (fixed) | — |

**Platform independence of model settings:** each platform stores its choice in its own place, so none can affect another.

## 2. Home model recommendation

**Behaviour:**
- Only verified catalog models that fit comfortably, aren't installed and are better than the current one.
- Dismiss and Remind me later (7 days) are respected.
- It never downloads or switches anything by itself.

**This PC (RTX A2000 12 GB, 15.8 GB RAM, 17.9 GB free):** no recommendation, which is correct; qwen2.5:14b would be too tight.

**Tests:**

| Platform | Tests |
|---|---|
| Backend | `test_model_recommendation_only_for_verified_comfortable_upgrades` (positive case on a simulated 24 GB GPU; disk, GPU, Ollama-down and unknown-model cases) |
| Android | `upgradeRecommendationIsDeviceSpecificAndConservative` (7 cases) |
| Web | 5 visibility checks |

## 3. Command and tool path

user words → phrase / plan / suggestion detection → permission (`actions.propose.local`, + `actions.suggest.local` for AI suggestions) → the action type's switch → strict validation → **preview** → **Do it** (permission checked again) → the feature's own code → log (no content) → result / Undo.

| Check | Result | Evidence |
|---|---|---|
| A model-written "Task created" when no tool ran | Honest note appended (all platforms) | T + real llama3.2 through the UI |
| An unsupported command | The chat answers; if it claims success, the note explains nothing ran and how to use Abhi actions | T |
| Permission denied | Nothing proposed or executed; revoking before Do it returns 403 | T (`test_intel_78`, `Intel80Test`) |
| Invalid arguments (impossible date, bad time, title not from the user's words, unknown type) | Rejected; no proposal | Shared cases (Python = JS = Kotlin) |
| Tool failure (for example memory turned off) | Logged as "failed"; error shown, no success message | T |
| Small local models and tool calling | Not assumed. Chat has no app tools; actions use deterministic phrases or strict validation of one JSON suggestion | Design + T |
| Real local model suggestion | Correct event proposal; 22.7 s cold, 3.1 s warm | E (previous cycle) |

## 4. Not changed (approval required)

1. Letting the chat model call app tools directly. This changes the architecture and the permissions.
2. Default assistant name "Abhify" → "Abhi". Also, the default **user** name is "Abhi" (`database.DEFAULT_PREFS`, since 7.2.1), which collides with the assistant's product identity. Changing either default changes existing behaviour.
