"""9.6 dev.2 unified personal context (Windows + Web app): shared cases (also run by Android's PersonalContext96Test),
the real _prepare path on a throw-away database, the D2 switch, local-only (never online), and D3's language rule."""
import asyncio
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import companion_ai as ca
import personal_context as pc

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
CASES = json.loads((HERE / "data" / "personal_context_cases.json").read_text(encoding="utf-8"))
DAY = 86_400_000
NOW = 1_800_000_000_000


def _hits(case):
    return [{"conversation_id": h["c"], "title": "Chat " + h["c"], "at": NOW - h["days"] * DAY, "question": h["q"], "answer": h["a"]}
            for h in case["hits"]]


# ---------------------------------------------------------------- shared cases
@pytest.mark.parametrize("case", CASES["topics"], ids=lambda c: c["q"][:30])
def test_topics_shared(case):
    assert pc.topics(case["q"]) == set(case["want"])


@pytest.mark.parametrize("case", CASES["language"], ids=lambda c: c["q"][:30])
def test_language_note_shared(case):
    assert (ca.language_note(case["q"]) is not None) == case["note"]
    assert (ca.LANGUAGE_NOTE in ca.turn(case["q"], [])) == case["note"]


@pytest.mark.parametrize("case", CASES["rank"], ids=lambda c: c["q"][:30])
def test_rank_shared(case):
    assert [r["conversation_id"] for r in pc.rank_chats(case["q"], _hits(case), NOW)] == case["want"]


