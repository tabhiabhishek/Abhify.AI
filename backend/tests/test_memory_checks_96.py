"""9.6 dev.3 memory intelligence (Windows + Web app): shared cases (also run by Android's MemoryChecks96Test), "remember that"
checks in the chat tool, review findings with "keep", the optional never-used review, "why it's useful", and in-chat corrections
(used at once, memory only offered). Plus: every Web module must parse (a syntax error in app.js once slipped past text-only tests)."""
import asyncio
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import companion_ai as ca
import memory_checks as mc

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
CASES = json.loads((HERE / "data" / "memory_checks_cases.json").read_text(encoding="utf-8"))
DAY = mc.DAY


def _items(contents):
    return [{"id": i + 1, "content": c} for i, c in enumerate(contents)]


def _kind(block):
    if block is None:
        return None
    return "sensitive" if "sensitive detail" in block else "duplicate" if block.startswith("Already in memory") else "conflict"


def _finding_items(f):
    now = f["now_days"] * DAY
    return now, [{"id": m["id"], "content": m["content"], "created_at": now - m["created_days"] * DAY, "use_count": m["use_count"]} for m in f["items"]]


# ---------------------------------------------------------------- shared cases (Python)
@pytest.mark.parametrize("case", CASES["similar"], ids=lambda c: c["a"][:24])
def test_similar(case):
    assert mc.similar(case["a"], case["b"]) is case["want"]


@pytest.mark.parametrize("case", CASES["contradicts"], ids=lambda c: c["a"][:14] + "|" + c["b"][:14])
def test_contradicts(case):
    assert mc.contradicts(case["a"], case["b"]) is case["want"]
    assert mc.contradicts(case["b"], case["a"]) is case["want"]                      # symmetric


@pytest.mark.parametrize("case", CASES["sensitive"], ids=lambda c: c["q"][:24])
def test_sensitive(case):
    assert mc.sensitive(case["q"]) == case["want"]


@pytest.mark.parametrize("case", CASES["remember"], ids=lambda c: c["q"][:24])
def test_remember_block(case):
    assert _kind(mc.remember_block(case["q"], _items(case["items"]))) == case["want"]


@pytest.mark.parametrize("case", CASES["correction"], ids=lambda c: c["q"][:24])
def test_correction(case):
    assert mc.correction(case["q"]) == case["want"]
    assert (mc.CORRECTION_NOTE in ca.turn(case["q"], [])) is (case["want"] is not None)


@pytest.mark.parametrize("case", CASES["offer"], ids=lambda c: c["q"][:24])
def test_correction_offer(case):
    hit = mc.correction_offer(case["q"], case["prev"], _items(case["items"]))
    assert (hit["content"] if hit else None) == case["want"]


def test_findings_and_dismiss():
    f = CASES["findings"]
    now, items = _finding_items(f)
    assert [x["key"] for x in mc.findings(items, now, unused_days=f["unused_days"])] == f["want"]
    assert [x["key"] for x in mc.findings(items, now, set(f["dismissed"]), f["unused_days"])] == f["want_after_dismiss"]
    assert all(x["kind"] != "unused" for x in mc.findings(items, now))                # off unless the user turns it on


@pytest.mark.parametrize("case", CASES["why"], ids=lambda c: c["want"][:24])
def test_why_useful(case):
    assert mc.why_useful(case["m"], 0) == case["want"]


# ---------------------------------------------------------------- shared cases (Web module, in Node)
def _node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    return node


