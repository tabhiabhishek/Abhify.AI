"""8.9 quality pass (owner checklist C reliability, D privacy): long conversations, large inputs, database integrity,
consistent deletion across the semantic index, and Connections / recommendations that never touch the network."""
from __future__ import annotations

import asyncio
import socket
import sqlite3
import time

socket._real_getaddrinfo = socket.getaddrinfo


def test_c_long_conversation_keeps_the_prompt_bounded_and_fast(migrated):
    import agent
    import companion_ai
    import database as db
    import memory_service as mem
    cid = mem.ensure_conversation(None, "long chat")
    with db.connect() as c:                                   # 3,000 messages, the way a long-running chat accumulates them
        c.executemany("INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)",
                      [(cid, "user" if i % 2 == 0 else "assistant", f"message {i} about kubernetes autoscaling " * 20) for i in range(3000)])
    t = time.perf_counter()
    _, _, inputs, *_ = asyncio.run(agent._prepare("And what about pods?", cid, None, None))
    msgs = inputs["messages"]
    assert len(msgs) <= companion_ai.HISTORY_WINDOW + 2                                # system + window + this question
    assert sum(len(str(m.content)) for m in msgs) < 80_000
    assert time.perf_counter() - t < 5


def test_c_large_inputs_are_capped_not_loaded_whole(migrated):
    import os_core
    import task_runner
    from fastapi.testclient import TestClient
    import main
    t = task_runner.create("summary", "", {"type": "text", "text": "x" * 500_000}, None)
    assert len(t["source"]["text"]) == task_runner.MAX_SOURCE_CHARS                     # a pasted 500k text is cut to the limit
    items = [{"id": f"i{k}", "title": f"note {k}", "text": ("alpha%d beta%d " % (k % 37, k % 41)) * 300} for k in range(600)]
    t0 = time.perf_counter(); r = os_core.relate(items)
    assert time.perf_counter() - t0 < 10 and len(r["links"]) <= os_core.MAX_LINKS       # Connections caps at 400 items
    big = b"%PDF-" + b"0" * (main.settings.max_upload_mb * 1024 * 1024 + 10)
    assert TestClient(main.app).post("/knowledge/upload", files={"file": ("big.pdf", big, "application/pdf")}).status_code == 413


def test_c_database_upgrade_is_idempotent_and_intact(migrated):
    import database as db
    import local_file_service as lfs
    db.migrate(); db.migrate()                                                          # every start runs it: twice is a no-op
    con = sqlite3.connect(lfs.db_path())
    try:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        con.close()


def test_d_bulk_deletes_also_clear_the_semantic_index(migrated, monkeypatch):
    import consent
    import database as db
    import memory_service as mem
    import projects
    import semantic_search
    calls = []
    monkeypatch.setattr(semantic_search, "remove", lambda kind, item: calls.append((kind, item)))
    consent.set_grant("search.semantic.local", True)
    a = mem.ensure_conversation(None, "a"); mem.ensure_conversation(None, "b")
    mem.delete_all_conversations()
    assert ("conversation_every", "*") in calls
    old = mem.ensure_conversation(None, "old")
    with db.connect() as c:
        c.execute("UPDATE conversations SET updated_at = datetime('now', '-40 days') WHERE id = ?", (old,))
    db.set_prefs(history_retention_days=30)
    assert mem.purge_expired_history() == 1 and ("conversation_all", old) in calls
    p = projects.create("Gone", "notes")
    projects.delete(p["id"])
    assert ("project", p["id"]) in calls
    m = mem.add_memory("temporary fact", "general")
    mem.delete_all_memories()
    assert ("memory", str(m["id"])) in calls or ("memory", m["id"]) in calls
    consent.set_grant("search.semantic.local", False)
    calls.clear(); mem.delete_all_conversations()
    # 10.4.0-dev.2 (P0): search off still removes them from an index that exists (remove() opens nothing when there is
    # no index: test_memory_733 / test_semantic_purge_104)
    assert calls == [("conversation_every", "*")]


def test_d_connections_and_recommendations_never_use_the_network(migrated, monkeypatch):
    import graph_service
    import memory_service as mem
    import projects
    from fastapi.testclient import TestClient
    import main
    cid = mem.ensure_conversation(None, "k8s"); mem.add_message(cid, "user", "kubernetes horizontal autoscaler tuning")
    projects.create("Cluster", "kubernetes horizontal autoscaler runbook")

    real_connect = socket.socket.connect

    def local_only(self, addr, *a, **k):                      # loopback (the event loop's own pipe) is fine; anything else fails
        host = addr[0] if isinstance(addr, tuple) else str(addr)
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"network used: {addr}")
        return real_connect(self, addr, *a, **k)
    monkeypatch.setattr(socket.socket, "connect", local_only)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: (_ for _ in ()).throw(AssertionError(f"DNS lookup: {host}"))
                        if host not in ("127.0.0.1", "::1", "localhost", None) else socket._real_getaddrinfo(host, *a, **k))
    assert graph_service.connections()["links"]
    c = TestClient(main.app)
    assert c.get("/career/path").status_code == 200 and c.get("/os/weekly?offset=0").status_code == 200
