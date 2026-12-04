"""Builds tests/data/os_cases.json (7.9 / 8.0 Personal AI OS rules): inputs with HAND-CHECKED expectations (asserted here
first), then the Python reference output (os_core) recorded so the Web (os-core.js) and Android (OsCore.kt) ports must
match it exactly.
Run: backend\\.venv\\Scripts\\python backend\\tests\\make_os_cases.py"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import actions_core as ac  # noqa: E402
import hub_core as hc  # noqa: E402
import os_core as oc  # noqa: E402

T = 20789                                    # Wednesday 2026-12-02
DAY = 86_400_000
ALL = list(ac.ACTIONS)
NOON = T * DAY + 12 * 3_600_000              # 2026-12-02 12:00 UTC

# ---------------------------------------------------------------- voice-first stop phrases
STOP = [("stop", True), ("Stop.", True), ("Abhi, stop listening", True), ("goodbye!", True), ("That's all", True),
        ("exit voice mode", True), ("stop the timer", False), ("bye bye now", False), ("tell me a story", False), ("", False)]
for t, want in STOP:
    assert oc.is_stop(t) is want, t

# ---------------------------------------------------------------- which messages the model may check
REQ = [("add a reminder to call mom", True), ("Schedule lunch with Sam on friday", True), ("remind me to drink water", True),
       ("add?", False), ("what should I add to my plan?", False), ("tell me a joke", False), ("plan", False),
       ("make me a poem", False), ("Abhi, please book time to study tomorrow", True)]
for t, want in REQ:
    assert oc.looks_like_request(t) is want, t

# ---------------------------------------------------------------- model replies -> proposals (hand-checked)
TEXT = "remind me about the dentist appointment tomorrow at half past nine"
MODEL = [
    ("ok event", TEXT, '{"action":"calendar.add","title":"Dentist appointment","date":"2026-12-03","time":"09:30","minutes":30}', ALL,
     ("calendar.add", {"title": "Dentist appointment", "date": "2026-12-03", "start_min": 570, "minutes": 30})),
    ("event default length, text around json", TEXT, 'Sure! {"action": "calendar.add", "title": "Dentist", "date": "tomorrow", "time": "9:30"} done', ALL,
     ("calendar.add", {"title": "Dentist", "date": "2026-12-03", "start_min": 570, "minutes": 60})),
    ("event all day", "add the dentist to my calendar on 2026-12-10", '{"action":"calendar.add","title":"Dentist","date":"2026-12-10","time":null}', ALL,
     ("calendar.add", {"title": "Dentist", "date": "2026-12-10", "start_min": None, "minutes": None})),
    ("past date refused", TEXT, '{"action":"calendar.add","title":"Dentist","date":"2026-12-01","time":"09:30"}', ALL, None),
    ("bad time refused", TEXT, '{"action":"calendar.add","title":"Dentist","date":"2026-12-03","time":"9.30pm"}', ALL, None),
    ("impossible date", TEXT, '{"action":"calendar.add","title":"Dentist","date":"2026-02-30"}', ALL, None),
    ("title not from the user's words", TEXT, '{"action":"calendar.add","title":"Board meeting","date":"2026-12-03"}', ALL, None),
    ("switched off", TEXT, '{"action":"calendar.add","title":"Dentist","date":"2026-12-03"}', ["goal.create"], None),
    ("never a memory", "save that my pin is 1234", '{"action":"memory.save","text":"my pin is 1234"}', ALL, None),
    ("none", "start writing my essay", '{"action":"none"}', ALL, None),
    ("not json", "start writing my essay", "I think you want a focus session.", ALL, None),
    ("goal", "set myself a target to run a marathon by 2027-04-01", '{"action":"goal.create","title":"Run a marathon","date":"2027-04-01"}', ALL,
     ("goal.create", {"title": "Run a marathon", "target_date": "2027-04-01"})),
    ("goal no date", "set a target to learn piano", '{"action":"goal.create","title":"Learn piano","date":null}', ALL,
     ("goal.create", {"title": "Learn piano", "target_date": None})),
    ("habit", "track drinking water every day", '{"action":"habit.create","title":"Drink water"}', ALL,
     ("habit.create", {"title": "Drink water", "schedule": {"type": "daily"}})),
    ("habit check", "tick off my reading for today", '{"action":"habit.check","title":"Reading"}', ALL,
     ("habit.check", {"title": "Reading", "day": "2026-12-02"})),
    ("focus", "begin a deep work block of 40 minutes for the essay", '{"action":"focus.start","minutes":40,"label":"essay"}', ALL,
     ("focus.start", {"minutes": 40, "label": "essay"})),
    ("focus default", "begin deep work now", '{"action":"focus.start"}', ALL, ("focus.start", {"minutes": 25, "label": ""})),
    ("focus too long", "begin deep work now", '{"action":"focus.start","minutes":600}', ALL, None),
    ("focus fractional", "begin deep work now", '{"action":"focus.start","minutes":12.5}', ALL, None),
    ("focus label not user's", "begin deep work now", '{"action":"focus.start","minutes":30,"label":"taxes"}', ALL, None),
    ("task android", "put buying milk on my list for tomorrow", '{"action":"task.create","title":"Buy milk","date":"tomorrow"}', ALL,
     ("task.create", {"title": "Buy milk", "due": "2026-12-03"})),
]
for name, text, reply, en, want in MODEL:
    plat = "android" if want and want[0] == "task.create" else "windows"
    got = oc.from_model(reply, text, T, plat, en)
    assert (got is None) == (want is None), name
    if want:
        assert (got["action"], got["params"]) == want, (name, got)
        assert got["source"] == "ai" and got["preview"] == ac.preview(*want)
assert oc.from_model('{"action":"task.create","title":"Buy milk"}', "put buy milk on the list", T, "windows", ALL) is None   # to-dos: Android only

# ---------------------------------------------------------------- plans (hand-checked)
w = oc.plan("plan my week", T, "windows", ALL)
assert w["kind"] == "week" and len(w["steps"]) == 6
assert [s["params"]["date"] for s in w["steps"]] == ["2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-09"]
assert w["steps"][0]["params"] == {"title": "Focus block", "date": "2026-12-03", "start_min": 540, "minutes": 50}
assert w["steps"][5]["params"] == {"title": "Weekly review", "date": "2026-12-09", "start_min": 1020, "minutes": 30}
i = oc.plan("prepare for interview as Data Analyst on 2026-12-06", T, "web", ALL)
assert i["title"] == "Interview preparation: Data Analyst"
assert [(s["action"], s["params"].get("date") or s["params"].get("target_date")) for s in i["steps"]] == [
    ("goal.create", "2026-12-06"), ("calendar.add", "2026-12-03"), ("calendar.add", "2026-12-04"), ("calendar.add", "2026-12-05"), ("calendar.add", "2026-12-06")]
i2 = oc.plan("plan interview on tomorrow", T, "web", ALL)                 # practice days in the past are skipped
assert [s["params"]["title"] for s in i2["steps"]] == ["Interview prep", "Interview"]
assert oc.plan("plan interview on today", T, "web", ALL) is None
s = oc.plan("plan study for SQL by 2026-12-12", T, "android", ALL)
assert [x["action"] for x in s["steps"]] == ["goal.create", "habit.create"] + ["calendar.add"] * 5
assert [x["params"]["date"] for x in s["steps"][2:]] == ["2026-12-03", "2026-12-05", "2026-12-07", "2026-12-09", "2026-12-11"]
s2 = oc.plan("plan my revision for statistics by 2027-01-30", T, "android", ALL)
assert len(s2["steps"]) == 2 + oc.PLAN_MAX_SESSIONS
only = oc.plan("plan my week", T, "windows", ["goal.create"])
assert only is None                                                      # no step allowed -> no plan
part = oc.plan("plan study for SQL by 2026-12-12", T, "windows", ["calendar.add"])
assert [x["allowed"] for x in part["steps"]] == [False, False] + [True] * 5
assert oc.plan("plan my week", T, "windows", []) is None
assert oc.plan("plan study for SQL by 2026-12-03", T, "windows", ALL) is None   # too soon
assert oc.plan("plan study for SQL by 2026-02-30", T, "windows", ALL) is None

PLANS = [("plan my week", "windows", ALL), ("Abhi, plan this week.", "android", ["calendar.add"]),
         ("prepare for interview as Data Analyst on 2026-12-06", "web", ALL), ("plan interview on tomorrow", "web", ALL),
         ("prepare me for my interview for Senior QA at Acme on 2026-12-20", "windows", ALL), ("plan interview on today", "web", ALL),
         ("plan study for SQL by 2026-12-12", "android", ALL), ("plan my revision for statistics by 2027-01-30", "android", ALL),
         ("plan study for SQL by 2026-12-12", "windows", ["calendar.add"]), ("plan my week", "windows", ["goal.create"]),
         ("plan my week", "windows", []), ("plan study for SQL by 2026-12-03", "windows", ALL), ("plan study for SQL by 2026-02-30", "windows", ALL),
         ("plan a trip to Goa", "windows", ALL)]

# ---------------------------------------------------------------- monthly review (hand-checked)
def at(day, h=12):
    return day * DAY + h * 3_600_000


EMPTY = oc.monthly({}, T)
assert EMPTY["from"] == "2026-11-03" and EMPTY["to"] == "2026-12-02"
assert EMPTY["highlights"] == ["Nothing recorded in the last 30 days yet. Study, focus, goals and habits will appear here."]
INP = {
    "offset": 330,
    "events": [{"day": T, "kind": "lesson", "n": 2}, {"day": T - 3, "kind": "answer", "n": 4, "ok": 3}, {"day": T - 10, "kind": "active", "n": 0},
               {"day": T - 40, "kind": "lesson", "n": 1}, {"day": T - 31, "kind": "seconds", "n": 600}],
    "focus": [{"id": "f1", "kind": "focus", "state": "completed", "planned_ms": 25 * 60_000, "paused_at": None, "started_at": at(T - 1, 9), "ended_at": at(T - 1, 9) + 25 * 60_000, "paused_total_ms": 0},
              {"id": "f2", "kind": "focus", "state": "completed", "planned_ms": 50 * 60_000, "paused_at": None, "started_at": at(T - 5, 9), "ended_at": at(T - 5, 9) + 50 * 60_000, "paused_total_ms": 0},
              {"id": "f3", "kind": "short_break", "state": "completed", "planned_ms": 5 * 60_000, "paused_at": None, "started_at": at(T - 1, 10), "ended_at": at(T - 1, 10) + 5 * 60_000, "paused_total_ms": 0},
              {"id": "f4", "kind": "focus", "state": "cancelled", "planned_ms": 25 * 60_000, "paused_at": None, "started_at": at(T - 2, 9), "ended_at": at(T - 2, 9) + 5 * 60_000, "paused_total_ms": 0},
              {"id": "f5", "kind": "focus", "state": "completed", "planned_ms": 25 * 60_000, "paused_at": None, "started_at": at(T - 45, 9), "ended_at": at(T - 45, 9) + 25 * 60_000, "paused_total_ms": 0}],
    "goals": [{"id": "g1", "title": "Ship", "status": "done", "updated_at": at(T - 2), "progress": 100},
              {"id": "g2", "title": "Run", "status": "active", "target_date": "2026-11-30", "progress": 40, "milestones": []},
              {"id": "g3", "title": "Read", "status": "active", "target_date": "2027-01-01", "milestones": [{"done": True}, {"done": False}, {"done": False}]},
              {"id": "g4", "title": "Old", "status": "done", "updated_at": at(T - 50)},
              {"id": "g5", "title": "Gone", "status": "archived"}],
    "habits": [{"id": "h1", "title": "Walk", "schedule": {"type": "daily"}, "created": "2026-11-25",
                "checkins": ["2026-11-25", "2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01"]},
               {"id": "h2", "title": "Floss", "schedule": {"type": "daily"}, "created": "2026-11-28", "checkins": ["2026-11-29"]},
               {"id": "h3", "title": "Gym", "schedule": {"type": "weekly", "times": 3}, "created": "2026-11-01", "checkins": ["2026-12-01"]},
               {"id": "h4", "title": "Hidden", "archived": True, "checkins": []}],
    "actions": [{"id": "a1", "action": "goal.create", "status": "done", "at": at(T - 1)}, {"id": "a2", "action": "focus.start", "status": "undone", "at": at(T - 3)},
                {"id": "a3", "action": "goal.create", "status": "declined", "at": at(T - 3)}, {"id": "a4", "action": "goal.create", "status": "done", "at": at(T - 40)}],
}
M = oc.monthly(INP, T)
assert M["learning"]["this"] == {"active_days": 3, "lessons": 2, "minutes": 0, "answered": 4, "correct": 3, "accuracy": 75}
assert M["learning"]["last"]["active_days"] == 2 and M["learning"]["last"]["minutes"] == 10
assert M["focus"] == {"this": {"sessions": 2, "minutes": 75}, "last": {"sessions": 1, "minutes": 25}}
assert M["goals"] == {"active": 2, "done_recent": 1, "overdue": 1, "avg_progress": 37}       # (40 + 33) / 2 = 36.5 -> 37
assert [h["title"] for h in M["habits"]] == ["Walk", "Floss", "Gym"]
assert M["habits"][0]["rate_30"] == 100 and M["habits"][1]["rate_30"] == 25                   # Floss: 1 of 4 due days (28..1; today open)
assert M["habits"][2]["rate_30"] is None and M["habits"][2]["week_done"] == 1
assert M["actions"] == {"done": 2, "undone": 1}
assert M["highlights"] == ["You studied on 3 days (+1 vs the 30 days before).", "4 practice answers, 75% correct.",
                           "75 minutes of focus in 2 sessions.", "1 goal completed.", "1 goal past the target date.",
                           'Best habit: "Walk" (100% of due days).']

# ---------------------------------------------------------------- 8.3 weekly progress (hand-checked, same INP)
WE = oc.weekly({}, T)
assert WE["from"] == "2026-11-26" and WE["to"] == "2026-12-02" and WE["habits"] == {"this": 0, "last": 0}
assert WE["highlights"] == ["Nothing recorded this week yet. Study, focus, goals and habits will appear here."]
W = oc.weekly(INP, T)
assert W["learning"]["this"]["active_days"] == 2 and W["learning"]["this"]["answered"] == 4 and W["learning"]["last"]["active_days"] == 1
assert W["focus"] == {"this": {"sessions": 2, "minutes": 75}, "last": {"sessions": 0, "minutes": 0}}
assert W["habits"] == {"this": 8, "last": 1}             # Walk 26.11-01.12 (6) + Floss + Gym; Walk 25.11 is last week
assert W["goals_done"] == 1 and W["actions_done"] == 2   # declined and 40-day-old actions don't count
assert W["highlights"] == ["You studied on 2 days this week (+1 vs last week).", "4 practice answers, 75% correct.",
                           "75 minutes of focus (+75 vs last week).", "8 habit check-ins (+7 vs last week).", "1 goal completed.",
                           "2 Abhi actions done."]

# ---------------------------------------------------------------- 8.3 today's top 3 priorities (hand-checked)
PRIO = [["  Ship   the   report ", {"text": "Call mum", "done": True}, ""], [{"text": "a"}, {"text": "A"}, {"text": "b"}], ["x" * 130], [], None,
        ["x" * 119 + "😀😀", 0, {"text": None}]]                        # review: 120 code points everywhere; 0 is "0"; None dropped
assert oc.clean_priorities(PRIO[5]) == [{"text": "x" * 119 + "😀", "done": False}, {"text": "0", "done": False}]
assert oc.clean_priorities(PRIO[0]) == [{"text": "Ship the report", "done": False}, {"text": "Call mum", "done": True}]
assert oc.clean_priorities(PRIO[1]) == [{"text": "a", "done": False}, {"text": "b", "done": False}]       # duplicates ignore case
assert oc.clean_priorities(PRIO[2]) == [{"text": "x" * 120, "done": False}]
assert oc.clean_priorities(None) == []
PRIO_BAD = [["one", "two", "three", "four"]]
try:
    oc.clean_priorities(PRIO_BAD[0])
    raise AssertionError("4 priorities")
except ValueError:
    pass

# ---------------------------------------------------------------- 8.5 connections (hand-checked)
REL = [{"id": "c1", "kind": "conversation", "title": "Kubernetes autoscaling", "text": "How do I scale pods with the horizontal autoscaler in kubernetes"},
       {"id": "d1", "kind": "document", "title": "runbook.pdf", "text": "Kubernetes autoscaling runbook: horizontal pod autoscaler settings"},
       {"id": "p1", "kind": "project", "title": "Project: Thesis", "text": "Write chapter on transformers attention"},
       {"id": "n1", "kind": "note", "title": "Attention notes", "text": "transformers attention heads and positional encoding"},
       {"id": "x1", "kind": "note", "title": "Shopping", "text": "milk bread eggs 2026"},
       {"id": "", "kind": "note", "title": "no id", "text": "kubernetes autoscaling"}]
RL = oc.relate(REL)
assert [(l["a"], l["b"], l["score"]) for l in RL["links"]] == [("c1", "d1", 4), ("p1", "n1", 2)]   # kubernetes is in 2 of 5 = cap 2: counts
assert RL["links"][0]["reason"] == "Both mention autoscaler, autoscaling, horizontal"                # 3 words, rarest then a-z
assert RL["links"][1]["words"] == ["attention", "transformers"] and "x1" not in RL["items"]
assert oc.relate([]) == {"links": [], "items": {}} and oc.relate(REL, 1)["links"] == RL["links"][:1]
REL3 = [{"id": "doc:😀", "title": "", "text": "crimson cobalt"}, {"id": "doc:～", "title": "", "text": "emerald magenta"},
        {"id": "doc:q", "title": "", "text": "crimson cobalt"}, {"id": "doc:r", "title": "", "text": "emerald magenta"},
        {"id": "doc:s", "title": "", "text": "walnut"}, {"id": "doc:t", "title": "", "text": "maple"},
        {"id": "doc:u", "title": "", "text": "birch"}]                                            # review: ties ordered by code point
assert [l["a"] for l in oc.relate(REL3)["links"]] == ["doc:～", "doc:😀"]   # U+FF5E < U+1F600 by code point
REL2 = [{"id": f"i{k}", "title": "python notes", "text": "python language tips"} for k in range(4)]       # words in every item are not distinctive
assert oc.relate(REL2)["links"] == []

# ---------------------------------------------------------------- 8.6 routines (hand-checked; T is Wednesday 2026-12-02)
assert oc.clean_schedule({"time": "7:05"}) == {"type": "daily", "time": "07:05"}
assert oc.clean_schedule({"type": "weekdays", "days": [4, 0, 0], "time": "18:00"}) == {"type": "weekdays", "days": [0, 4], "time": "18:00"}
SCHED_BAD = [{}, {"time": "25:00"}, {"type": "weekdays", "days": [], "time": "08:00"}, {"type": "weekdays", "days": [7], "time": "08:00"},
             {"type": "hourly", "time": "08:00"}, {"type": "weekdays", "days": ["x"], "time": "08:00"},
             {"type": "weekdays", "days": "135", "time": "08:00"}, {"type": "weekdays", "days": [True], "time": "08:00"},   # review: strict on all platforms
             {"type": "weekdays", "days": [1.5], "time": "08:00"}]
assert oc.clean_schedule({"type": "weekdays", "days": [" 1", "3"], "time": "8:00"}) == {"type": "weekdays", "days": [1, 3], "time": "08:00"}
for bad in SCHED_BAD:
    try:
        oc.clean_schedule(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
assert oc.routine_slot({"time": "08:00"}, T, 8 * 60) == "2026-12-02 08:00" and oc.routine_slot({"time": "08:00"}, T, 8 * 60 - 1) is None
assert oc.routine_slot({"type": "weekdays", "days": [0, 4], "time": "08:00"}, T, 600) is None              # not a Wednesday routine
ROUT = [{"id": "r1", "schedule": {"time": "08:00"}, "last_slot": "2026-12-01 08:00"},                       # yesterday's run: due again
        {"id": "r2", "schedule": {"time": "08:00"}, "last_slot": "2026-12-02 08:00"},                       # already ran today
        {"id": "r3", "schedule": {"time": "08:00"}, "enabled": False},                                      # paused
        {"id": "r4", "schedule": {"type": "weekdays", "days": [2], "time": "09:30"}},                       # Wednesday, never ran
        {"id": "r5", "schedule": {"time": "23:00"}},                                                        # later today
        {"id": "r6", "schedule": {"time": "bad"}},                                                          # broken: skipped
        {"id": "r7", "schedule": {"time": "08:00"}, "enabled": None}]                                       # only False pauses
assert oc.due_routines(ROUT, T, 10 * 60) == [{"id": "r1", "slot": "2026-12-02 08:00"}, {"id": "r4", "slot": "2026-12-02 09:30"}, {"id": "r7", "slot": "2026-12-02 08:00"}]
assert oc.new_routine_slot({"time": "08:00"}, T, 600) == "2026-12-02 08:00" and oc.new_routine_slot({"time": "11:00"}, T, 600) is None

# ---------------------------------------------------------------- habit reminders (hand-checked)
assert oc.clean_remind("8:05") == "08:05" and oc.clean_remind("") is None and oc.clean_remind(None) is None
for bad in ("24:00", "8", "08:60", "8am"):
    try:
        oc.clean_remind(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
HAB = [{"id": "h1", "title": "Walk", "schedule": {"type": "daily"}, "remind": "08:00", "checkins": []},
       {"id": "h2", "title": "Read", "schedule": {"type": "daily"}, "remind": "21:00", "checkins": []},
       {"id": "h3", "title": "Floss", "schedule": {"type": "daily"}, "remind": "07:00", "checkins": ["2026-12-02"]},
       {"id": "h4", "title": "Swim", "schedule": {"type": "weekdays", "days": [0, 4]}, "remind": "06:00", "checkins": []},
       {"id": "h5", "title": "Gym", "schedule": {"type": "weekly", "times": 1}, "remind": "06:00", "checkins": ["2026-11-30"]},
       {"id": "h6", "title": "Yoga", "schedule": {"type": "daily"}, "remind": "09:00", "checkins": []},
       {"id": "h7", "title": "Old", "archived": True, "schedule": {"type": "daily"}, "remind": "06:00", "checkins": []},
       {"id": "h8", "title": "Broken", "schedule": {"type": "daily"}, "remind": "99:99", "checkins": []}]
R = oc.due_reminders(HAB, T, 9 * 60 + 30, ["h6|2026-12-02", "h1|2026-12-01"])
assert [r["id"] for r in R] == ["h1"]                     # h2 later, h3 done, h4 not today (Wed), h5 week met, h6 fired, h7 archived, h8 bad
assert R[0] == {"id": "h1", "title": "Walk", "key": "h1|2026-12-02", "time": "08:00"}
assert oc.prune_fired(["h6|2026-12-02", "h1|2026-12-01"], T) == ["h6|2026-12-02"]

REMIND = [(HAB, 9 * 60 + 30, ["h6|2026-12-02", "h1|2026-12-01"]), (HAB, 21 * 60, []), (HAB, 0, []), (HAB, 23 * 60 + 59, ["h1|2026-12-02", "h2|2026-12-02"])]

# ---------------------------------------------------------------- honest answers (hand-checked)
CLAIMS = [("Task created: **Buy Milk**\n* Status: Pending", True), ("I've scheduled the meeting for 3 pm.", True),
          ("✅ Reminder set for tomorrow at 9:00.", True), ("Your event has been added to the calendar.", True),
          ("I have successfully created the goal.", True), ("Done! I just added it to your to-do list.", True),
          ("To create a task, open Projects and press Add.", False), ("A new law has been created in France.", False),
          ("You could set a reminder for 9am.", False), ("I can't create tasks, but here is a plan.", False), ("", False),
          ("The meeting was scheduled by the board last year in the report.", False)]
for t, want in CLAIMS:
    assert oc.claims_action(t) is want, t
ha, fl = oc.honest_answer("Task created: Buy milk", [])
assert fl and ha.endswith(oc.ACTION_CLAIM_NOTE) and ha.startswith("Task created: Buy milk\n\n> ")
assert oc.honest_answer("Task created: Buy milk", ["save_memory"]) == ("Task created: Buy milk", False)   # a tool really ran
assert oc.honest_answer(ha, []) == (ha, False)                                                           # never twice

# ---------------------------------------------------------------- record the reference output
out = {
    "today": T,
    "stop": [{"text": t, "want": oc.is_stop(t)} for t, _ in STOP],
    "request": [{"text": t, "want": oc.looks_like_request(t)} for t, _ in REQ],
    "prompt": [{"text": TEXT, "allowed": ALL, "want": oc.suggest_prompt(TEXT, T, ALL)},
               {"text": "begin focus", "allowed": ["focus.start", "memory.save"], "want": oc.suggest_prompt("begin focus", T, ["focus.start", "memory.save"])}],
    "model": [{"name": n, "text": t, "reply": r, "enabled": e, "platform": "android" if w and w[0] == "task.create" else "windows",
               "want": oc.from_model(r, t, T, "android" if w and w[0] == "task.create" else "windows", e)} for n, t, r, e, w in MODEL]
             + [{"name": "to-do on windows", "text": "put buy milk on the list", "reply": '{"action":"task.create","title":"Buy milk"}', "enabled": ALL,
                 "platform": "windows", "want": None}],
    "plans": [{"text": t, "platform": p, "enabled": e, "want": oc.plan(t, T, p, e)} for t, p, e in PLANS],
    "monthly": [{"input": {}, "want": EMPTY}, {"input": INP, "want": M}],
    "weekly": [{"input": {}, "want": WE}, {"input": INP, "want": W}],
    "priorities": [{"items": x, "want": oc.clean_priorities(x)} for x in PRIO] + [{"items": x, "error": True} for x in PRIO_BAD],
    "relate": [{"items": REL3, "limit": 20, "want": oc.relate(REL3)}, {"items": REL, "limit": 20, "want": RL}, {"items": REL, "limit": 1, "want": oc.relate(REL, 1)}, {"items": REL2, "limit": 20, "want": oc.relate(REL2)}],
    "schedule": [{"value": v, "want": oc.clean_schedule(v)} for v in ({"time": "7:05"}, {"type": "weekdays", "days": [4, 0, 0], "time": "18:00"}, {"type": "daily", "time": "00:00"},
                                                                      {"type": "weekdays", "days": [" 1", "3"], "time": "8:00"})]
                + [{"value": v, "error": True} for v in SCHED_BAD],
    "routines_due": [{"routines": ROUT, "now_min": n, "want": oc.due_routines(ROUT, T, n)} for n in (0, 8 * 60, 10 * 60, 23 * 60 + 59)],
    "routine_slot": [{"schedule": sc, "now_min": n, "want": oc.routine_slot(sc, T, n)} for sc, n in (({"time": "08:00"}, 480), ({"time": "08:00"}, 479),
                     ({"type": "weekdays", "days": [0, 4], "time": "08:00"}, 600), ({"type": "weekdays", "days": [2], "time": "08:00"}, 600))],
    "remind_clean": [{"value": v, "want": oc.clean_remind(v)} for v in ("8:05", "23:59", "00:00", "", None)] + [{"value": v, "error": True} for v in ("24:00", "8", "08:60", "8am")],
    "remind_due": [{"habits": h, "now_min": n, "fired": f, "want": oc.due_reminders(h, T, n, f)} for h, n, f in REMIND],
    "claims": [{"text": t, "want": oc.claims_action(t)} for t, _ in CLAIMS],
    "honest": [{"answer": x, "tools": tl, "want": list(oc.honest_answer(x, tl))} for x, tl in (("Task created: Buy milk", []), ("Task created: Buy milk", ["save_memory"]),
               (ha, []), ("Here is a plan.", []))],
    "note": oc.ACTION_CLAIM_NOTE,
    "prune": [{"fired": ["h6|2026-12-02", "h1|2026-12-01"], "want": oc.prune_fired(["h6|2026-12-02", "h1|2026-12-01"], T)}],
}
(HERE / "data" / "os_cases.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print("os_cases.json:", {k: len(v) for k, v in out.items() if isinstance(v, list)})
