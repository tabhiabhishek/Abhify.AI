"""9.0 AI Privacy Firewall (owner brief "Cross-Platform Privacy Firewall"): the shared rule, the Windows gateway, network-level
checks with a fake provider (nothing reaches a provider unless the firewall allowed exactly that text), the Web gateway,
the activity log (never content), and an audit that every module able to make network requests is a reviewed one.
Synthetic data only."""
import asyncio
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
CASES = json.loads((HERE / "data" / "firewall_cases.json").read_text(encoding="utf-8"))["cases"]


def run(coro):
    return asyncio.run(coro)


# --------------------------------------------------------------------------- the shared rule
def test_reference_cases_are_current_and_cover_the_brief():
    import sys
    sys.path.insert(0, str(HERE))
    import make_firewall_cases as m
    import privacy_firewall as pf
    assert [c["name"] for c in CASES] == [c[0] for c in m.CASES]
    for c in CASES:
        d = pf.decide([pf.ContextItem(i["source"], i["text"], approved_external=i.get("approved", False)) for i in c["items"]], c["terms"])
        assert (d.allowed, d.classification) == (c["allowed"], c["classification"]), c["name"]
    names = " ".join(c["name"] for c in CASES)
    for r in ("R1_", "R2_", "R3_", "R4_", "R5_", "R6_", "R7_", "R8_", "R9_", "R10_"):
        assert r in names                                                       # the owner's numbered checks
    for f in ("backend/privacy_cases.json", "frontend/privacy-cases.json", "android/app/src/main/assets/privacy_cases.json"):
        assert json.loads((ROOT / f).read_text(encoding="utf-8"))["cases"] == CASES   # shipped copies are identical


def test_keywords_alone_never_decide_and_uncertain_stays_local():
    import privacy_firewall as pf
    for q in ("latest news today", "weather now", "price of gold today", "current AI developments 2026"):
        assert pf.classify_text(q).classification == pf.PUBLIC                  # public: allowed only after consent + gates
    assert pf.classify_text("today my boss said I'm fired").classification != pf.PUBLIC
    d = pf.decide([pf.ContextItem("user_message", "How do I fix my project build?")])
    assert not d.allowed and d.classification == pf.UNCERTAIN


def test_inspection_failure_fails_closed():
    import privacy_firewall as pf

    class Boom:
        source_type = "user_message"

        @property
        def text(self):
            raise RuntimeError("broken")
    d = pf.decide([Boom()])                                                    # type: ignore[list-item]
    assert not d.allowed and d.reasons == ["INSPECTION_FAILED"]


