"""9.3 Phase B.1 (owner approved): search consent, the ddgs fence, local addresses bound to their port, weather and
exchange-rate checks at the network call, and cloud transparency.

ALL TESTS HERE ARE MOCKED: httpx.MockTransport and faked ddgs HTTP clients. None reaches the internet.
(The real network observation of ddgs is reported separately in docs/PRIVATE_WEB_RESEARCH_TEST_REPORT.md.)"""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import realtime as R

Q = "latest release of PyTorch"


def run(coro):
    return asyncio.run(coro)


def log_rows():
    p = R.lfs.logs_dir() / "privacy_activity.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


@pytest.fixture
def ddgs_calls(monkeypatch, migrated):
    calls = []

    def fake(q, n):
        calls.append(q)
        return [{"title": "PyTorch", "href": "https://pytorch.org/", "body": "2.9"}]
    monkeypatch.setattr(R, "_ddgs_text", fake)
    monkeypatch.setattr(R, "_online", lambda: True)
    return calls


@pytest.fixture
def consent():
    tok = R.CONSENT.set(None)
    yield R.CONSENT
    R.CONSENT.reset(tok)


# --------------------------------------------------------------------------- consent modes and first start
def test_new_install_asks_and_upgrade_keeps_automatic(data_root):
    (R.lfs.config_dir() / "consent.json").unlink()            # a brand-new install: no consent store, no data
    assert R.ensure_consent_initialized() == "new" and R.settings()["search_consent"] == "ask"
    assert R.ensure_consent_initialized() == "kept"            # decided once


def test_upgraded_install_keeps_searching_without_asking(data_root):
    assert R.ensure_consent_initialized() == "existing" and R.settings()["search_consent"] == "auto"


def test_an_owner_choice_is_never_overwritten(data_root):
    R.save_settings({"search_consent": "local_only"})
    assert R.ensure_consent_initialized() == "kept" and R.settings()["search_consent"] == "local_only"


def test_unknown_modes_are_refused(migrated):
    import main
    with TestClient(main.app) as c:
        assert c.put("/realtime/settings", json={"search_consent": "always"}).status_code == 422
        assert c.put("/realtime/settings", json={"ddgs_backend": "google"}).status_code == 422


def test_ask_mode_looks_nothing_up_without_an_ok(ddgs_calls, consent):
    R.save_settings({"search_consent": "ask"})
    live = run(R.lookup("search the web for " + Q))
    assert ddgs_calls == [] and live["sources"] == [] and "asks first" in " ".join(live["problems"])
    consent.set("declined")
    live = run(R.lookup("search the web for " + Q))
    assert ddgs_calls == [] and "chose to answer this on your computer" in " ".join(live["problems"])
    consent.set("ok")
    live = run(R.lookup("search the web for " + Q))
    assert ddgs_calls == [R.web_query("search the web for " + Q)] and live["sources"]   # the engine's exact words


def test_local_only_blocks_every_external_path(ddgs_calls, consent, monkeypatch):
    import agent
    import news_center
    R.save_settings({"search_consent": "local_only", "weather": True, "place": "Pune"})
    consent.set("ok")                                          # even an OK can't override Local only
    assert run(R.lookup("search the web for " + Q))["sources"] == [] and ddgs_calls == []
    monkeypatch.setattr(agent, "internet_available", lambda: True)
    assert agent.web_search.invoke({"query": Q}).startswith("NOT SEARCHED") and ddgs_calls == []
    google = []

    async def fake_run(*a, **k):
        google.append(1)
        return {"articles": [], "retrieved_at": 1, "from_cache": False, "failed": [], "problem": None}
    monkeypatch.setattr(news_center, "_run", fake_run)
    r = run(news_center.search("ISRO launch"))
    assert r["blocked"] and google == []
    hosts = []
    monkeypatch.setattr(R, "_transport", httpx.MockTransport(lambda req: hosts.append(req.url.host) or httpx.Response(500)))
    live = run(R.lookup("what's the weather in Pune right now"))
    assert hosts == [] and "Local only" in R.unavailable_reply(live)


def test_tool_follows_ask_mode(ddgs_calls, consent, monkeypatch):
    import agent
    monkeypatch.setattr(agent, "internet_available", lambda: True)
    R.save_settings({"search_consent": "ask"})
    assert agent.web_search.invoke({"query": Q}).startswith("NOT SEARCHED") and ddgs_calls == []
    consent.set("ok")
    assert "pytorch.org" in agent.web_search.invoke({"query": Q}) and ddgs_calls == [Q]


