"""10.4.0-dev.2 (H2, owner decision): an Ollama model that does not run on this computer (an Ollama cloud model, or an
Ollama address that is another computer) is an online provider. Chat with it passes the AI Privacy Firewall (current
message only, recorded with the real destination); every other use refuses it. No real network: a mock transport."""
import json
import socket

import httpx
import pytest

SECRET = "Ocelotbridge is my private medical note"
CLOUD = "gpt-oss:120b-cloud"


@pytest.fixture
def ol(migrated):
    import ollama_location
    ollama_location.reset()
    yield ollama_location
    ollama_location.reset()


# --------------------------------------------------------------------------- where a model runs
def test_the_address_is_resolved_not_trusted(ol, monkeypatch):
    seen = {}

    def fake(host, *_a, **_k):
        seen["host"] = host
        return [(socket.AF_INET, 0, 0, "", (seen.get("ip", "127.0.0.1"), 0))]
    monkeypatch.setattr(ol.socket, "getaddrinfo", fake)
    assert ol._only_loopback("http://127.0.0.1:11434") is True
    assert ol._only_loopback("http://[::1]:11434") is True
    assert ol._only_loopback("http://localhost:11434") is True and seen["host"] == "localhost"
    seen["ip"] = "10.0.0.5"                                                   # "localhost" mapped to another computer
    assert ol._only_loopback("http://localhost:11434") is False
    assert ol._only_loopback("http://192.168.1.50:11434") is False
    assert ol._only_loopback("http://ollama.example.net:11434") is False
    monkeypatch.setattr(ol.socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(OSError("no such host")))
    assert ol._only_loopback("http://my-ollama-box:11434") is False           # can't tell = not this computer


def test_cloud_models_are_recognised(ol):
    assert ol.where("qwen2.5:7b") == ol.THIS_PC
    for name in (CLOUD, "deepseek-v3.1:671b-cloud", "qwen3-coder:480b-cloud", "kimi-k2:1t-cloud", "llama3:cloud"):
        assert ol.where(name) == ol.CLOUD, name
    ol.note_tags([{"name": "mystery:latest", "remote_host": "https://ollama.com:443", "remote_model": "mystery"}])
    assert ol.where("mystery:latest") == ol.CLOUD                             # Ollama itself says it is remote
    assert ol.destination(CLOUD) == "https://ollama.com/api/chat"


def test_an_ollama_on_another_computer_makes_every_model_online(ol, monkeypatch):
    monkeypatch.setattr(ol, "endpoint_is_local", lambda url=None: False)
    assert ol.where("qwen2.5:7b") == ol.REMOTE and not ol.on_this_pc(None)


TAGS = {"models": [
    {"name": "qwen2.5:7b", "size": 4_700_000_000, "details": {"family": "qwen2", "parameter_size": "7.6B"}},
    {"name": CLOUD, "size": 384, "remote_model": "gpt-oss:120b", "remote_host": "https://ollama.com:443", "details": {"family": "gptoss"}},
]}


class _Resp:
    def __init__(self, d): self._d = d
    def json(self): return self._d


class _Client:
    def __init__(self, *a, **k): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def get(self, url): return _Resp(TAGS)
    async def post(self, url, json=None): return _Resp({})


def test_the_model_list_says_where_each_model_runs(ol, monkeypatch):
    import asyncio
    import system_service as system
    monkeypatch.setattr(system.httpx, "AsyncClient", _Client)
    system.invalidate_models()
    models = {m["name"]: m for m in asyncio.run(system.chat_models())["models"]}
    assert models["qwen2.5:7b"]["where"] == "this_pc" and models["qwen2.5:7b"]["online"] is False
    assert models[CLOUD]["where"] == "cloud" and models[CLOUD]["online"] is True


def test_adaptive_routing_never_picks_a_model_outside_this_computer(ol, monkeypatch):
    import asyncio
    import adaptive_service
    import system_service as system

    async def fake():
        return {"models": [{"name": "qwen2.5:7b", "where": "this_pc", "default": True}, {"name": CLOUD, "where": "cloud"}]}
    monkeypatch.setattr(system, "chat_models", fake)
    assert [m["name"] for m in asyncio.run(adaptive_service._installed())] == ["qwen2.5:7b"]


# --------------------------------------------------------------------------- chat goes through the firewall
@pytest.fixture
def wire(ol, monkeypatch):
    """Records what would be sent to Ollama's /api/chat (no network)."""
    sent = []

    def handler(req: httpx.Request):
        sent.append(json.loads(req.content))
        lines = [json.dumps({"message": {"content": "A binary tree "}}), json.dumps({"message": {"content": "has two children."}, "done": True})]
        return httpx.Response(200, content="\n".join(lines).encode())
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **k: real(transport=httpx.MockTransport(handler)))
    yield sent


