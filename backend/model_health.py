"""model_health.py: 9.6 dev.4 (owner decision D4): the last model that answered on this computer, and models that failed to
load, so a failure can offer the model that worked last time (one tap in the chat; nothing switches by itself).

Stored in config/model_health.json (model names, times and a short reason class only: never a prompt or an answer). Only
failures of the model itself count ("Ollama isn't running" is not the model's fault and records nothing). Cloud models
(names starting with "@") are never recorded here.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any

_lock = threading.RLock()
_LOAD_FAIL = ("llama runner", "runner process", "failed to load", "out of memory", "requires more system memory",
              "unable to load", "error loading model", "cudamalloc", "insufficient memory", "not enough memory")


def _path():
    import local_file_service as lfs
    return lfs.config_dir() / "model_health.json"


def _load() -> dict[str, Any]:
    try:
        d = json.loads(_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d: dict[str, Any]) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    tmp.replace(p)


def is_load_failure(e: BaseException | str) -> bool:
    """A failure of the model itself (memory, a crashed runner, a damaged file), not of the connection to Ollama."""
    low = (e if isinstance(e, str) else f"{type(e).__name__}: {e}").lower()
    if "all connection attempts failed" in low or "connection refused" in low or "connecterror" in low:
        return False
    return any(k in low for k in _LOAD_FAIL)


def record_ok(model: str | None) -> None:
    if not model or model.startswith("@"):
        return
    with _lock:
        d = _load()
        if (d.get("last_good") or {}).get("model") == model and model not in (d.get("failed") or {}):
            return                                                    # nothing changed: no write on every answer
        d["last_good"] = {"model": model, "at": int(time.time())}
        (d.get("failed") or {}).pop(model, None)
        _save(d)


def record_failure(model: str | None, e: BaseException | str) -> bool:
    """Remembers that [model] failed to load (when it was the model's fault). True when it was recorded."""
    if not model or model.startswith("@") or not is_load_failure(e):
        return False
    with _lock:
        d = _load()
        f = d.setdefault("failed", {})
        cur = f.get(model) or {}
        f[model] = {"at": int(time.time()), "count": int(cur.get("count", 0)) + 1}
        _save(d)
    return True


def state() -> dict[str, Any]:
    d = _load()
    return {"last_good": d.get("last_good"), "failed": d.get("failed") or {}}


def offer(failed_model: str | None, installed: list[str] | None = None) -> str | None:
    """The model that worked last time, when it isn't the one that just failed (and, when known, is still installed)."""
    good = (_load().get("last_good") or {}).get("model")
    if not good or good == failed_model:
        return None
    if installed is not None and good not in installed:
        return None
    return good


def offer_text(failed_model: str | None, installed: list[str] | None = None) -> str:
    good = offer(failed_model, installed)
    return f" {good} worked last time on this computer: choose it in the model menu (or tap the button below)." if good else ""
