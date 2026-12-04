"""8.8 Adaptive Personal AI: pure rules (no I/O), checked against backend/tests/data/adaptive_cases.json.

* speed_update: a model's local speed record (tokens per second, seconds to the first token) as a running average over its
  last MAX_SAMPLES answers on this device. Same rule as Android SpeedStats.update.
* context_for: the context window to ask for when "Size the context to the model" is on: the largest of 4k / 8k / 16k that
  the model supports and that fits the free memory with a margin; never more than the model's own limit.
* adaptive_pick: with "Pick the best model for each question" on and the chat on its default model, a quick question goes
  to the fastest measured model and a deep one (coding, research, planning, a long question) to the largest measured model
  that is still fast enough here. Only models with a speed measured on this device are chosen (speeds are never guessed);
  otherwise the default model answers. Off by default.
"""
from __future__ import annotations

import re
from typing import Any

MAX_SAMPLES = 50
MIN_SAMPLES = 2            # a model needs this many measured answers before the adaptive choice uses it
MIN_DEEP_TPS = 5.0         # a "deep" model must still write at least this many tokens per second here
CONTEXTS = (4096, 8192, 16384)
DEEP_FOCUS = {"coding", "deep", "research", "planning"}
_CODE = re.compile(r"```|\b(?:def|class|function|import|SELECT|stack trace|traceback|error:|exception)\b", re.I)


def speed_update(entry: dict[str, Any] | None, tps: float | None, first_s: float | None) -> dict[str, Any]:
    e = dict(entry or {"answers": 0, "tps": None, "first_s": None})
    if not tps or tps <= 0:
        return e
    n = min(int(e.get("answers") or 0) + 1, MAX_SAMPLES)
    e["tps"] = round(tps if e.get("tps") is None else e["tps"] + (tps - e["tps"]) / n, 2)
    if first_s is not None and first_s >= 0:
        e["first_s"] = round(first_s if e.get("first_s") is None else e["first_s"] + (first_s - e["first_s"]) / n, 3)
    e["answers"] = int(e.get("answers") or 0) + 1
    return e


def context_for(model_ctx: int | None, params_b: float | None, free_gb: float | None) -> int:
    """free_gb: memory free for this model (with the model itself unloaded). 4096 unless more fits: 8192 needs about 1 GB and 16384 about 3 GB free beyond the model's own weights (~0.6 GB per
    billion parameters at 4-bit). Never above the model's own limit."""
    limit = int(model_ctx or 4096)
    need_model = 0.6 * float(params_b or 7.0)
    spare = (free_gb or 0.0) - need_model
    best = 4096
    for ctx, extra in ((8192, 1.0), (16384, 3.0)):
        if ctx <= limit and spare >= extra:
            best = ctx
    return min(best, limit)


def question_kind(text: str, focus: str | None = None) -> str:
    t = str(text or "").strip()
    words = len(t.split())
    if (focus or "") in DEEP_FOCUS or words > 60 or _CODE.search(t):
        return "deep"
    if words <= 12 and "\n" not in t:
        return "quick"
    return "normal"


def adaptive_pick(text: str, focus: str | None, default: str, models: list[dict[str, Any]], speed: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """{model, kind, reason}. models: [{name, params_b}] (installed chat models). speed: name -> speed_update record."""
    kind = question_kind(text, focus)
    measured = [m for m in models if (speed.get(m["name"]) or {}).get("answers", 0) >= MIN_SAMPLES and (speed[m["name"]].get("tps") or 0) > 0]
    keep = {"model": default, "kind": kind}
    if kind == "normal" or len(models) < 2:
        return {**keep, "reason": None}
    if not measured:
        return {**keep, "reason": "No speeds measured yet on this computer, so the default model answered."}
    tps = {m["name"]: speed[m["name"]]["tps"] for m in measured}
    if kind == "quick":
        best = sorted(measured, key=lambda m: (-tps[m["name"]], m["name"]))[0]["name"]
        if best == default:
            return {**keep, "reason": None}
        return {"model": best, "kind": kind, "reason": f"Quick question: {best} is the fastest model measured here ({tps[best]:g} tokens/s)."}
    ok = [m for m in measured if tps[m["name"]] >= MIN_DEEP_TPS]
    if not ok:
        return {**keep, "reason": None}
    best = sorted(ok, key=lambda m: (-(m.get("params_b") or 0.0), -tps[m["name"]], m["name"]))[0]["name"]
    if best == default:
        return {**keep, "reason": None}
    return {"model": best, "kind": kind, "reason": f"Detailed question: {best} is the largest model that is fast enough here ({tps[best]:g} tokens/s)."}


def params_b(size: str | None) -> float | None:
    """Ollama's parameter_size ("7.6B", "494.03M") in billions."""
    m = re.match(r"^\s*([\d.]+)\s*([BMK])", str(size or ""), re.I)
    if not m:
        return None
    v = float(m.group(1))
    return round(v * {"B": 1.0, "M": 0.001, "K": 0.000001}[m.group(2).upper()], 3)