def test_web_module_matches_the_shared_cases():
    node = _node()
    mod = (ROOT / "frontend" / "memory-checks.js").resolve().as_uri()
    script = f"""
const m = await import({json.dumps(mod)});
const C = JSON.parse(require('fs').readFileSync({json.dumps(str(HERE / 'data' / 'memory_checks_cases.json'))}, 'utf8'));
const failed = []; let passed = 0; const DAY = {DAY};
const ok = (cond, what) => {{ if (cond) passed++; else failed.push(what); }};
const items = (cs) => cs.map((c, i) => ({{ id: i + 1, content: c }}));
const kind = (b) => b === null ? null : b.includes('sensitive detail') ? 'sensitive' : b.startsWith('Already in memory') ? 'duplicate' : 'conflict';
for (const c of C.similar) ok(m.similar(c.a, c.b) === c.want, ['similar', c.a]);
for (const c of C.contradicts) ok(m.contradicts(c.a, c.b) === c.want && m.contradicts(c.b, c.a) === c.want, ['contradicts', c.a, c.b]);
for (const c of C.sensitive) ok(JSON.stringify(m.sensitive(c.q)) === JSON.stringify(c.want), ['sensitive', c.q, m.sensitive(c.q)]);
for (const c of C.remember) ok(kind(m.rememberBlock(c.q, items(c.items))) === c.want, ['remember', c.q]);
for (const c of C.correction) ok(m.correction(c.q) === c.want && (m.correctionNote(c.q) !== null) === (c.want !== null), ['correction', c.q, m.correction(c.q)]);
for (const c of C.offer) {{ const h = m.correctionOffer(c.q, c.prev, items(c.items)); ok((h ? h.content : null) === c.want, ['offer', c.q]); }}
const f = C.findings, now = f.now_days * DAY;
const fi = f.items.map((x) => ({{ id: x.id, content: x.content, created_at: now - x.created_days * DAY, use_count: x.use_count }}));
ok(m.findings(fi, now, new Set(), f.unused_days).map((x) => x.key).join(',') === f.want.join(','), ['findings']);
ok(m.findings(fi, now, new Set(f.dismissed), f.unused_days).map((x) => x.key).join(',') === f.want_after_dismiss.join(','), ['findings dismissed']);
for (const c of C.why) ok(m.whyUseful(c.m) === c.want, ['why', c.want]);
ok(m.CORRECTION_NOTE === {json.dumps(mc.CORRECTION_NOTE)}, ['same note text']);
console.log(JSON.stringify({{ passed, failed }}));
"""
    out = subprocess.run([node, "--input-type=commonjs", "-e", f"(async () => {{ {script} }})().catch((e) => {{ console.error(e); process.exit(1); }})"],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.stdout.strip(), out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [], r["failed"]
    n = sum(len(CASES[k]) for k in ("similar", "contradicts", "sensitive", "remember", "correction", "offer", "why")) + 3
    assert r["passed"] == n


def test_every_web_module_parses():
    """A syntax error anywhere in the Web app stops the whole page; text checks don't notice it."""
    node = _node()
    bad = []
    for f in sorted((ROOT / "frontend").glob("*.js")):
        r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if r.returncode != 0:
            bad.append(f"{f.name}: {r.stderr.strip().splitlines()[:3]}")
    assert bad == []


# ---------------------------------------------------------------- Windows: "remember that" in chat
def test_save_memory_tool_runs_the_checks(migrated):
    import agent
    import memory_service as mem
    mem.add_memory("Lives in Pune")

    def save(content, turn):
        tok = agent.USER_TURN.set(turn)
        try:
            return agent.save_memory.invoke({"content": content})
        finally:
            agent.USER_TURN.reset(tok)
    assert save("Lives in Bengaluru", "remember that I live in Bengaluru").startswith("Not saved to memory: it may contradict")
    assert save("Wifi password is hunter2", "remember that my wifi password is hunter2").startswith("Not saved to memory: it seems to contain")
    assert save("lives in Pune.", "remember that I live in Pune").startswith("Already in memory")
    assert save("Prefers short answers", "remember that I prefer short answers").startswith("Saved memory #")
    assert sorted(m["content"] for m in mem.list_memories()) == ["Lives in Pune", "Prefers short answers"]


# ---------------------------------------------------------------- Windows: review findings, keep, never used, why
def test_review_findings_keep_and_unused_setting(migrated):
    from fastapi.testclient import TestClient
    import main
    import memory_service as mem
    c = TestClient(main.app)
    a = mem.add_memory("Lives in Pune")
    b = mem.add_memory("I live in Bengaluru")
    r = c.get("/memory/review").json()
    keys = [f["key"] for f in r["findings"]]
    assert keys == [mc.pair_key("conflict", [a["id"], b["id"]])]
    assert {m["content"] for m in r["findings"][0]["items"]} == {"Lives in Pune", "I live in Bengaluru"}
    assert c.post("/memory/review/keep", json={"key": keys[0]}).json()["findings"] == []
    assert len(mem.list_memories()) == 2                                             # "keep both" changes no memory
    # never used: off by default; on, a memory older than N days that no answer used is suggested
    assert c.get("/preferences").json()["memory_unused_review_days"] == 0
    assert c.put("/preferences", json={"memory_unused_review_days": 30}).json()["memory_unused_review_days"] == 30
    with __import__("database").connect() as con:
        con.execute("UPDATE memories SET created_at = datetime('now', '-60 days'), updated_at = datetime('now', '-60 days') WHERE id = ?", (a["id"],))
    assert [f["kind"] for f in c.get("/memory/review").json()["findings"]] == ["unused"]
    mems = c.get("/memory").json()["memories"]
    assert all(m["why"] for m in mems)


# ---------------------------------------------------------------- Windows: in-chat corrections
def _prepare(monkeypatch, agent, message, cid):
    monkeypatch.setattr(agent, "get_agent", lambda *a, **k: "agent")
    monkeypatch.setattr(agent, "document_context", lambda q: ("", []))
    return asyncio.run(agent._prepare(message, cid, None, None))


def test_correction_is_used_at_once_and_memory_only_offered(monkeypatch, migrated):
    import agent
    import memory_service as mem
    mem.add_memory("Exam on Monday")
    cid = mem.ensure_conversation(None, "exam")
    mem.add_message(cid, "user", "My exam is on Monday, make a plan")
    mem.add_message(cid, "assistant", "Here is a plan for Monday.")
    prefs, _, inputs, *_ = _prepare(monkeypatch, agent, "no, I meant Tuesday", cid)
    assert mc.CORRECTION_NOTE in inputs["messages"][0].content
    assert "Exam on Monday" in prefs["_ctx"]["memory_note"] and "Nothing was changed" in prefs["_ctx"]["memory_note"]
    assert [m["content"] for m in mem.list_memories()] == ["Exam on Monday"]           # never changed by itself
    prefs, _, inputs, *_ = _prepare(monkeypatch, agent, "What else should I revise?", cid)
    assert mc.CORRECTION_NOTE not in inputs["messages"][0].content and "memory_note" not in prefs["_ctx"]


def test_no_offer_without_memory_consent_or_with_memory_off(monkeypatch, migrated):
    import agent
    import database as db
    import memory_service as mem
    mem.add_memory("Exam on Monday")
    cid = mem.ensure_conversation(None, "exam")
    mem.add_message(cid, "user", "My exam is on Monday")
    db.set_prefs(memory_enabled=False)
    prefs, _, inputs, *_ = _prepare(monkeypatch, agent, "no, I meant Tuesday", cid)
    assert "memory_note" not in prefs["_ctx"]
    assert mc.CORRECTION_NOTE in inputs["messages"][0].content                         # the answer still uses the correction


def test_memory_note_is_returned_with_the_answer_context():
    src = (ROOT / "backend" / "agent.py").read_text(encoding="utf-8")
    assert '"undecided", "memory_note") if k in ctx' in src
    cloud = src.split("async def stream_cloud")[1].split("\nasync def ")[0].split("\ndef ")[0]
    assert "memory_checks" not in cloud and "_correction_offer" not in cloud            # the online path gets no memory


# ---------------------------------------------------------------- Web wiring
def test_web_wiring():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    dev = app.split("async function deviceChat")[1].split("\nasync function ")[0]
    assert "mk.rememberBlock(fact" in dev and "mk.correctionNote(text)" in dev and "mk.correctionOffer(text, prev, memories)" in dev
    assert "memory_note: memNote" in dev
    assert "c.memory_note" in app and "data-open-memory" in app
    assert "keep: (key) => api('/memory/review/keep'" in app and "mk.findings(" in app and "mk.whyUseful(m)" in app
    assert "'./memory-checks.js'" in (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    src = (ROOT / "frontend" / "memory-checks.js").read_text(encoding="utf-8")
    for banned in ("fetch(", "XMLHttpRequest", "http://", "https://", "localStorage"):
        assert banned not in src, banned
    assert 'id="prefUnusedReview"' in (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_defaults():
    import database as db
    import main
    assert db.DEFAULT_PREFS["memory_unused_review_days"] == 0
    assert "memory_unused_review_days" in main.PrefsIn.model_fields
