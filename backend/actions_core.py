"""actions_core.py: 7.8 Personal AI Agents ("Abhi actions") rules (pure). Same rules as frontend/actions-core.js (Web) and
Android agent/ActionsCore.kt; shared cases in tests/data/actions_cases.json.

Proposal -> preview -> confirm -> audit -> undo, for a short allowlist of reversible actions:
- Proposals come ONLY from fixed phrase patterns applied to the user's own words (like Android voice actions and chat
  model switching). The AI model never proposes or runs an action.
- Nothing is proposed unless the permission actions.propose.local is granted AND that action type's own switch is on.
  Every switch is off by default on every platform and every install.
- Every action needs a preview and an explicit "Do it". Each run is recorded in an activity log WITHOUT content
  (action name, status, time, the id of the item it created); "Undo" reverses it (7 days).
"memory.save" uses "save memory: ..." only. "Remember that ..." keeps its existing behaviour everywhere.
Days are epoch days, as in hub_core.
"""
from __future__ import annotations

import re
from typing import Any

import hub_core as hc

ACTIONS: dict[str, dict[str, Any]] = {
    "goal.create": {"label": "Create a goal", "platforms": ("windows", "android", "web"), "undo": "goal.delete"},
    "habit.create": {"label": "Add a habit", "platforms": ("windows", "android", "web"), "undo": "habit.delete"},
    "habit.check": {"label": "Check off a habit for today", "platforms": ("windows", "android", "web"), "undo": "habit.uncheck"},
    "focus.start": {"label": "Start a focus session", "platforms": ("windows", "android", "web"), "undo": "focus.cancel"},
    "calendar.add": {"label": "Add a calendar event", "platforms": ("windows", "android", "web"), "undo": "calendar.delete"},
    "task.create": {"label": "Add a to-do", "platforms": ("android",), "undo": "task.delete"},
    "memory.save": {"label": "Save a memory you dictate", "platforms": ("windows", "android", "web"), "undo": "memory.delete"},
}
STATUSES = ("done", "declined", "undone", "failed")
LOG_MAX = 500
UNDO_DAYS = 7
FOCUS_DEFAULT, FOCUS_MAX = 25, 180
EVENT_DEFAULT = 60
_I = re.IGNORECASE
_DATE = r"(?P<date>\d{4}-\d{2}-\d{2}|today|tomorrow)"
P_GOAL = re.compile(r"^(?:add|create|new|set)\s+(?:a\s+)?(?:new\s+)?goal\s*:?\s+(?P<title>.+?)(?:\s+by\s+" + _DATE + r")?$", _I)
P_HABIT = re.compile(r"^(?:add|create|new|start)\s+(?:a\s+)?(?:new\s+)?(?:daily\s+)?habit\s*:?\s+(?P<title>.+)$", _I)
P_CHECK = re.compile(r"^(?:check(?:\s+off)?|tick(?:\s+off)?|mark|complete)\s+(?:the\s+|my\s+)?habit\s*:?\s+(?P<title>.+?)(?:\s+(?:as\s+)?done)?$", _I)
P_FOCUS = re.compile(r"^(?P<start>start\s+)?(?:a\s+)?focus(?:\s+session)?(?:\s+for)?(?:\s+(?P<min>\d{1,3})\s*(?:m|min|mins|minutes))?(?:\s+on\s+(?P<label>.+))?$", _I)
P_EVENT = re.compile(r"^(?:add|create|schedule|new)\s+(?:an?\s+)?(?:event|meeting|appointment)\s*:?\s+(?P<title>.+?)\s+(?:on\s+)?" + _DATE
                     + r"(?:\s+at\s+(?P<time>\d{1,2}(?::\d{2})?\s*(?:am|pm)?))?(?:\s+for\s+(?P<dur>\d{1,3})\s*(?P<unit>m|min|mins|minutes|h|hr|hrs|hour|hours))?$", _I)
P_TASK = re.compile(r"^(?:add|create|new)\s+(?:a\s+)?(?:to-?do|task)\s*:?\s+(?P<title>.+?)(?:\s+(?:due|by)\s+" + _DATE + r")?$", _I)
P_MEMORY = re.compile(r"^save\s+(?:a\s+|this\s+)?(?:as\s+a\s+)?memory\s*:?\s+(?P<text>.+)$", _I)
P_LEAD = re.compile(r"^(?:(?:hey|ok|okay)\s+)?(?:abhi\s*[,:]?\s+)?(?:please\s+)?", _I)
P_TIME = re.compile(r"^(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm)?$", _I)