def _personal_context():
    import memory_service as mem
    mem.add_memory(SECRET, category="fact")
    cid = mem.ensure_conversation(None, "earlier chat")
    mem.add_message(cid, "user", "Earlier I told you " + SECRET)
    mem.add_message(cid, "assistant", "Noted.")
    return cid


def test_a_cloud_ollama_model_gets_only_the_current_question(wire, monkeypatch):
    import asyncio
    import agent
    import consent
    import privacy_firewall as pf
    consent.set_grant("providers.access.online", True)
    cid = _personal_context()
    r = asyncio.run(agent.run_agent("What is a binary tree?", cid, model=CLOUD))
    assert r["answer"].startswith("A binary tree") and r.get("cloud") is True and r.get("provider") == "ollama"
    assert len(wire) == 1
    body = json.dumps(wire[0])
    assert "Ocelotbridge" not in body                                        # no memory, no earlier messages
    users = [m for m in wire[0]["messages"] if m["role"] == "user"]
    assert [m["content"] for m in users] == ["What is a binary tree?"]
    last = pf.activity(5)[0]
    assert last["destination"] == "ollama.com" and last["decision"] == "ALLOWED"  # the real destination is logged


def test_a_personal_question_never_reaches_a_cloud_ollama_model(wire):
    import asyncio
    import agent
    import consent
    import privacy_firewall as pf
    consent.set_grant("providers.access.online", True)
    _personal_context()
    with pytest.raises(ValueError) as e:
        asyncio.run(agent.run_agent("My password is hunter2, is it strong?", None, model=CLOUD))
    assert "was not asked" in str(e.value) and "nothing was sent" in str(e.value)
    assert wire == []
    assert pf.activity(5)[0]["decision"] == "BLOCKED"


def test_online_permission_is_needed(wire):
    import asyncio
    import agent
    import consent
    consent.set_grant("providers.access.online", False)
    with pytest.raises(ValueError, match="Privacy Center"):
        asyncio.run(agent.run_agent("What is a binary tree?", None, model=CLOUD))
    assert wire == []


def test_project_chats_refuse_a_model_outside_this_computer(wire):
    import asyncio
    import agent
    import consent
    consent.set_grant("providers.access.online", True)
    with pytest.raises(ValueError, match="Project chats"):
        asyncio.run(agent.run_agent("Summarise the project", None, model=CLOUD, project_id="p1"))
    assert wire == []


def test_an_ollama_on_another_computer_is_treated_the_same(wire, ol, monkeypatch):
    import asyncio
    import agent
    import consent
    import privacy_firewall as pf
    monkeypatch.setattr(ol, "endpoint_is_local", lambda url=None: False)
    monkeypatch.setattr(ol, "_base", lambda url=None: "http://192.168.1.50:11434")
    consent.set_grant("providers.access.online", True)
    _personal_context()
    r = asyncio.run(agent.run_agent("What is a binary tree?", None, model="qwen2.5:7b"))
    assert r.get("cloud") is True and "Ocelotbridge" not in json.dumps(wire)
    assert pf.activity(5)[0]["destination"] == "192.168.1.50"


def test_a_model_on_this_computer_is_unchanged(ol):
    import agent
    assert agent._remote_ollama("qwen2.5:7b", None) is None
    assert agent._remote_ollama(None, None) is None                          # the default model


# --------------------------------------------------------------------------- every other use refuses it
def test_other_features_refuse_a_model_outside_this_computer(ol):
    import agent
    import privacy_firewall as pf
    agent.get_llm.cache_clear()
    with pytest.raises(pf.PrivacyBlocked) as e:
        agent.get_llm(model=CLOUD)
    assert "stays on this computer" in str(e.value)
    assert pf.activity(5)[0]["reasons"] == ["OLLAMA_NOT_ON_THIS_COMPUTER"]
    assert agent.get_llm(model="qwen2.5:7b") is not None                     # local: as before


def test_documents_and_memories_are_never_embedded_on_another_computer(ol, monkeypatch):
    import knowledge
    import privacy_firewall as pf
    monkeypatch.setattr(ol, "endpoint_is_local", lambda url=None: False)
    with pytest.raises(pf.PrivacyBlocked):
        knowledge._ollama_embeddings("nomic-embed-text")


def test_images_are_never_sent_to_a_cloud_model(ol):
    import privacy_firewall as pf
    with pytest.raises(pf.PrivacyBlocked, match="Your image stays on this computer"):
        ol.refuse("llava:cloud", "Your image")