def test_news_tab_needs_the_ok_in_ask_mode(migrated, monkeypatch):
    import main
    import news_center
    google = []

    async def fake_run(*a, **k):
        google.append(1)
        return {"articles": [], "retrieved_at": 1, "from_cache": False, "failed": [], "problem": None}
    monkeypatch.setattr(news_center, "_run", fake_run)
    R.save_settings({"search_consent": "ask"})
    with TestClient(main.app) as c:
        assert c.get("/news/search", params={"q": "ISRO launch"}).json()["blocked"] is True and google == []
        assert "blocked" not in c.get("/news/search", params={"q": "ISRO launch", "ok": 1}).json() and google == [1]


def test_chat_endpoints_carry_the_owner_answer(migrated, monkeypatch):
    import main
    seen = []

    async def fake_run_agent(message, conversation_id, **kw):
        seen.append(R.CONSENT.get())
        return {"answer": "ok", "conversation_id": "c1", "tools_used": [], "sources": []}
    monkeypatch.setattr(main, "run_agent", fake_run_agent)
    with TestClient(main.app) as c:
        for body in ({"search_ok": True}, {"search_local": True}, {}):
            assert c.post("/chat", json={"message": "hello there", **body}).status_code == 200
    assert seen == ["ok", "declined", None]


# --------------------------------------------------------------------------- the pre-search check (nothing looked up)
def test_check_shows_service_and_exact_words_and_sends_nothing(ddgs_calls):
    R.save_settings({"search_consent": "ask"})
    r = R.plan_check("search the web for " + Q)
    assert r["ask"] is True and r["private"] is False and ddgs_calls == []
    web = [x for x in r["external"] if x["category"] == "web"][0]
    assert web["sent"] == R.web_query("search the web for " + Q) and "Wikipedia" in web["to"] and "DuckDuckGo" in web["to"]      # the ddgs services are named
    R.save_settings({"ddgs_backend": "duckduckgo"})
    assert "DuckDuckGo only" in [x for x in R.plan_check("search the web for " + Q)["external"] if x["category"] == "web"][0]["to"]
    assert log_rows() == []                                     # a check is not a request: nothing logged


def test_check_keeps_private_questions_local_without_asking(migrated):
    R.save_settings({"search_consent": "ask"})
    text = "latest news about riya.test@example.com"
    assert [c for c in R.resolve(text) if c in R.EXTERNAL]            # it WOULD look something up ...
    r = R.plan_check(text)
    assert r["private"] is True and r["ask"] is False                 # ... but the firewall keeps it local: nothing to ask


def test_check_in_local_only_and_automatic_never_asks(migrated):
    for mode in ("local_only", "auto"):
        R.save_settings({"search_consent": mode})
        assert R.plan_check("search the web for " + Q)["ask"] is False


def test_check_endpoint_is_local_only(migrated):
    import main
    with TestClient(main.app) as c:
        r = c.post("/search/check", json={"message": "search the web for " + Q}).json()
    assert {"mode", "external", "private", "ask"} <= set(r)


# --------------------------------------------------------------------------- ddgs: the fence around the library (mocked HTTP)
class FakeResp:
    status_code, text, content = 200, "", b""


@pytest.fixture
def ddgs_http(monkeypatch, migrated):
    import ddgs.http_client as hc
    hosts = []

    def fake_request(self, method, url, *a, **k):
        from urllib.parse import urlsplit
        hosts.append(urlsplit(url).hostname)
        return FakeResp()
    monkeypatch.setattr(hc.HttpClient, "request", fake_request)
    return hosts


def test_every_ddgs_text_engine_host_is_listed():
    """Pins the installed ddgs: a version that adds a text engine must be reviewed (and added) before it can be contacted."""
    import privacy_firewall as pf
    from urllib.parse import urlsplit
    from ddgs.engines import ENGINES
    for name, cls in ENGINES["text"].items():
        host = urlsplit(cls.search_url.replace("{lang}", "en")).hostname
        assert pf.ddgs_host_ok(host, "auto"), f"ddgs text engine {name} ({host}) is not reviewed"


def test_ddgs_auto_contacts_only_listed_services_and_logs_each(ddgs_http):
    import privacy_firewall as pf
    try:
        R._DDGS_REAL(Q, 5)
    except Exception:                                          # empty fake pages: the library finds nothing; that's fine here
        pass
    assert ddgs_http and all(pf.ddgs_host_ok(h, "auto") for h in ddgs_http)
    logged = {r["destination"] for r in log_rows() if r["purpose"] == "search" and "DDGS_UPSTREAM" in r["reasons"]}
    assert set(ddgs_http) <= logged and len(logged) > 1                                    # several services, each logged


def test_ddgs_duckduckgo_only_contacts_only_duckduckgo(ddgs_http):
    R.save_settings({"ddgs_backend": "duckduckgo"})
    try:
        R._DDGS_REAL(Q, 5)
    except Exception:
        pass
    assert ddgs_http and set(ddgs_http) == {"html.duckduckgo.com"}


