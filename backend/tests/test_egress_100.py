"""10.0 dev.1 (D9): the Privacy Firewall's content-free gate and the connector registry. News feeds and article pages now
pass the gate (feeds: the listed publishers only; every redirect hop public https; each request logged by host only)."""
import asyncio
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REG = json.loads((ROOT / "backend" / "connectors.json").read_text(encoding="utf-8"))


def test_the_registry_is_the_same_everywhere_and_complete():
    import privacy_firewall as pf
    for copy in (ROOT / "frontend" / "connectors.json", ROOT / "android/app/src/main/assets/connectors.json"):
        assert json.loads(copy.read_text(encoding="utf-8")) == REG, copy
    ids = [c["id"] for c in REG["connectors"]]
    assert len(ids) == len(set(ids)) >= 12
    known = set(pf.ALLOWLIST) | set(pf.EGRESS_PURPOSES) | {"drive", "companion"}
    for c in REG["connectors"]:
        assert c["purpose"] in known, c["id"]
        assert set(c) >= {"label", "hosts", "dynamic", "cells", "platforms", "risk", "data_out", "disconnect"} and c["platforms"]
        assert c["risk"] in ("read", "online", "sync") and c["data_out"] and c["disconnect"]
        assert c["hosts"] or c["dynamic"], c["id"]
    for purpose, hosts in pf.ALLOWLIST.items():                      # the AI/search gate's hosts are described too
        described = {h for c in REG["connectors"] if c["purpose"] == purpose for h in c["hosts"]}
        assert all(h in described or any(h.endswith("." + d) for d in described) for h in hosts), (purpose, hosts - described)


def test_feeds_pass_only_for_listed_publishers():
    import privacy_firewall as pf
    feeds = re.findall(r"https://[^\"\s]+", (ROOT / "backend" / "news_sources.json").read_text(encoding="utf-8"))
    assert len(feeds) >= 20 and all(pf.egress_ok("feeds", u) for u in feeds)
    assert not pf.egress_ok("feeds", "https://tracker.example/feed.xml")
    assert not pf.egress_ok("feeds", "http://feeds.bbci.co.uk/news/rss.xml")                  # https only
    assert pf.egress_ok("feeds", "https://cdn.example-publisher.com/feed.xml", first_hop=False)  # a redirect: public https
    assert not pf.egress_ok("feeds", "https://127.0.0.1/feed", first_hop=False)               # never into this computer
    assert pf.egress_ok("articles", "https://www.thehindu.com/news/story.ece") and not pf.egress_ok("articles", "https://192.168.1.5/")
    assert pf.egress_ok("downloads", "https://registry.ollama.ai/v2/library/llama3.2/manifests/latest")
    assert pf.egress_ok("downloads", "https://cdn-lfs.hf.co/repos/x") and not pf.egress_ok("downloads", "https://example.com/model.gguf")
    assert not pf.egress_ok("ai", "https://openrouter.ai/")                                    # AI requests use guard(), never this gate


def test_a_blocked_feed_never_reaches_the_network_and_is_logged(data_root, monkeypatch):
    import httpx
    import news_center
    import privacy_firewall as pf
    sent = []
    real = httpx.AsyncHTTPTransport.handle_async_request

    async def spy(self, request):                                          # the actual network step
        sent.append(str(request.url))
        return await real(self, request)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", spy)
    r = asyncio.run(news_center._run("t", [("Evil", "https://tracker.example/feed.xml", "rss")], "tech", {}, cache=False))
    assert "Evil" in r.get("failed", []) or not r.get("articles")
    assert all("tracker.example" not in u for u in sent)                    # the hook stopped it before any connection
    log = pf.egress_activity()
    assert log[0]["purpose"] == "feeds" and log[0]["destination"] == "tracker.example" and log[0]["decision"] == "BLOCKED"
    assert set(log[0]) == {"ts", "platform", "purpose", "destination", "decision", "reasons"}  # hosts only, never URLs or text


def test_tool_calls_are_logged_by_name_only(data_root):
    import tool_log
    tool_log.record(["knowledge_base_search", "knowledge_base_search", "web_search"], online=False)
    tool_log.record([])                                                     # an answer without tools: nothing logged
    rows = tool_log.recent()
    assert len(rows) == 1 and rows[0]["tools"] == ["knowledge_base_search", "web_search"] and rows[0]["online"] is False
    assert set(rows[0]) == {"ts", "platform", "source", "tools", "online"}
    src = (ROOT / "backend" / "agent.py").read_text(encoding="utf-8")
    assert "tool_log.record(tools_used" in src                              # every local answer records its tools


def test_graph_study_and_research_follow_the_records_switch(migrated):
    """10.0 dev.4 (D6): the Knowledge Graph's lessons, stories and research notebooks now need "Your projects and to-dos"."""
    import consent
    import graph_service
    import study
    sd = study.load(); sd.setdefault("lessons", {})["l1"] = {"title": "RAG basics", "markdown": "Retrieval then answer"}
    study.save(sd)
    assert any(x["kind"] == "lesson" for x in graph_service.items())                 # an existing install: on, as before
    consent.set_grant("assistant.records.local", False)
    assert not any(x["kind"] in ("lesson", "story", "research") for x in graph_service.items())


def test_updates_and_downloads_pass_the_gate():
    """10.0 dev.4 (D9): updates (only the addresses you configured) and downloads (the listed hosts) are checked and logged."""
    import privacy_firewall as pf
    assert not pf.egress_ok("updates", "https://updates.example.org/manifest.json")
    assert pf.egress_ok("updates", "https://updates.example.org/manifest.json", extra=["updates.example.org"])
    for url in ("https://ollama.com/download/OllamaSetup.exe", "https://huggingface.co/rhasspy/piper-voices/resolve/main/x.onnx",
                "https://files.pythonhosted.org/packages/x/vosk.whl", "https://alphacephei.com/vosk/models/m.zip"):
        assert pf.egress_ok("downloads", url), url
    root = ROOT / "backend"
    for f, needle in (("updates.py", 'pf.egress_hook("updates"'), ("setup_manager.py", 'pf.egress_hook("downloads")'),
                      ("natural_voice.py", 'pf.egress("downloads", url)'), ("wake_vosk.py", 'pf.egress("downloads", url)')):
        assert needle in (root / f).read_text(encoding="utf-8"), f
