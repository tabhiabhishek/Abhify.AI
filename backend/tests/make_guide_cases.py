"""8.9: writes tests/data/guide_cases.json from the Python reference (app_guide.match over frontend/app-guide.md).
JS (frontend/app-guide.js) and Android (intel/AppGuide.kt) are checked against the same cases."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import app_guide as g  # noqa: E402

S = g.sections()
assert len(S) >= 18 and all(s["keys"] and s["text"] for s in S)
Q = [("how do I turn on the natural voice?", ["Voice and natural voice"]), ("what is memory in a computer?", []),
     ("routine kaise banaye", ["AI tasks and routines"]), ("where is OCR setting", ["Images"]), ("Tell me a joke", []),
     ("Abhi, can you connect my notes?", []), ("abhi kya karu yaar", []), ("मैं थका हुआ हूँ", []),
     ("how to make backup", ["Backups, storage and updates"]), ("what model am I using in this app", ["Chat and models"]),
     ("what can you do?", ["About Abhify.AI"]), ("How do I set the top 3 priorities on home?", ["Home, Today and top 3"]),
     ("where can I see this week progress and connections", ["Abhi overview, weekly progress and connections"]),
     ("enable online provider groq api key", ["Privacy Center and online providers"]), ("", []),
     ("how do I attach an excel file in chat?", ["Files in Chat"]), ("how to switch to groq for one question", ["Switching models by voice or text"]),
     ("can I interrupt abhi while it is speaking?", ["Interrupting Abhi while it speaks"]), ("how do I set up the vosk wake word", ["Wake word"])]
for q, want in Q:
    got = [s["title"] for s in g.match(q, S)][:1]
    assert got == want[:1], (q, got, want)
out = {"questions": [{"q": q, "want": [s["title"] for s in g.match(q, S)]} for q, _ in Q],
       "block": [{"q": q, "want": g.block(q, S)} for q in ("how to make backup", "Tell me a joke")]}
(HERE / "data" / "guide_cases.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print("guide_cases.json:", {k: len(v) for k, v in out.items()})
