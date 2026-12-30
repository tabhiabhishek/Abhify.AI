"""10.3 P8: which installed model suits each kind of task on THIS computer, and why. Pure rules (advise) plus a small
reader (current). Recommendations only: nothing is switched or downloaded here; the user taps "Use" (an existing,
explicit model choice) or ignores it. Models not installed are named as text with their download size, never fetched.

Strength data is what the publishers state (the same family labels the Model Hub shows, adaptive_core._TRAITS), plus
Meta's model cards listing Hindi for Llama 3.1/3.2. Speeds are only ever ones measured on this computer.
"""
from __future__ import annotations

import re
from typing import Any

TASKS = (("conversation", "General conversation"), ("reasoning", "Reasoning"), ("coding", "Coding"),
         ("documents", "Document understanding"), ("summarization", "Summarization"), ("research", "Research assistance"),
         ("hindi", "Hindi & Hinglish"), ("translation", "Translation"))
HEADROOM_GB = 2.0            # left for Windows and the app when a model runs on the CPU
SLOW_TPS = 3.0
GOOD_TPS = 10.0
_NOT_CHAT = re.compile(r"embed|nomic|bge|minilm|llava|vision|moondream|whisper", re.I)


def traits(name: str) -> set[str]:
    n = name.lower()
    t: set[str] = set()
    if "coder" in n or "codellama" in n or "starcoder" in n:
        t.add("coding")
    if "deepseek-r1" in n or "phi4" in n or "phi-4" in n or "qwq" in n:
        t.add("reasoning")
    if re.search(r"llama3\.[123]", n):
        t.add("hindi")                                          # Meta lists Hindi among Llama 3.1/3.2's languages
    if "qwen" in n or "gemma" in n or re.search(r"llama3\.[123]", n):
        t.add("multilingual")
    return t


def params_b(name: str, catalog_params: str | None = None) -> float | None:
    for s in (catalog_params or "", name):
        m = re.search(r"(\d+(?:\.\d+)?)\s*[bB]\b", s.replace(":", " "))
        if m:
            return float(m.group(1))
    return None


def _need_gb(m: dict[str, Any]) -> float | None:
    if m.get("memory_required_gb"):
        return float(m["memory_required_gb"])
    if m.get("size_gb"):
        return round(float(m["size_gb"]) * 1.2 + 0.3, 1)
    p = m.get("params_b")
    return round(0.6 * p + 0.5, 1) if p else None


def _score(task: str, m: dict[str, Any], tps: float | None) -> float:
    t, p = m["traits"], m.get("params_b") or 3.0
    s = 0.0
    if task == "coding":
        s += 6 if "coding" in t else 0
    elif task == "reasoning":
        s += 6 if "reasoning" in t else 0
        s += min(p, 14) / 2
        s -= 3 if "coding" in t else 0
    elif task in ("hindi", "translation"):
        s += 6 if "hindi" in t else 3 if "multilingual" in t else 0
        s += min(p, 14) / 4
        s -= 3 if ("coding" in t or "reasoning" in t) else 0
    elif task in ("documents", "summarization", "research"):
        s += min(p, 14) / 1.5
        s -= 3 if ("coding" in t or "reasoning" in t) else 0
    else:                                                      # conversation: quick and pleasant
        s += min(p, 8) / 3
        s -= 4 if ("coding" in t or "reasoning" in t) else 0
    if tps is not None:
        s += 2 if tps >= GOOD_TPS else (-4 if tps < SLOW_TPS else 0)
        if task == "conversation":
            s += min(tps, 40) / 10
    return s


def _reasons(task: str, m: dict[str, Any], tps: float | None, answers: int, room: float) -> list[str]:
    r = ["installed"] if m.get("installed") else []
    need = m.get("need_gb")
    if need:
        r.append(f"needs about {need:g} GB, fits this computer ({room:g} GB available)")
    if tps is not None:
        r.append(f"{tps:g} tokens/s measured here over {answers} answer{'s' if answers != 1 else ''}" + (" (slow here)" if tps < SLOW_TPS else ""))
    else:
        r.append("speed not measured here yet")
    t = m["traits"]
    if task == "coding" and "coding" in t:
        r.append("a code model")
    if task == "reasoning" and "reasoning" in t:
        r.append("a reasoning model (thinks step by step, slower)")
    if task in ("hindi", "translation"):
        r.append("the publisher lists Hindi" if "hindi" in t else "multilingual (publisher), Hindi quality not stated" if "multilingual" in t
                 else "mainly English: Hindi may be weak")
    if task in ("documents", "summarization", "research") and (m.get("params_b") or 0) >= 7:
        r.append("larger model: better with long texts")
    return r


