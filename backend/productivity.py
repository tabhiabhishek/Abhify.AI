"""productivity.py: 7.4 calendar (.ics import) and Focus Mode on this computer.

Additive: two JSON files next to the other feature files (data/calendar.json, data/focus.json; both in every backup), no
database change, no account, no network, no sync. Rules live in ics_core.py and focus_core.py (shared with Web and Android).
"""
from __future__ import annotations

import datetime as _dt
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import focus_core
import ics_core

_lock = threading.RLock()


def _now() -> int:
    return int(time.time() * 1000)


def _file(name: str) -> Path:
    import local_file_service as lfs
    return lfs.data_dir() / name


def _load(name: str, empty: dict[str, Any]) -> dict[str, Any]:
    p = _file(name)
    if not p.exists():
        return json.loads(json.dumps(empty))
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else json.loads(json.dumps(empty))
    except (OSError, ValueError):                       # never overwritten: kept aside, then start empty
        p.rename(p.with_name(f"{p.stem}.corrupt-{_now()}{p.suffix}"))
        return json.loads(json.dumps(empty))


def _save(name: str, d: dict[str, Any]) -> None:
    p = _file(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


# --------------------------------------------------------------------------- calendar
CAL_EMPTY = {"schema": 1, "events": []}


def _cal() -> dict[str, Any]:
    return _load("calendar.json", CAL_EMPTY)


def preview(text: str) -> dict[str, Any]:
    """What an .ics file contains, with duplicates against what is already imported. Nothing is saved."""
    r = ics_core.parse(text)
    have = {e["key"] for e in _cal()["events"]}
    seen: set[str] = set()
    for e in r["events"]:
        e["duplicate"] = e["key"] in have or e["key"] in seen
        seen.add(e["key"])
        e["occurrences"] = ics_core.expand(e, limit=3)
    return r


def import_events(text: str, keys: list[str], source: str = "") -> dict[str, Any]:
    """Imports only the chosen events (re-parsed here, never trusted from the screen); duplicates are skipped."""
    r = ics_core.parse(text)
    wanted = set(keys)
    with _lock:
        d = _cal()
        have = {e["key"] for e in d["events"]}
        added, skipped = [], 0
        for e in r["events"]:
            if e["key"] not in wanted:
                continue
            if e["key"] in have:
                skipped += 1
                continue
            e.update({"id": "e-" + uuid.uuid4().hex[:10], "source": (source or "calendar.ics")[:120], "imported_at": _now()})
            d["events"].append(e)
            have.add(e["key"])
            added.append(e["id"])
        _save("calendar.json", d)
    return {"added": len(added), "skipped_duplicates": skipped, "errors": r["errors"]}


def events() -> list[dict[str, Any]]:
    out = []
    for e in _cal()["events"]:
        out.append({**e, "occurrences": ics_core.expand(e, limit=12)})
    return sorted(out, key=_sort_key)


def _sort_key(e: dict[str, Any]) -> tuple[int, str]:
    """Timed events by their UTC start; all-day (and floating) events by midnight UTC of their date."""
    if e.get("start_utc") is not None:
        return (e["start_utc"], e["start"])
    try:
        d = _dt.datetime.strptime(str(e["start"])[:10], "%Y-%m-%d").replace(tzinfo=_dt.timezone.utc)
        return (int(d.timestamp() * 1000), e["start"])
    except ValueError:
        return (0, str(e["start"]))


EDITABLE = ("title", "description", "location", "start", "end")


def edit_event(eid: str, changes: dict[str, Any]) -> dict[str, Any] | None:
    with _lock:
        d = _cal()
        for e in d["events"]:
            if e["id"] == eid:
                for k in EDITABLE:
                    if k in changes and changes[k] is not None:
                        e[k] = str(changes[k])[:5000 if k == "description" else 300]
                if "start" in changes or "end" in changes:          # an edited time is local wall time, in the event's own zone
                    from datetime import date, datetime, timedelta, timezone
                    if e["all_day"]:
                        date.fromisoformat(e["start"]); date.fromisoformat(e["end"])      # validates YYYY-MM-DD
                        e["start_utc"] = e["end_utc"] = None
                    elif e.get("offset") is not None:
                        def to_utc(s: str) -> int:
                            return int((datetime.fromisoformat(s) - timedelta(minutes=e["offset"])).replace(tzinfo=timezone.utc).timestamp() * 1000)
                        e["start_utc"], e["end_utc"] = to_utc(e["start"]), to_utc(e["end"])
                    else:                                                                  # floating: stays local wall time
                        datetime.fromisoformat(e["start"]); datetime.fromisoformat(e["end"])
                        e["start_utc"] = e["end_utc"] = None
                e["edited_at"] = _now()
                _save("calendar.json", d)
                return e
    return None


def delete_event(eid: str) -> bool:
    with _lock:
        d = _cal()
        n = len(d["events"])
        d["events"] = [e for e in d["events"] if e["id"] != eid]
        if len(d["events"]) == n:
            return False
        _save("calendar.json", d)
        return True


# --------------------------------------------------------------------------- focus
FOCUS_EMPTY = {"schema": 1, "current": None, "history": [], "settings": dict(focus_core.DEFAULTS)}


def _focus() -> dict[str, Any]:
    d = _load("focus.json", FOCUS_EMPTY)
    d.setdefault("settings", dict(focus_core.DEFAULTS))
    return d


def _settle(d: dict[str, Any], now: int) -> dict[str, Any]:
    """A session that ran out (also while the app was closed) moves to the history at its real end time."""
    cur = d.get("current")
    if cur:
        cur = focus_core.settle(cur, now)
        if cur["state"] in ("completed", "cancelled"):
            d["history"] = (d["history"] + [cur])[-2000:]
            d["current"] = None
        else:
            d["current"] = cur
    return d


def focus_state(offset_min: int = 0) -> dict[str, Any]:
    now = _now()
    with _lock:
        d = _settle(_focus(), now)
        _save("focus.json", d)
    cur = d["current"]
    return {"current": cur and {**cur, "elapsed_ms": focus_core.elapsed(cur, now), "remaining_ms": focus_core.remaining(cur, now)},
            "next_kind": focus_core.next_kind(d["history"], d["settings"]), "settings": d["settings"],
            "stats": focus_core.stats(d["history"], now, offset_min), "history": list(reversed(d["history"][-30:]))}


def focus_start(kind: str, minutes: int | None, label: str = "", task: dict | None = None) -> dict[str, Any]:
    now = _now()
    with _lock:
        d = _settle(_focus(), now)
        if d["current"]:
            raise ValueError("A session is already running. Pause, finish or cancel it first.")
        mins = minutes or d["settings"].get(kind, focus_core.DEFAULTS.get(kind, 25))
        d["current"] = focus_core.start(kind, int(mins), now, "f-" + uuid.uuid4().hex[:10], label, task)
        _save("focus.json", d)
    return focus_state()


def focus_action(action: str) -> dict[str, Any]:
    now = _now()
    with _lock:
        d = _settle(_focus(), now)
        cur = d["current"]
        if not cur:
            raise ValueError("No session is running.")
        cur = {"pause": focus_core.pause, "resume": focus_core.resume, "cancel": focus_core.cancel}[action](cur, now)
        d["current"] = cur
        d = _settle(d, now) if cur["state"] in ("completed", "cancelled") else d
        _save("focus.json", d)
    return focus_state()


def focus_settings(changes: dict[str, int]) -> dict[str, Any]:
    with _lock:
        d = _focus()
        for k in ("focus", "short_break", "long_break", "long_every"):
            if k in changes and changes[k] is not None:
                v = int(changes[k])
                if not (1 <= v <= (12 if k == "long_every" else 240)):
                    raise ValueError("Out of range.")
                d["settings"][k] = v
        _save("focus.json", d)
    return focus_state()


def linkable_tasks() -> list[dict[str, Any]]:
    """Read-only links for a focus session: projects' next actions and AI tasks (nothing in them is changed)."""
    import projects
    import task_runner
    out = []
    for p in projects.list_projects(include_archived=False):
        for n in ((p.get("status") or {}).get("next") or [])[:5]:
            out.append({"type": "project_next", "ref": p["id"], "title": f"{p['name']}: {n}"[:160]})
    for t in task_runner.load_all()[:20]:
        out.append({"type": "ai_task", "ref": t["id"], "title": t.get("title", "AI task")[:160]})
    return out
