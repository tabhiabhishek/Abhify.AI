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
    tp = task_pick(text, focus, default, models, speed)                    # 9.1: a language/coding/reasoning strength first
    if tp:
        return tp
    kind = question_kind(text, focus)
    measured =[m for m in models if (speed.get(m["name"]) or {}).get("answers", 0) >= MIN_SAMPLES and (speed[m["name"]].get("tps") or 0) > 0]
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


# ---------------------------------------------------------------------------- 9.1 task categories (same rules as Android TaskRouter)
TASKS = {  # name -> (label, publisher-stated strength the task wants, or None)
    "GENERAL": ("General conversation", None), "REASONING": ("Reasoning", "reasoning"), "CODING": ("Coding", "coding"),
    "DOCUMENT": ("Document analysis", None), "SUMMARY": ("Summarization", None), "RESEARCH": ("Research", None),
    "MULTILINGUAL": ("Hindi and other languages", "multilingual"), "TRANSLATION": ("Translation", "multilingual"),
    "SPEECH": ("Speech", None), "IMAGE": ("Image", "vision"),
}
HINGLISH = frozenset({"hai", "hain", "kya", "kaise", "kaisa", "kyun", "kyon", "nahi", "nahin", "mujhe", "mera", "meri", "aap", "tum",
                      "batao", "bataiye", "samjhao", "karo", "kariye", "kar", "mein", "ka", "ki", "ko", "se", "aur", "bhi", "yeh", "woh", "kab", "kahan"})
_TRANSLATE = re.compile(r"\b(translate|translation|in (hindi|english|marathi|tamil|telugu|bengali|gujarati|kannada|punjabi|urdu|french|spanish|german)\b)|अनुवाद", re.I)
_SUMMARY = re.compile(r"\b(summari[sz]e|summary|tl;?dr|key points|in short|brief(ly)?)\b|सारांश", re.I)
_TCODE = re.compile(r"```|\b(code|function|bug|error|exception|stack ?trace|compile|python|kotlin|java|javascript|sql|regex|api|class|debug)\b", re.I)
_REASON = re.compile(r"\b(why|prove|step by step|reason|logic|compare|calculate|solve|equation|maths?|puzzle|derive|which is better)\b", re.I)
_RESEARCH = re.compile(r"\b(latest|news|current affairs|research|sources?|recent)\b", re.I)
# Publisher-stated strengths by model family name (the same as the Model Hub's labels in app.js HUB_TRAITS)
_TRAITS = (("coder", "coding"), ("deepseek-r1", "reasoning"), ("phi4", "reasoning"), ("phi-4", "reasoning"), ("qwen", "multilingual"),
           ("gemma", "multilingual"), ("llava", "vision"), ("vision", "vision"), ("qwen2.5vl", "vision"), ("moondream", "vision"))  # 9.9: + the image models


def devanagari(text: str) -> float:
    letters = [c for c in str(text or "") if c.isalpha()]
    return sum(1 for c in letters if "ऀ" <= c <= "ॿ") / len(letters) if letters else 0.0


def task_category(text: str, focus: str | None = None, attachment: str | None = None) -> str:
    """The kind of request (a TASKS key). Same order and rules as Android TaskRouter.classify."""
    t = str(text or "").strip()
    f = (focus or "").upper()
    if attachment == "image":
        return "IMAGE"
    if attachment == "document":
        return "SUMMARY" if _SUMMARY.search(t) else "DOCUMENT"
    if _TRANSLATE.search(t):
        return "TRANSLATION"
    if devanagari(t) >= 0.2 or sum(1 for w in re.split(r"[^a-z]+", t.lower()) if w in HINGLISH) >= 2:
        return "MULTILINGUAL"
    if _SUMMARY.search(t):
        return "SUMMARY"
    if f == "CODING" or _TCODE.search(t):
        return "CODING"
    if f == "RESEARCH" or _RESEARCH.search(t):
        return "RESEARCH"
    if f == "DEEP" or _REASON.search(t):
        return "REASONING"
    return "GENERAL"


def model_traits(name: str) -> list[str]:
    n = str(name or "").lower()
    return sorted({t for k, t in _TRAITS if k in n})


def task_pick(text: str, focus: str | None, default: str, models: list[dict[str, Any]], speed: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """9.1: a measured, fast-enough installed model with the strength this task needs, when the default lacks it; else None."""
    task = task_category(text, focus)
    label, want = TASKS[task]
    if not want or want in model_traits(default) or len(models) < 2:
        return None
    ok = [m["name"] for m in models if m["name"] != default and want in model_traits(m["name"])
          and (speed.get(m["name"]) or {}).get("answers", 0) >= MIN_SAMPLES and (speed[m["name"]].get("tps") or 0) >= MIN_DEEP_TPS]
    if not ok:
        return None
    best = sorted(ok, key=lambda n: (-speed[n]["tps"], n))[0]
    return {"model": best, "kind": question_kind(text, focus), "task": task,
            "reason": f"{label}: {best} is stronger at this ({want}, according to its publisher; {speed[best]['tps']:g} tokens/s here)."}


def params_b(size: str | None) -> float | None:
    """Ollama's parameter_size ("7.6B", "494.03M") in billions."""
    m = re.match(r"^\s*([\d.]+)\s*([BMK])", str(size or ""), re.I)
    if not m:
        return None
    v = float(m.group(1))
    return round(v * {"B": 1.0, "M": 0.001, "K": 0.000001}[m.group(2).upper()], 3)
