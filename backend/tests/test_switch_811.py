"""8.11 switching models by text or voice: only configured providers, availability checked, one-question vs conversation."""
from __future__ import annotations

import asyncio

import model_switch as ms

CLOUD = [{"id": "@groq:llama-3.3-70b", "provider": "groq", "provider_title": "Groq", "model": "llama-3.3-70b"},
         {"id": "@openrouter:anthropic/claude-3.5-haiku", "provider": "openrouter", "provider_title": "OpenRouter", "model": "anthropic/claude-3.5-haiku"}]


def test_8_11_parsing_only_takes_known_targets():
    P = ms.parse_provider
    assert P("Switch to Groq")["value"] == "groq" and P("switch to groq")["scope"] == "conversation"
    assert P("Use Gemini for this question: what is RAG?") == {"kind": "route", "target": "provider", "value": "gemini", "scope": "once", "rest": "what is RAG?"}
    assert P("switch to groq and explain decorators")["rest"] == "explain decorators"
    assert P("Back to my local model")["target"] == "local" and P("go back to my default model")["target"] == "local"
    assert P("Use the fastest model")["target"] == "fastest" and P("use the best model on this device")["target"] == "best"
    assert P("Switch to Claude")["value"] == "claude" and P("use openai for this question: hi")["value"] == "gpt"
    assert P("use groq for the next question")["scope"] == "next" and P("Use OpenRouter for this conversation")["scope"] == "conversation"
    for ordinary in ("switch to dark mode", "use the fastest route to work", "switch to llama3.2", "use your judgement", "I use Groq at work"):
        assert P(ordinary) is None, ordinary


def _env(monkeypatch, cloud=CLOUD, online_ok=True, installed=("qwen2.5:latest", "llama3.2:latest")):
    import consent
    import providers
    import system_service as system
    consent.set_grant("providers.access.online", online_ok)
    monkeypatch.setattr(providers, "cloud_models", lambda: list(cloud))

    async def models():
        return {"ollama": True, "models": [{"name": n, "parameter_size": "7.6B" if n.startswith("qwen") else "3.2B"} for n in installed], "default": "qwen2.5:latest"}
    monkeypatch.setattr(system, "chat_models", models)
    monkeypatch.setattr(system, "active_models", lambda: {"llm": "qwen2.5:latest", "embed": "nomic-embed-text"})


def test_8_11_availability_is_checked_before_switching(migrated, monkeypatch):
    import system_service as system
    _env(monkeypatch)
    R = lambda q: asyncio.run(ms.resolve_target(ms.parse_provider(q)))        # noqa: E731
    assert R("switch to groq") == ("@groq:llama-3.3-70b", "")
    assert R("switch to claude") == ("@openrouter:anthropic/claude-3.5-haiku", "")      # a connected provider offers it
    model, why = R("switch to openai")
    assert model is None and "OpenAI / GPT isn't set up" in why and "Groq (llama-3.3-70b)" in why
    model, why = R("switch to gemini")
    assert model is None and "Gemini" in why                                    # not connected: never claimed
    assert R("back to my local model") == ("qwen2.5:latest", "")
    monkeypatch.setattr(system, "active_models", lambda: {"llm": "qwen2.5", "embed": "nomic-embed-text"})   # default saved without a tag
    async def models_untagged():
        return {"ollama": True, "models": [{"name": "llama3.2:latest", "parameter_size": "3.2B"}, {"name": "qwen2.5:latest", "parameter_size": "7.6B"}], "default": "qwen2.5"}
    monkeypatch.setattr(system, "chat_models", models_untagged)
    assert R("back to my local model") == ("qwen2.5:latest", "")              # 8.11 fix: not the first installed model
    _env(monkeypatch)
    assert R("use the best model") == ("qwen2.5:latest", "")                   # the largest installed
    model, why = R("use the fastest model")
    assert model is None and "no speeds are measured" in why
    import adaptive_service
    for _ in range(2):
        adaptive_service.record("llama3.2:latest", 60.0, 0.2); adaptive_service.record("qwen2.5:latest", 20.0, 0.5)
    assert R("use the fastest model") == ("llama3.2:latest", "")
    _env(monkeypatch, online_ok=False)
    model, why = R("switch to groq")
    assert model is None and "Privacy Center" in why                           # online AI not allowed


def test_8_11_conversation_switch_and_back_and_one_question(migrated, monkeypatch):
    import memory_service as mem
    _env(monkeypatch)
    r = asyncio.run(ms.handle("switch to groq", None))
    cid = r["conversation_id"]
    assert r["model_command"]["ok"] and mem.conversation_model(cid) == "@groq:llama-3.3-70b" and "never include your memories" in r["answer"]
    r = asyncio.run(ms.handle("back to my local model", cid))
    assert r["model_command"]["model"] == "qwen2.5:latest" and mem.conversation_model(cid) is None     # the default again
    r = asyncio.run(ms.handle("use groq for this question: what is RAG?", cid))
    assert r == {"once": "@groq:llama-3.3-70b", "message": "what is RAG?", "conversation_id": cid, "label": r["label"]}
    assert mem.conversation_model(cid) is None                                  # a one-question switch changes nothing
    r = asyncio.run(ms.handle("switch to openai", cid))
    assert r["model_command"]["ok"] is False and "Still using" in r["answer"]


def test_8_11_one_question_route_answers_once_without_remembering(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import agent
    import main
    import memory_service as mem
    _env(monkeypatch)
    used = []

    async def fake_stream(message, cid, model=None, **kw):
        used.append((message, model))
        cid = mem.ensure_conversation(cid, message)
        yield {"type": "token", "text": "ok"}
        yield {"type": "done", "answer": "ok", "conversation_id": cid, "model": model}
    monkeypatch.setattr(main, "_chat_model", lambda req: _async((req.model, None)))
    monkeypatch.setattr(agent, "stream_agent", fake_stream)
    c = TestClient(main.app)
    lines = c.post("/chat/stream", json={"message": "use groq for this question: what is RAG?"}).text.strip().split("\n")
    import json
    done = json.loads(lines[-1])
    assert used[-1] == ("what is RAG?", "@groq:llama-3.3-70b") and "answered this question only" in done["model_notice"]
    assert mem.conversation_model(done["thread_id"]) is None
    lines = c.post("/chat/stream", json={"message": "switch to groq and explain decorators"}).text.strip().split("\n")
    evs = [json.loads(x) for x in lines]
    assert evs[0]["type"] == "model_command" and evs[0]["model"] == "@groq:llama-3.3-70b" and used[-1] == ("explain decorators", "@groq:llama-3.3-70b")


async def _coro(v):
    return v


def _async(v):
    return _coro(v)
