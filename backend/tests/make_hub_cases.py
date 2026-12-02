"""Builds tests/data/hub_cases.json: inputs with HAND-CHECKED facts (asserted here first), then the Python reference output
(hub_core) recorded so the Web (hub-core.js) and Android (HubCore.kt) ports must match it exactly.
Run: backend\\.venv\\Scripts\\python backend\\tests\\make_hub_cases.py"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import hub_core  # noqa: E402

TODAY = "2026-12-02"                       # a Wednesday, epoch day 20789
T = hub_core.day_of(TODAY)
assert T == 20789 and hub_core.weekday(T) == 2 and hub_core.iso_of(T) == TODAY


def days(a, b):
    return [hub_core.iso_of(d) for d in range(hub_core.day_of(a), hub_core.day_of(b) + 1)]


HABITS = [
    {"name": "daily, today still open", "habit": {"id": "h1", "title": "Read", "schedule": {"type": "daily"}, "created": "2026-11-25",
                                                  "checkins": ["2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01"]},
     "hand": {"current": 4, "best": 4, "rate_7": 67, "rate_30": 57, "due_today": True, "done_today": False}},
    {"name": "daily, done today", "habit": {"id": "h2", "title": "Walk", "schedule": {"type": "daily"}, "created": "2026-11-30",
                                            "checkins": ["2026-12-01", "2026-12-02"]},
     "hand": {"current": 2, "best": 2, "rate_7": 67, "due_today": False, "done_today": True}},
    {"name": "Mon/Wed/Fri skips other days", "habit": {"id": "h3", "title": "Gym", "schedule": {"type": "weekdays", "days": [0, 2, 4]},
                                                       "created": "2026-11-23", "checkins": ["2026-11-23", "2026-11-25", "2026-11-27", "2026-11-30", "2026-12-02"]},
     "hand": {"current": 5, "best": 5, "rate_7": 100, "due_today": False}},
    {"name": "a missed day ends the run, best kept", "habit": {"id": "h4", "title": "Journal", "schedule": {"type": "daily"}, "created": "2026-11-10",
                                                               "checkins": days("2026-11-10", "2026-11-20") + ["2026-11-30", "2026-12-01"]},
     "hand": {"current": 2, "best": 11}},
    {"name": "3 times a week, three weeks met", "habit": {"id": "h5", "title": "Run", "schedule": {"type": "weekly", "times": 3}, "created": "2026-11-16",
                                                         "checkins": ["2026-11-16", "2026-11-18", "2026-11-20", "2026-11-23", "2026-11-24", "2026-11-26",
                                                                      "2026-11-30", "2026-12-01", "2026-12-02"]},
     "hand": {"unit": "weeks", "current": 3, "best": 3, "week_done": 3, "due_today": False, "done_today": True}},
    {"name": "3 times a week, this week still open", "habit": {"id": "h6", "title": "Swim", "schedule": {"type": "weekly", "times": 3}, "created": "2026-11-16",
                                                              "checkins": ["2026-11-16", "2026-11-18", "2026-11-20", "2026-11-23", "2026-11-24", "2026-11-26", "2026-11-30"]},
     "hand": {"current": 2, "best": 2, "week_done": 1, "week_target": 3, "due_today": True}},
    {"name": "new habit, nothing yet", "habit": {"id": "h7", "title": "Stretch", "schedule": {"type": "daily"}, "created": TODAY, "checkins": []},
     "hand": {"current": 0, "best": 0, "rate_7": None, "rate_30": None, "due_today": True}},
    {"name": "check-in before the created date counts from that day", "habit": {"id": "h8", "title": "Water", "schedule": {"type": "daily"},
                                                                                "created": "2026-12-01", "checkins": ["2026-11-29", "2026-11-30", "2026-12-01"]},
     "hand": {"current": 3, "best": 3}},
]
for c in HABITS:
    got = hub_core.habit_stats(c["habit"], T)
    for k, v in c["hand"].items():
        assert got[k] == v, (c["name"], k, got[k], v)
    c["expect"] = got

TOGGLE = [
    {"name": "check today", "checkins": ["2026-12-01"], "day": TODAY, "expect": ["2026-12-01", TODAY]},
    {"name": "uncheck", "checkins": ["2026-12-01", TODAY], "day": "2026-12-01", "expect": [TODAY]},
    {"name": "seven days ago is allowed", "checkins": [], "day": "2026-11-25", "expect": ["2026-11-25"]},
    {"name": "eight days ago is refused", "checkins": [], "day": "2026-11-24", "expect": "error"},
    {"name": "the future is refused", "checkins": [], "day": "2026-12-03", "expect": "error"},
]
for c in TOGGLE:
    try:
        got = hub_core.toggle(c["checkins"], c["day"], T)
    except ValueError:
        got = "error"
    assert got == c["expect"], c

GOALS = [
    {"name": "1 of 3", "goal": {"milestones": [{"done": True}, {"done": False}, {"done": False}]}, "expect": 33},
    {"name": "2 of 3 rounds up", "goal": {"milestones": [{"done": True}, {"done": True}, {"done": False}]}, "expect": 67},
    {"name": "1 of 2", "goal": {"milestones": [{"done": True}, {"done": False}]}, "expect": 50},
    {"name": "all done", "goal": {"milestones": [{"done": True}] * 3}, "expect": 100},
    {"name": "manual", "goal": {"milestones": [], "progress": 45}, "expect": 45},
    {"name": "manual is capped", "goal": {"progress": 150}, "expect": 100},
    {"name": "nothing yet", "goal": {}, "expect": 0},
]
for c in GOALS:
    assert hub_core.goal_progress(c["goal"]) == c["expect"], c

NOW = 1796191200000                         # 2026-12-02T06:00:00Z = 11:30 in India (offset 330)
OFF = 330
assert hub_core.today(NOW, OFF) == T
EVENTS = [
    {"title": "UTC meeting", "all_day": False, "start": "2026-12-02T04:00:00", "end": "2026-12-02T05:00:00", "offset": 0, "rrule": None, "location": "Room 1"},
    {"title": "Lunch", "all_day": False, "start": "2026-12-02T14:00:00", "end": "2026-12-02T15:00:00", "offset": 330, "rrule": None},
    {"title": "Floating", "all_day": False, "start": "2026-12-02T08:00:00", "end": "2026-12-02T08:30:00", "offset": None, "rrule": None},
    {"title": "Holiday", "all_day": True, "start": "2026-12-02", "end": "2026-12-03", "rrule": None},
    {"title": "Conference", "all_day": True, "start": "2026-11-30", "end": "2026-12-05", "rrule": None},
    {"title": "Weekly sync", "all_day": False, "start": "2026-11-04T07:00:00", "end": "2026-11-04T07:15:00", "offset": 330, "rrule": "FREQ=WEEKLY;BYDAY=WE"},
    {"title": "Tomorrow", "all_day": False, "start": "2026-12-03T10:00:00", "end": "2026-12-03T11:00:00", "offset": 330, "rrule": None},
    {"title": "Late call", "all_day": False, "start": "2026-12-01T20:00:00", "end": "2026-12-01T20:45:00", "offset": 0, "rrule": None},
    {"title": "After midnight", "all_day": False, "start": "2026-12-02T19:00:00", "end": "2026-12-02T20:00:00", "offset": 0, "rrule": None},
    {"title": "Old daily", "all_day": False, "start": "2026-11-01T06:00:00", "end": "2026-11-01T06:10:00", "offset": 330, "rrule": "FREQ=DAILY;COUNT=5"},
]
AGENDA = hub_core.agenda(EVENTS, NOW, OFF)
assert [(a["title"], a["start"], a["end"]) for a in AGENDA] == [
    ("Conference", None, None), ("Holiday", None, None), ("Late call", "01:30", "02:15"), ("Weekly sync", "07:00", "07:15"),
    ("Floating", "08:00", "08:30"), ("UTC meeting", "09:30", "10:30"), ("Lunch", "14:00", "15:00")], AGENDA

FOCUS = {"today_minutes": 50, "today_sessions": 2, "week_minutes": 180, "week_sessions": 7, "week": [0, 25, 30, 25, 0, 50, 50]}
GOAL_LIST = [
    {"id": "g1", "title": "Learn Spanish", "status": "active", "target_date": "2027-03-01", "milestones": [{"id": "m1", "title": "A1", "done": True}, {"id": "m2", "title": "A2", "done": False}]},
    {"id": "g2", "title": "Ship 7.5", "status": "active", "target_date": "2026-11-30", "milestones": [], "progress": 80},
    {"id": "g3", "title": "Read 12 books", "status": "active", "milestones": [], "progress": 25},
    {"id": "g4", "title": "Emergency fund", "status": "active", "target_date": "2026-12-20", "milestones": [{"id": "m", "title": "x", "done": False}]},
    {"id": "g5", "title": "Old goal", "status": "done", "milestones": []},
]
BASE = {"now": NOW, "offset_min": OFF, "events": EVENTS, "focus": FOCUS, "goals": GOAL_LIST,
        "habits": [HABITS[0]["habit"], HABITS[2]["habit"], HABITS[4]["habit"], {**HABITS[1]["habit"], "archived": True}],
        "study": [{"title": "Python", "done": 3, "total": 10, "streak": 4}, {"title": "Empty", "done": 0, "total": 0, "streak": 0}],
        "memories": [{"text": "I want to run a marathon next year"}, {"text": "learn spanish"}, {"text": "  "}]}
SECTIONS = [
    {"name": "everything", "input": BASE},
    {"name": "memories permission off", "input": {**BASE, "memories": None}},
    {"name": "nothing recorded yet", "input": {"now": NOW, "offset_min": OFF, "events": [], "focus": {"today_minutes": 0, "today_sessions": 0, "week_minutes": 0,
                                                                                                      "week_sessions": 0, "week": [0] * 7},
                                                "goals": [], "habits": [], "study": [], "memories": []}},
]
for c in SECTIONS:
    c["expect"] = hub_core.sections(c["input"])
full = {s["id"]: [i["text"] for i in s["items"]] for s in SECTIONS[0]["expect"]}
assert list(full) == ["agenda", "focus", "goals", "habits", "study", "memories"], list(full)
assert full["agenda"][0] == "All day · Conference" and full["agenda"][2] == "01:30–02:15 · Late call" and full["agenda"][-1] == "+1 more"
assert full["focus"] == ["Today: 50 min in 2 sessions", "Last 7 days: 180 min"]
assert full["goals"] == ["Ship 7.5 — 80% · overdue since 2026-11-30", "Emergency fund — 0% · due 2026-12-20",
                         "Learn Spanish — 50% · due 2027-03-01", "+1 more active"], full["goals"]
assert full["habits"] == ["Still to do today: Read", "Done today: Gym, Run", "Gym: 5-day streak"], full["habits"]
assert full["study"] == ["Python — 3/10 lessons · 4-day streak"]
assert full["memories"] == ["I want to run a marathon next year"]
assert "memories" not in [s["id"] for s in SECTIONS[1]["expect"]]
assert SECTIONS[2]["expect"] == []

out = {"spec": "7.5 Hub rules, shared by backend/hub_core.py, frontend/hub-core.js and Android hub/HubCore.kt. Today = "
               f"{TODAY} (epoch day {T}). Hand-checked facts are asserted in make_hub_cases.py; values are the Python reference output.",
       "today": TODAY, "habits": HABITS, "toggle": TOGGLE, "goals": GOALS,
       "agenda": {"now": NOW, "offset_min": OFF, "events": EVENTS, "expect": AGENDA}, "sections": SECTIONS}
(HERE / "data" / "hub_cases.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print("hub_cases.json:", len(HABITS), "habits,", len(TOGGLE), "toggles,", len(GOALS), "goals,", len(AGENDA), "agenda items,", len(SECTIONS), "section cases")
