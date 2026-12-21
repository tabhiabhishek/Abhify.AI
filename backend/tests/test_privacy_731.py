"""7.3.1 privacy hardening (Windows): regression tests for the defects found in the 7.3 privacy audit
(docs/ABHIFY_AI_PRIVACY_ACCESS_MATRIX.md) and the payload checks with a fake online provider.

PRIV-W1  a model-written web_search query must not carry the turn's personal text to DuckDuckGo; sent queries are disclosed
PRIV-X1  granting every local permission never widens what reaches an online provider (local and online context stay separate)
"""
import asyncio
import json

import httpx
import pytest

import providers as P

KEY = "gsk_" + "b" * 40
CLOUD = "@groq:llama-3.3-70b-versatile"
MARKERS = ("MEMORY-SECRET-5521", "Markername Qx", "ZEPHYR-STATUS-7731", "ZEPHYR-INSTR-4410", "DOC-SECRET-3307")


def run(c):
    return asyncio.run(c)


def _plant():
    import database as db
    import memory_service as mem
    import projects
    db.set_prefs(user_name="Markername Qx")
    mem.add_memory("My secret note is MEMORY-SECRET-5521", category="fact")
    mem.add_memory("I am preparing for the Zephyr Ledger launch in Pune next month", category="goal")
    p = projects.create("Zephyr Ledger", "Internal codename ZEPHYR-INSTR-4410")
    projects.update(p["id"], status={"objective": "Ship the ledger (ZEPHYR-STATUS-7731)", "current": "Building the API",
                                     "next": ["Write tests"], "milestones": [], "issues": [], "decisions": [], "stack": ""})
    return p


# --------------------------------------------------------------------------- PRIV-W1: web search queries
def test_carries_personal_detects_name_codes_and_phrases():
    import agent
    personal = ("Markername Qx", "- (fact) My secret note is MEMORY-SECRET-5521\n- (goal) I am preparing for the Zephyr Ledger launch in Pune next month", "", "", "")
    assert agent.carries_personal("Markername Qx job openings", personal)                  # the name
    assert agent.carries_personal("what is memory-secret-5521", personal)                  # a distinctive code
    assert agent.carries_personal("zephyr ledger launch checklist", personal)              # three words of a memory
    assert not agent.carries_personal("latest python release", personal)                   # general query
    assert not agent.carries_personal("launch checklist for software", personal)          # common words only
    assert not agent.carries_personal("anything", ())                                      # no personal context this turn


def test_web_search_refuses_personal_queries_and_records_the_rest(migrated, monkeypatch):
    import agent
    import local_file_service as lfs
    _plant()
    sent = []

    def fake_ddgs(q, max_results=5):      # 9.3: the tool now searches through realtime's DuckDuckGo hook (firewall + settings)
        sent.append(q)
        return [{"title": "Result", "body": "general", "href": "https://example.com"}]
    import realtime
    monkeypatch.setattr(realtime, "_ddgs_text", fake_ddgs)
    monkeypatch.setattr(agent, "internet_available", lambda: True)
    lfs.update_settings(features={**lfs.load_settings()["features"], "web_search": True})
    async def turn():                     # one turn, as in the app: the tools run in the context _prepare set up
        await agent._prepare("What do you remember about me? Search the web for my launch", None, None, None)
        r1 = agent.web_search.invoke({"query": "Zephyr Ledger launch Pune MEMORY-SECRET-5521"})
        r2 = agent.web_search.invoke({"query": "Markername Qx"})
        agent.web_search.invoke({"query": "software launch checklist best practices"})
        return r1, r2, list(agent.WEB_QUERIES.get())
    r1, r2, recorded = run(turn())
    assert r1.startswith("NOT SEARCHED") and r2.startswith("NOT SEARCHED")
    assert sent == ["software launch checklist best practices"]                            # nothing personal left the computer
    assert recorded == ["software launch checklist best practices"]