def _squash(s: Any) -> str:
    return " ".join(str(s or "").split())


def normalize(text: str) -> str:
    t = _squash(text)
    t = P_LEAD.sub("", t, count=1)
    return re.sub(r"[.!]+$", "", t).strip()


def _day(word: str | None, today: int) -> int | None:
    if not word:
        return None
    w = word.lower()
    if w == "today":
        return today
    if w == "tomorrow":
        return today + 1
    return hc.day_of(word)


def _clock(s: str | None) -> int | None:
    """'14:30' -> 870, '9am' -> 540, '12am' -> 0, '9' -> 540. None when it isn't a real time."""
    if not s:
        return None
    m = P_TIME.match(s.strip())
    if not m:
        return None
    h, mi, ap = int(m.group("h")), int(m.group("m") or 0), (m.group("ap") or "").lower()
    if ap:
        if not 1 <= h <= 12:
            return None
        h = (0 if h == 12 else h) + (12 if ap == "pm" else 0)
    if h > 23 or mi > 59:
        return None
    return h * 60 + mi


def hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _title(s: str | None, n: int = 120) -> str:
    return _squash(s)[:n]


def parse(text: str, today: int, platform: str, enabled: list[str] | None = None) -> dict[str, Any] | None:
    """The one proposal the user's own words ask for, or None. [enabled] limits it to the action types switched on."""
    t = normalize(text)
    if not t or len(t) > 600:
        return None
    ok = [a for a, spec in ACTIONS.items() if platform in spec["platforms"] and (enabled is None or a in enabled)]
    p = None
    try:
        if (m := P_EVENT.match(t)) and "calendar.add" in ok:
            start = _clock(m.group("time"))
            if m.group("time") and start is None:
                return None
            dur = None
            if start is not None:
                dur = EVENT_DEFAULT
                if m.group("dur"):
                    dur = int(m.group("dur")) * (60 if m.group("unit").lower().startswith("h") else 1)
                if not 1 <= dur <= 24 * 60:
                    return None
            p = {"action": "calendar.add", "params": {"title": _title(m.group("title")), "date": hc.iso_of(_day(m.group("date"), today)),
                                                       "start_min": start, "minutes": dur}}
        elif (m := P_GOAL.match(t)) and "goal.create" in ok:
            d = _day(m.group("date"), today)
            p = {"action": "goal.create", "params": {"title": _title(m.group("title")), "target_date": hc.iso_of(d) if d is not None else None}}
        elif (m := P_CHECK.match(t)) and "habit.check" in ok:
            p = {"action": "habit.check", "params": {"title": _title(m.group("title"), 80), "day": hc.iso_of(today)}}
        elif (m := P_HABIT.match(t)) and "habit.create" in ok:
            p = {"action": "habit.create", "params": {"title": _title(m.group("title"), 80), "schedule": {"type": "daily"}}}
        elif (m := P_FOCUS.match(t)) and "focus.start" in ok and (m.group("start") or m.group("min")):
            mins = int(m.group("min") or FOCUS_DEFAULT)
            if not 1 <= mins <= FOCUS_MAX:
                return None
            p = {"action": "focus.start", "params": {"minutes": mins, "label": _title(m.group("label"), 80)}}
        elif (m := P_TASK.match(t)) and "task.create" in ok:
            d = _day(m.group("date"), today)
            p = {"action": "task.create", "params": {"title": _title(m.group("title")), "due": hc.iso_of(d) if d is not None else None}}
        elif (m := P_MEMORY.match(t)) and "memory.save" in ok:
            p = {"action": "memory.save", "params": {"text": _squash(m.group("text"))[:500]}}
    except ValueError:                                       # an impossible date such as 2026-02-30
        return None
    if not p:
        return None
    if not (p["params"].get("title") or p["params"].get("text") or p["action"] == "focus.start"):
        return None
    return {**p, "preview": preview(p["action"], p["params"]), "risk": "reversible"}


