"""9.2 Phase 3: writes data/graph_cases.json from the Python reference (os_core.graph). The Web (os-core.js graph) and
Android (OsCore.graph) implementations must give exactly the same answers. Run: python tests/make_graph_cases.py"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
import os_core as oc  # noqa: E402

DAY = 86_400_000
T0 = 1_765_000_000_000
ITEMS = [
    {"id": "project:p1", "kind": "project", "title": "Project: Solar pump", "text": "solar pump irrigation farmers village budget", "at": T0},
    {"id": "conversation:c1", "kind": "conversation", "title": "Pump sizing", "text": "solar pump irrigation sizing panels litres",
     "at": T0 + DAY, "links": [{"to": "project:p1", "rel": "in_project"}]},
    {"id": "document:Budget.pdf", "kind": "document", "title": "Budget.pdf", "text": "village budget farmers subsidy panels", "at": T0 + 2 * DAY,
     "links": [{"to": "project:p1", "rel": "in_project"}, {"to": "project:gone", "rel": "in_project"}]},
    {"id": "goal:g1", "kind": "goal", "title": "Goal: Finish the pump pilot", "text": "pilot pump village", "at": T0 + 3 * DAY,
     "links": [{"to": "project:p1", "rel": "for_project"}]},
    {"id": "memory:7", "kind": "memory", "title": "Memory (preference)", "text": "prefers subsidy reports with litres per panels"},
    {"id": "research:r1", "kind": "research", "title": "Research: Subsidy rules", "text": "subsidy rules farmers irrigation state scheme", "at": T0 + 9 * DAY},
    {"id": "lesson:l1", "kind": "lesson", "title": "Lesson: Kotlin coroutines", "text": "kotlin coroutines dispatchers flows"},
    {"id": "note:n1", "kind": "note", "title": "Coroutines cheat sheet", "text": "kotlin coroutines dispatchers scopes", "at": T0 + 5 * DAY},
]
UNI = [{"id": "doc:😀", "kind": "document", "title": "a", "text": "alpha bravo charlie"},
       {"id": "doc:～", "kind": "document", "title": "b", "text": "alpha bravo delta"},
       {"id": "doc:x", "kind": "document", "title": "c", "text": "echo foxtrot golf"}]
CORR = {"added": [{"a": "memory:7", "b": "goal:g1", "note": "why I set this goal"}, {"a": "lesson:l1", "b": "gone:1"}, {"a": "x", "b": "x"}],
        "confirmed": ["lesson:l1|note:n1", "gone:1|project:p1"],
        "hidden": ["document:Budget.pdf|project:p1"]}
CASES = [
    {"name": "everything", "args": {}},
    {"name": "with corrections", "args": {"corrections": CORR}},
    {"name": "limit 3", "args": {"corrections": CORR, "limit": 3}},
    {"name": "search pump", "args": {"q": "Pump"}},
    {"name": "search two words", "args": {"q": "subsidy farmers"}},
    {"name": "only documents", "args": {"kinds": ["document"]}},
    {"name": "documents or goals", "args": {"kinds": ["document", "goal"], "corrections": CORR}},
    {"name": "date range", "args": {"since": T0 + DAY, "until": T0 + 3 * DAY}},
    {"name": "since only", "args": {"since": T0 + 6 * DAY}},
    {"name": "focus project", "args": {"focus": "project:p1"}},
    {"name": "focus memory with corrections", "args": {"focus": "memory:7", "corrections": CORR}},
    {"name": "hide a suggestion", "args": {"corrections": {"hidden": ["note:n1|lesson:l1", "lesson:l1|note:n1"]}}},
    {"name": "bad corrections", "args": {"corrections": {"added": "nope", "confirmed": None, "hidden": ["nobar", "|x", "a|a", 7]}}},
    {"name": "8.9 hidden in list order", "args": {"corrections": {"hidden": ["note:n1|lesson:l1"]}}},
    {"name": "nothing", "args": {"q": "zebra"}},
]


def run(items, a):
    return oc.graph(items, a.get("corrections"), a.get("q", ""), a.get("kinds"), a.get("since"), a.get("until"), a.get("focus"), a.get("limit", oc.GRAPH_MAX))


out = {"graph": [{"name": c["name"], "items": ITEMS, **c["args"], "want": run(ITEMS, c["args"])} for c in CASES]
       + [{"name": "code point order", "items": UNI, "want": run(UNI, {})}, {"name": "empty", "items": [], "want": run([], {})}],
       "pair_key": [{"a": a, "b": b, "want": oc.pair_key(a, b)} for a, b in (("b", "a"), ("a", "b"), ("doc:😀", "doc:～"), ("doc:～", "doc:😀"))]}
w = {c["name"]: c["want"] for c in out["graph"]}
# the reference itself is checked before the cases are written
assert w["everything"]["links"][0]["kind"] == "recorded" and all(l["kind"] in ("recorded", "suggested") for l in w["everything"]["links"])
assert w["with corrections"]["pruned"] == 2 and w["with corrections"]["links"][0]["kind"] == "yours"
assert not any({l["a"], l["b"]} == {"document:Budget.pdf", "project:p1"} for l in w["with corrections"]["links"])     # hidden, even a recorded one
assert any(l["kind"] == "confirmed" for l in w["with corrections"]["links"])
assert not any(l["kind"] == "suggested" for l in w["hide a suggestion"]["links"])
assert w["8.9 hidden in list order"]["corrections"]["hidden"] == ["lesson:l1|note:n1"] and len(w["8.9 hidden in list order"]["links"]) == 3
assert w["everything"]["links"][0]["reason"] == "Pump sizing is part of Project: Solar pump"
assert w["limit 3"]["total"] > 3 and len(w["limit 3"]["links"]) == 3
assert w["nothing"]["links"] == [] and w["empty"] == {"links": [], "total": 0, "counts": {}, "corrections": {"added": [], "confirmed": [], "hidden": []}, "pruned": 0, "items": {}}
assert all("project:p1" in (l["a"], l["b"]) for l in w["focus project"]["links"])
assert w["code point order"]["links"][0]["a"] == "doc:～"
(HERE / "data" / "graph_cases.json").write_bytes((json.dumps(out, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
print("graph_cases.json:", {c["name"]: len(c["want"]["links"]) for c in out["graph"]})
