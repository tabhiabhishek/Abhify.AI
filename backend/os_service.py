"""os_service.py: 8.0 Personal AI OS on this computer (read-only views + habit reminder bookkeeping).

- Abhi overview: one page across Today (agenda, habits, focus), goals, skills, research notebooks, Abhi actions and the
  monthly review. Built from the features' own local records on request; nothing new is collected.
- Monthly review (os_core.monthly): the last 30 days next to the 30 days before.
- Habit reminders: an optional time per habit (hub.save_habit "remind"). While the app is open, the page asks every
  minute which reminders are due; each one is shown once per day (data/reminders.json keeps today's shown keys only).
Additive: one small JSON file (reminders.json, only today's keys; not personal content), no database change, no network.
"""
from __future__ import annotations

import threading
from datetime import date
from typing import Any

import hub_core
import os_core
import productivity

_lock = threading.RLock()
FIRED_EMPTY: dict[str, Any] = {"schema": 1, "fired": []}


def _offset(offset_min: int | None) -> int:
    import hub
    return hub.local_offset() if offset_min is None else offset_min


def _review_inputs(off: int) -> tuple[dict[str, Any], int]:
    """The records the monthly review and weekly progress read (local files only; nothing new is collected)."""
    import actions
    import career_intel
    import hub
    t = hub_core.today(productivity._now(), off)
    inp = hub.inputs(off)
    f = productivity._focus()
    return {"offset": off, "events": career_intel.events(off), "focus": f.get("history") or [],
            "goals": inp["goals"], "habits": inp["habits"], "actions": actions._data()["log"]}, t


def monthly(offset_min: int | None = None) -> dict[str, Any]:
    return os_core.monthly(*_review_inputs(_offset(offset_min)))


def weekly(offset_min: int | None = None) -> dict[str, Any]:
    """8.3: this week vs the week before (os_core.weekly), from the same records as the monthly review."""
    return os_core.weekly(*_review_inputs(_offset(offset_min)))


def overview(offset_min: int | None = None) -> dict[str, Any]:
    import actions
    import career_intel
    import hub
    import research
    off = _offset(offset_min)
    sk = career_intel.my_skills()
    nbs = research.notebooks()
    st = actions.settings()
    return {"today": hub.today_summary(off), "monthly": monthly(off), "weekly": weekly(off),
            "skills": {"overall": sk.get("overall"), "counts": sk.get("counts"), "strongest": sk.get("strongest"), "focus": sk.get("focus"),
                       "rated": len(sk.get("skills") or [])},
            "research": {"notebooks": len(nbs), "recent": [{"id": n["id"], "title": n.get("title"), "sources": n.get("sources", 0)} for n in nbs[:3]]},
            "actions": {"permission": st["permission"], "suggest": st["suggest"], "enabled": sum(1 for v in st["enabled"].values() if v)}}


def _review_reminder(iso: str, fired: list[str]) -> list[dict[str, Any]]:
    """9.8: when the Study review reminder is on (off by default) and reviews are due, one notice a day."""
    if f"review|{iso}" in fired:
        return []
    try:
        import study
        r = study.review_today(date.fromisoformat(iso))
    except Exception:  # noqa: BLE001  (a reminder never breaks the habit reminders)
        return []
    if not r["reminder"] or not r["count"]:
        return []
    return [{"id": "review", "kind": "review", "title": f"{r['count']} review{'' if r['count'] == 1 else 's'} due", "key": f"review|{iso}",
             "count": r["count"], "time": None}]


def check_reminders(offset_min: int | None = None) -> dict[str, Any]:
    """The habit reminders due now (each shown once per day); marks them as shown."""
    off = _offset(offset_min)
    now = productivity._now()
    t = hub_core.today(now, off)
    now_min = ((now // 60_000) + off) % 1440
    with _lock:
        d = productivity._load("reminders.json", FIRED_EMPTY)
        fired = os_core.prune_fired(d.get("fired") or [], t)
        import hub
        habits = productivity._load("habits.json", hub.HABITS_EMPTY)["habits"]
        due = os_core.due_reminders(habits, t, now_min, fired)
        due += _review_reminder(hub_core.iso_of(t), fired)
        if due or fired != (d.get("fired") or []):
            productivity._save("reminders.json", {"schema": 1, "fired": fired + [r["key"] for r in due]})
    return {"due": due}
