"""focus_core.py: 7.4 Focus Mode rules (pure). Same rules as frontend/focus-core.js (Web) and Android focus/FocusCore.kt;
shared cases in tests/data/focus_cases.json.

A session is stored as timestamps (never as a running timer), so it survives a restart or an interruption: ``settle()``
completes a session whose time ran out while the app was closed, at the moment it really ended.
Pomodoro: focus 25 min, short break 5, long break 15 after every 4 completed focus sessions (all configurable).
"""
from __future__ import annotations

from typing import Any

MIN = 60_000
DAY = 86_400_000
DEFAULTS = {"focus": 25, "short_break": 5, "long_break": 15, "long_every": 4}
KINDS = ("focus", "short_break", "long_break")


def start(kind: str, minutes: int, now: int, sid: str, label: str = "", task: dict | None = None) -> dict[str, Any]:
    if kind not in KINDS:
        raise ValueError("Unknown session type.")
    if not 1 <= int(minutes) <= 240:
        raise ValueError("Choose between 1 and 240 minutes.")
    return {"id": sid, "kind": kind, "label": (label or "").strip()[:120], "task": task, "planned_ms": int(minutes) * MIN,
            "started_at": now, "paused_total_ms": 0, "paused_at": None, "ended_at": None, "state": "running"}


def elapsed(s: dict[str, Any], now: int) -> int:
    end = s["ended_at"] if s["ended_at"] is not None else (s["paused_at"] if s["paused_at"] is not None else now)
    return max(0, min(s["planned_ms"], end - s["started_at"] - s["paused_total_ms"]))


def remaining(s: dict[str, Any], now: int) -> int:
    return s["planned_ms"] - elapsed(s, now)


def settle(s: dict[str, Any], now: int) -> dict[str, Any]:
    """A running session whose time is up becomes completed at its real end time (after a restart too)."""
    if s["state"] == "running" and now - s["started_at"] - s["paused_total_ms"] >= s["planned_ms"]:
        return {**s, "state": "completed", "ended_at": s["started_at"] + s["paused_total_ms"] + s["planned_ms"]}
    return s


def pause(s: dict[str, Any], now: int) -> dict[str, Any]:
    s = settle(s, now)
    return {**s, "state": "paused", "paused_at": now} if s["state"] == "running" else s


def resume(s: dict[str, Any], now: int) -> dict[str, Any]:
    if s["state"] != "paused":
        return s
    return {**s, "state": "running", "paused_total_ms": s["paused_total_ms"] + (now - s["paused_at"]), "paused_at": None}


def cancel(s: dict[str, Any], now: int) -> dict[str, Any]:
    s = settle(s, now)
    if s["state"] in ("completed", "cancelled"):
        return s
    paused = s["paused_total_ms"] + ((now - s["paused_at"]) if s["paused_at"] is not None else 0)
    return {**s, "state": "cancelled", "ended_at": now, "paused_total_ms": paused, "paused_at": None}


def next_kind(history: list[dict[str, Any]], settings: dict[str, int] | None = None) -> str:
    """After focus: a short break, or a long one after every [long_every] completed focus sessions; after a break: focus."""
    st = {**DEFAULTS, **(settings or {})}
    done = [h for h in history if h["state"] == "completed"]
    if not done or done[-1]["kind"] != "focus":
        return "focus"
    since_long = 0
    for h in reversed(done):
        if h["kind"] == "long_break":
            break
        if h["kind"] == "focus":
            since_long += 1
    return "long_break" if since_long % st["long_every"] == 0 else "short_break"


def stats(history: list[dict[str, Any]], now: int, offset_min: int = 0) -> dict[str, Any]:
    """Completed focus time today and for each of the last 7 local days (offset = the device's UTC offset in minutes)."""
    def day(ts: int) -> int:
        return (ts + offset_min * MIN) // DAY
    today = day(now)
    days = {today - i: {"minutes": 0, "sessions": 0} for i in range(7)}
    for h in history:
        if h["kind"] == "focus" and h["state"] == "completed" and h.get("ended_at") is not None:
            d = day(h["ended_at"])
            if d in days:
                days[d]["minutes"] += round(elapsed(h, h["ended_at"]) / MIN)
                days[d]["sessions"] += 1
    week = [days[today - i] for i in range(6, -1, -1)]
    return {"today_minutes": days[today]["minutes"], "today_sessions": days[today]["sessions"],
            "week_minutes": sum(x["minutes"] for x in week), "week_sessions": sum(x["sessions"] for x in week),
            "week": [x["minutes"] for x in week]}
