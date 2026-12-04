"""8.8: writes tests/data/adaptive_cases.json from the Python reference (adaptive_core), after hand-checked asserts.
Android SpeedStats is checked against the same speed cases."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import adaptive_core as ad  # noqa: E402

# ---- speed: running average over the last 50 answers (hand-checked)
e = ad.speed_update(None, 20.0, 0.5)
assert e == {"answers": 1, "tps": 20.0, "first_s": 0.5}
e = ad.speed_update(e, 10.0, 1.5)
assert e == {"answers": 2, "tps": 15.0, "first_s": 1.0}
assert ad.speed_update(e, None, 1.0) == e and ad.speed_update(e, 0, None) == e      # no speed reported: unchanged
e3 = ad.speed_update(e, 30.0, None)
assert e3 == {"answers": 3, "tps": 20.0, "first_s": 1.0}
big = {"answers": 80, "tps": 10.0, "first_s": 1.0}
assert ad.speed_update(big, 60.0, 1.0) == {"answers": 81, "tps": 11.0, "first_s": 1.0}   # weight 1/50 once past 50 answers
SPEED = [(None, 20.0, 0.5), ({"answers": 1, "tps": 20.0, "first_s": 0.5}, 10.0, 1.5), (e, None, 1.0), (e, 30.0, None), (big, 60.0, 1.0), (None, 12.345, None)]

# ---- context (hand-checked)
assert ad.context_for(32768, 7.0, 4.0) == 4096          # 4.2 GB for the model: no spare
assert ad.context_for(32768, 7.0, 6.0) == 8192          # 1.8 GB spare
assert ad.context_for(32768, 7.0, 9.0) == 16384         # 4.8 GB spare
assert ad.context_for(8192, 1.5, 32.0) == 8192          # the model's own limit
assert ad.context_for(2048, 0.5, 32.0) == 2048          # a small-context model stays at its limit
assert ad.context_for(None, None, None) == 4096

# ---- adaptive choice (hand-checked)
M = [{"name": "qwen2.5:14b", "params_b": 14.8}, {"name": "qwen2.5:7b", "params_b": 7.6}, {"name": "qwen2.5:1.5b", "params_b": 1.5}]
S = {"qwen2.5:14b": {"answers": 5, "tps": 9.0}, "qwen2.5:7b": {"answers": 9, "tps": 22.0}, "qwen2.5:1.5b": {"answers": 3, "tps": 61.5}}
assert ad.question_kind("what time is it in Tokyo?") == "quick"
assert ad.question_kind("fix this:\n```py\nx=1\n```") == "deep" and ad.question_kind("hi", "coding") == "deep"
assert ad.question_kind("Tell me about the history of the Roman empire and why it fell over the centuries please") == "normal"
q = ad.adaptive_pick("what time is it in Tokyo?", None, "qwen2.5:7b", M, S)
assert q["model"] == "qwen2.5:1.5b" and q["reason"].startswith("Quick question: qwen2.5:1.5b") and "61.5" in q["reason"]
d = ad.adaptive_pick("explain this traceback", None, "qwen2.5:7b", M, S)
assert d["model"] == "qwen2.5:14b" and d["kind"] == "deep"
assert ad.adaptive_pick("explain this traceback", None, "qwen2.5:7b", M, {**S, "qwen2.5:14b": {"answers": 5, "tps": 3.0}})["model"] == "qwen2.5:7b"   # too slow here
assert ad.adaptive_pick("hi", None, "qwen2.5:7b", M, {})["reason"].startswith("No speeds measured")
assert ad.adaptive_pick("hi", None, "qwen2.5:7b", M, {"qwen2.5:1.5b": {"answers": 1, "tps": 80.0}})["model"] == "qwen2.5:7b"   # 1 answer is not enough
assert ad.adaptive_pick("hi", None, "qwen2.5:7b", M[1:2], S) == {"model": "qwen2.5:7b", "kind": "quick", "reason": None}      # one model
assert ad.params_b("7.6B") == 7.6 and ad.params_b("494.03M") == 0.494 and ad.params_b(None) is None
PICKS = [("what time is it in Tokyo?", None, "qwen2.5:7b", S), ("explain this traceback", None, "qwen2.5:7b", S), ("hi", "coding", "qwen2.5:14b", S),
         ("Tell me about the history of the Roman empire and why it fell over the centuries please", None, "qwen2.5:7b", S), ("hi", None, "qwen2.5:7b", {}),
         ("hi", None, "qwen2.5:1.5b", S)]

out = {"speed": [{"entry": a, "tps": b, "first_s": c, "want": ad.speed_update(a, b, c)} for a, b, c in SPEED],
       "context": [{"model_ctx": a, "params_b": b, "free_gb": c, "want": ad.context_for(a, b, c)} for a, b, c in
                   ((32768, 7.0, 4.0), (32768, 7.0, 6.0), (32768, 7.0, 9.0), (8192, 1.5, 32.0), (2048, 0.5, 32.0), (None, None, None))],
       "pick": [{"text": t, "focus": f, "default": dft, "models": M, "speed": sp, "want": ad.adaptive_pick(t, f, dft, M, sp)} for t, f, dft, sp in PICKS]}
(HERE / "data" / "adaptive_cases.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
print("adaptive_cases.json:", {k: len(v) for k, v in out.items()})
