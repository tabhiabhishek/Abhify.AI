"""10.4.0-dev.2 (H3): text from your transcripts and images (Ask in chat) is a private source for the AI Privacy Firewall.
It never reaches an online model (a chosen provider, the Auto router, a fallback, an Ollama cloud model) and is never
looked up online; ordinary messages are unchanged. No network."""
import asyncio
import json

import httpx
import pytest

TRANSCRIPT = "Summarize this transcript of \"Team call\":\n\n[00:01] Priya: the quarterly numbers look fine."
OCR = "About this text from receipt.png:\n\nTOTAL 42.00 THANK YOU"


@pytest.fixture
def online(migrated):
    import consent
    import ollama_location
    ollama_location.reset()
    consent.set_grant("providers.access.online", True)
    yield
    ollama_location.reset()


def _blocked_by_media(kind, text, model="@groq:llama-3.3-70b-versatile"):
    import agent
    import privacy_firewall as pf
    tok = agent.MEDIA_TURN.set(kind)
    try:
        with pytest.raises(pf.PrivacyBlocked) as e:
            asyncio.run(_drain(agent.stream_cloud(text, None, model)))
        return e.value
    finally:
        agent.MEDIA_TURN.reset(tok)


async def _drain(gen):
    async for _ in gen:
        pass


def test_transcript_text_never_goes_to_an_online_provider(online):
    import privacy_firewall as pf
    b = _blocked_by_media("transcript", TRANSCRIPT)
    assert "PRIVATE_SOURCE:transcript" in b.decision.reasons
    assert pf.activity(1)[0]["decision"] == "BLOCKED" and pf.activity(1)[0]["destination"] == "(not sent)"
    import database as db
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM conversations").fetchone()[0] == 0     # decided before anything is saved


def test_text_read_from_an_image_never_goes_online(online):
    b = _blocked_by_media("image", OCR)
    assert "PRIVATE_SOURCE:image" in b.decision.reasons


def test_an_ordinary_message_is_not_affected(online):
    import agent
    import privacy_firewall as pf
    assert agent.MEDIA_TURN.get() is None
    early = pf.classify_text("What is a binary tree?", pf.private_terms())
    assert early.classification == pf.PUBLIC                                 # the same path as before (no media tag)


def test_an_ollama_cloud_model_never_sees_media_text(online, monkeypatch):
    import agent
    sent = []
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **k: real(transport=httpx.MockTransport(lambda r: (sent.append(r), httpx.Response(200))[1])))
    tok = agent.MEDIA_TURN.set("transcript")
    try:
        with pytest.raises(ValueError, match="was not asked"):
            asyncio.run(agent.run_agent(TRANSCRIPT, None, model="gpt-oss:120b-cloud"))
    finally:
        agent.MEDIA_TURN.reset(tok)
    assert sent == []


def test_media_text_is_never_looked_up_online(online):
    import main
    import realtime
    req = main.ChatRequest(message=TRANSCRIPT, media_kind="transcript", search_ok=True)
    assert main._search_answer(req) == "media"
    tok = realtime.CONSENT.set("media")
    try:
        for mode in ("auto", "ask"):
            ok, why = realtime.consent_allows({"search_consent": mode})
            assert ok is False and "transcript or image" in why
    finally:
        realtime.CONSENT.reset(tok)


def test_the_auto_router_never_routes_media_text(online, monkeypatch):
    import main
    import providers
    monkeypatch.setattr(providers, "route", lambda *a, **k: ("@groq:llama-3.3-70b-versatile", "for this"))
    monkeypatch.setattr(providers, "router_settings", lambda: {"ask": False})
    req = main.ChatRequest(message=TRANSCRIPT, media_kind="transcript")
    assert asyncio.run(main._chat_model(req)) == (None, None)
    req2 = main.ChatRequest(message="What is a binary tree?")
    assert asyncio.run(main._chat_model(req2))[0] == "@groq:llama-3.3-70b-versatile"   # ordinary messages: as before


def test_the_api_accepts_only_known_media_kinds(online):
    import main
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        main.ChatRequest(message="x", media_kind="email")
    assert json.loads(main.ChatRequest(message="x").model_dump_json())["media_kind"] is None
