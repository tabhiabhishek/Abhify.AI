"""os_core.py: 7.9 / 8.0 "Personal AI OS" rules (pure). Same rules as frontend/os-core.js (Web) and Android
agent/OsCore.kt; shared cases in tests/data/os_cases.json (make_os_cases.py).

- Voice-first mode: the stop phrases that end a hands-free conversation, and how many silent turns end it.
- AI-suggested actions (8.0): which messages may be checked by the LOCAL model, the prompt, and the strict validation
  of the model's reply. A suggestion becomes an ordinary 7.8 proposal (same preview, Do it, log, undo); it is only made
  when the Privacy Center permission actions.suggest.local is granted on top of actions.propose.local and the action
  type's own switch. The model can never run anything, never save a memory, and its title must use the user's words.
- Multi-step plans (8.0): "plan my week", "prepare for interview as <role> on <date>", "plan study for <topic> by
  <date>" become a list of ordinary proposals; every step is approved (and undone) on its own.
- Monthly review (8.0): the last 30 days next to the 30 days before, from data already on the device.
- Habit reminders (8.0): an optional reminder time per habit; which reminders are due now.
Days are epoch days, as in hub_core.
"""
from __future__ import annotations

import json
import re
from typing import Any

import actions_core as ac
import focus_core as fc
import hub_core as hc
import skills_core as kc

# --------------------------------------------------------------------------- voice-first mode
STOP_PHRASES = ("stop", "stop listening", "goodbye", "bye", "good bye", "exit voice mode", "end voice mode", "stop voice mode",
                "that's all", "thats all", "that is all")
SILENCE_LIMIT = 2


def is_stop(text: str) -> bool:
    """True when the whole utterance asks to end voice-first mode ("stop", "goodbye", "that's all", ...)."""
    t = re.sub(r"[^a-z' ]+", " ", ac.normalize(text).lower())
    t = " ".join(t.replace("abhi", " ").split())
    return t in STOP_PHRASES


# --------------------------------------------------------------------------- AI-suggested actions
SUGGESTABLE = ("goal.create", "habit.create", "habit.check", "focus.start", "calendar.add", "task.create")   # never memory.save
REQUEST_VERBS = ("add", "create", "schedule", "set", "start", "begin", "remind", "book", "plan", "log", "track", "put", "new",
                 "check", "tick", "mark")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HM = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
_FIELDS = {
    "goal.create": '{"action":"goal.create","title":"...","date":"YYYY-MM-DD or null"}',
    "habit.create": '{"action":"habit.create","title":"..."}',
    "habit.check": '{"action":"habit.check","title":"the habit\'s name"}',
    "focus.start": '{"action":"focus.start","minutes":25,"label":"... or empty"}',
    "calendar.add": '{"action":"calendar.add","title":"...","date":"YYYY-MM-DD","time":"HH:MM or null","minutes":60}',
    "task.create": '{"action":"task.create","title":"...","date":"YYYY-MM-DD or null"}',
}


def looks_like_request(text: str) -> bool:
    """Only messages that start like a request ("add …", "schedule …", "remind me …") are checked by the model."""
    t = ac.normalize(text)
    words = t.split()
    return 2 <= len(words) <= 40 and not t.endswith("?") and words[0].lower() in REQUEST_VERBS


def suggest_prompt(text: str, today: int, allowed: list[str]) -> str:
    acts = [a for a in SUGGESTABLE if a in allowed]
    lines = [f"You turn one request into at most one app action. Today is {hc.iso_of(today)}.", "Allowed actions:"]
    lines += [f"- {_FIELDS[a]}" for a in acts]
    lines += ['If the request is not clearly one of these, reply {"action":"none"}.', "Reply with one JSON object only.",
              f"Request: {ac._squash(text)[:400]}"]
    return "\n".join(lines)


def _tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", str(s or "").lower()) if len(w) >= 3}


def _first_json(reply: str) -> dict[str, Any] | None:
    m = re.search(r"\{.*\}", str(reply or ""), re.S)
    if not m:
        return None
    try:
        o = json.loads(m.group(0))
    except ValueError:
        return None
    return o if isinstance(o, dict) else None


def _date_or_none(v: Any, today: int, required: bool) -> tuple[bool, str | None]:
    if v in (None, "", "null"):
        return (not required, None)
    s = str(v).strip().lower()
    if s in ("today", "tomorrow"):
        return True, hc.iso_of(today + (s == "tomorrow"))
    if not _ISO.match(s):
        return False, None
    try:
        d = hc.day_of(s)
    except ValueError:
        return False, None
    return (d >= today, hc.iso_of(d))


