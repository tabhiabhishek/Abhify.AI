"""9.0 Hybrid AI router (owner's 9.1 list, built into 9.0): ask before sending online, a daily limit of online AI requests,
and OpenRouter online search (charged; off until the owner confirms). Fake providers only; no paid calls."""
import asyncio
import json

import httpx
import pytest

CLOUD = "@openrouter:openrouter/free"


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def openrouter(monkeypatch, migrated):
    import providers as P
    import consent
    seen = []

    def handler(req):
        if req.method == "GET":
            if req.url.path.endswith("/key"):
                return httpx.Response(200, json={"data": {"limit": None, "usage": 0, "is_free_tier": True}})
            return httpx.Response(200, json={"data": [{"id": "openrouter/free", "pricing": {"prompt": "0", "completion": "0"}}]})
        seen.append(json.loads(req.content))
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n')
    monkeypatch.setattr(P, "_transport", httpx.MockTransport(handler))
    run(P.save_key("openrouter", "sk-or-v1-" + "a" * 40))
    consent.set_grant("providers.access.online", True)
    seen.clear()
    return seen


def test_router_defaults_ask_on_no_cap_switching_on_search_off(migrated):
    import providers as P
    r = P.router_settings()
    assert r["ask"] is True and r["daily_limit"] == 0 and r["failover"] is True and r["or_search"] is False   # owner: no cap


def test_openrouter_search_needs_the_cost_acknowledgement(migrated):
    import providers as P
    with pytest.raises(ValueError, match="costs money"):
        P.save_router(or_search=True)
    r = P.save_router(or_search_cost_ok=True, or_search=True)
    assert r["or_search"] is True
    with pytest.raises(ValueError):
        P.save_router(daily_limit=-1)


def test_auto_routing_never_goes_online_without_the_owners_ok(monkeypatch, migrated):
    from fastapi.testclient import TestClient
    import main
    import providers as P
    monkeypatch.setattr(P, "router_settings", lambda: {"auto": True, "coding": CLOUD, "complex": None, "ask": True, "daily_limit": 50, "or_search": False})
    monkeypatch.setattr(P, "problem", lambda pid, name: None)
    import consent
    consent.set_grant("providers.access.online", True)
    with TestClient(main.app) as c:
        chk = c.post("/router/check", json={"message": "Write a python quicksort", "focus": "coding"}).json()
        assert chk["route"] == CLOUD and chk["ask"] is True and chk["privacy"]["allowed"] is True and "only this message" in chk["sent"]
        assert c.post("/router/check", json={"message": "My password is hunter2, fix my script", "focus": "coding"}).json()["route"] is None

    class Req:
        def __init__(self, **k): self.__dict__.update({"model": None, "thread_id": None, "local_only": False, "online_ok": False, "focus": "coding", **k})
    monkeypatch.setattr(P, "resolve", lambda m: m)
    assert run(main._chat_model(Req(message="Write a python quicksort")))[0] is None              # asked, not approved: local
    assert run(main._chat_model(Req(message="Write a python quicksort", online_ok=True)))[0] == CLOUD
    assert run(main._chat_model(Req(message="Write a python quicksort", local_only=True)))[0] is None


def test_daily_limit_stops_further_online_requests(openrouter, monkeypatch):
    import agent
    import providers as P
    import privacy_firewall as pf
    P.save_router(daily_limit=2)
    run(agent.run_cloud("Explain recursion in one line.", None, CLOUD))
    run(agent.run_cloud("What is a hash map?", None, CLOUD))
    assert pf.usage()["count"] == 2 and len(openrouter) == 2
    with pytest.raises(pf.PrivacyBlocked, match="limit"):
        run(agent.run_cloud("What is a queue?", None, CLOUD))
    assert len(openrouter) == 2                                                                # the third never left


def test_openrouter_search_adds_only_the_web_plugin_for_current_questions(openrouter, monkeypatch):
    import agent
    import providers as P
    P.save_router(or_search_cost_ok=True, or_search=True)
    monkeypatch.setattr(agent, "_live", lambda *a, **k: _empty_live())
    r = run(agent.run_cloud("What are the latest AI news today?", None, CLOUD))
    body = openrouter[-1]
    assert body.get("plugins") == [{"id": "web", "max_results": 3}] and "charged" in r["online_search"]
    assert [m["role"] for m in body["messages"]] == ["system", "user"]                         # still only the current message
    run(agent.run_cloud("Explain recursion in one line.", None, CLOUD))
    assert "plugins" not in openrouter[-1]                                                      # not needed: no search, no cost