def test_an_unlisted_ddgs_destination_is_refused_and_logged(migrated):
    sent = []

    class Client:
        def request(self, method, url, *a, **k):
            sent.append(url)

    class Engine:
        http_client = Client()
    eng = Engine()
    R._fence_ddgs(eng, "duckduckgo")
    with pytest.raises(PermissionError):
        eng.http_client.request("GET", "https://www.google.com/search?q=x")
    assert sent == [] and log_rows()[-1]["decision"] == "BLOCKED" and log_rows()[-1]["destination"] == "www.google.com"


def test_ddgs_that_cannot_be_fenced_sends_nothing(ddgs_http, monkeypatch):
    import ddgs
    monkeypatch.setattr(ddgs.DDGS, "_get_engines", lambda self, *a: (_ for _ in ()).throw(AttributeError("changed")))
    with pytest.raises(R.Unavailable) as e:
        R._DDGS_REAL(Q, 5)
    assert e.value.state == "blocked" and ddgs_http == []


# --------------------------------------------------------------------------- a pass for a local address is bound to its exact port
def test_a_pass_for_a_local_port_cannot_reach_another_local_port(migrated):
    """Kept after SearXNG was removed: a destination on this computer (e.g. a custom AI endpoint) is bound to host AND port."""
    import privacy_firewall as pf
    assert pf._dest("http://127.0.0.1:1234/v1/chat") == "127.0.0.1:1234" and pf._dest("https://api.groq.com/x") == "api.groq.com"
    ps = pf.Pass("ai", pf._dest("http://127.0.0.1:1234/v1"), pf.payload_digest(["hi"]))
    pf.verify(ps, "ai", "http://127.0.0.1:1234/v1/chat", ["hi"])                  # same port: accepted
    with pytest.raises(pf.PrivacyBlocked):
        pf.verify(ps, "ai", "http://127.0.0.1:6379/", ["hi"])                     # another local service: refused


# --------------------------------------------------------------------------- weather and exchange rates: checked at the call
GEO = {"results": [{"name": "Pune", "latitude": 18.5, "longitude": 73.8, "country": "India", "admin1": "Maharashtra", "population": 3000000}]}
FC = {"timezone": "Asia/Kolkata", "utc_offset_seconds": 19800, "current": {"time": "2026-12-15T10:00", "temperature_2m": 25,
      "weather_code": 1, "wind_speed_10m": 5, "relative_humidity_2m": 40}, "current_units": {"temperature_2m": "°C", "wind_speed_10m": "km/h"}}


@pytest.fixture
def meteo(monkeypatch, migrated):
    seen = []

    def handler(request):
        seen.append(request.url.host)
        if "geocoding" in request.url.host:
            return httpx.Response(200, json=GEO)
        if "frankfurter" in request.url.host:
            return httpx.Response(200, json={"base": "USD", "date": "2026-12-15", "rates": {"INR": 84.1}, "amount": 1})
        return httpx.Response(200, json=FC)
    monkeypatch.setattr(R, "_transport", httpx.MockTransport(handler))
    monkeypatch.setattr(R, "_online", lambda: True)
    R.save_settings({"weather": True, "fx": True})
    return seen


def test_weather_requests_each_verify_their_pass(meteo, monkeypatch):
    import privacy_firewall as pf
    verified = []
    real = pf.verify
    monkeypatch.setattr(pf, "verify", lambda p, purpose, url, texts: verified.append((purpose, pf._dest(url))) or real(p, purpose, url, texts))
    items, why, state = run(R._lookup_one("weather", "weather in Pune", R.settings(), True, True))
    assert state == "ready" and meteo == ["geocoding-api.open-meteo.com", "api.open-meteo.com"]
    assert ("weather", "geocoding-api.open-meteo.com") in verified and ("weather", "api.open-meteo.com") in verified
    assert {r["destination"] for r in log_rows() if r["purpose"] == "weather"} >= {"api.open-meteo.com", "geocoding-api.open-meteo.com"}


def test_fx_request_verifies_its_pass(meteo, monkeypatch):
    import privacy_firewall as pf
    verified = []
    real = pf.verify
    monkeypatch.setattr(pf, "verify", lambda p, purpose, url, texts: verified.append(purpose) or real(p, purpose, url, texts))
    items, why, state = run(R._lookup_one("fx", "convert 100 USD to INR", R.settings(), True, True))
    assert state == "ready" and meteo == ["api.frankfurter.dev"] and "fx" in verified


@pytest.mark.parametrize("cat,text", [("weather", "weather in Pune"), ("fx", "convert 100 USD to INR")])
def test_a_failed_check_at_the_call_sends_nothing(meteo, monkeypatch, cat, text):
    import privacy_firewall as pf

    def refuse(p, purpose, url, texts):
        raise pf.PrivacyBlocked(pf.Decision(False, pf.UNCERTAIN, ["NO_VALID_PASS"]), purpose, pf._dest(url))
    monkeypatch.setattr(pf, "verify", refuse)
    items, why, state = run(R._lookup_one(cat, text, R.settings(), True, True))
    assert state == "blocked" and meteo == []