def test_web_rule_matches_and_web_gateway_blocks_everything_unapproved():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    out = subprocess.run([node, str(HERE / "js" / "privacy_harness.mjs"), str(ROOT / "frontend"), str(HERE / "data" / "firewall_cases.json")],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [] and r["passed"] == len(CASES)
    g = r["gateway"]
    assert g["same_origin"] == "sent" and g["own_server"] == "sent" and g["model_file"] == "sent"
    assert g["unknown_host"] == g["ai_provider_from_web"] == g["model_host_with_body"] == g["http_downgrade"] == g["xhr_unknown"] == "PrivacyBlocked"
    assert r["sent"] == ["app.abhify.example", "192.168.1.20:8000", "huggingface.co"]            # nothing else left the "browser"
    assert all(x["keys"] == ["classification", "consent", "decision", "destination", "platform", "reasons", "ts"] for x in r["log"])
    assert "secret" not in r["logText"] and "my notes" not in r["logText"] and "messages" not in r["logText"]   # host only, never a path or query


# --------------------------------------------------------------------------- Windows: network-level checks with a fake provider
@pytest.fixture
def fake_provider(monkeypatch, migrated):
    """Groq connected with a fake key; every request that would leave this computer is recorded (MockTransport)."""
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


def _chat_bodies(seen):
    return [s for s in seen if s["path"].endswith("/chat/completions")]


@pytest.mark.parametrize("question", [
    "Send the summary to riya.test@example.com please",           # R2
    "Call me on +91 98765 43210 after the meeting",                # R3
    "Deliver it to Flat 12B, Lotus Residency, Pune",               # R4
    "My wifi password is Tiger@1234, is it strong?",               # R5
    "What did I tell you about the trip?",                         # R10 (uncertain)
])
def test_private_or_uncertain_requests_never_reach_the_provider(fake_provider, monkeypatch, question):
    import agent
    import privacy_firewall as pf
    with pytest.raises(pf.PrivacyBlocked):
        run(agent.run_cloud(question, None, CLOUD))
    assert _chat_bodies(fake_provider) == []                        # captured at the network layer: nothing left


def test_public_request_carries_only_the_current_message(fake_provider, monkeypatch):
    """R1 + R6/R7/R8: a public question goes out alone: no earlier turns, memories or documents (they're never added)."""
    import agent
    import memory_service as mem
    mem.add_memory("FAKE-MEMORY-7781 lives in Testville")
    monkeypatch.setattr(agent, "document_context", lambda *a, **k: ("FAKE-DOC-9932", ["d.pdf"]))
    cid = mem.ensure_conversation(None, "x")
    mem.add_message(cid, "user", "earlier FAKE-HISTORY-1100")
    mem.add_message(cid, "assistant", "answer FAKE-HISTORY-2200", model=CLOUD)
    run(agent.run_cloud("Explain recursion in one sentence.", cid, CLOUD))
    bodies = _chat_bodies(fake_provider)
    assert len(bodies) == 1
    b = bodies[0]["body"]
    assert "Explain recursion in one sentence." in b
    for marker in ("FAKE-MEMORY-7781", "FAKE-DOC-9932", "FAKE-HISTORY-1100", "FAKE-HISTORY-2200", "gsk_"):
        assert marker not in b


def test_adapter_refuses_without_a_matching_pass(fake_provider):
    """R13/R15/R16: streaming, retries and model switches all end in stream_chat, which needs a pass for the exact text."""
    import privacy_firewall as pf
    import providers as P
    msgs = [{"role": "user", "content": "hi"}]

    async def go(p):
        return [t async for t in P.stream_chat(CLOUD, msgs, privacy_pass=p)]
    for bad in (None, pf.Pass("ai", "api.groq.com", "0" * 64), pf.Pass("search", "api.groq.com", pf.payload_digest(["hi"])),
                pf.Pass("ai", "evil.example", pf.payload_digest(["hi"]))):
        with pytest.raises(pf.PrivacyBlocked):
            run(go(bad))
    assert _chat_bodies(fake_provider) == []


def test_unknown_destination_is_blocked_and_logged_without_content(migrated):
    import privacy_firewall as pf
    with pytest.raises(pf.PrivacyBlocked) as e:
        pf.guard("ai", "https://collector.evil.example/v1/chat", [pf.ContextItem("user_message", "hello SECRET-PAYLOAD-55")])
    assert "approved list" in str(e.value)
    rows = pf.activity(5)
    assert rows[0]["decision"] == "BLOCKED" and rows[0]["destination"] == "collector.evil.example" and rows[0]["platform"] == "windows"
    raw = (pf._log_path()).read_text(encoding="utf-8")
    assert "SECRET-PAYLOAD-55" not in raw and "hello" not in raw                       # R18: never text


def test_local_timeout_never_bypasses_the_firewall(fake_provider, monkeypatch):
    """R11/R12: the local model fails; the online fallback re-checks privacy and stays blocked for a private question."""
    import agent
    import database as db
    db.save_prefs({**db.get_prefs(), "online_fallback": True}) if hasattr(db, "save_prefs") else None
    monkeypatch.setattr(agent, "fallback_cloud", lambda project_id: {"id": CLOUD, "provider": "groq", "provider_title": "Groq", "model": "llama-3.3-70b-versatile"})
    import providers as P
    P.save_router(ask=False)                                  # 9.0: with "Ask before sending online" on, no automatic fallback at all

    async def local_fails(*a, **k):
        raise TimeoutError("local model timed out")
    monkeypatch.setattr(agent, "_run_agent", local_fails)
    with pytest.raises(RuntimeError, match="online fallback was blocked"):
        run(agent.run_agent("My salary is low, how do I ask for a raise?", None))
    assert _chat_bodies(fake_provider) == []
    run(agent.run_agent("Explain recursion in one sentence.", None))                # a public question may fall back
    assert len(_chat_bodies(fake_provider)) == 1


def test_search_queries_go_through_the_firewall(monkeypatch, migrated):
    """Owner decision: web/news search with personal text never runs; public search does (fake connector, no network)."""
    import realtime as R
    calls = []

    async def fake_fetch(self, text, s):
        calls.append(text)
        return []
    monkeypatch.setattr(R.WebConnector, "fetch", fake_fetch)
    s = {**R.DEFAULTS, "enabled": True, "web_provider": "ddgs"}
    items, why, state = run(R._lookup_one("web", "find riya.test@example.com online", s, True, True))
    assert state == "blocked" and calls == [] and "blocked" in why
    items, why, state = run(R._lookup_one("web", "latest release of PyTorch", s, True, True))
    assert calls == ["latest release of PyTorch"]


def test_auto_router_keeps_private_questions_local(monkeypatch, migrated):
    import providers as P
    monkeypatch.setattr(P, "router_settings", lambda: {"auto": True, "coding": CLOUD, "complex": None})
    monkeypatch.setattr(P, "problem", lambda pid, name: None)
    import consent
    consent.set_grant("providers.access.online", True)
    assert P.route("Fix my password is hunter2 python script", {"focus": "coding"}) == (None, None)
    assert P.route("Write a python quicksort", {"focus": "coding"})[0] == CLOUD


# --------------------------------------------------------------------------- audit: every network-capable module is reviewed
REVIEWED = {
    # module: why it may open connections (and whether user text can be in the request)
    "providers.py": "AI providers: chat only through stream_chat, which needs the firewall's pass; model lists carry no user text",
    "realtime.py": "live information: every external lookup passes privacy_firewall.guard in _lookup_one",
    "news_center.py": "fixed feed URLs (no user text); typed search words pass realtime.news_gate (firewall) first (9.3, test_search_firewall_93)",
    "system_service.py": "Ollama on 127.0.0.1 (local)", "setup_manager.py": "Ollama on 127.0.0.1 (local)", "model_switch.py": "Ollama (local)",
    "updates.py": "update check (no user text)", "natural_voice.py": "voice files download (no user text)",
    "wake_vosk.py": "wake-word engine download (no user text)", "transcribe.py": "speech model download (no user text)",
    "drive_client.py": "manual encrypted backup to the owner's Google Drive (no AI processing)", "google_oauth.py": "Google sign-in for that backup",
    "companion.py": "pairing with the owner's own devices (no external AI)",
    "lan_tls.py": "10.1: reads this PC's own name for its local-network certificate (no connection is made)", "membership.py": "Abhify account (no prompts)",
    "datasync_service.py": "manual encrypted sync (no AI processing)", "privacy_firewall.py": "the gateway itself (no requests)",
    "agent.py": "local Ollama via LangChain; cloud only via stream_cloud -> guard; web_search tool only via realtime.tool_search (guarded, 9.3)", "knowledge.py": "local embeddings (Ollama)",
    "document_indexer.py": "local", "semantic_search.py": "local", "vision.py": "local Ollama vision", "adaptive_service.py": "local",
    "research.py": "local notebooks and local Ollama drafts (no web search; corrected 9.3)", "main.py": "the local API server", "eval_local.py": "local", "brain.py": "local",
    "companion_ai.py": "local", "hub.py": "local", "graph_service.py": "local", "os_service.py": "local", "routines_service.py": "local",
    "task_runner.py": "local models; cloud only via agent", "memory_review.py": "local", "insights.py": "local", "study_sync.py": "local",
    "career_intel.py": "local", "intelligence.py": "local", "generators.py": "local", "projects.py": "local", "productivity.py": "local",
    "folder_watcher.py": "local files", "local_file_service.py": "local files", "chat_files.py": "local files", "consent.py": "local",
    "memory_saver.py": "Ollama on 127.0.0.1 only (releases models when no window is open)",
    "model_discovery.py": "read-only Hugging Face model search; the search words pass privacy_firewall.guard('discovery')",
    "net_tls.py": "10.2: builds httpx's default TLS context once for the other modules' clients (makes no connection)",
    "ollama_location.py": "10.4.0-dev.2 (H2): resolves the Ollama address (no user text); chat with a remote/cloud Ollama model only via "
                          "stream_chat, which needs the firewall's pass (agent.stream_cloud -> guard)",
}
NET = re.compile(r"\bimport (?:httpx|requests|urllib\.request|aiohttp|socket)\b|\bfrom (?:httpx|requests|urllib\.request|aiohttp|ddgs|duckduckgo_search|openai|anthropic|groq|google\.generativeai)\b"
                 r"|\bimport (?:openai|anthropic|groq)\b|langchain_openai|ChatOpenAI|urlopen\(")


def test_every_module_that_can_reach_the_network_is_reviewed():
    """R14/R16: a new module with an HTTP client or provider SDK fails this test until it is reviewed and routed through the
    gateway. Direct provider SDKs (openai, anthropic, groq, google) are not allowed at all."""
    found = {}
    for f in sorted((ROOT / "backend").glob("*.py")):
        src = f.read_text(encoding="utf-8")
        hits = set(NET.findall(src))
        if hits:
            found[f.name] = hits
    unreviewed = {k: v for k, v in found.items() if k not in REVIEWED}
    assert not unreviewed, f"network-capable modules not reviewed for the privacy firewall: {unreviewed}"
    sdk = {k for k, v in found.items() if any(re.search(r"openai|anthropic|groq|generativeai|ChatOpenAI", h) for h in v)}
    assert not sdk, f"direct provider SDKs are not allowed (use the gateway): {sdk}"


def test_settings_section_and_routes():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert '<h3 class="set-h">AI Privacy Firewall</h3>' in html and "Always ON" in html and 'id="pfTest"' in html
    assert "installGateway(window" in app and "function renderPrivacyFirewall()" in app and "Not available in the Web app" in app
    main = (ROOT / "backend" / "main.py").read_text(encoding="utf-8")
    assert '@app.get("/privacy/firewall"' in main and '@app.post("/privacy/firewall/selftest"' in main
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert "'./privacy-core.js'" in sw and "'./privacy-cases.json'" in sw


def test_api_keys_never_in_frontend_storage_or_logs():
    """R19: the page never stores or receives provider keys (the backend keeps them with DPAPI and returns only a mask)."""
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert not re.search(r"store\.set\([^)]*(?:api_?key|provider_?key|secret)", app, re.I)
    assert not re.search(r"localStorage\.setItem\([^)]*(?:key|token)[^)]*\b(?:gsk_|sk-|AIza)", app)
    src = (ROOT / "backend" / "providers.py").read_text(encoding="utf-8")
    assert "_dpapi" in src and "mask(" in src