def _int_in(v: Any, lo: int, hi: int, default: int | None) -> int | None:
    if v in (None, "", "null"):
        return default
    if isinstance(v, bool):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    if isinstance(v, float) and v != n:
        return None
    return n if lo <= n <= hi else None


def from_model(reply: str, text: str, today: int, platform: str, enabled: list[str]) -> dict[str, Any] | None:
    """The model's reply as an ordinary proposal, or None. Strict: an allowed, switched-on action type (never a memory),
    a title that uses the user's own words, real dates (today or later) and times. Nothing else is accepted."""
    o = _first_json(reply)
    if not o:
        return None
    a = str(o.get("action") or "")
    if a not in SUGGESTABLE or a not in enabled or platform not in ac.ACTIONS[a]["platforms"]:
        return None
    words = _tokens(text)
    title = ac._squash(o.get("title") or o.get("label") or "")
    if a != "focus.start":
        if not title or len(title) > 120 or not (_tokens(title) & words):
            return None
    if a == "goal.create":
        ok, d = _date_or_none(o.get("date"), today, False)
        if not ok:
            return None
        q = {"title": title, "target_date": d}
    elif a == "habit.create":
        q = {"title": title[:80], "schedule": {"type": "daily"}}
    elif a == "habit.check":
        q = {"title": title[:80], "day": hc.iso_of(today)}
    elif a == "focus.start":
        mins = _int_in(o.get("minutes"), 1, ac.FOCUS_MAX, ac.FOCUS_DEFAULT)
        label = ac._squash(o.get("label") or "")[:80]
        if mins is None or (label and not (_tokens(label) & words)):
            return None
        q = {"minutes": mins, "label": label}
    elif a == "calendar.add":
        ok, d = _date_or_none(o.get("date"), today, True)
        if not ok:
            return None
        t = o.get("time")
        start = None
        if t not in (None, "", "null"):
            m = _HM.match(str(t).strip())
            if not m:
                return None
            start = int(m.group(1)) * 60 + int(m.group(2))
        mins = _int_in(o.get("minutes"), 1, 24 * 60, ac.EVENT_DEFAULT) if start is not None else None
        if start is not None and mins is None:
            return None
        q = {"title": title, "date": d, "start_min": start, "minutes": mins}
    else:                                                    # task.create
        ok, d = _date_or_none(o.get("date"), today, False)
        if not ok:
            return None
        q = {"title": title, "due": d}
    return {"action": a, "params": q, "preview": ac.preview(a, q), "risk": "reversible", "source": "ai"}


# --------------------------------------------------------------------------- multi-step plans
_I = re.IGNORECASE
P_WEEK = re.compile(r"^plan\s+(?:my|this|the)\s+week$", _I)
P_INTERVIEW = re.compile(r"^(?:plan|prepare)\s+(?:me\s+)?(?:for\s+)?(?:my\s+|an?\s+|the\s+)?interview(?:\s+(?:for|as)\s+(?P<role>.+?))?\s+on\s+"
                         + ac._DATE + r"$", _I)
P_STUDY = re.compile(r"^plan\s+(?:my\s+)?(?:study|studying|revision|learning)\s+(?:for\s+|of\s+)?(?P<topic>.+?)\s+by\s+" + ac._DATE + r"$", _I)
PLAN_MAX_SESSIONS = 6


def _step(action: str, q: dict[str, Any], enabled: list[str]) -> dict[str, Any]:
    return {"action": action, "params": q, "preview": ac.preview(action, q), "risk": "reversible", "allowed": action in enabled}


def _event(title: str, day: int, start: int, minutes: int) -> dict[str, Any]:
    return {"title": title, "date": hc.iso_of(day), "start_min": start, "minutes": minutes}