def test_weather_retry_is_checked_again(migrated, monkeypatch):
    import privacy_firewall as pf
    calls, verified = [], []

    def handler(request):
        calls.append(request.url.host)
        if len(calls) == 1:
            raise httpx.ConnectError("first attempt fails", request=request)
        return httpx.Response(200, json=GEO if "geocoding" in request.url.host else FC)
    monkeypatch.setattr(R, "_transport", httpx.MockTransport(handler))
    real = pf.verify
    monkeypatch.setattr(pf, "verify", lambda p, purpose, url, texts: verified.append(purpose) or real(p, purpose, url, texts))
    R.save_settings({"weather": True})
    items, why, state = run(R._lookup_one("weather", "weather in Pune", R.settings(), True, True))
    assert state == "ready" and verified.count("weather") >= 3        # 1st try geocode, retry geocode + forecast


def test_weather_with_private_text_contacts_nothing(meteo):
    items, why, state = run(R._lookup_one("weather", "weather in Pune for riya.test@example.com", R.settings(), True, True))
    assert state == "blocked" and meteo == []


# --------------------------------------------------------------------------- cloud AI transparency and local research
@pytest.fixture
def cloud(monkeypatch, migrated):
    import providers as P
    seen = []

    def handler(req):
        seen.append({"host": req.url.host, "path": req.url.path, "body": req.content.decode("utf-8", "replace")})
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "llama-3.3-70b-versatile"}]})
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n')
    monkeypatch.setattr(P, "_transport", httpx.MockTransport(handler))
    run(P.save_key("groq", "gsk_" + "f" * 40))
    import consent
    consent.set_grant("providers.access.online", True)
    seen.clear()
    return seen


CLOUD = "@groq:llama-3.3-70b-versatile"


def test_cloud_answer_with_web_results_says_what_was_sent(cloud, ddgs_calls):
    import agent
    out = run(agent.run_cloud("search the web for " + Q, None, CLOUD))
    assert "cloud_disclosure" in out and "current question" in out["cloud_disclosure"] and "1 public result" in out["cloud_disclosure"]
    body = [s for s in cloud if s["path"].endswith("/chat/completions")][0]["body"]
    assert "pytorch.org" in body                                               # the public result was indeed sent


def test_cloud_answer_without_web_results_has_no_disclosure(cloud):
    import agent
    out = run(agent.run_cloud("Explain recursion in one sentence.", None, CLOUD))
    assert "cloud_disclosure" not in out


def test_auto_routing_keeps_research_local_unless_ok(migrated, monkeypatch):
    import main
    import providers as P
    monkeypatch.setattr(P, "route", lambda message, det: (CLOUD, "for coding"))
    monkeypatch.setattr(P, "router_settings", lambda: {"ask": False})
    req = main.ChatRequest(message="search the web for " + Q)
    assert run(main._chat_model(req))[0] is None                              # research: stays local
    req = main.ChatRequest(message="search the web for " + Q, online_ok=True)
    assert run(main._chat_model(req))[0] == CLOUD                             # the owner said OK
    req = main.ChatRequest(message="Write a python quicksort")
    assert run(main._chat_model(req))[0] == CLOUD                             # not research: unchanged behaviour


def test_online_fallback_never_takes_a_research_answer_online(migrated, monkeypatch):
    import agent
    import providers as P

    async def broken(*a, **k):
        raise ConnectionError("ollama down")
    monkeypatch.setattr(agent, "_run_agent", broken)
    monkeypatch.setattr(agent, "fallback_cloud", lambda project_id=None: {"id": CLOUD, "provider": "groq", "provider_title": "Groq", "model": "llama"})
    monkeypatch.setattr(P, "router_settings", lambda: {"ask": False})
    called = []

    async def cloud_run(*a, **k):
        called.append(1)
        return {"answer": "x"}
    monkeypatch.setattr(agent, "run_cloud", cloud_run)
    with pytest.raises(RuntimeError) as e:
        run(agent.run_agent("search the web for " + Q, None))
    assert "written on this computer" in str(e.value) and called == []
    run(agent.run_agent("Explain recursion in one sentence.", None))          # not research: the fallback works as before
    assert called == [1]


def test_openrouter_search_plugin_follows_local_only(migrated, monkeypatch, consent):
    import agent
    R.save_settings({"search_consent": "local_only"})
    assert R.consent_allows(R.settings())[0] is False
    src = (R.lfs.Path(agent.__file__)).read_text(encoding="utf-8")
    assert "realtime.consent_allows(realtime.settings())[0])" in src           # the plugin condition includes the search setting
