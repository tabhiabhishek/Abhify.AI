"""
memory_saver.py: 8.13 (owner: "when the application is open it loads the model; otherwise free up the memory").

Each open Abhify.AI window on this computer tells the backend it is there (POST /system/presence every minute, and once more
when it closes). While a window is visible the chat model is kept ready (refreshed in Ollama every few minutes, so the first
answer never waits for a load). When no window is left (closed, or silent for 3 minutes, e.g. the browser was killed), the
models this app loaded are released: the chat model in Ollama (keep_alive 0) and the Whisper speech model in this process.
Nothing is deleted from disk and no setting changes; the next window warms them again. Models of other apps are never touched
(only the app's own chat model is released; the embedding model, used by the knowledge watcher, stays as Ollama decides).
"""
from __future__ import annotations

import asyncio
import logging
import time
import net_tls  # 10.2: one shared TLS context (see net_tls.py)

log = logging.getLogger(__name__)

STALE_S = 180.0          # a window that hasn't spoken for this long is gone
CLOSED_GRACE_S = 20.0    # after the last window closed (a reload comes back within this)
KEEP_EVERY_S = 240.0     # Ollama keeps a model 5 min after use: refresh before that while a window is visible

_windows: dict[str, float] = {}
_state = {"empty_since": None, "released": True, "last_keep": 0.0, "releases": 0}


def seen(wid: str, state: str, now: float | None = None) -> None:
    """A window reported 'open' | 'visible' | 'hidden' | 'closed'. Pure bookkeeping (tested)."""
    now = time.monotonic() if now is None else now
    wid = (wid or "?")[:64]
    if state == "closed":
        _windows.pop(wid, None)
    else:
        _windows[wid] = now
        _state["released"] = False
    if not live(now):
        _state["empty_since"] = _state["empty_since"] or now
    else:
        _state["empty_since"] = None


def live(now: float | None = None) -> list[str]:
    now = time.monotonic() if now is None else now
    return [w for w, t in _windows.items() if now - t < STALE_S]


def should_release(now: float | None = None) -> bool:
    """True when no window is left and the models weren't released yet. Pure (tested)."""
    now = time.monotonic() if now is None else now
    if _state["released"] or live(now):
        return False
    since = _state["empty_since"]
    if since is None:                       # every window went silent without saying goodbye
        return bool(_windows)
    return now - since >= CLOSED_GRACE_S


def should_keep(visible: bool, now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    return visible and now - _state["last_keep"] >= KEEP_EVERY_S


async def keep_ready(model: str | None) -> None:
    """A visible window: the chat model stays loaded (an empty request; nothing is generated)."""
    import system_service as system
    _state["last_keep"] = time.monotonic()
    try:
        name = await system.resolve_chat_model(model) if model else system.active_models()["llm"]
        await system.preload_model(name)
    except Exception as e:  # noqa: BLE001 - best effort (Ollama down, model removed)
        log.info("keep-ready skipped: %s", type(e).__name__)


async def release() -> dict:
    """Frees the memory of the models this app loaded. Best effort; returns what was released."""
    import httpx
    import system_service as system
    import transcribe
    from config import get_settings
    _state["released"] = True
    _state["releases"] += 1
    out = {"ollama": [], "whisper": transcribe.unload()}
    mine = {m for m in (system._last_chat_model, system.active_models()["llm"]) if m}
    url = get_settings().ollama_base_url
    try:
        async with httpx.AsyncClient(verify=net_tls.context(), timeout=5) as client:
            loaded = [m.get("name", "") for m in (await client.get(f"{url}/api/ps")).json().get("models", [])]
            for name in loaded:
                if any(system.model_installed(m, [name]) for m in mine):
                    await client.post(f"{url}/api/generate", json={"model": name, "keep_alive": 0})
                    out["ollama"].append(name)
    except Exception as e:  # noqa: BLE001 - Ollama frees it on its own after 5 minutes anyway
        log.info("release: Ollama not reached (%s)", type(e).__name__)
    log.info("No Abhify.AI window open: released %s", out)
    return out


async def watch(stop: asyncio.Event) -> None:
    """Background check every 10 s (started with the app)."""
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=10)
        except asyncio.TimeoutError:
            pass
        if not stop.is_set() and should_release():
            try:
                await release()
            except Exception as e:  # noqa: BLE001 - never stops the app
                log.warning("memory release failed: %s", type(e).__name__)


def status() -> dict:
    return {"windows": len(live()), "released": _state["released"], "releases": _state["releases"]}