def plan(text: str, today: int, platform: str, enabled: list[str]) -> dict[str, Any] | None:
    """A multi-step plan your words ask for (each step an ordinary proposal), or None. None too when no step's action type
    is switched on (enabled is empty without the permission)."""
    t = ac.normalize(text)
    if not t or len(t) > 300:
        return None
    en = [a for a in enabled if platform in ac.ACTIONS.get(a, {}).get("platforms", ())]
    steps: list[dict[str, Any]] = []
    try:
        if P_WEEK.match(t):
            kind, title = "week", "Plan for the week"
            days, d = [], today + 1
            while len(days) < 5:
                if hc.weekday(d) < 5:
                    days.append(d)
                d += 1
            steps = [_step("calendar.add", _event("Focus block", x, 9 * 60, 50), en) for x in days]
            steps.append(_step("calendar.add", _event("Weekly review", days[-1], 17 * 60, 30), en))
        elif m := P_INTERVIEW.match(t):
            day = ac._day(m.group("date"), today)
            if day is None or day <= today:
                return None
            role = ac._squash(m.group("role") or "")[:60]
            kind, title = "interview", "Interview preparation" + (f": {role}" if role else "")
            steps = [_step("goal.create", {"title": "Interview prep" + (f": {role}" if role else ""), "target_date": hc.iso_of(day)}, en)]
            steps += [_step("calendar.add", _event("Interview practice" + (f": {role}" if role else ""), day - k, 18 * 60, 45), en)
                      for k in (3, 2, 1) if day - k > today]
            steps.append(_step("calendar.add", _event("Interview" + (f": {role}" if role else ""), day, 10 * 60, 60), en))
        elif m := P_STUDY.match(t):
            day = ac._day(m.group("date"), today)
            topic = ac._squash(m.group("topic"))[:60]
            if day is None or day < today + 2 or not topic:
                return None
            kind, title = "study", f"Study plan: {topic}"
            steps = [_step("goal.create", {"title": f"Learn {topic}", "target_date": hc.iso_of(day)}, en),
                     _step("habit.create", {"title": f"Study {topic}"[:80], "schedule": {"type": "daily"}}, en)]
            d = today + 1
            while d < day and len(steps) < 2 + PLAN_MAX_SESSIONS:
                steps.append(_step("calendar.add", _event(f"Study: {topic}", d, 19 * 60, 45), en))
                d += 2
        else:
            return None
    except ValueError:                                       # an impossible date such as 2026-02-30
        return None
    if not any(s["allowed"] for s in steps):
        return None
    return {"kind": kind, "title": title, "steps": steps}


