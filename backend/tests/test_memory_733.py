"""7.3.3 personal memory management (Windows): shared review cases, details in the side file (schema unchanged), retention,
expired memories kept but not used, deletion excluded at once, history without content, explicit-request memory creation,
API and backups. The memories table itself is unchanged (schema v7)."""
import asyncio
import json
from pathlib import Path

import pytest

CASES = json.loads((Path(__file__).parent / "data" / "memory_review_cases.json").read_text(encoding="utf-8"))


def run(c):
    return asyncio.run(c)


@pytest.mark.parametrize("case", CASES["review"], ids=lambda c: c["name"])
def test_review_cases(case):
    import memory_review
    assert memory_review.review(case["memories"], case["last_closed"], CASES["now"]) == case["expect"]


@pytest.mark.parametrize("case", CASES["retention"], ids=lambda c: c["name"])
def test_retention_cases(case):
    import memory_review
    assert memory_review.retention(case["current"], case["days"], CASES["now"]) == case["expect"]


@pytest.mark.parametrize("case", CASES["remember"], ids=lambda c: c["text"])
def test_remember_cases(case):
    import memory_review
    assert memory_review.is_remember_request(case["text"]) is case["expect"]


def test_schema_is_unchanged(migrated):
    import database as db
    assert db.SCHEMA_VERSION == 7                                           # 7.2.1 can still open the database


def test_details_retention_and_history_without_content(migrated):
    import local_file_service as lfs
    import memory_service as mem
    m = mem.add_memory("My secret plan HISTORY-SECRET-1", category="fact")
    out = mem.set_details(m["id"], purpose="for interview practice", keep_days=30)
    assert out["purpose"] == "for interview practice" and out["expires_at"] and out["source_detail"] == "added by you"
    assert mem.set_details(m["id"], keep_days=0)["expires_at"] is None          # keep forever
    mem.update_memory(m["id"], content="My secret plan HISTORY-SECRET-2")
    actions = [e["action"] for e in mem.history(m["id"])]
    assert actions[:2] == ["created", "details"] and "edited" in actions
    raw = (lfs.memory_dir() / "events.jsonl").read_text(encoding="utf-8")
    assert "HISTORY-SECRET" not in raw                                      # the history never copies content
    assert (lfs.memory_dir() / "meta.json").exists()


def test_expired_memory_is_kept_but_not_used_and_usage_is_recorded(migrated):
    import memory_service as mem
    keep = mem.add_memory("I prefer PyTorch examples KEEP-1", category="preference")
    old = mem.add_memory("Trip to Goa in May EXPIRED-1", category="fact")
    mem.set_meta(old["id"], expires_at=1)                                   # expired long ago
    ctx = mem.memory_context("what do you know about me")
    assert "KEEP-1" in ctx and "EXPIRED-1" not in ctx
    assert mem.get_memory(old["id"]) is not None                            # never deleted automatically
    d = mem.with_details(mem.get_memory(keep["id"]))
    assert d["use_count"] == 1 and d["last_used_at"]
    assert any(e["action"] == "used" and e["module"] == "assistant" for e in mem.history(keep["id"]))


def test_deleted_memory_leaves_context_details_and_index_at_once(migrated, monkeypatch):
    import memory_service as mem
    removed = []
    import types, sys
    fake = types.SimpleNamespace(remove=lambda kind, item: removed.append((kind, item)))
    monkeypatch.setitem(sys.modules, "semantic_search", fake)
    import consent
    consent.ensure_initialized(); consent.set_grant("search.semantic.local", True)
    a = mem.add_memory("Keep this one OTHER-1", category="fact")
    b = mem.add_memory("Delete this one GONE-1", category="fact")
    mem.set_details(b["id"], purpose="temporary")
    assert mem.delete_memory(b["id"])
    assert "GONE-1" not in mem.memory_context("delete this one") and "OTHER-1" in mem.memory_context("keep this one")
    assert mem.meta_of(b["id"]) == {} and ("memory", str(b["id"])) in removed
    assert mem.get_memory(a["id"]) is not None                              # unrelated memories untouched
    assert mem.history(b["id"])[-1]["action"] == "deleted"