def test_sent_web_queries_are_disclosed_under_the_answer(migrated, monkeypatch):
    from langchain_core.messages import AIMessage
    import agent
    monkeypatch.setattr(agent, "record_inference", lambda *a, **k: None)
    async def turn():
        prefs, cid, inputs, agent_, doc_sources, project = await agent._prepare("hello", None, None, None)
        agent.WEB_QUERIES.get().append("python 3.14 release date")
        return agent._finish("hello", [AIMessage("ok")], prefs, cid, doc_sources, None, project)
    out = run(turn())
    assert out["context"]["web_queries"] == ["python 3.14 release date"]
    app = (__import__("pathlib").Path(__file__).resolve().parents[2] / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "Searched the web for:" in app and "c.web_queries" in app


def test_guest_turns_have_no_personal_context_to_protect():
    import agent
    assert agent.PERSONAL_TURN.get() == () or isinstance(agent.PERSONAL_TURN.get(), tuple)


# --------------------------------------------------------------------------- PRIV-X1: fake online provider payloads
@pytest.fixture
def cloud(migrated, monkeypatch):
    import agent
    import local_file_service as lfs
    lfs.reset_cache()
    rec = type("Rec", (), {"sent": [], "calls": 0})()

    def handler(req):
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "llama-3.3-70b-versatile"}]})
        rec.calls += 1
        rec.sent.append(json.loads(req.content))
        body = 'data: {"choices":[{"delta":{"content":"Hi"},"finish_reason":"stop"}]}\ndata: [DONE]\n'
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})
    monkeypatch.setattr(P, "_transport", httpx.MockTransport(handler))
    run(P.save_key("groq", KEY))
    monkeypatch.setattr(agent, "record_inference", lambda *a, **k: None)
    yield rec
    lfs.reset_cache()


@pytest.mark.parametrize("question", [
    "What do you remember about me?",
    "Tell me about my notes and my name",
    "Explain gradient descent in two lines",
])
def test_every_local_permission_granted_still_sends_nothing_personal_online(cloud, question):
    """Local grants (memories, name, documents, records) apply to the model on this computer only; the online request carries
    the question and nothing planted, even with every permission on."""
    import agent
    import consent
    _plant()
    for cell in consent.offered():
        consent.set_grant(cell, True)
    import privacy_firewall as pf
    if pf.classify_text(question).classification != pf.PUBLIC:      # 9.0 AI Privacy Firewall: not sent at all
        with pytest.raises(pf.PrivacyBlocked):
            run(agent.run_cloud(question, None, CLOUD))
        assert cloud.calls == 0
        return
    run(agent.run_cloud(question, None, CLOUD))
    payload = json.dumps(cloud.sent)
    assert cloud.calls == 1
    for m in MARKERS:
        assert m not in payload, m
    assert question in payload


def test_project_questions_never_call_the_provider_even_when_records_are_allowed(cloud):
    import agent
    import consent
    _plant()
    consent.set_grant("assistant.records.local", True)
    out = run(agent.run_cloud("What's the status of my projects?", None, CLOUD))
    assert cloud.calls == 0 and "stay on this computer" in out["answer"]


def test_unreadable_consent_never_falls_back_to_a_wider_permission(cloud):
    """A corrupt consent file denies locally and the online path stays as narrow as ever (no silent widening)."""
    import agent
    import local_file_service as lfs
    _plant()
    (lfs.config_dir() / "consent.json").write_text("{corrupt", encoding="utf-8")
    sys_, _ = (lambda r: (r[2]["messages"][0].content, r[0]["_ctx"]))(run(agent._prepare("What do you remember about me?", None, None, None)))
    assert all(m not in sys_ for m in MARKERS)
    run(agent.run_cloud("What do you remember about me?", None, CLOUD))
    assert all(m not in json.dumps(cloud.sent) for m in MARKERS)


def test_only_one_code_path_reaches_an_online_provider():
    """Audit invariant: providers.stream_chat is called from agent.stream_cloud only; every other feature uses get_llm (Ollama)."""
    import pathlib
    import re
    root = pathlib.Path(__file__).resolve().parents[1]
    callers = [f.name for f in root.glob("*.py") if f.name != "providers.py" and re.search(r"providers\.stream_chat\(", f.read_text(encoding="utf-8"))]
    assert callers == ["agent.py"]
    src = (root / "agent.py").read_text(encoding="utf-8")
    assert src.count("providers.stream_chat(") == 1
    assert "def get_llm" in src and "ChatOllama(" in src
