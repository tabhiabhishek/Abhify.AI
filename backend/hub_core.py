"""hub_core.py: 7.5 Personal Intelligence Hub rules (pure). Same rules as frontend/hub-core.js (Web) and Android
hub/HubCore.kt; shared cases in tests/data/hub_cases.json.

- Goals: progress from milestones (or a manual 0-100 when a goal has none).
- Habits: daily, chosen weekdays (0 = Monday), or N times per ISO week. Check-ins are local dates ("YYYY-MM-DD").
  A habit that is due today but not yet checked never breaks a streak (today is still open). Missed days are just missed.
- Agenda: today's calendar occurrences in the device's local time (offset = the device's UTC offset in minutes).
- Briefing sections: Agenda, Focus, Goals, Habits, Study, From your memories, appended to the existing briefings.
Days are epoch days (days since 1970-01-01); 1970-01-01 was a Thursday.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

import ics_core

MIN = 60_000
DAY = 86_400_000
EDIT_WINDOW_DAYS = 7
_EPOCH = date(1970, 1, 1).toordinal()


# --------------------------------------------------------------------------- days
def day_of(iso: str) -> int:
    return date.fromisoformat(iso[:10]).toordinal() - _EPOCH


def iso_of(day: int) -> str:
    return date.fromordinal(day + _EPOCH).isoformat()


def today(now: int, offset_min: int = 0) -> int:
    return (now + offset_min * MIN) // DAY


def weekday(day: int) -> int:
    """0 = Monday ... 6 = Sunday."""
    return (day + 3) % 7


def week_of(day: int) -> int:
    """ISO week index (weeks start on Monday)."""
    return (day + 3) // 7


def pct(done: int, total: int) -> int:
    """Rounded half up, integers only (identical on every platform)."""
    return (done * 200 + total) // (2 * total)


# --------------------------------------------------------------------------- goals
def goal_progress(goal: dict[str, Any]) -> int:
    ms = goal.get("milestones") or []
    if ms:
        return pct(sum(1 for m in ms if m.get("done")), len(ms))
    return max(0, min(100, int(goal.get("progress") or 0)))


def validate_goal(goal: dict[str, Any]) -> dict[str, Any]:
    title = str(goal.get("title") or "").strip()
    if not title:
        raise ValueError("Give the goal a title.")
    if goal.get("target_date"):
        day_of(str(goal["target_date"]))                      # YYYY-MM-DD, raises otherwise
    if goal.get("status", "active") not in ("active", "done", "archived"):
        raise ValueError("Unknown goal status.")
    return {**goal, "title": title[:120], "why": str(goal.get("why") or "").strip()[:500]}


# --------------------------------------------------------------------------- habits
def is_due(habit: dict[str, Any], day: int) -> bool:
    s = habit.get("schedule") or {"type": "daily"}
    if s["type"] == "weekdays":
        return weekday(day) in (s.get("days") or [])
    return True                                               # daily; weekly: any day of the week counts


def validate_habit(habit: dict[str, Any]) -> dict[str, Any]:
    title = str(habit.get("title") or "").strip()
    if not title:
        raise ValueError("Give the habit a name.")
    s = habit.get("schedule") or {"type": "daily"}
    if s["type"] == "weekdays":
        days = sorted({int(d) for d in s.get("days") or []})
        if not days or any(d < 0 or d > 6 for d in days):
            raise ValueError("Choose at least one weekday.")
        s = {"type": "weekdays", "days": days}
    elif s["type"] == "weekly":
        t = int(s.get("times") or 0)
        if not 1 <= t <= 7:
            raise ValueError("Choose between 1 and 7 times a week.")
        s = {"type": "weekly", "times": t}
    elif s["type"] == "daily":
        s = {"type": "daily"}
    else:
        raise ValueError("Unknown schedule.")
    return {**habit, "title": title[:80], "schedule": s}


def can_check(day: int, today_day: int) -> bool:
    """Today and the previous 7 days can be checked or unchecked; never the future."""
    return 0 <= today_day - day <= EDIT_WINDOW_DAYS


def toggle(checkins: list[str], iso: str, today_day: int) -> list[str]:
    d = day_of(iso)
    if not can_check(d, today_day):
        raise ValueError("Only today and the last 7 days can be changed.")
    have = sorted(set(checkins))
    return [x for x in have if x != iso_of(d)] if iso_of(d) in have else sorted(have + [iso_of(d)])


def habit_stats(habit: dict[str, Any], today_day: int) -> dict[str, Any]:
    done = {day_of(x) for x in habit.get("checkins") or []}
    created = day_of(habit["created"]) if habit.get("created") else (min(done) if done else today_day)
    created = min([created] + list(done))
    s = habit.get("schedule") or {"type": "daily"}
    done_today = today_day in done
    if s["type"] == "weekly":
        target = int(s["times"])
        counts: dict[int, int] = {}
        for d in done:
            if d <= today_day:
                counts[week_of(d)] = counts.get(week_of(d), 0) + 1
        this_week = week_of(today_day)
        met = lambda w: counts.get(w, 0) >= target                       # noqa: E731
        w = this_week if met(this_week) else this_week - 1
        current = 0
        while w >= week_of(created) and met(w):
            current += 1
            w -= 1
        best = run = 0
        for w in range(week_of(created), this_week + 1):
            run = run + 1 if met(w) else (run if w == this_week else 0)
            best = max(best, run)
        return {"unit": "weeks", "current": current, "best": best, "done_today": done_today,
                "due_today": counts.get(this_week, 0) < target and not done_today,
                "week_done": counts.get(this_week, 0), "week_target": target, "rate_7": None, "rate_30": None}

    def due_days(lo: int, hi: int) -> list[int]:
        return [d for d in range(max(lo, created), hi + 1) if is_due(habit, d) and not (d == today_day and d not in done)]
    current = 0
    d = today_day if done_today or not is_due(habit, today_day) else today_day - 1
    while d >= created:
        if is_due(habit, d):
            if d not in done:
                break
            current += 1
        d -= 1
    best = run = 0
    for d in due_days(created, today_day):
        run = run + 1 if d in done else 0
        best = max(best, run)

    def rate(n: int) -> int | None:
        days = due_days(today_day - n + 1, today_day)
        return pct(sum(1 for d in days if d in done), len(days)) if days else None
    return {"unit": "days", "current": current, "best": best, "done_today": done_today,
            "due_today": is_due(habit, today_day) and not done_today, "week_done": None, "week_target": None,
            "rate_7": rate(7), "rate_30": rate(30)}


# --------------------------------------------------------------------------- agenda
def _wall_ms(local: str) -> int:
    return int(datetime.fromisoformat(local).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _hhmm(ms: int) -> str:
    m = (ms % DAY) // MIN
    return f"{m // 60:02d}:{m % 60:02d}"


def agenda(events: list[dict[str, Any]], now: int, offset_min: int = 0) -> list[dict[str, Any]]:
    """Today's occurrences in device-local time: all-day first, then by start time, then title."""
    t = today(now, offset_min)
    until = iso_of(t + 2)
    out = []
    for e in events:
        occ = ics_core.expand(e, limit=5000, until=until)
        if e.get("all_day"):
            span = max(1, day_of(e["end"]) - day_of(e["start"])) if e.get("end") else 1
            if any(day_of(o) <= t < day_of(o) + span for o in occ):
                out.append({"title": e.get("title") or "(no title)", "all_day": True, "start": None, "end": None,
                            "location": e.get("location") or "", "_k": -1})
            continue
        dur = _wall_ms(e["end"]) - _wall_ms(e["start"]) if e.get("end") else 0
        shift = 0 if e.get("offset") is None else (offset_min - int(e["offset"])) * MIN    # floating = device time
        for o in occ:
            st = _wall_ms(o) + shift
            if st // DAY == t:
                out.append({"title": e.get("title") or "(no title)", "all_day": False, "start": _hhmm(st),
                            "end": _hhmm(st + dur) if dur > 0 else None, "location": e.get("location") or "", "_k": st % DAY})
    out.sort(key=lambda a: (a["_k"], a["title"].lower()))
    for a in out:
        del a["_k"]
    return out


