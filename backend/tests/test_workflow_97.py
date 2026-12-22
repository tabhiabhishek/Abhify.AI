"""9.7 dev.1: the shared workflow rules (Python reference + Web port against the shared cases), the agent catalogue,
and the task fixes C1 (a damaged tasks file is kept, never overwritten), C3 (history of 200, says when full) and
C4 (deleting a task needs confirm=true)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import workflow_core as wc

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CASES = json.loads((HERE / "data" / "workflow_cases.json").read_text(encoding="utf-8"))
CAT = wc.load_catalog()


# ---------------------------------------------------------------- the reference output still matches the recorded cases
def test_python_matches_the_shared_cases():
    for c in CASES["plans"]:
        assert wc.check_plan(CAT, c["agent"], c["steps"], c["platform"]) == c["result"], c
    for c in CASES["templates"]:
        assert wc.plan_or_template(CAT, c["agent"], None, c["platform"]) == c["result"], c
    for c in CASES["fallback"]:
        assert wc.plan_or_template(CAT, c["agent"], c["steps"], c["platform"]) == c["result"], c
    for c in CASES["risks"]:
        assert (wc.risk(CAT, c["type"]), wc.needs_approval(CAT, c["type"])) == (c["risk"], c["approval"])
    for c in CASES["moves"]:
        assert wc.can_move(c["from"], c["to"]) is c["ok"]
    for c in CASES["parse"]:
        assert wc.parse_plan(c["text"]) == c["steps"]
    for c in CASES["choose"]:
        assert wc.choose_agent(CAT, c["text"], c["platform"]) == c["agent"], c
    for c in CASES["delegate"]:
        assert wc.delegate_check(CAT, c["chain"], c["target"], c["key"], c["seen"], c["used"]) == c["result"], c
    for c in CASES["budget"]:
        assert wc.budget_check(CAT, c["started"], c["step_started"], c["steps_run"], c["now"]) == c["result"], c
    for c in CASES["outcome"]:
        assert (wc.resume_point(c["steps"]), wc.outcome(c["steps"]), wc.counts(c["steps"])) == (c["resume"], c["outcome"], c["counts"])
    for c in CASES["model"]:
        assert wc.model_ok(CAT, c["agent"], c["params_b"]) == c["ok"]
    for c in CASES["plan_prompts"]:
        assert wc.plan_prompt(CAT, c["agent"], c["request"], c["platform"]) == c["prompt"]
    for c in CASES["step_prompts"]:
        assert wc.step_prompt(CAT, c["request"], c["step"], c["inputs"], c["max_chars"]) == c["prompt"]
    for c in CASES["words"]:
        assert wc.query_words(c["text"]) == c["words"]
    for c in CASES["rank"]:
        assert wc.found_text(wc.rank_items(c["query"], c["items"], c["k"])) == c["found"]
    for c in CASES["records"]:
        assert wc.records_text(c["sections"], c["type"]) == c["text"]
    for c in CASES["career"]:
        assert wc.career_text(c["skills"]) == c["text"]
    for c in CASES["items"]:
        r = wc.parse_items(c["type"], c["text"], c["today"])
        assert r == c["result"] and (wc.items_text(c["type"], r["items"]) if r["items"] else None) == c["approval"]
    for c in CASES["available"]:
        assert wc.create_available(c["type"], c["platform"]) == c["ok"]
    for c in CASES["offers"]:
        assert wc.workflow_offer(CAT, c["text"], c["platform"]) == c["offer"]
    for c in CASES["prepare_prompts"]:
        assert wc.prepare_prompt(CAT, c["request"], c["step"], c["inputs"], c["max_chars"], c["today"]) == c["prompt"]


def test_a_trailing_newline_is_not_a_valid_id():
    assert wc.check_plan(CAT, "learning", [{"id": "a\n", "type": "lesson"}], "android")["errors"] == ["BAD_ID:0"]
    assert wc.check_plan(CAT, "learning", [{"id": "a", "type": "lesson", "args": {"topic\n": "x"}}], "android")["errors"] == ["BAD_ARGS:a"]


# ---------------------------------------------------------------- the catalogue
def test_the_three_catalogue_copies_are_identical():
    ref = (ROOT / "backend" / "agents.json").read_bytes()
    assert (ROOT / "frontend" / "agents.json").read_bytes() == ref
    assert (ROOT / "android" / "app" / "src" / "main" / "assets" / "agents.json").read_bytes() == ref


def test_catalogue_is_consistent_and_safe():
    ids = [a["id"] for a in CAT["agents"]]
    assert ids == ["research", "documents", "learning", "career", "productivity", "knowledge", "coding"]
    for a in CAT["agents"]:
        assert set(a["steps"]) <= set(CAT["step_types"]), a["id"]
        assert not set(a["steps"]) & set(CAT["never"]), a["id"]                  # no agent can delete, send, upload, pay, change settings or run code
        assert set(a["delegates"]) <= set(ids) and a["id"] not in a["delegates"]
        assert ("delegate" in a["steps"]) == bool(a["delegates"]), a["id"]
        assert a["does"] and a["never_does"] and a["purpose"] and a["keywords"]
        assert set(a["platforms"]) <= {"android", "windows", "web"}
    assert [a["id"] for a in CAT["agents"] if a["online"] == "ask_each_time"] == ["research"]       # D6
    assert {a["online"] for a in CAT["agents"]} == {"never", "ask_each_time"}
    assert all(t["risk"] in CAT["risks"] for t in CAT["step_types"].values())
    assert [t for t, v in CAT["step_types"].items() if v["risk"] == "online"] == ["web_search"]
    assert set(CAT["never"]) >= {"delete_data", "change_settings", "change_privacy", "send_message", "upload_personal", "spend_money", "run_code"}   # D3, D8
    lim = CAT["limits"]
    assert (lim["max_steps"], lim["max_delegations"], lim["max_depth"], lim["step_timeout_s"], lim["workflow_timeout_s"]) == (8, 3, 1, 300, 1800)   # D4
    # a delegated agent never has more reach than the one that asked
    for a in CAT["agents"]:
        for d in a["delegates"]:
            assert wc.agent(CAT, d)["online"] == "never" or a["online"] == "ask_each_time"


# ---------------------------------------------------------------- the Web port
def _node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    return node


def test_web_module_matches_the_shared_cases():
    node = _node()
    mod = (ROOT / "frontend" / "workflow-core.js").resolve().as_uri()
    script = f"""
