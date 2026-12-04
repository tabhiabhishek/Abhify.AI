"""8.11: writes tests/data/switch_cases.json from the Python reference (model_switch.parse_provider). Android ModelSwitchIntent.parseRoute is checked against it."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import model_switch as ms  # noqa: E402

QS = ["Switch to Groq", "switch to groq and explain decorators", "Use Gemini for this question: what is RAG?", "Back to my local model",
      "go back to my default model", "switch back to my local model", "Use the fastest model", "use the best model on this device",
      "Use OpenRouter for this conversation", "Switch to Claude", "use openai for this question: hi", "use groq for the next question",
      "Abhi, switch to groq please", "hey abhi can you switch to gemini", "switch to dark mode", "use the fastest route to work", "switch to llama3.2",
      "use your judgement", "I use Groq at work", "please use the local model", "switch to chat gpt for this question - write a haiku",
      "change to openrouter then summarise the news", "back to groq", ""]
out = {"cases": [{"q": q, "want": ms.parse_provider(q)} for q in QS]}
(HERE / "data" / "switch_cases.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print("switch_cases.json:", len(QS), "matched:", sum(1 for c in out["cases"] if c["want"]))
