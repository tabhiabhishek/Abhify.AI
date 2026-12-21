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


# --------------------------------------------------------------------------- 8.3 weekly progress
def weekly(inp: dict[str, Any], today: int) -> dict[str, Any]:
    """The last 7 days (today-6 .. today) next to the 7 days before, from the same records as monthly(): study (skills
    events), focus sessions, habit check-ins, goals completed and Abhi actions done. Read-only. Same rules and cases as
    frontend/os-core.js weekly and Android OsCore.weekly (tests/data/os_cases.json "weekly")."""
    off = int(inp.get("offset") or 0)
    lo, prev_lo = today - 6, today - 13
    learn = {"this": kc._period(inp.get("events") or [], lo, today), "last": kc._period(inp.get("events") or [], prev_lo, lo - 1)}

    def focus_in(a: int, b: int) -> dict[str, int]:
        s = m = 0
        for h in inp.get("focus") or []:
            if h.get("kind") == "focus" and h.get("state") == "completed" and h.get("ended_at") is not None:
                d = _ms_day(h["ended_at"], off)
                if d is not None and a <= d <= b:
                    s += 1
                    m += (fc.elapsed(h, h["ended_at"]) + fc.MIN // 2) // fc.MIN
        return {"sessions": s, "minutes": m}
    focus = {"this": focus_in(lo, today), "last": focus_in(prev_lo, lo - 1)}
    h_this = h_last = 0
    for h in inp.get("habits") or []:
        if h.get("archived"):
            continue
        for c in h.get("checkins") or []:
            try:
                d = hc.day_of(str(c))
            except ValueError:
                continue
            if lo <= d <= today:
                h_this += 1
            elif prev_lo <= d < lo:
                h_last += 1
    goals_done = sum(1 for g in inp.get("goals") or [] if g.get("status") == "done" and lo <= (_ms_day(g.get("updated_at"), off) or -1) <= today)
    acts = 0
    for e in inp.get("actions") or []:
        d = _ms_day(e.get("at"), off)
        if d is not None and lo <= d <= today and e.get("status") in ("done", "undone"):
            acts += 1

    def vs(diff: int) -> str:
        return f" ({_signed(diff)} vs last week)." if diff else " (same as last week)."
    hl: list[str] = []
    lt, ll = learn["this"], learn["last"]
    if lt["active_days"]:
        hl.append(f"You studied on {_pl(lt['active_days'], 'day')} this week" + vs(lt["active_days"] - ll["active_days"]))
    if lt["answered"]:
        hl.append(f"{_pl(lt['answered'], 'practice answer')}, {lt['accuracy']}% correct.")
    if focus["this"]["minutes"]:
        hl.append(f"{focus['this']['minutes']} minutes of focus" + vs(focus["this"]["minutes"] - focus["last"]["minutes"]))
    if h_this:
        hl.append(_pl(h_this, "habit check-in") + vs(h_this - h_last))
    if goals_done:
        hl.append(f"{_pl(goals_done, 'goal')} completed.")
    if acts:
        hl.append(f"{_pl(acts, 'Abhi action')} done.")
    if not hl:
        hl.append("Nothing recorded this week yet. Study, focus, goals and habits will appear here.")
    return {"from": hc.iso_of(lo), "to": hc.iso_of(today), "learning": learn, "focus": focus,
            "habits": {"this": h_this, "last": h_last}, "goals_done": goals_done, "actions_done": acts, "highlights": hl[:6]}


# --------------------------------------------------------------------------- 8.3 today's top 3 priorities
MAX_PRIORITIES = 3


def clean_priorities(items: Any) -> list[dict[str, Any]]:
    """Up to 3 priorities for today: text trimmed (spaces collapsed, at most 120 characters), empty ones dropped, duplicates
    (ignoring case) dropped, done as a bool. More than 3 is an error. Same rule in os-core.js and OsCore.kt."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for it in items or []:
        text = it.get("text") if isinstance(it, dict) else it
        t = " ".join(("" if text is None or isinstance(text, bool) else str(text)).split())[:120]
        if not t or t.lower() in seen:
            continue
        seen.add(t.lower())
        out.append({"text": t, "done": bool(it.get("done")) if isinstance(it, dict) else False})
    if len(out) > MAX_PRIORITIES:
        raise ValueError("Up to 3 priorities a day: keep the ones that matter most.")
    return out


# --------------------------------------------------------------------------- 8.5 connections (explainable links between your items)
STOP_WORDS = frozenset("""that this with from have what your about they will would there their which when were been into more some than them
then these like just also only over such very make made each most other does here much many well could should after before because while
where being using used need want know help please thanks thank abhi abhify chat question answer hello okay sure yes""".split())
MAX_LINKS = 20


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", str(text or "").lower()) if len(w) >= 4 and w not in STOP_WORDS and not w.isdigit()}


def relate(items: list[dict[str, Any]], limit: int = MAX_LINKS) -> dict[str, Any]:
    """Links between your own items (chats, documents, projects, notes, lessons, research) that share distinctive words:
    words found in at least two items but in no more than 30% of them (at least 2). A link needs 2 shared words; its
    reason names up to 3 of them (the rarest first). Local and read-only; same rule and cases as os-core.js relate and
    Android OsCore.relate (os_cases.json "relate")."""
    its = [it for it in items or [] if it.get("id")][:400]
    ws = [_words(f"{it.get('title') or ''} {it.get('text') or ''}") for it in its]
    df: dict[str, int] = {}
    for w in ws:
        for x in w:
            df[x] = df.get(x, 0) + 1
    cap = max(2, (len(its) * 3) // 10)
    links = []
    for i in range(len(its)):
        for j in range(i + 1, len(its)):
            shared = [w for w in ws[i] & ws[j] if 2 <= df[w] <= cap]
            if len(shared) < 2:
                continue
            shared.sort(key=lambda w: (df[w], w))
            links.append({"a": its[i]["id"], "b": its[j]["id"], "score": len(shared), "words": shared[:3],
                          "reason": "Both mention " + ", ".join(shared[:3])})
    links.sort(key=lambda l: (-l["score"], l["a"], l["b"]))
    links = links[:limit]
    used = {x for l in links for x in (l["a"], l["b"])}
    return {"links": links, "items": {it["id"]: {"kind": it.get("kind"), "title": it.get("title")} for it in its if it["id"] in used}}


# --------------------------------------------------------------------------- 9.2 Phase 3: the personal knowledge graph
# Same rules and cases as os-core.js graph and Android OsCore.graph (os_cases.json "graph"). Pure: no storage, no I/O.
# Link kinds, strongest first: "yours" (added by you), "recorded" (a fact the app already stores: this chat is in that
# project, this goal is for that project), "confirmed" (a suggestion you confirmed), "suggested" (shared words; a guess,
# always labelled). Corrections: {"added": [{a, b, note}], "confirmed": ["a|b"], "hidden": ["a|b"]}; a correction whose
# item no longer exists is dropped (returned as "corrections" with "pruned" > 0 so the caller saves the cleaned copy).
REL_LABEL = {"in_project": "is part of", "for_project": "is a goal for", "for_goal": "belongs to", "for_skill": "practises",
             "in_workspace": "is a note in"}
KIND_ORDER = {"yours": 0, "recorded": 1, "confirmed": 2, "suggested": 3}
GRAPH_MAX = 60


def pair_key(a: str, b: str) -> str:
    """The same key whichever way round the link was made."""
    return f"{a}|{b}" if a <= b else f"{b}|{a}"


def clean_corrections(c: Any) -> dict[str, list]:
    c = c if isinstance(c, dict) else {}
    added = [{"a": str(x["a"]), "b": str(x["b"]), "note": str(x.get("note") or "")[:200]}
             for x in (c.get("added") if isinstance(c.get("added"), list) else []) if isinstance(x, dict) and x.get("a") and x.get("b") and x["a"] != x["b"]][:500]
    def keys(v: Any) -> list[str]:                 # "a|b" in either order (8.9 hid links as a|b in list order) -> one key, no repeats
        out: list[str] = []
        for k in (v if isinstance(v, list) else [])[:500]:
            a, sep, b = str(k).partition("|")
            if sep and a and b and a != b and pair_key(a, b) not in out:
                out.append(pair_key(a, b))
        return out
    return {"added": added, "confirmed": keys(c.get("confirmed")), "hidden": keys(c.get("hidden"))}


def graph(items: list[dict[str, Any]], corrections: Any = None, q: str = "", kinds: list[str] | None = None,
          since: int | None = None, until: int | None = None, focus: str | None = None, limit: int = GRAPH_MAX) -> dict[str, Any]:
    """{links, items, corrections, pruned, counts, total}. items: {id, kind, title, text, at?, links?: [{to, rel}]}.
    Filters: q (every word in either item's title or the link's reason), kinds (either end is of one of these kinds),
    since/until (either end's "at", in ms; items without a date don't pass a date filter), focus (links touching that id)."""
    its = [it for it in items or [] if it.get("id")][:400]
    by = {it["id"]: it for it in its}
    c = clean_corrections(corrections)
    before = len(c["added"]) + len(c["confirmed"]) + len(c["hidden"])

    def both(k: str) -> bool:
        a, _, b = k.partition("|")
        return a in by and b in by
    c = {"added": [x for x in c["added"] if x["a"] in by and x["b"] in by],
         "confirmed": [k for k in c["confirmed"] if both(k)], "hidden": [k for k in c["hidden"] if both(k)]}
    pruned = before - (len(c["added"]) + len(c["confirmed"]) + len(c["hidden"]))
    hidden, confirmed = set(c["hidden"]), set(c["confirmed"])

    out: dict[str, dict[str, Any]] = {}

    def put(a: str, b: str, kind: str, reason: str, score: int = 0, rel: str | None = None) -> None:
        k = pair_key(a, b)
        if k in hidden:
            return
        cur = out.get(k)
        if cur is None or KIND_ORDER[kind] < KIND_ORDER[cur["kind"]]:
            a2, b2 = k.split("|", 1)
            out[k] = {"a": a2, "b": b2, "kind": kind, "reason": reason, "score": score, **({"rel": rel} if rel else {})}

    for x in c["added"]:
        put(x["a"], x["b"], "yours", "Linked by you" + (f": {x['note']}" if x["note"] else ""))
    for it in its:
        for r in it.get("links") or []:
            to, rel = r.get("to"), r.get("rel")
            if to in by and to != it["id"]:
                put(it["id"], to, "recorded", f"{it.get('title') or it['id']} {REL_LABEL.get(rel, 'is linked to')} {by[to].get('title') or to}", rel=rel)
    for l in relate(its, 10 ** 6)["links"]:
        k = pair_key(l["a"], l["b"])
        put(l["a"], l["b"], "confirmed" if k in confirmed else "suggested", l["reason"], l["score"])

    words = [w for w in re.findall(r"[a-z0-9]+", str(q or "").lower()) if w]
    ks = set(kinds or [])

    def keep(l: dict[str, Any]) -> bool:
        ends = (by[l["a"]], by[l["b"]])
        if focus and focus not in (l["a"], l["b"]):
            return False
        if ks and not any(e.get("kind") in ks for e in ends):
            return False
        if since is not None or until is not None:
            if not any(e.get("at") is not None and (since is None or e["at"] >= since) and (until is None or e["at"] <= until) for e in ends):
                return False
        if words:
            hay = f"{ends[0].get('title') or ''} {ends[1].get('title') or ''} {l['reason']}".lower()
            if not all(w in hay for w in words):
                return False
        return True

    links = sorted((l for l in out.values() if keep(l)), key=lambda l: (KIND_ORDER[l["kind"]], -l["score"], l["a"], l["b"]))
    total = len(links)
    links = links[:limit]
    used = {x for l in links for x in (l["a"], l["b"])}
    counts: dict[str, int] = {}
    for l in links:
        counts[l["kind"]] = counts.get(l["kind"], 0) + 1
    return {"links": links, "total": total, "counts": counts, "corrections": c, "pruned": pruned,
            "items": {i: {"kind": by[i].get("kind"), "title": by[i].get("title"), "at": by[i].get("at")} for i in sorted(used)}}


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


# --------------------------------------------------------------------------- 8.6 routines (a saved AI task on a schedule you choose)
MAX_ROUTINES = 10


def clean_schedule(s: Any) -> dict[str, Any]:
    """{"type": "daily", "time": "HH:MM"} or {"type": "weekdays", "days": [0 = Monday .. 6], "time": "HH:MM"}."""
    s = s if isinstance(s, dict) else {}
    try:
        t = clean_remind(s.get("time"))
    except ValueError:
        t = None
    if not t:
        raise ValueError("Choose a time for the routine, like 08:30.")
    if s.get("type") == "weekdays":
        raw = s.get("days")
        def day(d: Any) -> int | None:                     # whole numbers, or digit strings; never booleans
            if isinstance(d, bool):
                return None
            if isinstance(d, int):
                return d
            if isinstance(d, str) and d.strip().isdigit() and d.strip().isascii():
                return int(d.strip())
            return None
        vals = [day(d) for d in raw] if isinstance(raw, list) else [None]
        days = [] if any(v is None for v in vals) else sorted(set(vals))
        if not days or any(d < 0 or d > 6 for d in days):
            raise ValueError("Choose at least one weekday.")
        return {"type": "weekdays", "days": days, "time": t}
    if s.get("type") not in (None, "daily"):
        raise ValueError("A routine runs daily or on chosen weekdays.")
    return {"type": "daily", "time": t}


def routine_slot(schedule: dict[str, Any], today: int, now_min: int) -> str | None:
    """Today's run slot ("YYYY-MM-DD HH:MM") once its time has passed and today is a scheduled day; else None."""
    try:
        s = clean_schedule(schedule)
    except ValueError:
        return None
    if s["type"] == "weekdays" and hc.weekday(today) not in s["days"]:
        return None
    mins = int(s["time"][:2]) * 60 + int(s["time"][3:])
    return f"{hc.iso_of(today)} {s['time']}" if mins <= now_min else None


def new_routine_slot(schedule: dict[str, Any], today: int, now_min: int) -> str | None:
    """The slot to record as already handled when a routine is created or rescheduled: today's slot if its time has passed,
    so a new routine first runs at its next scheduled time (never immediately)."""
    return routine_slot(schedule, today, now_min)


def due_routines(routines: list[dict[str, Any]], today: int, now_min: int) -> list[dict[str, Any]]:
    """Routines to run now: switched on, today's slot reached and not run for that slot yet (one run per slot; a slot
    missed while the app was closed runs once when it opens later the same day, never for earlier days)."""
    out = []
    for r in routines or []:
        if r.get("enabled", True) is False:
            continue
        slot = routine_slot(r.get("schedule") or {}, today, now_min)
        if slot and r.get("last_slot") != slot:
            out.append({"id": r.get("id"), "slot": slot})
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
               r"(?:(?:has been|have been|was|were|is now)\s*)?(?:successfully\s+)?(?:created|added|scheduled|set|saved|booked|started)\b", re.I | re.M),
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
