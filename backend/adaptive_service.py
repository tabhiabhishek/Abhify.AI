"""8.8 Adaptive Personal AI, Windows / desktop side (rules in adaptive_core).

* Speed by model: after each local answer, Ollama's own numbers (tokens per second; load + prompt time = time to the first
  token) update a running average per model in <data>/model_speed.json. Numbers only, never content; nothing is sent.
* "Size the context to the model" (preference adaptive_context, off by default): asks Ollama for a 4k / 8k / 16k context
  window, within the model's own limit and the free memory (GPU memory when there is an NVIDIA GPU, else RAM).
* "Pick the best model for each question" (preference adaptive_model, off by default): when the chat is on the default
  model, a quick question may go to the fastest measured model and a detailed one to the largest model that is fast enough
  here. The answer says which model answered and why. A model you pick for a chat is never changed.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any

import adaptive_core as ac
import local_file_service as lfs
import net_tls  # 10.2: one shared TLS context (see net_tls.py)

log = logging.getLogger(__name__)
_lock = threading.RLock()
_ctx: dict[str, int] = {}                 # model -> context window currently asked for (only while adaptive_context is on)
_model_ctx: dict[str, int | None] = {}    # model -> its own context limit (Ollama /api/show), cached for the session


def _file():
    return lfs.data_dir() / "model_speed.json"


def speeds() -> dict[str, dict[str, Any]]:
    with _lock:
        f = _file()
        if not f.is_file():
            return {}
        try:
            return dict(json.loads(f.read_text(encoding="utf-8")).get("models") or {})
        except (OSError, ValueError):
            return {}


def record(model: str | None, tps: float | None, first_s: float | None) -> None:
    if not model or not tps:
        return
    with _lock:
        d = speeds()
        d[model] = {**ac.speed_update(d.get(model), tps, first_s), "at": int(time.time())}
        f = _file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"schema": 1, "models": d}, indent=1), encoding="utf-8")
        tmp.replace(f)


def clear_speeds() -> None:
    with _lock:
        _file().unlink(missing_ok=True)                    # only this app's own speed numbers


def _prefs() -> dict[str, Any]:
    import database as db
    return db.get_prefs()


def settings() -> dict[str, Any]:
    p = _prefs()
    return {"adaptive_model": bool(p.get("adaptive_model", False)), "adaptive_context": bool(p.get("adaptive_context", False))}


async def _installed() -> list[dict[str, Any]]:
    import system_service
    info = await system_service.chat_models()
    return [{"name": m["name"], "params_b": ac.params_b(m.get("parameter_size")), "default": m.get("default")} for m in info.get("models", [])
            if m.get("where", "this_pc") == "this_pc"]                 # 10.4.0-dev.2 (H2): never routes to a remote/cloud model


async def pick(message: str, focus: str | None) -> dict[str, Any] | None:
    """The model for this question when adaptive_model is on, or None (the default model answers as before)."""
    if not settings()["adaptive_model"]:
        return None
    try:
        models = await _installed()
    except Exception:                                    # Ollama not reachable: the normal path reports it
        return None
    default = next((m["name"] for m in models if m.get("default")), None)
    if not default or len(models) < 2:
        return None
    r = ac.adaptive_pick(message, None if focus in (None, "auto") else focus, default, models, speeds())
    return r if r["model"] != default else ({**r, "model": None} if r.get("reason") else None)


async def _model_limit(model: str) -> int | None:
    if model in _model_ctx:
        return _model_ctx[model]
    import httpx
    from config import get_settings
    limit = None
    try:
        async with httpx.AsyncClient(verify=net_tls.context(), timeout=5) as client:
            info = (await client.post(f"{get_settings().ollama_base_url}/api/show", json={"model": model})).json().get("model_info") or {}
        limit = next((int(v) for k, v in info.items() if k.endswith(".context_length") and isinstance(v, (int, float))), None)
    except Exception:
        pass
    if limit is not None:                                  # a failed lookup is tried again next time
        _model_ctx[model] = limit
    return limit


def _loaded_gb(model: str) -> tuple[float, float]:
    """(GB in GPU memory, GB in total) that Ollama holds for [model] right now (/api/ps); (0, 0) when not loaded."""
    import httpx
    from config import get_settings
    try:
        ps = httpx.get(f"{get_settings().ollama_base_url}/api/ps", timeout=3).json().get("models", [])
    except Exception:
        return 0.0, 0.0
    for m in ps:
        if m.get("name") == model or m.get("model") == model:
            return (m.get("size_vram") or 0) / 1024 ** 3, (m.get("size") or 0) / 1024 ** 3
    return 0.0, 0.0


def _free_gb(model: str) -> float:
    """Memory free for [model] as if it were not loaded: free now + what it already holds. Without this, a warm model
    would count twice and the size would flip between answers (each flip reloads the model)."""
    import system_service
    vram, total = _loaded_gb(model)
    gpus = system_service._gpu_usage()
    if gpus:
        return max(g["vram_total_gb"] - g["vram_used_gb"] for g in gpus) + vram
    import psutil
    return psutil.virtual_memory().available / 1024 ** 3 + (total - vram)


async def prepare_context(model: str) -> int | None:
    """Sets the context window for [model] before an answer (adaptive_context on), or clears it (off). When it changes,
    the cached model clients are rebuilt so the new size applies to this answer."""
    import asyncio
    want = None
    if settings()["adaptive_context"]:
        try:
            models = await _installed()
            params = next((m["params_b"] for m in models if m["name"] == model), None)
            free = await asyncio.to_thread(_free_gb, model)
            want = ac.context_for(await _model_limit(model), params, free)
        except Exception:
            want = None
    with _lock:
        if _ctx.get(model) != want:
            if want is None:
                _ctx.pop(model, None)
            else:
                _ctx[model] = want
            reset_clients()
    return want


def ctx_hint(model: str | None) -> int | None:
    return _ctx.get(model or "") if model else None


def reset_clients() -> None:
    import agent
    for fn in (agent.get_llm, agent.get_agent, agent._live_agent, agent._project_agent, agent._mode_agent):
        fn.cache_clear()
