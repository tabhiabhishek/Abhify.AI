"""Builds tests/data/actions_cases.json: phrases with HAND-CHECKED expected proposals (asserted here first), then the Python
reference output (actions_core) recorded so the Web (actions-core.js) and Android (ActionsCore.kt) ports must match it.
Run: backend\\.venv\\Scripts\\python backend\\tests\\make_actions_cases.py"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import actions_core as ac  # noqa: E402

T = 20789                                    # Wednesday 2026-12-02
ALL = list(ac.ACTIONS)

# (phrase, platform, hand-checked (action, params) or None)
PHRASES = [
    ("add goal Learn Spanish by 2027-03-01", "windows", ("goal.create", {"title": "Learn Spanish", "target_date": "2027-03-01"})),
    ("Abhi, please create a new goal: run a 10k.", "web", ("goal.create", {"title": "run a 10k", "target_date": None})),
    ("set goal finish thesis by tomorrow", "android", ("goal.create", {"title": "finish thesis", "target_date": "2026-12-03"})),
    ("add habit read 20 minutes", "windows", ("habit.create", {"title": "read 20 minutes", "schedule": {"type": "daily"}})),
    ("check off habit Read", "android", ("habit.check", {"title": "Read", "day": "2026-12-02"})),
    ("mark my habit walk as done", "web", ("habit.check", {"title": "walk", "day": "2026-12-02"})),
    ("start focus", "windows", ("focus.start", {"minutes": 25, "label": ""})),
    ("focus 45 min on the report", "android", ("focus.start", {"minutes": 45, "label": "the report"})),
    ("start a focus session for 50 minutes", "web", ("focus.start", {"minutes": 50, "label": ""})),
    ("focus", "windows", None),                                                    # needs "start" or minutes
    ("focus 500 min", "windows", None),                                            # over 180
    ("add event Dentist on 2026-12-05 at 9:30am for 45 min", "windows",
     ("calendar.add", {"title": "Dentist", "date": "2026-12-05", "start_min": 570, "minutes": 45})),
    ("schedule a meeting Team sync tomorrow at 14:00", "android", ("calendar.add", {"title": "Team sync", "date": "2026-12-03", "start_min": 840, "minutes": 60})),
    ("add event Holiday 2026-12-24", "web", ("calendar.add", {"title": "Holiday", "date": "2026-12-24", "start_min": None, "minutes": None})),
    ("add event Late call today at 23:30 for 2 hours", "windows", ("calendar.add", {"title": "Late call", "date": "2026-12-02", "start_min": 1410, "minutes": 120})),
    ("add event Party today at 12am", "windows", ("calendar.add", {"title": "Party", "date": "2026-12-02", "start_min": 0, "minutes": 60})),
    ("add event Bad today at 25:00", "windows", None),
    ("add event Nope on 2026-02-30", "windows", None),
    ("add to-do buy milk due tomorrow", "android", ("task.create", {"title": "buy milk", "due": "2026-12-03"})),
    ("add task buy milk", "windows", None),                                        # to-dos: Android only
    ("save memory: my locker code is in the blue notebook", "windows", ("memory.save", {"text": "my locker code is in the blue notebook"})),
    ("remember that I like tea", "windows", None),                                 # existing behaviour, never an action
    ("what is my goal for this week?", "windows", None),
    ("add goal", "windows", None),
    ("", "web", None),
]
for text, plat, want in PHRASES:
    got = ac.parse(text, T, plat)
    if want is None:
        assert got is None, (text, got)
    else:
        assert got and (got["action"], got["params"]) == want, (text, got)

assert ac.parse("add goal x", T, "windows", enabled=[]) is None
assert ac.parse("add goal x", T, "windows", enabled=["goal.create"])["action"] == "goal.create"
assert ac.preview("calendar.add", {"title": "Dentist", "date": "2026-12-05", "start_min": 570, "minutes": 45}) == 'Add the event "Dentist" on 2026-12-05 at 09:30 for 45 min'

HABITS = [{"id": "h1", "title": "Read"}, {"id": "h2", "title": "Read the news"}, {"id": "h3", "title": "Walk", "archived": False},
          {"id": "h4", "title": "Stretch", "archived": True}]
RESOLVE = [("read", {"id": "h1"}), ("walk", {"id": "h3"}), ("news", {"id": "h2"}), ("re", {"id": None}), ("stretch", {"id": None}), ("swim", {"id": None})]
for q, want in RESOLVE:
    assert ac.resolve_habit(q, HABITS)["id"] == want["id"], (q, ac.resolve_habit(q, HABITS))

ICS = [{"title": "Dentist; check, ok", "date": "2026-12-05", "start_min": 570, "minutes": 45},
       {"title": "Holiday", "date": "2026-12-31", "start_min": None, "minutes": None},
       {"title": "Late call", "date": "2026-12-02", "start_min": 1410, "minutes": 120}]
i0 = ac.ics_of(ICS[0], "abhi-1")
assert "SUMMARY:Dentist\\; check\\, ok\r\n" in i0 and "DTSTART:20261205T093000\r\nDTEND:20261205T101500\r\n" in i0
assert "DTSTART;VALUE=DATE:20261231\r\nDTEND;VALUE=DATE:20270101" in ac.ics_of(ICS[1], "abhi-2")
assert "DTEND:20261203T013000" in ac.ics_of(ICS[2], "abhi-3")

S = ac.default_settings()
assert ac.enabled_actions(S, "windows", True) == [] and ac.enabled_actions({"enabled": {a: True for a in ALL}}, "windows", False) == []
assert ac.enabled_actions({"enabled": {a: True for a in ALL}}, "web", True) == [a for a in ALL if a != "task.create"]
assert ac.enabled_actions({"enabled": {"goal.create": "yes"}}, "windows", True) == []             # only a real true counts

E = ac.log_entry("a1", "goal.create", "done", 1_000, "g-1")
assert set(E) == {"id", "action", "status", "at", "ref"}
NOW = 1_000 + 7 * 86_400_000
assert ac.can_undo(E, NOW) and not ac.can_undo(E, NOW + 1) and not ac.can_undo({**E, "status": "undone"}, 1_000)
LOG = []
for i in range(510):
    LOG = ac.append(LOG, ac.log_entry(f"x{i}", "focus.start", "done", i, "f"))
assert len(LOG) == 500 and LOG[0]["id"] == "x10"

out = {
    "today": T,
    "parse": [{"text": t, "platform": p, "expect": ac.parse(t, T, p)} for t, p, _ in PHRASES],
    "parse_enabled": [{"text": "add goal x", "platform": "windows", "enabled": [], "expect": None},
                      {"text": "add goal x", "platform": "windows", "enabled": ["goal.create"], "expect": ac.parse("add goal x", T, "windows", ["goal.create"])},
                      {"text": "add habit x", "platform": "web", "enabled": ["goal.create"], "expect": None}],
    "normalize": [{"text": t, "expect": ac.normalize(t)} for t in ["  Hey Abhi, please add goal X!!", "ok abhi: start focus.", "Please   do it"]],
    "resolve": {"habits": HABITS, "cases": [{"q": q, "expect": ac.resolve_habit(q, HABITS)} for q, _ in RESOLVE]},
    "ics": [{"params": q, "uid": f"abhi-{i + 1}", "expect": ac.ics_of(q, f"abhi-{i + 1}")} for i, q in enumerate(ICS)],
    "enabled": [{"settings": s, "platform": p, "permission": perm, "expect": ac.enabled_actions(s, p, perm)} for s, p, perm in [
        (S, "windows", True), ({"enabled": {a: True for a in ALL}}, "windows", False), ({"enabled": {a: True for a in ALL}}, "web", True),
        ({"enabled": {a: True for a in ALL}}, "android", True), ({"enabled": {"goal.create": "yes", "focus.start": True}}, "windows", True), (None, "web", True)]],
    "can_undo": [{"entry": e, "now": n, "expect": ac.can_undo(e, n)} for e, n in [(E, NOW), (E, NOW + 1), ({**E, "status": "undone"}, 1_000), ({**E, "ref": None}, 1_000)]],
    "actions": {a: {"platforms": list(s["platforms"]), "undo": s["undo"]} for a, s in ac.ACTIONS.items()},
}
(HERE / "data" / "actions_cases.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print("ok", len(out["parse"]))