# --------------------------------------------------------------------------- monthly review (last 30 days)
def _pl(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _signed(n: int) -> str:
    return f"+{n}" if n > 0 else str(n)


def _ms_day(ms: Any, offset_min: int) -> int | None:
    try:
        return hc.today(int(ms), offset_min)
    except (TypeError, ValueError):
        return None


def monthly(inp: dict[str, Any], today: int) -> dict[str, Any]:
    """inp: events (skills events), focus (focus history), goals, habits, actions (activity log), offset (UTC offset, min).
    The last 30 days (today-29 .. today) next to the 30 days before."""
    off = int(inp.get("offset") or 0)
    lo, prev_lo = today - 29, today - 59
    learn = {"this": kc._period(inp.get("events") or [], lo, today), "last": kc._period(inp.get("events") or [], prev_lo, lo - 1)}

    def focus_in(a: int, b: int) -> dict[str, int]:
        s = m = 0
        for h in inp.get("focus") or []:
            if h.get("kind") == "focus" and h.get("state") == "completed" and h.get("ended_at") is not None:
                d = _ms_day(h["ended_at"], off)
                if d is not None and a <= d <= b:
                    s += 1
                    m += (fc.elapsed(h, h["ended_at"]) + fc.MIN // 2) // fc.MIN       # half up, integers (same everywhere)
        return {"sessions": s, "minutes": m}
    focus = {"this": focus_in(lo, today), "last": focus_in(prev_lo, lo - 1)}

    goals = [g for g in inp.get("goals") or [] if g.get("status") != "archived"]
    active = [g for g in goals if g.get("status", "active") == "active"]
    done_recent = sum(1 for g in goals if g.get("status") == "done" and (_ms_day(g.get("updated_at"), off) or -1) >= lo)
    overdue = 0
    for g in active:
        try:
            if g.get("target_date") and hc.day_of(str(g["target_date"])) < today:
                overdue += 1
        except ValueError:
            pass
    avg = (sum(hc.goal_progress(g) for g in active) * 2 + len(active)) // (2 * len(active)) if active else None

    habits = []
    for h in inp.get("habits") or []:
        if h.get("archived"):
            continue
        st = hc.habit_stats(h, today)
        habits.append({"id": h.get("id"), "title": h.get("title"), "rate_30": st["rate_30"],
                       "week_done": st["week_done"], "week_target": st["week_target"]})
    habits.sort(key=lambda x: (-(x["rate_30"] if x["rate_30"] is not None else -1), str(x["title"] or "")))

    acts = {"done": 0, "undone": 0}
    for e in inp.get("actions") or []:
        d = _ms_day(e.get("at"), off)
        if d is not None and lo <= d <= today and e.get("status") in ("done", "undone"):
            acts[e["status"]] += 1
            if e["status"] == "undone":
                acts["done"] += 1                                  # an undone action was done first

    hl: list[str] = []
    lt, ll = learn["this"], learn["last"]
    if lt["active_days"]:
        diff = lt["active_days"] - ll["active_days"]
        hl.append(f"You studied on {_pl(lt['active_days'], 'day')}" + (f" ({_signed(diff)} vs the 30 days before)." if diff else " (same as the 30 days before)."))
    if lt["answered"]:
        hl.append(f"{_pl(lt['answered'], 'practice answer')}, {lt['accuracy']}% correct.")
    if focus["this"]["minutes"]:
        hl.append(f"{focus['this']['minutes']} minutes of focus in {_pl(focus['this']['sessions'], 'session')}.")
    if done_recent:
        hl.append(f"{_pl(done_recent, 'goal')} completed.")
    if overdue:
        hl.append(f"{_pl(overdue, 'goal')} past the target date.")
    best = next((h for h in habits if h["rate_30"]), None)
    if best:
        hl.append(f'Best habit: "{best["title"]}" ({best["rate_30"]}% of due days).')
    if not hl:
        hl.append("Nothing recorded in the last 30 days yet. Study, focus, goals and habits will appear here.")
    return {"from": hc.iso_of(lo), "to": hc.iso_of(today), "learning": learn, "focus": focus,
            "goals": {"active": len(active), "done_recent": done_recent, "overdue": overdue, "avg_progress": avg},
            "habits": habits, "actions": acts, "highlights": hl[:6]}


# --------------------------------------------------------------------------- habit reminders
def clean_remind(v: Any) -> str | None:
    """A habit's optional reminder time: "HH:MM" (24-hour) or None. Raises ValueError for anything else."""
    if v in (None, ""):
        return None
    m = _HM.match(str(v).strip())
    if not m:
        raise ValueError("Use a reminder time like 08:30.")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def due_reminders(habits: list[dict], today: int, now_min: int, fired: list[str]) -> list[dict[str, Any]]:
    """Reminders to show now: a habit with a reminder time that has passed today, still due today and not checked off,
    and not reminded yet today (fired holds "id|YYYY-MM-DD" keys)."""
    out = []
    iso = hc.iso_of(today)
    for h in habits:
        r = h.get("remind")
        if h.get("archived") or not r:
            continue
        try:
            hm = clean_remind(r)
        except ValueError:
            continue
        mins = int(hm[:2]) * 60 + int(hm[3:])
        key = f"{h.get('id')}|{iso}"
        if mins <= now_min and key not in fired and hc.habit_stats(h, today)["due_today"]:
            out.append({"id": h.get("id"), "title": h.get("title"), "key": key, "time": hm})
    return out


def prune_fired(fired: list[str], today: int) -> list[str]:
    iso = hc.iso_of(today)
    return [k for k in fired if k.endswith("|" + iso)]


# --------------------------------------------------------------------------- honest answers (8.0 reliability fix)
# A chat model without tools sometimes writes "Task created: Buy milk" or "I've scheduled the meeting" although nothing was
# done (reproduced 2026-11-27 with llama3.2 on Windows). When an answer claims an app action and no tool ran, the app adds
# a note saying so. The answer itself is kept; nothing is hidden.
ACTION_CLAIM_NOTE = ("Note from Abhify: nothing was actually created or changed. The AI only wrote text; no action ran. "
                     "To let Abhi do this, turn on Abhi actions in the Privacy Center and ask with a phrase like "
                     "\"add event Dentist tomorrow at 9am\" or \"add goal …\".")
_CLAIM_PATTERNS = [
    re.compile(r"\bi(?:'ve| have| just)\s+(?:successfully\s+)?(?:created|added|scheduled|set up|set|saved|booked|logged|started|"
               r"deleted|removed|updated|cancell?ed|marked|checked off)\b", re.I),
    re.compile(r"^[\s>*_#✅✔-]*(?:task|to-?do|reminder|event|meeting|appointment|goal|habit|alarm|timer|focus session)s?\b[\s*_]*"
               r"(?:has been|have been|was|were|is now)?\s*(?:successfully\s+)?(?:created|added|scheduled|set|saved|booked|started)\b", re.I | re.M),
    re.compile(r"\b(?:task|to-?do|reminder|event|meeting|appointment|goal|habit|alarm|timer)s?\b[^.!?\n]{0,40}?\b(?:has|have)\s+been\s+"
               r"(?:successfully\s+)?(?:created|added|scheduled|saved|booked|set)\b", re.I),
]


def claims_action(text: str) -> bool:
    """True when an answer says it performed an app action (created a task, scheduled an event, set a reminder, ...)."""
    t = str(text or "")
    return any(p.search(t) for p in _CLAIM_PATTERNS)


def honest_answer(answer: str, tools_used: list[str] | None) -> tuple[str, bool]:
    """(answer, flagged): when the answer claims an app action but no tool ran, the note is appended once."""
    a = str(answer or "")
    if tools_used or ACTION_CLAIM_NOTE in a or not claims_action(a):
        return a, False
    return a.rstrip() + "\n\n> " + ACTION_CLAIM_NOTE, True