def test_web_module_matches_the_shared_cases():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    mod = (ROOT / "frontend" / "personal-context.js").resolve().as_uri()
    script = f"""
const m = await import({json.dumps(mod)});
const C = JSON.parse(require('fs').readFileSync({json.dumps(str(HERE / 'data' / 'personal_context_cases.json'))}, 'utf8'));
const failed = []; let passed = 0; const NOW = {NOW}, DAY = {DAY};
for (const c of C.topics) {{ const got = [...m.topics(c.q)].sort().join(','); if (got === [...c.want].sort().join(',')) passed++; else failed.push(['topics', c.q, got]); }}
for (const c of C.language) {{ if ((m.languageNote(c.q) !== null) === c.note) passed++; else failed.push(['language', c.q]); }}
for (const c of C.rank) {{ const hits = c.hits.map((h) => ({{ cid: h.c, title: 'Chat ' + h.c, at: NOW - h.days * DAY, question: h.q, answer: h.a }}));
  const got = m.rankChats(c.q, hits, NOW).map((r) => r.cid).join(','); if (got === c.want.join(',')) passed++; else failed.push(['rank', c.q, got]); }}
// pairs: only user -> answer pairs from other chats
const ps = m.pairs([{{ id: 1, cid: 'a', role: 'user', content: 'q1', at: 1 }}, {{ id: 2, cid: 'a', role: 'assistant', content: 'a1', at: 2 }},
  {{ id: 3, cid: 'b', role: 'user', content: 'q2', at: 3 }}, {{ id: 4, cid: 'b', role: 'assistant', content: 'a2', at: 4 }}, {{ id: 5, cid: 'a', role: 'user', content: 'q3', at: 5 }}], 'b');
if (ps.length === 1 && ps[0].question === 'q1' && ps[0].answer === 'a1') passed++; else failed.push(['pairs', JSON.stringify(ps)]);
const all = await m.gather('Kotlin interview prep tips', 'now', {{ earlierChats: true, homeTopics: false,
  messages: async () => [{{ id: 1, cid: 'x', role: 'user', content: 'Kotlin interview prep', at: NOW - DAY }}, {{ id: 2, cid: 'x', role: 'assistant', content: 'Practise coroutines.', at: NOW - DAY }}] }}, NOW);
if (all.text.includes('Practise coroutines') && all.labels[0].startsWith('Earlier chat:')) passed++; else failed.push(['gather', JSON.stringify(all)]);
const off = await m.gather('Kotlin interview prep tips', 'now', {{ earlierChats: false, homeTopics: false, messages: async () => {{ throw new Error('must not read'); }} }}, NOW);
if (off.text === '') passed++; else failed.push(['off', off.text]);
console.log(JSON.stringify({{ passed, failed }}));
"""
    out = subprocess.run([node, "--input-type=commonjs", "-e", f"(async () => {{ {script} }})().catch((e) => {{ console.error(e); process.exit(1); }})"],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.stdout.strip(), out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [], r["failed"]
    assert r["passed"] == len(CASES["topics"]) + len(CASES["language"]) + len(CASES["rank"]) + 3


# ---------------------------------------------------------------- budget and labels
def test_one_budget_priority_and_labels():
    hub = [("your goals (Home, on this computer)", "- Learn Kotlin — 40%")]
    chats = [pc.chat_part({"title": "Kotlin prep", "at": NOW - DAY, "question": "Kotlin interview prep", "answer": "Practise coroutines."}, NOW)]
    r = pc.assemble(hub, chats)
    assert r["text"].index("your goals") < r["text"].index("earlier chat")
    assert r["labels"] == ["Home: goals", 'Earlier chat: "Kotlin prep" (yesterday)']
    assert pc.assemble(hub, chats, budget=60)["text"] == ""
    assert pc.assemble([], [])["labels"] == []
    assert len(pc.assemble([("x", "y" * 5000)], [])["text"]) < pc.MAX_BUDGET + 200


# ---------------------------------------------------------------- the real path (throw-away database)
def _seed(mem):
    other = mem.ensure_conversation(None, "Kotlin interview prep")
    mem.add_message(other, "user", "How do I prepare for a Kotlin interview? PERSONAL-CTX-4471")
    mem.add_message(other, "assistant", "Practise coroutines, collections and null safety.")
    mem.add_message(other, "user", "remember that my Kotlin interview is on Friday")
    mem.add_message(other, "assistant", "Saved to memory.")
    return other


def _prepare(monkeypatch, agent, message, cid="current"):
    monkeypatch.setattr(agent, "get_agent", lambda *a, **k: "agent")
    monkeypatch.setattr(agent, "document_context", lambda q: ("", []))
    async def run():
        r = await agent._prepare(message, cid, None, None)
        _prepare.personal = agent.PERSONAL_TURN.get()                              # a context variable: read inside the task
        return r
    return asyncio.run(run())


def test_prepare_adds_earlier_chats_locally(monkeypatch, migrated):
    import agent
    import memory_service as mem
    _seed(mem)
    prefs, cid, inputs, *_ = _prepare(monkeypatch, agent, "Tips for my Kotlin interview prepare plan?")
    system = inputs["messages"][0].content
    assert "PERSONAL-CTX-4471" in system and "Practise coroutines" in system and pc.HEADER in system
    assert "is on Friday" not in system                                            # a "remember that" turn never comes back
    assert any(u.startswith("Earlier chat: ") for u in prefs["_ctx"]["used"])
    assert "PERSONAL-CTX-4471" in _prepare.personal[2]                     # a model-written web query can't repeat it


def test_switch_off_and_unrelated_questions(monkeypatch, migrated):
    import agent
    import database as db
    import memory_service as mem
    _seed(mem)
    _, _, inputs, *_ = _prepare(monkeypatch, agent, "What is the capital of France?")
    assert pc.HEADER not in inputs["messages"][0].content
    db.set_prefs(earlier_chats_context=False)
    _, _, inputs, *_ = _prepare(monkeypatch, agent, "Tips for my Kotlin interview prepare plan?")
    assert "PERSONAL-CTX-4471" not in inputs["messages"][0].content


def test_current_chat_is_not_its_own_earlier_chat(monkeypatch, migrated):
    import agent
    import memory_service as mem
    other = _seed(mem)
    _, _, inputs, *_ = _prepare(monkeypatch, agent, "Tips for my Kotlin interview prepare plan?", cid=other)
    assert pc.HEADER not in inputs["messages"][0].content


def test_slow_step_is_skipped(monkeypatch, migrated):
    import time
    import agent
    monkeypatch.setattr(pc, "TIME_CAP_S", 0.05)
    monkeypatch.setattr(pc, "gather", lambda *a: (time.sleep(0.5), {"text": "SLOW-CTX", "labels": ["x"]})[1])
    _, _, inputs, *_ = _prepare(monkeypatch, agent, "Tips for my Kotlin interview?")
    assert "SLOW-CTX" not in inputs["messages"][0].content


def test_never_online():
    src = (ROOT / "backend" / "agent.py").read_text(encoding="utf-8")
    cloud = src.split("async def stream_cloud")[1].split("\nasync def ")[0].split("\ndef ")[0]
    assert "personal_context" not in cloud and 'pc["text"]' not in cloud
    guest = src.split("async def run_guest")[1].split("PROJECT_RULES")[0]
    assert "personal_context" not in guest
    assert src.count("personal_context.gather") == 1


def test_web_wiring_is_in_browser_only():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    dev = app.split("async function deviceChat")[1].split("\nasync function ")[0]
    assert "import('./personal-context.js')" in dev and "msgs[0].content += pcx.text" in dev and ".concat(pcx.labels)" in dev
    assert app.count("personal-context.js") == 1                                    # nowhere else (no online path)
    assert "'./personal-context.js'" in (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    src = (ROOT / "frontend" / "personal-context.js").read_text(encoding="utf-8")
    for banned in ("fetch(", "XMLHttpRequest", "http://", "https://", "localStorage"):
        assert banned not in src, banned
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'id="prefEarlierChats"' in html


def test_default_is_on_and_api_accepts_it():
    import database as db
    import main
    assert db.DEFAULT_PREFS["earlier_chats_context"] is True
    assert "earlier_chats_context" in main.PrefsIn.model_fields
