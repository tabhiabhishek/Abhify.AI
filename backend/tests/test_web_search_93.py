"""9.3 Phase B (kept after the owner removed SearXNG): general web search behaviour that applies to every provider: defaults,
result limit, de-duplication, unsafe links, injected text, cancellation, and old SearXNG settings falling back safely.
ALL MOCKED (realtime._ddgs_text is faked); nothing reaches the internet."""
from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import realtime as R

Q = "latest release of PyTorch"


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def ddgs(monkeypatch, migrated):
    state = {"calls": [], "rows": [{"title": "PyTorch 2.9", "href": "https://pytorch.org/blog/", "body": "Released."}]}

    def fake(q, n):
        state["calls"].append((q, n))
        return state["rows"]
    monkeypatch.setattr(R, "_ddgs_text", fake)
    monkeypatch.setattr(R, "_online", lambda: True)
    return state


def web(text=Q):
    return run(R._lookup_one("web", text, R.settings(), True, True))


def test_defaults_are_duckduckgo_with_5_results_and_the_engine_time_limit(migrated):
    s = R.settings()
    assert s["web_provider"] == "ddgs" and s["web_results"] == 5 and s["web_timeout"] == 0
    assert R.WEB_PROVIDERS == ("ddgs", "brave", "tavily", "none")                 # SearXNG removed (owner)
    assert R.REGISTRY.get("web").timeout(s) == R.TIMEOUT


def test_searxng_choices_are_refused_and_an_old_value_falls_back(migrated):
    import main
    with TestClient(main.app) as c:
        assert c.put("/realtime/settings", json={"web_provider": "searxng"}).status_code == 422
        assert c.put("/realtime/settings", json={"web_provider": "auto"}).status_code == 422
        assert c.post("/realtime/searxng/test", json={}).status_code in (404, 405)
    R.lfs.update_settings(realtime={**R.public_settings(), "web_provider": "searxng"})   # a settings file from a test build
    assert R.settings()["web_provider"] == "ddgs" and R.REGISTRY.get("web").enabled(R.settings())[0]


def test_result_limit_is_applied(ddgs):
    R.save_settings({"web_results": 2})
    ddgs["rows"] = [{"title": str(i), "href": f"https://e{i}.example/", "body": "x"} for i in range(8)]
    items, _, state = web()
    assert state == "ready" and len(items) == 2 and ddgs["calls"][0][1] == 2


def test_duplicates_are_merged_and_unsafe_links_dropped(ddgs):
    ddgs["rows"] = [
        {"title": "bad", "href": "javascript:alert(1)", "body": "x"},
        {"title": "local", "href": "http://127.0.0.1/admin", "body": "x"},
        {"title": "PyTorch", "href": "https://www.pytorch.org/blog/?utm_source=x", "body": "a"},
        {"title": "PyTorch again", "href": "https://pytorch.org/blog", "body": "b"},
        {"title": "Python", "href": "https://docs.python.org/3/", "body": "c"}]
    live = run(R.lookup("search the web for " + Q))
    urls = [s["url"] for s in live["sources"] if s["kind"] == "web"]
    assert urls == ["https://www.pytorch.org/blog/?utm_source=x", "https://docs.python.org/3/"]


def test_time_limit_setting_is_used(ddgs, monkeypatch):
    R.save_settings({"web_timeout": 4})
    assert R.REGISTRY.get("web").timeout(R.settings()) == 4.0


def test_a_cancelled_search_leaves_nothing_running(migrated, monkeypatch):
    monkeypatch.setattr(R, "_online", lambda: True)
    monkeypatch.setattr(R, "_ddgs_text", lambda q, n: time.sleep(2) or [])

    async def go():
        t = asyncio.create_task(R._lookup_one("web", Q, R.settings(), True, True))
        await asyncio.sleep(0.1)
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t
        return dict(R._inflight)
    assert run(go()) == {}


def test_pre_search_check_names_duckduckgo_services(ddgs):
    R.save_settings({"search_consent": "ask"})
    web = [x for x in R.plan_check("search the web for " + Q)["external"] if x["category"] == "web"][0]
    assert web["to"].startswith("DuckDuckGo search:") and "Wikipedia" in web["to"] and ddgs["calls"] == []


def test_lookup_reports_how_long_it_took(ddgs):
    live = run(R.lookup("search the web for " + Q))
    assert isinstance(live["took_ms"], int) and live["took_ms"] >= 0 and live["state"] == "verified"
    app = (Path(R.__file__).resolve().parents[1] / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "live.took_ms" in app and "Sources verified${took}" in app          # shown as "Sources verified · 3.2 s"