# --------------------------------------------------------------------------- briefing sections
def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def sections(inp: dict[str, Any]) -> list[dict[str, Any]]:
    """Inputs: now, offset_min, events, focus (focus_core.stats or None), goals, habits, study [{title, done, total,
    streak}], memories (None when the memories permission is off, else [{text}]). Empty sections are left out."""
    now, off = inp["now"], inp.get("offset_min", 0)
    t = today(now, off)
    t_iso = iso_of(t)
    out: list[dict[str, Any]] = []

    def sec(sid: str, title: str, items: list[dict[str, str]]) -> None:
        if items:
            out.append({"id": sid, "title": title, "items": items})

    ag = agenda(inp.get("events") or [], now, off)
    items = [{"text": ("All day · " if a["all_day"] else a["start"] + ("–" + a["end"] if a["end"] else "") + " · ") + a["title"],
              "source": "your imported calendar"} for a in ag[:6]]
    if len(ag) > 6:
        items.append({"text": f"+{len(ag) - 6} more", "source": "your imported calendar"})
    sec("agenda", "Today's agenda", items)

    f = inp.get("focus")
    if f and f.get("week_minutes"):
        sec("focus", "Focus", [{"text": f"Today: {f['today_minutes']} min in {_plural(f['today_sessions'], 'session')}", "source": "Focus Mode"},
                               {"text": f"Last 7 days: {f['week_minutes']} min", "source": "Focus Mode"}])

    goals = sorted([g for g in inp.get("goals") or [] if g.get("status", "active") == "active"],
                   key=lambda g: (g.get("target_date") or "9999-12-31", g["title"].lower()))
    items = []
    for g in goals[:3]:
        td = g.get("target_date")
        due = "" if not td else (f" · due {td}" if td >= t_iso else f" · overdue since {td}")
        items.append({"text": f"{g['title']} — {goal_progress(g)}%{due}", "source": "your goals"})
    if len(goals) > 3:
        items.append({"text": f"+{len(goals) - 3} more active", "source": "your goals"})
    sec("goals", "Goals", items)

    habits = [h for h in inp.get("habits") or [] if not h.get("archived")]
    if habits:
        st = [(h, habit_stats(h, t)) for h in habits]
        todo = [h["title"] for h, s in st if s["due_today"]]
        done = [h["title"] for h, s in st if s["done_today"]]
        items = []
        if todo:
            items.append({"text": "Still to do today: " + ", ".join(todo), "source": "your habits"})
        if done:
            items.append({"text": "Done today: " + ", ".join(done), "source": "your habits"})
        if not items:
            items.append({"text": "Nothing due today.", "source": "your habits"})
        streaks = sorted([(s["current"], h["title"], s["unit"]) for h, s in st if s["current"] >= 2], key=lambda x: (-x[0], x[1].lower()))
        if streaks:
            n, title, unit = streaks[0]
            items.append({"text": f"{title}: {n}-{unit[:-1]} streak", "source": "your habits"})
        sec("habits", "Habits", items)

    study = [c for c in inp.get("study") or [] if c.get("total")]
    sec("study", "Study", [{"text": f"{c['title']} — {c['done']}/{c['total']} lessons" + (f" · {c['streak']}-day streak" if (c.get("streak") or 0) >= 2 else ""),
                            "source": "Study courses"} for c in study[:3]])

    mems = inp.get("memories")
    if mems is not None:
        titles = {g["title"].strip().lower() for g in inp.get("goals") or []}
        picked = [m["text"].strip() for m in mems if m.get("text", "").strip() and m["text"].strip().lower() not in titles][:2]
        sec("memories", "From your memories", [{"text": (x[:137] + "...") if len(x) > 140 else x, "source": "saved memory (goal)"} for x in picked])
    return out