def advise(installed: list[dict[str, Any]], catalog: list[dict[str, Any]], ram_gb: float | None, vram_gb: float | None,
           speeds: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """installed: [{name, size_gb}] chat models from Ollama; catalog: model_catalog.json "models"; speeds: adaptive_service.
    Returns {"room_gb", "tasks": [{id, label, pick: {name, reasons} | None, also: [names], not_installed: {name, download_gb,
    reason} | None, note}]}. Installed models first; a pick must fit this computer."""
    cat = {c["name"]: c for c in catalog}
    room = round(max(float(vram_gb or 0), float(ram_gb or 0) - HEADROOM_GB), 1)
    have = []
    for m in installed:
        name = m["name"]
        if _NOT_CHAT.search(name):
            continue
        c = cat.get(name) or cat.get(name.replace(":latest", "")) or {}
        x = {"name": name, "installed": True, "size_gb": m.get("size_gb"), "params_b": params_b(name, c.get("parameters")),
             "memory_required_gb": c.get("memory_required_gb"), "traits": traits(name)}
        x["need_gb"] = _need_gb(x)
        have.append(x)
    names = {h["name"] for h in have} | {h["name"].replace(":latest", "") for h in have}
    out = []
    for tid, label in TASKS:
        fits = [h for h in have if not h["need_gb"] or h["need_gb"] <= room]
        ranked = sorted(fits, key=lambda h: (-_score(tid, h, (speeds.get(h["name"]) or {}).get("tps")), h["name"]))
        pick = None
        if ranked:
            h = ranked[0]
            sp = speeds.get(h["name"]) or {}
            pick = {"name": h["name"], "reasons": _reasons(tid, h, sp.get("tps"), int(sp.get("answers") or 0), room)}
        # a better fitting model that is NOT installed: named as text only, with its size
        cands = []
        for c in catalog:
            if c["name"] in names or _NOT_CHAT.search(c["name"]) or float(c.get("memory_required_gb") or 99) > room:
                continue
            x = {"name": c["name"], "params_b": params_b(c["name"], c.get("parameters")), "traits": traits(c["name"])}
            cands.append(x)
        better = sorted(cands, key=lambda x: (-_score(tid, x, None), x["name"]))
        ni = None
        if better and (not ranked or _score(tid, better[0], None) > _score(tid, ranked[0], None) + 1.5):
            b = better[0]
            cb = cat[b["name"]]
            ni = {"name": b["name"], "download_gb": round(float(cb.get("download_bytes") or 0) / 1e9, 1),
                  "reason": cb.get("use") or "suits this task"}
        note = None if pick else ("No installed chat model fits this computer's memory." if have else "No chat model is installed yet.")
        out.append({"id": tid, "label": label, "pick": pick, "also": [h["name"] for h in ranked[1:3]], "not_installed": ni, "note": note})
    return {"room_gb": room, "tasks": out}


async def current() -> dict[str, Any]:
    """The advice for this computer now (installed models, hardware facts from the 10.2 cache, measured speeds)."""
    import json
    from pathlib import Path

    import adaptive_service
    import system_service as system
    st = await system.ollama_status()
    hw = await system.hardware()
    ram = system._ram()
    catalog = json.loads((Path(__file__).parent / "model_catalog.json").read_text(encoding="utf-8"))["models"]
    vram = max((g.get("vram_gb") or 0 for g in hw.get("gpus") or []), default=0)
    res = advise(st.get("models") or [], catalog, ram.get("total_gb"), vram, adaptive_service.speeds())
    res["ollama"] = bool(st.get("reachable"))
    return res
