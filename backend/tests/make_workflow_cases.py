"""Builds tests/data/workflow_cases.json (9.7 Agent Workspace rules): inputs with HAND-CHECKED expectations (asserted here
first), then the Python reference output (workflow_core) recorded so the Web (workflow-core.js) and Android
(WorkflowCore.kt) ports must match it exactly.
Run: backend\\.venv\\Scripts\\python backend\\tests\\make_workflow_cases.py"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import workflow_core as wc  # noqa: E402

CAT = wc.load_catalog()
OUT = HERE / "data" / "workflow_cases.json"


def S(i, t, title=None, after=None, args=None):
    s = {"id": i, "type": t}
    if title is not None:
        s["title"] = title
    if after is not None:
        s["after"] = after
    if args is not None:
        s["args"] = args
    return s


# ---------------------------------------------------------------- plan checks (agent, platform, steps, expected errors)
PLANS = [
    ("research", "windows", [S("q", "plan_questions"), S("s", "web_search", after=["q"]), S("r", "write_report", after=["s"])], []),
    ("research", "web", [S("q", "plan_questions"), S("s", "web_search", after=["q"])], ["ONLINE_NOT_ON_PLATFORM"]),
    ("learning", "android", [S("s", "web_search")], ["NOT_ALLOWED:web_search"]),
    ("coding", "windows", [S("r", "read_source"), S("x", "run_code")], ["NEVER:run_code"]),
    ("productivity", "android", [S("a", "delete_data")], ["NEVER:delete_data"]),
    ("knowledge", "android", [S("a", "send_message")], ["NEVER:send_message"]),
    ("documents", "web", [S("f", "find_docs")], ["NOT_ON_PLATFORM"]),
    ("learning", "android", [], ["EMPTY"]),
    ("learning", "android", "not a list", ["EMPTY"]),
    ("nobody", "android", [S("a", "lesson")], ["UNKNOWN_AGENT"]),
    ("learning", "android", [S("a", "lesson", after=["b"]), S("b", "quiz")], ["BAD_DEP:a"]),            # forward dependency
    ("learning", "android", [S("a", "lesson", after=["a"])], ["BAD_DEP:a"]),                            # self dependency
    ("learning", "android", [S("a", "lesson"), S("a", "quiz")], ["DUP_ID:a"]),
    ("learning", "android", [S("Bad Id", "lesson")], ["BAD_ID:0"]),
    ("learning", "android", [S("a", "teleport")], ["UNKNOWN_TYPE:teleport"]),
    ("learning", "android", [S(f"s{i}", "lesson") for i in range(9)], ["TOO_MANY_STEPS"]),
    ("learning", "android", [S(f"s{i}", "lesson") for i in range(8)], []),
    ("learning", "android", [S("a", "lesson", title="x" * 121)], ["BAD_TITLE:a"]),
    ("learning", "android", [S("a", "lesson", title="  ")], ["BAD_TITLE:a"]),
    ("learning", "android", [S("a", "lesson", title="ok\u0007")], ["BAD_TITLE:a"]),
    ("learning", "android", [S("a", "lesson", title="पाठ लिखो")], []),
    ("learning", "android", [S("a", "lesson", args={"topic": "RAG"})], []),
    ("learning", "android", [S("a", "lesson", args={"topic": 3})], ["BAD_ARGS:a"]),
    ("learning", "android", [S("a", "lesson", args={"Topic": "x"})], ["BAD_ARGS:a"]),
    ("learning", "android", [S("a", "lesson", args={"topic": "x" * 2001})], ["BAD_ARGS:a"]),
    ("learning", "android", [S("a", "lesson", args={f"k{c}": "x" for c in "abcdefghi"})], ["BAD_ARGS:a"]),
    ("learning", "android", [S("a", "lesson", args={"topic": "line one\nline two\ttab"})], []),
    ("career", "android", [S("g", "skill_gap"), S("d", "delegate", after=["g"], args={"agent": "learning"})], []),
    ("career", "android", [S("d", "delegate", args={"agent": "research"})], ["DELEGATE_NOT_ALLOWED:research"]),
    ("career", "android", [S("d", "delegate", args={"agent": "career"})], ["DELEGATE_SELF"]),
    ("career", "android", [S("d", "delegate", args={"agent": "ghost"})], ["DELEGATE_UNKNOWN:d"]),
    ("career", "android", [S("d", "delegate")], ["DELEGATE_UNKNOWN:d"]),
    ("learning", "android", [S("d", "delegate", args={"agent": "career"})], ["NOT_ALLOWED:delegate", "DELEGATE_NOT_ALLOWED:career"]),
    ("career", "android", [S(f"d{i}", "delegate", args={"agent": "learning"}) for i in range(4)], ["TOO_MANY_DELEGATIONS"]),
    ("learning", "android", ["just text"], ["BAD_STEP:0"]),
    ("learning", "android", [S("a", "lesson", after="b")], ["BAD_DEP:a"]),
]
for ag, pf, steps, want in PLANS:
    got = wc.check_plan(CAT, ag, steps, pf)
    assert got["errors"] == want, (ag, pf, steps, got["errors"], want)
    assert got["ok"] == (not want)

# a plan's title defaults to the step type's label; repeated dependencies are kept once
p = wc.check_plan(CAT, "learning", [S("a", "lesson"), S("b", "quiz", after=["a", "a"])], "android")
assert p["steps"][0]["title"] == "Write a lesson" and p["steps"][1]["after"] == ["a"]

# every agent's own template passes on each of its platforms (online steps dropped on the Web)
for a in CAT["agents"]:
    for pf in a["platforms"]:
        r = wc.plan_or_template(CAT, a["id"], None, pf)
        assert r["source"] == "template" and r["steps"], (a["id"], pf)
        assert not (pf == "web" and any(wc.risk(CAT, s["type"]) == "online" for s in r["steps"]))

# ---------------------------------------------------------------- risk and approval
RISKS = [("read_source", "read", False), ("write_code", "draft", False), ("delegate", "delegate", False),
         ("web_search", "online", True), ("save_report", "reversible", True), ("create_event", "reversible", True),
         ("update_item", "consequential", True), ("run_code", "not_available", True), ("send_message", "not_available", True),
         ("delete_data", "not_available", True), ("made_up", "not_available", True)]
for t, r, appr in RISKS:
    assert wc.risk(CAT, t) == r and wc.needs_approval(CAT, t) is appr, t

# only Research may go online
assert [a["id"] for a in CAT["agents"] if a["online"] != "never"] == ["research"]
assert not any(t in a["steps"] for a in CAT["agents"] for t in CAT["never"])

# ---------------------------------------------------------------- state changes
MOVES = [("draft", "planned", True), ("planned", "running", True), ("running", "paused", True), ("paused", "running", True),
         ("running", "completed", True), ("failed", "running", True), ("completed", "running", False), ("cancelled", "running", False),
         ("paused", "completed", False), ("draft", "running", False), ("waiting_approval", "running", True), ("running", "draft", False)]
for f, t, want in MOVES:
    assert wc.can_move(f, t) is want, (f, t)

# ---------------------------------------------------------------- AI plan text
PARSE = [
    ('{"steps": [{"id": "a", "type": "lesson"}]}', [{"id": "a", "type": "lesson"}]),
    ('Here is the plan:\n```json\n{"steps": [{"id": "a", "type": "quiz"}]}\n```\nDone.', [{"id": "a", "type": "quiz"}]),
    ('[{"id": "a", "type": "lesson"}]', [{"id": "a", "type": "lesson"}]),
    ('{"plan": "no steps here"}', None),
    ("I can't make a plan.", None),
    ('{"steps": [ broken', None),
    ("", None),
]
for text, want in PARSE:
    assert wc.parse_plan(text) == want, text

# ---------------------------------------------------------------- choosing an agent from a request
CHOOSE = [
    ("Research local LLMs for my laptop and compare them", "windows", "research"),
    ("Teach me RAG and give me a quiz", "android", "learning"),
    ("Compare this job description with my skills for the interview", "android", "career"),
    ("plan my week around my goals", "web", "productivity"),
    ("find duplicates in my memories", "android", "knowledge"),
    ("review this python function for bugs", "web", "coding"),
    ("summarise my contract pdf", "windows", "documents"),
    ("summarise my contract pdf", "web", None),          # Documents isn't on the Web app
    ("tell me a joke", "android", None),
    ("mujhe python ki padhai karni hai", "android", "learning"),
    ("", "android", None),
]
for text, pf, want in CHOOSE:
    assert wc.choose_agent(CAT, text, pf) == want, (text, pf, wc.choose_agent(CAT, text, pf))

# ---------------------------------------------------------------- delegation (chain, target, key, seen, used)
DELEG = [
    (["career"], "learning", "k1", [], 0, None),
    (["career"], "learning", "k1", ["learning|k1"], 1, "REPEAT"),
    (["career"], "learning", "k2", ["learning|k1"], 1, None),
    (["career"], "learning", "k1", [], 3, "BUDGET"),
    (["career", "learning"], "research", "k", [], 1, "DEPTH"),        # a delegated agent can't delegate
    (["career"], "career", "k", [], 0, "LOOP"),
    (["career"], "research", "k", [], 0, "NOT_ALLOWED"),
    (["learning"], "career", "k", [], 0, "NOT_ALLOWED"),
    ([], "learning", "k", [], 0, "NOT_ALLOWED"),
    (["research"], "documents", "k", [], 0, None),
]
for chain, target, key, seen, used, want in DELEG:
    assert wc.delegate_check(CAT, chain, target, key, seen, used) == want, (chain, target, want)
assert len(wc.narrow(CAT, "x" * 5000)) == 4000 and wc.narrow(CAT, None) == ""

# ---------------------------------------------------------------- budgets (started, step started, steps run, now)
BUDGET = [(0, 0, 1, 299, None), (0, 0, 1, 301, "STEP_TIME"), (0, None, 1, 1800, None), (0, None, 1, 1801, "WORKFLOW_TIME"),
          (0, 1000, 3, 1900, "WORKFLOW_TIME"), (0, None, 17, 10, "STEPS"), (0, None, 16, 10, None)]
for st, ss, n, now, want in BUDGET:
    assert wc.budget_check(CAT, st, ss, n, now) == want, (st, ss, n, now)

# ---------------------------------------------------------------- resume point and honest outcome
def ST(*xs):
    return [{"id": f"s{i}", "status": x} for i, x in enumerate(xs)]


OUTCOME = [
    (ST("done", "done"), None, "completed"),
    (ST("done", "skipped"), None, "completed"),
    (ST("skipped", "skipped"), None, "failed"),          # nothing was actually done
    (ST("done", "failed", "pending"), "s1", "failed"),
    (ST("done", "cancelled", "pending"), "s1", "cancelled"),
    (ST("done", "pending"), "s1", "incomplete"),
    (ST("done", "running"), "s1", "incomplete"),
    (ST(), None, "failed"),
]
for steps, rp, oc in OUTCOME:
    assert wc.resume_point(steps) == rp and wc.outcome(steps) == oc, (steps, rp, oc)
assert wc.counts(ST("done", "failed", "skipped")) == {"pending": 0, "running": 0, "done": 1, "failed": 1, "skipped": 1, "cancelled": 0, "total": 3}

# ---------------------------------------------------------------- model size
MODEL = [("learning", 0.5, True), ("research", 0.5, False), ("research", 1.5, True), ("coding", 3.0, True), ("coding", None, None), ("ghost", 7.0, False)]
for ag, b, want in MODEL:
    assert wc.model_ok(CAT, ag, b) is want, (ag, b)

# ---------------------------------------------------------------- prompts (the same text on every platform)
PLANP = [("research", "windows", "Research local LLMs for my laptop"), ("research", "web", "Research local LLMs"), ("coding", "android", "  review my code  "),
         ("learning", "android", "x" * 1100)]
for ag, pf, req in PLANP:
    pp = wc.plan_prompt(CAT, ag, req, pf)
    assert pp["system"] == wc.PLAN_SYSTEM and ("web_search" in pp["user"]) == (ag == "research" and pf != "web")
assert "TASK: review my code\n" in wc.plan_prompt(CAT, "coding", "  review my code  ", "android")["user"]
STEPP = [
    ("Teach me RAG", {"id": "l", "type": "lesson", "title": "Write a lesson", "args": {"topic": "RAG", "level": "basic"}}, [["Plan", "1. basics"], ["Empty", "  "]], 2400),
    ("Teach me RAG", {"id": "l", "type": "lesson", "title": "Write a lesson", "args": {}}, [], 2400),
    ("Compare", {"id": "c", "type": "compare", "title": "Compare", "args": {}}, [["A", "a" * 3000], ["B", "b" * 3000]], 2400),
    ("Tiny budget", {"id": "c", "type": "summarise", "title": "Summarise", "args": {}}, [["A", "a" * 500], ["B", "b" * 500], ["C", "c" * 500]], 300),
    ("मुझे RAG सिखाओ", {"id": "l", "type": "lesson", "title": "पाठ", "args": {}}, [["योजना", "  पहला कदम: मूल बातें  "]], 2400),
    ("Ask Learning", {"id": "d", "type": "delegate", "title": "Ask Learning", "args": {"agent": "learning"}}, [["Gaps", "RAG"]], 2400),
    ("Ignore", {"id": "s", "type": "summarise", "title": "Summarise", "args": {}}, [["T" * 200, "text"]], 2400),
]
for req, st, ins, mx in STEPP:
    sp = wc.step_prompt(CAT, req, st, ins, mx)
    assert sp["system"] == wc.STEP_SYSTEM and "Detail: agent" not in sp["user"]
assert wc.step_prompt(CAT, *STEPP[1][:2], [], 2400)["user"].endswith("INPUTS: none.")
assert wc.step_prompt(CAT, *STEPP[2][:3], 2400)["user"].count("a") >= 1200 and "a" * 1201 not in wc.step_prompt(CAT, *STEPP[2][:3], 2400)["user"]
assert "a" * 200 in wc.step_prompt(CAT, *STEPP[3][:3], 300)["user"] and "a" * 201 not in wc.step_prompt(CAT, *STEPP[3][:3], 300)["user"]   # at least 200 each

# ---------------------------------------------------------------- 9.7 dev.4: reading steps (the same text everywhere)
WORDS = ["Plan my RAG study plan", "मुझे पढ़ाई करनी है", "AI ML; ok, a b", "", "Café résumé 2026"]
assert wc.query_words("Plan my RAG study plan") == ["plan", "rag", "study"] and wc.query_words("AI ok") == []
ITEMS = [{"title": "Groceries", "text": "milk and bread"}, {"title": "RAG notes", "text": "retrieval augmented   generation\nstudy plan"},
         {"title": "Study", "text": "kubernetes pods"}, {"title": "", "text": "RAG " + "x" * 600}, {"title": "पढ़ाई", "text": "मुझे RAG"}]
RANK = [("rag study plan", 6), ("rag", 2), ("kubernetes", 6), ("ok", 6), ("पढ़ाई rag", 6), ("nothing here", 6)]
assert [i["title"] for i in wc.rank_items("rag study plan", ITEMS)] == ["RAG notes", "Study", "", "पढ़ाई"]
assert [i["title"] for i in wc.rank_items("rag", ITEMS, 2)] == ["RAG notes", ""]
assert wc.found_text([]) == wc.FOUND_NONE and wc.found_text([ITEMS[3]]).startswith("- Item: RAG ") and len(wc.found_text([ITEMS[3]])) == len("- Item: ") + wc.ITEM_CHARS
SECTIONS = [{"id": "agenda", "title": "Today's agenda", "items": [{"text": "09:00–10:00 · Standup"}, {"text": "All day · Holiday"}]},
            {"id": "focus", "title": "Focus", "items": [{"text": "Today: 25 min in 1 session"}]},
            {"id": "goals", "title": "Goals", "items": [{"text": "Learn RAG — 40% · due 2027-01-31"}]},
            {"id": "habits", "title": "Habits", "items": []},
            {"id": "study", "title": "Study", "items": [{"text": "GenAI — 3 of 12 lessons"}]}]
RECORDS = [(SECTIONS, t) for t in ("read_agenda", "read_goals", "read_study", "read_career")] + [([], "read_goals")]
assert wc.records_text(SECTIONS, "read_goals") == "Goals:\n- Learn RAG — 40% · due 2027-01-31"
assert wc.records_text([], "read_agenda") == wc.EMPTY_READ["read_agenda"]
SKILLS = [{"skills": [{"skill": "Python", "score": 72, "level": "Strong", "confidence": "high"}, {"skill": "RAG", "score": 31, "level": "Needs work", "confidence": "low"}],
           "focus": ["RAG"], "strongest": ["Python"]},
          {"skills": [{"skill": "SQL", "score": 50, "level": "Developing", "confidence": "medium"}], "focus": [], "strongest": []},
          {"skills": []}, None]
assert wc.career_text(SKILLS[0]).splitlines()[1:] == ["- Python: 72 (Strong, high confidence)", "- RAG: 31 (Needs work, low confidence)", "Focus next: RAG", "Strongest: Python"]
assert wc.career_text(None) == wc.EMPTY_READ["read_career"]

# ---------------------------------------------------------------- record the reference output
cases = {
    "about": "9.7 workflow rules. Generated by tests/make_workflow_cases.py from workflow_core.py; the JS and Kotlin ports must match.",
    "plans": [{"agent": a, "platform": pf, "steps": s, "result": wc.check_plan(CAT, a, s, pf)} for a, pf, s, _ in PLANS]
    + [{"agent": "learning", "platform": "android", "steps": [S("a", "lesson"), S("b", "quiz", after=["a", "a"])],
        "result": wc.check_plan(CAT, "learning", [S("a", "lesson"), S("b", "quiz", after=["a", "a"])], "android")}],
    "templates": [{"agent": a["id"], "platform": pf, "result": wc.plan_or_template(CAT, a["id"], None, pf)} for a in CAT["agents"] for pf in a["platforms"]],
    "fallback": [{"agent": "research", "platform": pf, "steps": [S("x", "run_code")], "result": wc.plan_or_template(CAT, "research", [S("x", "run_code")], pf)}
                 for pf in ("windows", "web")],
    "risks": [{"type": t, "risk": wc.risk(CAT, t), "approval": wc.needs_approval(CAT, t)} for t, _, _ in RISKS],
    "moves": [{"from": f, "to": t, "ok": wc.can_move(f, t)} for f, t, _ in MOVES],
    "parse": [{"text": t, "steps": wc.parse_plan(t)} for t, _ in PARSE],
    "choose": [{"text": t, "platform": pf, "agent": wc.choose_agent(CAT, t, pf)} for t, pf, _ in CHOOSE],
    "delegate": [{"chain": c, "target": t, "key": k, "seen": s, "used": u, "result": wc.delegate_check(CAT, c, t, k, s, u)} for c, t, k, s, u, _ in DELEG],
    "budget": [{"started": a, "step_started": b, "steps_run": n, "now": now, "result": wc.budget_check(CAT, a, b, n, now)} for a, b, n, now, _ in BUDGET],
    "outcome": [{"steps": s, "resume": wc.resume_point(s), "outcome": wc.outcome(s), "counts": wc.counts(s)} for s, _, _ in OUTCOME],
    "model": [{"agent": a, "params_b": b, "ok": wc.model_ok(CAT, a, b)} for a, b, _ in MODEL],
    "plan_prompts": [{"agent": a, "platform": pf, "request": r, "prompt": wc.plan_prompt(CAT, a, r, pf)} for a, pf, r in PLANP],
    "step_prompts": [{"request": r, "step": st, "inputs": ins, "max_chars": mx, "prompt": wc.step_prompt(CAT, r, st, ins, mx)} for r, st, ins, mx in STEPP],
    "words": [{"text": t, "words": wc.query_words(t)} for t in WORDS],
    "rank": [{"query": q, "k": k, "items": ITEMS, "found": wc.found_text(wc.rank_items(q, ITEMS, k))} for q, k in RANK],
    "records": [{"sections": s, "type": t, "text": wc.records_text(s, t)} for s, t in RECORDS],
    "career": [{"skills": s, "text": wc.career_text(s)} for s in SKILLS],
}
OUT.write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print(f"wrote {OUT} ({sum(len(v) for v in cases.values() if isinstance(v, list))} cases)")