const m = await import({json.dumps(mod)});
const fs = require('fs');
const C = JSON.parse(fs.readFileSync({json.dumps(str(HERE / 'data' / 'workflow_cases.json'))}, 'utf8'));
const CAT = JSON.parse(fs.readFileSync({json.dumps(str(ROOT / 'frontend' / 'agents.json'))}, 'utf8'));
const failed = []; let passed = 0;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const ok = (cond, what) => {{ if (cond) passed++; else failed.push(what); }};
for (const c of C.plans) ok(same(m.checkPlan(CAT, c.agent, c.steps, c.platform), c.result), ['plan', c.agent, c.platform, m.checkPlan(CAT, c.agent, c.steps, c.platform).errors]);
for (const c of C.templates) ok(same(m.planOrTemplate(CAT, c.agent, null, c.platform), c.result), ['template', c.agent, c.platform]);
for (const c of C.fallback) ok(same(m.planOrTemplate(CAT, c.agent, c.steps, c.platform), c.result), ['fallback', c.platform]);
for (const c of C.risks) ok(m.risk(CAT, c.type) === c.risk && m.needsApproval(CAT, c.type) === c.approval, ['risk', c.type]);
for (const c of C.moves) ok(m.canMove(c.from, c.to) === c.ok, ['move', c.from, c.to]);
for (const c of C.parse) ok(same(m.parsePlan(c.text), c.steps), ['parse', c.text]);
for (const c of C.choose) ok(m.chooseAgent(CAT, c.text, c.platform) === c.agent, ['choose', c.text, m.chooseAgent(CAT, c.text, c.platform)]);
for (const c of C.delegate) ok(m.delegateCheck(CAT, c.chain, c.target, c.key, c.seen, c.used) === c.result, ['delegate', c.chain, c.target]);
for (const c of C.budget) ok(m.budgetCheck(CAT, c.started, c.step_started, c.steps_run, c.now) === c.result, ['budget', c]);
for (const c of C.outcome) ok(m.resumePoint(c.steps) === c.resume && m.outcome(c.steps) === c.outcome && same(m.counts(c.steps), c.counts), ['outcome', c.steps]);
for (const c of C.model) ok(m.modelOk(CAT, c.agent, c.params_b) === c.ok, ['model', c.agent, c.params_b]);
for (const c of C.plan_prompts) ok(same(m.planPrompt(CAT, c.agent, c.request, c.platform), c.prompt), ['plan prompt', c.agent, c.platform]);
for (const c of C.step_prompts) ok(same(m.stepPrompt(CAT, c.request, c.step, c.inputs, c.max_chars), c.prompt), ['step prompt', c.request]);
for (const c of C.words) ok(same(m.queryWords(c.text), c.words), ['words', c.text, m.queryWords(c.text)]);
for (const c of C.rank) ok(m.foundText(m.rankItems(c.query, c.items, c.k)) === c.found, ['rank', c.query]);
for (const c of C.records) ok(m.recordsText(c.sections, c.type) === c.text, ['records', c.type]);
for (const c of C.career) ok(m.careerText(c.skills) === c.text, ['career', c.text]);
for (const c of C.items) {{ const r = m.parseItems(c.type, c.text, c.today); ok(same(r, c.result) && (r.items.length ? m.itemsText(c.type, r.items) : null) === c.approval, ['items', c.type, c.text, r]); }}
for (const c of C.available) ok(m.createAvailable(c.type, c.platform) === c.ok, ['available', c.type, c.platform]);
for (const c of C.offers) ok(same(m.workflowOffer(CAT, c.text, c.platform), c.offer), ['offer', c.text]);
for (const c of C.prepare_prompts) ok(same(m.preparePrompt(CAT, c.request, c.step, c.inputs, c.max_chars, c.today), c.prompt), ['prepare', c.request]);
console.log(JSON.stringify({{ passed, failed }}));
"""
    out = subprocess.run([node, "--input-type=commonjs", "-e", f"(async () => {{ {script} }})().catch((e) => {{ console.error(e); process.exit(1); }})"],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.stdout.strip(), out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [], r["failed"]
    assert r["passed"] == sum(len(v) for v in CASES.values() if isinstance(v, list))


def test_web_module_is_cached_offline_and_never_calls_out():
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert "'./workflow-core.js'" in sw and "'./agents.json'" in sw
    js = (ROOT / "frontend" / "workflow-core.js").read_text(encoding="utf-8")
    assert "fetch(" not in js and "localStorage" not in js and "XMLHttpRequest" not in js


# ---------------------------------------------------------------- C1, C3, C4 on Windows
def test_a_damaged_tasks_file_is_kept_not_overwritten(migrated):
    import task_runner
    f = task_runner._file()
    f.parent.mkdir(parents=True, exist_ok=True)
    for bad in ("{not json", json.dumps({"tasks": []}), json.dumps([{"title": "no id"}])):
        f.write_text(bad, encoding="utf-8")
        assert task_runner.load_all() == []
        assert not f.exists()                                                     # moved aside, so the next save can't overwrite it
        kept = sorted(f.parent.glob("tasks.damaged-*.json"))
        assert kept and kept[-1].read_text(encoding="utf-8") == bad
        for k in kept:
            k.unlink()
    assert task_runner.load_all() == []                                           # no file at all: simply empty, nothing moved
    assert not list(f.parent.glob("tasks.damaged-*.json"))


def test_two_damaged_files_in_one_second_are_both_kept(migrated):
    import task_runner
    f = task_runner._file()
    f.parent.mkdir(parents=True, exist_ok=True)
    for bad in ("{one", "{two"):
        f.write_text(bad, encoding="utf-8")
        task_runner.load_all()
    kept = sorted(p.read_text(encoding="utf-8") for p in f.parent.glob("tasks.damaged-*.json"))
    assert kept == ["{one", "{two"]


def test_history_keeps_200_and_says_when_full(migrated):
    import main
    import task_runner
    assert task_runner.MAX_TASKS == 200
    tasks = [{"id": f"t{i}", "title": f"Task {i}", "status": "completed", "steps": [], "created_at": i} for i in range(205)]
    task_runner._save_all(tasks)
    assert len(task_runner.load_all()) == 200 and task_runner.load_all()[0]["id"] == "t5"
    with TestClient(main.app) as c:
        r = c.get("/tasks").json()
        assert r["full"] is True and r["limit"] == 200 and len(r["tasks"]) == 200
        task_runner._save_all(tasks[:3])
        r = c.get("/tasks").json()
        assert r["full"] is False and len(r["tasks"]) == 3


def test_deleting_a_task_needs_confirmation(migrated):
    import main
    import task_runner
    task_runner._save_all([{"id": "keep", "title": "Keep me", "status": "completed", "steps": [], "created_at": 1}])
    with TestClient(main.app) as c:
        assert c.delete("/tasks/keep").status_code == 400
        assert [t["id"] for t in task_runner.load_all()] == ["keep"]
        assert c.delete("/tasks/keep?confirm=true").json() == {"deleted": True}
        assert task_runner.load_all() == []
    app_js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "api(`/tasks/${row.dataset.tid}?confirm=true`, { method: 'DELETE' })" in app_js
    assert "The history is full (${limit} tasks)" in app_js
