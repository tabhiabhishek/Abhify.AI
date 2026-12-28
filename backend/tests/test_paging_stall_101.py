"""10.1 (E1/E2, owner): every chat is reachable on Windows (paging, total, title search); a model that stops sending is
stopped with a plain message, a slow but steady answer is never cut, and the stream reader in the page has a silence timer."""
import json
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def client(migrated, monkeypatch):
    import main
    import system_service as system

    async def no_ollama():
        return {"reachable": False, "url": "x", "version": None, "models": []}
    monkeypatch.setattr(system, "ollama_status", no_ollama)
    monkeypatch.setattr(system, "internet_available", lambda: False)
    with TestClient(main.app) as c:
        yield c


# ------------------------------------------------------------------ E1
def test_more_than_50_chats_are_reachable_in_stable_pages(client):
    import database as db
    import memory_service as mem
    ids = [mem.ensure_conversation(None, f"Chat {i:03d}") for i in range(75)]
    with db.connect() as c:                                 # many with the same time: the id breaks ties
        c.execute("UPDATE conversations SET updated_at = '2026-12-01 10:00:00'")
    first = client.get("/conversations").json()
    assert len(first["conversations"]) == 50 and first["total"] == 75 and first["next_offset"] == 50   # default unchanged
    second = client.get("/conversations", params={"offset": 50}).json()
    assert len(second["conversations"]) == 25 and second["next_offset"] is None
    seen = [c["id"] for c in first["conversations"] + second["conversations"]]
    assert sorted(seen) == sorted(ids) and len(set(seen)) == 75                          # nothing skipped or repeated
    assert len(client.get("/conversations", params={"limit": 200}).json()["conversations"]) == 75
    assert client.get("/conversations", params={"limit": 201}).status_code == 422
    assert client.get("/conversations", params={"offset": -1}).status_code == 422


def test_title_search_is_plain_text(client):
    import memory_service as mem
    mem.ensure_conversation(None, "Rust lifetimes")
    mem.ensure_conversation(None, "100% done_list")
    mem.ensure_conversation(None, "Cooking pasta")
    assert [c["title"] for c in client.get("/conversations", params={"q": "rust"}).json()["conversations"]] == ["Rust lifetimes"]
    assert [c["title"] for c in client.get("/conversations", params={"q": "%"}).json()["conversations"]] == ["100% done_list"]
    assert [c["title"] for c in client.get("/conversations", params={"q": "_"}).json()["conversations"]] == ["100% done_list"]
    r = client.get("/conversations", params={"q": "nothing like this"}).json()
    assert r["conversations"] == [] and r["total"] == 0 and r["next_offset"] is None


def test_the_page_offers_older_chats_and_search():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "Show older (" in app and 'id="histQ"' in app and "&offset=${hist.next}" in app
    assert "api('/conversations?limit=200'" in app                                     # the palette


# ------------------------------------------------------------------ E2
def _fake_ollama(chunks: int, gap: float, stall_after: int | None = None):
    """A local server speaking Ollama's streaming /api/chat: [chunks] pieces [gap] s apart; after [stall_after] pieces it
    goes silent (keeps the connection open). Returns (base_url, stop)."""
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(4)
    stop = threading.Event()

    def handle(conn):
        with conn:
            conn.settimeout(10)
            data = b""
            while b"\r\n\r\n" not in data:
                data += conn.recv(65536)
            head, body = data.split(b"\r\n\r\n", 1)
            n = int(next((ln.split(b":")[1] for ln in head.split(b"\r\n") if ln.lower().startswith(b"content-length")), b"0"))
            while len(body) < n:
                body += conn.recv(65536)
            conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/x-ndjson\r\nTransfer-Encoding: chunked\r\n\r\n")

            def send(obj):
                line = (json.dumps(obj) + "\n").encode()
                conn.sendall(f"{len(line):x}\r\n".encode() + line + b"\r\n")
            for i in range(chunks):
                if stall_after is not None and i >= stall_after:
                    stop.wait(30); return
                send({"model": "fake", "created_at": "2026-12-28T00:00:00Z", "message": {"role": "assistant", "content": f"w{i} "}, "done": False})
                time.sleep(gap)
            send({"model": "fake", "created_at": "2026-12-28T00:00:00Z", "message": {"role": "assistant", "content": ""}, "done": True,
                  "done_reason": "stop", "total_duration": 1, "load_duration": 1, "prompt_eval_count": 1, "prompt_eval_duration": 1,
                  "eval_count": chunks, "eval_duration": 1})
            conn.sendall(b"0\r\n\r\n")

    def serve():
        srv.settimeout(0.5)
        while not stop.is_set():
            try:
                c, _ = srv.accept()
            except OSError:
                continue
            threading.Thread(target=handle, args=(c,), daemon=True).start()
    threading.Thread(target=serve, daemon=True).start()
    return f"http://127.0.0.1:{srv.getsockname()[1]}", lambda: (stop.set(), srv.close())


def _llm(base, read):
    from langchain_ollama import ChatOllama
    return ChatOllama(model="fake", base_url=base, client_kwargs={"timeout": httpx.Timeout(connect=2.0, read=read, write=5.0, pool=2.0)})


def test_a_model_that_stops_sending_is_stopped():
    base, stop = _fake_ollama(chunks=5, gap=0.05, stall_after=2)
    try:
        t0 = time.time()
        with pytest.raises(httpx.ReadTimeout):
            _llm(base, read=1.0).invoke("hi")
        assert time.time() - t0 < 8
    finally:
        stop()
    import main
    assert main.friendly_upstream(httpx.ReadTimeout("timed out")).startswith("Ollama took too long")      # a plain message


def test_a_slow_but_steady_answer_is_never_cut():
    base, stop = _fake_ollama(chunks=6, gap=0.6)                    # 3.6 s in all, never more than 0.6 s of silence
    try:
        out = _llm(base, read=1.0).invoke("hi")
        assert out.content.split() == [f"w{i}" for i in range(6)]
    finally:
        stop()


def test_the_real_settings():
    import agent
    import knowledge
    assert agent.CHAT_TIMEOUT.read == 300 and agent.CHAT_TIMEOUT.connect == 10
    assert knowledge.EMBED_TIMEOUT["read"] == 600
    llm = agent.get_llm.__wrapped__(model="any-model")
    assert llm._client._client.timeout.read == 300
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "const STREAM_STALL_MS = 330000;" in app and "The model stopped responding" in app