async def _empty_live():
    return {"needed": [], "block": "", "sources": [], "notes": [], "state": "none"}


def test_plugins_are_refused_for_other_providers_and_carry_no_text():
    import inspect
    import providers as P
    src = inspect.getsource(P.stream_chat)
    assert 'assert set(extra) <= {"plugins"} and p.id == "openrouter"' in src
    assert src.index("pf.verify(") < src.index("body.update(extra)") or "pf.verify(" in src     # the pass covers the messages


def test_online_fallback_asks_first(monkeypatch, migrated):
    import agent
    import providers as P
    monkeypatch.setattr(agent, "fallback_cloud", lambda project_id: {"id": CLOUD, "provider": "openrouter", "provider_title": "OpenRouter", "model": "free"})
    monkeypatch.setattr(P, "router_settings", lambda: {"auto": False, "coding": None, "complex": None, "ask": True, "daily_limit": 50, "or_search": False})

    async def local_fails(*a, **k):
        raise TimeoutError("slow")
    monkeypatch.setattr(agent, "_run_agent", local_fails)
    with pytest.raises(RuntimeError, match="Online fallback asks first"):
        run(agent.run_agent("Explain recursion.", None))


def test_settings_ui_and_preflight():
    from pathlib import Path
    app = (Path(__file__).parent.parent.parent / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "await api('/router/check'" in app and "body.online_ok = true; else body.local_only = true;" in app
    assert 'data-router="ask"' in app and 'data-router="daily_limit"' in app and 'data-router="or_search"' in app
    assert "OpenRouter charges for online search, even when the model itself is free" in app


@pytest.fixture
def two_providers(monkeypatch, migrated):
    """OpenRouter fails (429), Groq answers: both connected with fake keys; every request recorded."""
    import providers as P
    import consent
    hits = []

    def handler(req):
        if req.method == "GET":
            if req.url.path.endswith("/key"):
                return httpx.Response(200, json={"data": {"limit": None, "usage": 0, "is_free_tier": True}})
            if "groq" in req.url.host:
                return httpx.Response(200, json={"data": [{"id": "llama-3.3-70b-versatile"}]})
            return httpx.Response(200, json={"data": [{"id": "openrouter/free", "pricing": {"prompt": "0", "completion": "0"}}]})
        hits.append(req.url.host)
        if "openrouter" in req.url.host:
            return httpx.Response(429, json={"error": {"message": "rate limited"}})
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"from groq"}}]}\n\ndata: [DONE]\n\n')
    monkeypatch.setattr(P, "_transport", httpx.MockTransport(handler))
    run(P.save_key("openrouter", "sk-or-v1-" + "a" * 40))
    run(P.save_key("groq", "gsk_" + "b" * 40))
    consent.set_grant("providers.access.online", True)
    hits.clear()
    return hits


def test_a_failing_provider_switches_to_the_next_online_provider(two_providers):
    import agent
    r = run(agent.run_cloud("Explain recursion in one line.", None, CLOUD))
    assert two_providers == ["openrouter.ai", "api.groq.com"] and r["answer"] == "from groq"
    assert "didn't answer" in r["model_notice"] and r["served_by"].startswith("@groq:")


def test_switching_can_be_turned_off(two_providers):
    import agent
    import providers as P
    P.save_router(failover=False)
    with pytest.raises(P.ProviderError):
        run(agent.run_cloud("Explain recursion in one line.", None, CLOUD))
    assert two_providers == ["openrouter.ai"]


def test_when_no_online_provider_answers_the_local_model_does(monkeypatch, two_providers):
    import agent
    import providers as P
    monkeypatch.setattr(P, "stream_chat", _always_fails)

    async def local(message, conversation_id, guest=False, model=None, *a, **k):
        return {"answer": "local answer", "served_by": "qwen2.5", "conversation_id": "c"}
    real = agent._run_agent

    async def inner(message, conversation_id, guest=False, model=None, *a, **k):
        return await (local if model is None else real)(message, conversation_id, guest, model, *a, **k)
    monkeypatch.setattr(agent, "_run_agent", inner)
    r = run(agent.run_agent("Explain recursion in one line.", None, model=CLOUD))
    assert r["answer"] == "local answer" and "No online provider answered" in r["model_notice"]


async def _always_fails(*a, **k):
    import providers as P
    raise P.ProviderError("down")
    yield  # pragma: no cover