def preview(action: str, q: dict[str, Any]) -> str:
    if action == "goal.create":
        return f'Create the goal "{q["title"]}"' + (f' with target date {q["target_date"]}' if q.get("target_date") else "")
    if action == "habit.create":
        return f'Add the daily habit "{q["title"]}"'
    if action == "habit.check":
        return f'Check off the habit "{q["title"]}" for today ({q["day"]})'
    if action == "focus.start":
        return f'Start a {q["minutes"]}-minute focus session' + (f' on "{q["label"]}"' if q.get("label") else "")
    if action == "calendar.add":
        when = f' at {hhmm(q["start_min"])} for {q["minutes"]} min' if q.get("start_min") is not None else " (all day)"
        return f'Add the event "{q["title"]}" on {q["date"]}{when}'
    if action == "task.create":
        return f'Add the to-do "{q["title"]}"' + (f' due {q["due"]}' if q.get("due") else "")
    if action == "memory.save":
        return f'Save this memory: "{q["text"]}"'
    raise ValueError("Unknown action.")


def resolve_habit(title: str, habits: list[dict]) -> dict[str, Any]:
    """The habit a spoken title means: exact name (any case), else the only active habit whose name contains it (or is
    contained in it). Ambiguous or unknown: no id, with the candidates to show."""
    q = _squash(title).lower()
    act = [h for h in habits if not h.get("archived")]
    exact = [h for h in act if _squash(h.get("title")).lower() == q]
    if len(exact) == 1:
        return {"id": exact[0]["id"], "candidates": [exact[0]["title"]]}
    near = [h for h in act if q and (q in _squash(h.get("title")).lower() or _squash(h.get("title")).lower() in q)]
    return {"id": near[0]["id"] if len(near) == 1 else None, "candidates": [h["title"] for h in (exact or near)][:5]}


def _ics_text(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _stamp(day: int, minute: int | None) -> str:
    iso = hc.iso_of(day).replace("-", "")
    return iso if minute is None else f"{iso}T{minute // 60:02d}{minute % 60:02d}00"


def ics_of(q: dict[str, Any], uid: str) -> str:
    """A one-event calendar (floating local time) for the existing .ics import path, so the new event is stored exactly
    like an imported one and can be edited or deleted in Calendar as usual."""
    d = hc.day_of(q["date"])
    if q.get("start_min") is None:
        start, end = f"DTSTART;VALUE=DATE:{_stamp(d, None)}", f"DTEND;VALUE=DATE:{_stamp(d + 1, None)}"
    else:
        e = q["start_min"] + q["minutes"]
        start, end = f"DTSTART:{_stamp(d, q['start_min'])}", f"DTEND:{_stamp(d + e // 1440, e % 1440)}"
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Abhify.AI//Abhi actions//EN", "BEGIN:VEVENT", f"UID:{uid}",
                        f"SUMMARY:{_ics_text(q['title'])}", start, end, "END:VEVENT", "END:VCALENDAR", ""])


# --------------------------------------------------------------------------- settings, permission, activity log
def default_settings() -> dict[str, Any]:
    return {"schema": 1, "enabled": {a: False for a in ACTIONS}}


def enabled_actions(settings: dict[str, Any] | None, platform: str, permission: bool) -> list[str]:
    """Action types Abhi may propose: none without the permission; otherwise those switched on (default: none)."""
    if not permission:
        return []
    en = (settings or {}).get("enabled") or {}
    return [a for a, spec in ACTIONS.items() if platform in spec["platforms"] and en.get(a) is True]


def log_entry(entry_id: str, action: str, status: str, at: int, ref: str | None = None) -> dict[str, Any]:
    """One activity-log row. Never any content: no titles, no text, no parameters."""
    if action not in ACTIONS:
        raise ValueError("Unknown action.")
    if status not in STATUSES:
        raise ValueError("Unknown status.")
    return {"id": str(entry_id)[:40], "action": action, "status": status, "at": int(at), "ref": None if ref is None else str(ref)[:80]}


def append(log: list[dict], entry: dict) -> list[dict]:
    return [*log, entry][-LOG_MAX:]


def can_undo(entry: dict, now: int) -> bool:
    return entry.get("status") == "done" and bool(entry.get("ref")) and now - int(entry.get("at", 0)) <= UNDO_DAYS * hc.DAY


def mark(log: list[dict], entry_id: str, status: str) -> list[dict]:
    if status not in STATUSES:
        raise ValueError("Unknown status.")
    return [{**e, "status": status} if e.get("id") == entry_id else e for e in log]
