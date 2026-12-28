"""10.0 dev.1 (approved plan 2.5): a local log of the tools Abhi's chat used for each answer (knowledge search, memory
search or save, web search, ...). Tool names, the time and whether the answer came from an online model only; never the
question, the answer, search words or results. Shown on the Integrations page (dev.4). Kept in logs/, like the firewall log."""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any

log = logging.getLogger("abhify.tools")
MAX = 500
_LOCK = threading.Lock()


def _path():
    import local_file_service as lfs
    return lfs.logs_dir() / "tool_calls.jsonl"


def record(tools: list[str], online: bool = False, source: str = "chat") -> None:
    """One entry per answer that used at least one tool."""
    names = [str(t)[:60] for t in dict.fromkeys(tools or []) if t][:10]
    if not names:
        return
    entry = {"ts": int(time.time()), "platform": "windows", "source": source, "tools": names, "online": bool(online)}
    try:
        p = _path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            lines = p.read_text(encoding="utf-8").splitlines()[-(MAX - 1):] if p.exists() else []
            lines.append(json.dumps(entry))
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception as e:  # noqa: BLE001 - an answer never fails because of its log
        log.info("tool log not written (%s)", type(e).__name__)


def recent(limit: int = 50) -> list[dict[str, Any]]:
    try:
        p = _path()
        rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []
        return list(reversed(rows))[:limit]
    except Exception:  # noqa: BLE001
        return []
