"""8.6 Routines (Intelligent Automation Hub), Windows / desktop side.

A routine is an AI task you set up and approved once (template, source, request, model), repeated on a schedule you choose
(daily or chosen weekdays at a time). While Abhify is open, the app checks once a minute (POST /routines/check); each due
routine creates an ordinary AI task and runs it, so its results, retry and cancel are in AI tasks as usual. One run per
scheduled slot; a slot missed while the app was closed runs once when it opens later that day, never for earlier days.
A new or rescheduled routine first runs at its next scheduled time. Nothing runs in the background when the app is closed
and nothing is sent anywhere: the task uses the local model, as AI tasks always do.

Stored in <data>/data/routines.json (no database change; included in backups).
"""
from __future__ import annotations

import threading
import time
import uuid
from typing import Any

import hub_core as hc
import local_file_service as lfs
import os_core as oc
import task_runner

MAX_RUNS = 20
_lock = threading.RLock()


def _file():
    p = lfs.data_dir() / "routines.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _load() -> list[dict[str, Any]]:
    import json
    f = _file()
    if not f.is_file():
        return []
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        items = d.get("routines") if isinstance(d, dict) else None
        if not isinstance(items, list):
            raise ValueError("not a routines file")
        return [r for r in items if isinstance(r, dict) and r.get("id")]
    except (OSError, ValueError):
        try:
            f.replace(f.with_name(f"routines.corrupt-{int(time.time())}.json"))  # kept for the owner, never deleted
        except OSError:
            pass
        return []


def _save(items: list[dict[str, Any]]) -> None:
    import json
    f = _file()
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"schema": 1, "routines": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def _now_ms() -> int:
    return int(time.time() * 1000)


def _clock(offset: int) -> tuple[int, int]:
    """(local day number, minutes since local midnight) for a UTC offset in minutes."""
    ms = _now_ms()
    day = hc.today(ms, offset)
    return day, ((ms // 60000) + offset) % 1440


def list_all() -> list[dict[str, Any]]:
    with _lock:
        return _load()


def create(body: dict[str, Any], offset: int = 0) -> dict[str, Any]:
    """From an existing AI task (task_id) or a full definition (template, request, source, model, options)."""
    with _lock:
        items = _load()
        if len(items) >= oc.MAX_ROUTINES:
            raise ValueError(f"Up to {oc.MAX_ROUTINES} routines. Delete one you no longer need first.")
        sched = oc.clean_schedule(body.get("schedule"))
        src = body
        if body.get("task_id"):
            t = task_runner.get(str(body["task_id"]))
            if not t:
                raise ValueError("That AI task no longer exists.")
            src = {"template": t["type"], "request": t.get("request") or "", "source": t["source"], "model": t.get("model"),
                   "options": t.get("options") or {}, "project_id": t.get("project_id")}
        tpl = task_runner.TEMPLATES.get(str(src.get("template")))
        if not tpl:
            raise ValueError("Choose an AI task to repeat.")
        task_runner._clean_source(src.get("source") or {})                    # same source rules as a task
        name = " ".join(str(body.get("name") or (src.get("request") if src.get("template") == "custom" else tpl["title"]) or "").split())[:60]
        if not name:
            raise ValueError("Give the routine a name.")
        day, mins = _clock(offset)
        r = {"id": uuid.uuid4().hex[:12], "name": name, "template": src["template"], "request": str(src.get("request") or "")[:1000],
             "source": task_runner._clean_source(src.get("source") or {}), "model": src.get("model"), "options": src.get("options") or {},
             "project_id": src.get("project_id"), "schedule": sched, "enabled": True, "created_at": _now_ms(),
             "last_slot": oc.new_routine_slot(sched, day, mins), "runs": []}
        items.append(r)
        _save(items)
        return r


def update(rid: str, body: dict[str, Any], offset: int = 0) -> dict[str, Any]:
    with _lock:
        items = _load()
        r = next((x for x in items if x["id"] == rid), None)
        if not r:
            raise KeyError(rid)
        if "name" in body:
            name = " ".join(str(body["name"] or "").split())[:60]
            if not name:
                raise ValueError("Give the routine a name.")
            r["name"] = name
        if "schedule" in body:
            r["schedule"] = oc.clean_schedule(body["schedule"])
            day, mins = _clock(offset)
            r["last_slot"] = oc.new_routine_slot(r["schedule"], day, mins)      # rescheduling never runs it at once
        if "enabled" in body:
            r["enabled"] = bool(body["enabled"])
            if r["enabled"]:                                                     # resuming never catches up on today's slot
                day, mins = _clock(offset)
                r["last_slot"] = oc.new_routine_slot(r["schedule"], day, mins) or r.get("last_slot")
        _save(items)
        return r


def delete(rid: str) -> bool:
    """Removes the routine only; the AI tasks it already created stay in AI tasks."""
    with _lock:
        items = _load()
        keep = [x for x in items if x["id"] != rid]
        if len(keep) == len(items):
            return False
        _save(keep)
        return True


def _run(r: dict[str, Any], slot: str | None) -> dict[str, Any]:
    entry = {"at": _now_ms(), "slot": slot, "task_id": None, "error": None}
    try:
        t = task_runner.create(r["template"], r.get("request") or "", r["source"], r.get("model"), r.get("options") or None, r.get("project_id"))
        entry["task_id"] = t["id"]
        task_runner.start(t["id"])
    except Exception as e:                                                       # recorded in the routine's history
        entry["error"] = str(e)[:300]
    r["runs"] = ([entry] + (r.get("runs") or []))[:MAX_RUNS]
    if slot:
        r["last_slot"] = slot
    return entry


def run_now(rid: str) -> dict[str, Any]:
    """Run once now, on request (does not change the schedule)."""
    with _lock:
        items = _load()
        r = next((x for x in items if x["id"] == rid), None)
        if not r:
            raise KeyError(rid)
        entry = _run(r, None)
        _save(items)
        return {"routine": r, "run": entry}


def check(offset: int = 0) -> dict[str, Any]:
    """Called once a minute while the app is open: runs each due routine once for its slot."""
    with _lock:
        items = _load()
        day, mins = _clock(offset)
        due = oc.due_routines(items, day, mins)
        ran = []
        for d in due:
            r = next(x for x in items if x["id"] == d["id"])
            ran.append({"id": r["id"], "name": r["name"], **_run(r, d["slot"])})
        if ran:
            _save(items)
        return {"ran": ran}
