"""hub.py: 7.5 Personal Intelligence Hub on this computer: goals, habits, the Home "Today with Abhi" summary and the extra
briefing sections.

Additive: two JSON files next to the other feature files (data/goals.json, data/habits.json; both in every backup), no
database change, no account, no network, no sync. Rules live in hub_core.py (shared with Web and Android). Links to Study
courses, project next actions and AI tasks are read-only references; nothing in the linked item is changed.
"""
from __future__ import annotations

import threading
import uuid
from datetime import date, datetime
from typing import Any

import hub_core
import productivity

_lock = threading.RLock()
GOALS_EMPTY = {"schema": 1, "goals": []}
HABITS_EMPTY = {"schema": 1, "habits": []}
MAX_GOALS, MAX_HABITS, MAX_MILESTONES, MAX_LINKS = 200, 100, 50, 10
LINK_KINDS = ("study_course", "project_next", "ai_task", "text")


def _id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def local_offset() -> int:
    """This computer's UTC offset in minutes (the backend runs on the same computer as the app)."""
    off = datetime.now().astimezone().utcoffset()
    return int(off.total_seconds() // 60) if off else 0


def _today_iso(offset_min: int | None) -> str:
    return hub_core.iso_of(hub_core.today(productivity._now(), local_offset() if offset_min is None else offset_min))


def _links(raw: Any) -> list[dict[str, str]]:
    out = []
    for x in (raw or [])[:MAX_LINKS]:
        kind = str((x or {}).get("kind") or "")
        if kind not in LINK_KINDS:
            raise ValueError("Unknown link type.")
        out.append({"kind": kind, "ref": str(x.get("ref") or "")[:80], "label": str(x.get("label") or "").strip()[:160]})
    return out


def _milestones(raw: Any, old: list[dict] | None = None) -> list[dict[str, Any]]:
    out = []
    for m in (raw or [])[:MAX_MILESTONES]:
        title = str((m or {}).get("title") or "").strip()[:120]
        if title:
            out.append({"id": str(m.get("id") or _id("m"))[:20], "title": title, "done": bool(m.get("done"))})
    return out


# --------------------------------------------------------------------------- goals
def goals() -> list[dict[str, Any]]:
    return [{**g, "progress_pct": hub_core.goal_progress(g)} for g in productivity._load("goals.json", GOALS_EMPTY)["goals"]]


def save_goal(body: dict[str, Any], gid: str | None = None) -> dict[str, Any]:
    now = productivity._now()
    with _lock:
        d = productivity._load("goals.json", GOALS_EMPTY)
        old = next((g for g in d["goals"] if g["id"] == gid), None) if gid else None
        if gid and not old:
            raise KeyError(gid)
        if not old and len(d["goals"]) >= MAX_GOALS:
            raise ValueError(f"Up to {MAX_GOALS} goals.")
        base = dict(old or {"id": _id("g"), "created_at": now, "status": "active", "milestones": [], "links": [], "progress": 0})
        for k in ("title", "why", "target_date", "status", "progress"):
            if k in body and body[k] is not None:
                base[k] = body[k]
        if "target_date" in body and not body["target_date"]:
            base["target_date"] = None
        if "milestones" in body and body["milestones"] is not None:
            base["milestones"] = _milestones(body["milestones"])
        if "links" in body and body["links"] is not None:
            base["links"] = _links(body["links"])
        base["progress"] = max(0, min(100, int(base.get("progress") or 0)))
        g = hub_core.validate_goal(base)
        g["updated_at"] = now
        d["goals"] = [g if x["id"] == g["id"] else x for x in d["goals"]] if old else d["goals"] + [g]
        productivity._save("goals.json", d)
    return {**g, "progress_pct": hub_core.goal_progress(g)}


def delete_goal(gid: str) -> bool:
    with _lock:
        d = productivity._load("goals.json", GOALS_EMPTY)
        n = len(d["goals"])
        d["goals"] = [g for g in d["goals"] if g["id"] != gid]
        if len(d["goals"]) == n:
            return False
        productivity._save("goals.json", d)
        return True


def goal_from_memory(memory_id: int) -> dict[str, Any]:
    """Creates a goal from a saved memory; the memory itself is not changed."""
    import memory_service as mem
    m = next((x for x in mem.list_memories() if x["id"] == memory_id), None)
    if not m:
        raise KeyError(memory_id)
    text = " ".join(str(m["content"]).split())
    return save_goal({"title": text[:120], "why": "From a saved memory", "links": [{"kind": "text", "ref": f"memory:{memory_id}", "label": text[:160]}]})


# --------------------------------------------------------------------------- habits
def habits(offset_min: int | None = None) -> list[dict[str, Any]]:
    t = hub_core.day_of(_today_iso(offset_min))
    return [{**h, "stats": hub_core.habit_stats(h, t)} for h in productivity._load("habits.json", HABITS_EMPTY)["habits"]]


def save_habit(body: dict[str, Any], hid: str | None = None, offset_min: int | None = None) -> dict[str, Any]:
    now = productivity._now()
    with _lock:
        d = productivity._load("habits.json", HABITS_EMPTY)
        old = next((h for h in d["habits"] if h["id"] == hid), None) if hid else None
        if hid and not old:
            raise KeyError(hid)
        if not old and len(d["habits"]) >= MAX_HABITS:
            raise ValueError(f"Up to {MAX_HABITS} habits.")
        base = dict(old or {"id": _id("h"), "created": _today_iso(offset_min), "created_at": now, "checkins": [], "archived": False})
        for k in ("title", "schedule", "archived"):
            if k in body and body[k] is not None:
                base[k] = body[k]
        base["archived"] = bool(base.get("archived"))
        if "remind" in body:                                   # 8.0: optional reminder time ("HH:MM"); None clears it
            import os_core
            base["remind"] = os_core.clean_remind(body["remind"])
        h = hub_core.validate_habit(base)
        h["updated_at"] = now
        d["habits"] = [h if x["id"] == h["id"] else x for x in d["habits"]] if old else d["habits"] + [h]
        productivity._save("habits.json", d)
    return {**h, "stats": hub_core.habit_stats(h, hub_core.day_of(_today_iso(offset_min)))}


def check_habit(hid: str, day: str | None = None, offset_min: int | None = None) -> dict[str, Any]:
    """Checks or unchecks a day (default today). Only today and the last 7 days can change."""
    t_iso = _today_iso(offset_min)
    t = hub_core.day_of(t_iso)
    with _lock:
        d = productivity._load("habits.json", HABITS_EMPTY)
        h = next((x for x in d["habits"] if x["id"] == hid), None)
        if not h:
            raise KeyError(hid)
        h["checkins"] = hub_core.toggle(h.get("checkins") or [], day or t_iso, t)[-3660:]
        h["updated_at"] = productivity._now()
        productivity._save("habits.json", d)
    return {**h, "stats": hub_core.habit_stats(h, t)}


def delete_habit(hid: str) -> bool:
    with _lock:
        d = productivity._load("habits.json", HABITS_EMPTY)
        n = len(d["habits"])
        d["habits"] = [h for h in d["habits"] if h["id"] != hid]
        if len(d["habits"]) == n:
            return False
        productivity._save("habits.json", d)
        return True


# --------------------------------------------------------------------------- read-only link targets
def linkable() -> list[dict[str, str]]:
    import study
    out = [{"kind": "study_course", "ref": c["id"], "label": c["title"][:160]} for c in study.overview()["courses"]]
    out += [{"kind": t["type"], "ref": t["ref"], "label": t["title"]} for t in productivity.linkable_tasks()]
    return out


# --------------------------------------------------------------------------- Home summary and briefing sections
def _study_inputs() -> list[dict[str, Any]]:
    import study
    try:
        d = study.load()
    except Exception:                                   # Study data unreadable: the Hub simply leaves Study out
        return []
    today = date.today()
    rows = []
    for c in d["courses"].values():
        total = sum(len(m["lessons"]) for m in study.course_outline(c)["modules"])
        done = len(c.get("done", []))
        if not total or done >= total:
            continue
        active = set(c.get("days", {})) | {datetime.fromtimestamp(h["at"] / 1000).date().isoformat() for h in c.get("history", []) if h.get("at")}
        rows.append({"title": c["title"], "done": done, "total": total,
                     "streak": study.sc.streak(sorted(active), today) if active else 0, "_last": max(active) if active else ""})
    rows.sort(key=lambda r: (r["_last"], r["title"].lower()), reverse=True)
    return [{k: v for k, v in r.items() if k != "_last"} for r in rows]


def _goal_memories() -> list[dict[str, str]] | None:
    """None unless the assistant-memories permission is granted (read on every request)."""
    import consent
    if not consent.allows("assistant.memories.local"):
        return None
    import memory_service as mem
    return [{"text": m["content"]} for m in mem.list_memories() if m.get("category") == "goal"]


def inputs(offset_min: int | None = None) -> dict[str, Any]:
    """Read-only: nothing is written while the Hub or a briefing is built."""
    import focus_core
    offset_min = local_offset() if offset_min is None else offset_min
    now = productivity._now()
    f = productivity._focus()
    cur = focus_core.settle(f["current"], now) if f.get("current") else None
    hist = f["history"] + ([cur] if cur and cur["state"] == "completed" else [])      # a session that just ran out counts
    fs = focus_core.stats(hist, now, offset_min)
    return {"now": now, "offset_min": offset_min, "events": productivity._cal()["events"], "focus": fs,
            "goals": productivity._load("goals.json", GOALS_EMPTY)["goals"], "habits": productivity._load("habits.json", HABITS_EMPTY)["habits"],
            "study": _study_inputs(), "memories": _goal_memories()}


def today_summary(offset_min: int | None = None) -> dict[str, Any]:
    """Home "Today with Abhi": agenda, focus, nearest goals and today's habits, from local records only."""
    inp = inputs(offset_min)
    offset_min = inp["offset_min"]
    t = hub_core.today(inp["now"], offset_min)
    active = sorted([g for g in inp["goals"] if g.get("status", "active") == "active"],
                    key=lambda g: (g.get("target_date") or "9999-12-31", g["title"].lower()))
    hs = [{"id": h["id"], "title": h["title"], "schedule": h["schedule"], "stats": hub_core.habit_stats(h, t)}
          for h in inp["habits"] if not h.get("archived")]
    return {"today": hub_core.iso_of(t), "agenda": hub_core.agenda(inp["events"], inp["now"], offset_min), "focus": inp["focus"],
            "goals": [{"id": g["id"], "title": g["title"], "target_date": g.get("target_date"), "progress_pct": hub_core.goal_progress(g)} for g in active[:3]],
            "goals_active": len(active), "habits": hs}


def extend_briefing(result: dict[str, Any], offset_min: int | None = None) -> dict[str, Any]:
    """Appends the 7.5 sections to an existing briefing (its own sections are kept, in order, unchanged)."""
    extra = hub_core.sections(inputs(offset_min))
    secs = result.get("sections", []) + [{"title": s["title"], "items": s["items"], "id": s["id"]} for s in extra]
    return {**result, "sections": secs, "empty": not secs}


# --------------------------------------------------------------------------- 8.3 today's top 3 priorities
PRIORITIES_EMPTY = {"schema": 1, "day": "", "items": []}


def priorities(offset_min: int | None = None) -> dict[str, Any]:
    """Today's priorities (data/priorities.json, in every backup). A new day starts empty; yesterday's list is not carried over."""
    import os_core
    off = local_offset() if offset_min is None else offset_min
    today = hub_core.iso_of(hub_core.today(productivity._now(), off))
    d = productivity._load("priorities.json", PRIORITIES_EMPTY)
    items = d.get("items") if d.get("day") == today else []
    try:
        items = os_core.clean_priorities(items)
    except ValueError:                                          # an edited file with too many: keep the first 3, cleaned
        items = os_core.clean_priorities((items or [])[:os_core.MAX_PRIORITIES])
    return {"day": today, "items": items}


def set_priorities(items: Any, offset_min: int | None = None) -> dict[str, Any]:
    import os_core
    off = local_offset() if offset_min is None else offset_min
    today = hub_core.iso_of(hub_core.today(productivity._now(), off))
    clean = os_core.clean_priorities(items)                 # ValueError -> 422
    with _lock:
        productivity._save("priorities.json", {"schema": 1, "day": today, "items": clean})
    return {"day": today, "items": clean}