def test_delete_never_opens_the_search_index_when_semantic_search_is_off(migrated, monkeypatch):
    """Otherwise Chroma would hold data/chroma open and a backup restore couldn't move it aside (Windows locks).
    10.4.0-dev.2 (P0): a delete now always asks the index to forget the item (it used to be skipped while search was off,
    which left the text in an existing index), but with no index nothing opens Chroma and nothing is created."""
    import knowledge
    import memory_service as mem
    opened = []
    real = knowledge._client
    monkeypatch.setattr(knowledge, "_client", lambda path: (opened.append(path), real(path))[1])
    import consent
    consent.ensure_initialized()
    assert consent.allows("search.semantic.local") is False                  # opt-in: off until turned on
    m = mem.add_memory("Delete me SILENT-1", category="fact")
    assert mem.delete_memory(m["id"]) and mem.delete_all_memories() == 0
    cid = mem.ensure_conversation(None, "a chat"); mem.add_message(cid, "user", "hello")
    mem.delete_conversation(cid)
    assert opened == []


def test_weekly_review_state_and_close(migrated):
    import memory_service as mem
    mem.add_memory("New this week WEEK-1", category="fact")
    r = mem.review_state()
    assert r["due"] is True and [m["content"] for m in r["learned_items"]] == ["New this week WEEK-1"]
    mem.close_review()
    assert mem.review_state()["due"] is False


def test_memories_are_created_only_on_an_explicit_request(migrated):
    import agent
    import memory_service as mem

    async def turn(msg, content):
        await agent._prepare(msg, None, None, None)
        return agent.save_memory.invoke({"content": content})
    out = run(turn("My exam is on Friday, I'm nervous", "Exam on Friday"))
    assert out.startswith("Not saved") and mem.list_memories() == []
    out = run(turn("Remember that my exam is on Friday", "Exam on Friday"))
    assert out.startswith("Saved memory") and mem.with_details(mem.list_memories()[0])["source_detail"] == "saved from chat when you asked"


def test_memory_api(migrated):
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    m = c.post("/memory", json={"content": "API memory API-1", "category": "fact"}).json()
    r = c.patch(f"/memory/{m['id']}", json={"purpose": "testing", "keep_days": 90}).json()
    assert r["purpose"] == "testing" and r["expires_at"] and r["content"] == "API memory API-1"
    listed = c.get("/memory").json()["memories"][0]
    assert {"purpose", "expires_at", "last_used_at", "use_count", "source_detail", "created_ms"} <= set(listed)
    assert c.get("/memory/review").json()["due"] is True
    assert c.post("/memory/review/done").json() == {"closed": True}
    assert c.get("/memory/review").json()["due"] is False
    assert [e["action"] for e in c.get(f"/memory/{m['id']}/history").json()["events"]][0] == "created"
    assert c.patch(f"/memory/{m['id']}", json={"keep_days": -1}).status_code == 422
    assert c.patch(f"/memory/{m['id']}", json={"pinned": True}).json()["pinned"] == 1   # existing fields still work


def test_memory_details_are_in_backups(migrated):
    import zipfile
    import database as db
    import local_file_service as lfs
    import memory_service as mem
    m = mem.add_memory("Backed up BACKUP-1", category="fact")
    mem.set_details(m["id"], purpose="backup test")
    z = zipfile.ZipFile(lfs.create_backup("t", schema_version=db.SCHEMA_VERSION))
    assert "data/memory/meta.json" in z.namelist() and "backup test" in z.read("data/memory/meta.json").decode()


def test_unreadable_side_file_never_breaks_memories(migrated):
    import local_file_service as lfs
    import memory_service as mem
    mem.add_memory("Still works SIDE-1", category="fact")
    lfs.memory_dir().mkdir(parents=True, exist_ok=True)
    (lfs.memory_dir() / "meta.json").write_text("{corrupt", encoding="utf-8")
    assert "SIDE-1" in mem.memory_context("still works")
    assert mem.with_details(mem.list_memories()[0])["purpose"] == ""
