"""10.0 dev.5 (approved plan 2.6): the model fallback chain. When the chosen local model fails to load and another local
model worked last time, that model answers this one message with a note; the conversation keeps its model; online models
never stand in; when Ollama itself is down (not the model's fault) the error is shown as before."""
import pytest


def test_who_may_stand_in(migrated):
    import main
    assert main._fallback_model("big:70b", {"use_model": "qwen2.5:7b"}) == "qwen2.5:7b"
    assert main._fallback_model("big:70b", {}) is None                                   # nothing worked before: the error, as before
    assert main._fallback_model("@groq/llama", {"use_model": "qwen2.5:7b"}) is None       # an online model: never replaced locally
    assert main._fallback_model("big:70b", {"use_model": "@openai/gpt"}) is None          # never an online stand-in
    assert main._fallback_model("qwen2.5:7b", {"use_model": "qwen2.5:7b"}) is None
    n = main._fallback_notice("big:70b", "qwen2.5:7b")
    assert "big:70b couldn't load" in n and "qwen2.5:7b" in n and "keeps its model" in n


def test_the_last_good_model_answers_once(migrated, monkeypatch):
    import main
    import model_health as mh
    from fastapi.testclient import TestClient
    mh.record_ok("qwen2.5:7b")
    calls = []

    async def fake_run(message, thread_id, model=None, **kw):
        calls.append(model)
        if model == "big:70b":
            raise RuntimeError("llama runner process has terminated")
        return {"answer": "Answered.", "conversation_id": "c1", "sources": [], "tools_used": []}

    async def fake_choice(req):
        return "big:70b", None
    monkeypatch.setattr(main, "run_agent", fake_run)
    monkeypatch.setattr(main, "_chat_model", fake_choice)
    r = TestClient(main.app).post("/chat", json={"message": "hello there"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert calls == ["big:70b", "qwen2.5:7b"] and body["answer"] == "Answered." and "couldn't load" in body["model_notice"]


def test_ollama_down_is_shown_not_hidden(migrated, monkeypatch):
    import main
    import model_health as mh
    from fastapi.testclient import TestClient
    mh.record_ok("qwen2.5:7b")

    async def down(message, thread_id, model=None, **kw):
        raise ConnectionError("All connection attempts failed")

    async def fake_choice(req):
        return "big:70b", None
    monkeypatch.setattr(main, "run_agent", down)
    monkeypatch.setattr(main, "_chat_model", fake_choice)
    r = TestClient(main.app).post("/chat", json={"message": "hello there"})
    assert r.status_code == 503 and "Ollama" in r.json()["detail"]
