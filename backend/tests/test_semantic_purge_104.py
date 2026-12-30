"""10.4.0-dev.2 (P0, deletion means deletion): deleted chats and memories must not stay in the local semantic index or in
the database file, whether semantic search is on or off. These tests read the actual files on disk (Chroma's folder,
abhify.db), not only what the app shows. Fake local embeddings: no Ollama, no network."""
import sqlite3

import pytest

SECRET_MEM = "Zebraquill memory about my private doctor visit"
SECRET_MSG = "Quokkaflint message about my bank overdraft"
SECRET_TITLE = "Narwhalspire chat title"


@pytest.fixture
def sem(kb):
    import consent
    consent.set_grant("search.semantic.local", True)
    yield kb


def _disk_has(folder, token: str) -> list[str]:
    """Every file under folder whose raw bytes contain token (as UTF-8, any case)."""
    hits = []
    for p in folder.rglob("*"):
        if p.is_file():
            b = p.read_bytes().lower()
            if token.lower().encode() in b:
                hits.append(str(p.relative_to(folder)).replace("\\", "/"))
    return hits


def _chroma():
    import local_file_service as lfs
    return lfs.chroma_dir()


def _plant():
    import memory_service as mem
    m = mem.add_memory(SECRET_MEM, category="fact")
    cid = mem.ensure_conversation(None, SECRET_TITLE)
    mem.add_message(cid, "user", SECRET_MSG)
    return m, cid


def _ids():
    import semantic_search
    store, _ = semantic_search._collection(create=False)
    return set(store.get(include=[]).get("ids") or []) if store is not None else set()


def _refs():
    """(kind, ref) of every entry in the index."""
    import semantic_search
    store, _ = semantic_search._collection(create=False)
    if store is None:
        return set()
    return {(m["kind"], m["ref"]) for m in store.get(include=["metadatas"])["metadatas"]}


def test_the_index_never_stores_text_or_titles(sem):
    import semantic_search
    _plant()
    r = semantic_search.search("doctor visit bank overdraft", k=20)
    assert r["method"] == "semantic" and r["results"]                     # the index works
    assert any(x["title"] for x in r["results"])                           # titles come from the sources
    store, _ = semantic_search._collection(create=False)
    got = store.get(include=["documents", "metadatas"])
    assert all(d is None for d in got["documents"])
    assert all(set(m) <= {"kind", "ref", "item", "hash", "model"} for m in got["metadatas"])
    for word in ("Zebraquill", "Quokkaflint", "Narwhalspire"):
        assert _disk_has(_chroma(), word) == []                            # not on disk at all


def test_delete_while_search_is_off_still_leaves_the_index(sem):
    import consent
    import memory_service as mem
    import semantic_search
    m, cid = _plant()
    semantic_search.search("doctor", k=20)
    assert {("memory", str(m["id"])), ("conversation", str(cid))} <= _refs()
    consent.set_grant("search.semantic.local", False)                     # off, but the index is still on disk
    mem.delete_memory(m["id"])
    mem.delete_conversation(cid)
    assert _refs() == set()


def test_turning_search_off_drops_the_whole_index(sem):
    from fastapi.testclient import TestClient
    import main
    import semantic_search
    _plant()
    semantic_search.search("doctor", k=20)
    assert _ids()
    c = TestClient(main.app)
    assert c.put("/privacy/consent", json={"cell": "search.semantic.local", "value": False}).status_code == 200
    store, _ = semantic_search._collection(create=False)
    assert store is None                                                    # gone, not just hidden


def test_revoking_one_kind_removes_only_that_kind(sem):
    from fastapi.testclient import TestClient
    import main
    import semantic_search
    m, cid = _plant()
    semantic_search.search("doctor", k=20)
    c = TestClient(main.app)
    assert c.put("/privacy/consent", json={"cell": "assistant.memories.local", "value": False}).status_code == 200
    assert _refs() == {("conversation", str(cid))}


def test_turning_memory_off_removes_memories_from_the_index(sem):
    from fastapi.testclient import TestClient
    import main
    import semantic_search
    m, _ = _plant()
    semantic_search.search("doctor", k=20)
    c = TestClient(main.app)
    assert c.put("/preferences", json={"memory_enabled": False}).status_code == 200
    assert f"memory:{m['id']}" not in _ids()


def test_prune_catches_deletes_that_missed_the_index(sem, monkeypatch):
    """A delete whose index step failed (crash, locked file) is caught by the start-up prune."""
    import memory_service as mem
    import semantic_search
    m, _ = _plant()
    semantic_search.search("doctor", k=20)
    monkeypatch.setattr(semantic_search, "remove", lambda *a: (_ for _ in ()).throw(RuntimeError("interrupted")))
    mem.delete_memory(m["id"])                                             # the index step fails, the delete succeeds
    assert f"memory:{m['id']}" in _ids()
    monkeypatch.undo()
    assert semantic_search.prune()["removed"] >= 1
    assert f"memory:{m['id']}" not in _ids()


def test_no_index_is_created_by_a_delete_or_a_prune(kb):
    import memory_service as mem
    import semantic_search
    m, cid = _plant()
    mem.delete_memory(m["id"]); mem.delete_conversation(cid)
    assert semantic_search.prune() == {"removed": 0}
    assert semantic_search._collection(create=False)[0] is None


def _legacy_index(text_items: dict[str, str]):
    """An index as 7.3.4–10.4.0-dev.1 made it: text and title stored next to the vectors."""
    import knowledge
    from langchain_chroma import Chroma
    from conftest import FakeEmbeddings
    store = Chroma(client=knowledge.client(), collection_name="abhify_personal_v1", embedding_function=FakeEmbeddings("nomic-embed-text"))
    store.add_texts(list(text_items.values()), ids=list(text_items),
                    metadatas=[{"kind": "memory", "item": i, "title": t[:40]} for i, t in text_items.items()])
    return store


def _knowledge_doc():
    import knowledge
    col = knowledge.client().get_or_create_collection("knowledge_keep_test", embedding_function=None)
    col.add(ids=["k1"], embeddings=[[0.1] * 8], documents=["Platypusroad document text stays"])
    return col


def test_old_index_with_text_is_purged_and_the_file_compacted(kb):
    import knowledge
    import semantic_search
    store = _legacy_index({"memory:1": SECRET_MEM, "memory:2": "Wombatcrest deleted earlier"})
    store.delete(ids=["memory:2"])                                          # Chroma keeps deleted text in its file
    _knowledge_doc()
    assert _disk_has(_chroma(), "Zebraquill") and _disk_has(_chroma(), "Wombatcrest")
    del store
    semantic_search._release_chroma()                                       # = the next start of the app (new process)
    out = semantic_search.purge_legacy()
    assert out["purged"] and out["collections"] == ["abhify_personal_v1"]
    for word in ("Zebraquill", "Wombatcrest"):
        assert _disk_has(_chroma(), word) == [], word
    keep = knowledge.client().get_collection("knowledge_keep_test", embedding_function=None).get(include=["documents"])
    assert keep["documents"] == ["Platypusroad document text stays"]          # your documents' index is untouched
    assert not (_chroma() / semantic_search.PURGE_MARK).exists()
    assert semantic_search.purge_legacy() == {"purged": False}               # nothing left to do


def test_an_interrupted_purge_finishes_at_the_next_start(kb, monkeypatch):
    import semantic_search
    _legacy_index({"memory:1": SECRET_MEM})
    semantic_search._release_chroma()                                       # = the next start of the app (new process)
    monkeypatch.setattr(semantic_search, "_vacuum_chroma", lambda: (_ for _ in ()).throw(sqlite3.OperationalError("database is locked")))
    with pytest.raises(sqlite3.OperationalError):
        semantic_search.purge_legacy()
    assert (_chroma() / semantic_search.PURGE_MARK).exists()                 # remembered for the next start
    assert _disk_has(_chroma(), "Zebraquill")                               # dropped, but still in free pages
    monkeypatch.undo()
    semantic_search._release_chroma()                                       # = the next start
    assert semantic_search.purge_legacy()["purged"] is True                  # resumed: no old collection, marker present
    assert _disk_has(_chroma(), "Zebraquill") == []
    assert not (_chroma() / semantic_search.PURGE_MARK).exists()


def test_startup_cleanup_never_raises(kb, monkeypatch):
    import main
    import semantic_search
    calls = []
    monkeypatch.setattr(semantic_search, "purge_legacy", lambda: calls.append("p") or (_ for _ in ()).throw(OSError("busy")))
    main._semantic_index_cleanup(attempts=2, wait_s=0, purge_only=True)
    assert calls == ["p", "p"]
    monkeypatch.setattr(semantic_search, "prune", lambda: calls.append("r") or (_ for _ in ()).throw(OSError("busy")))
    main._semantic_index_cleanup(attempts=1, wait_s=0)
    assert calls == ["p", "p", "r"]


def test_deleted_text_is_not_left_in_the_database_file(migrated):
    """Deleted rows are overwritten (secure_delete) and the write-ahead log is checkpointed and truncated."""
    import local_file_service as lfs
    import memory_service as mem
    m, cid = _plant()
    folder = lfs.db_path().parent
    assert _disk_has(folder, "Zebraquill") and _disk_has(folder, "Quokkaflint")
    mem.delete_memory(m["id"])
    mem.delete_conversation(cid)
    for word in ("Zebraquill", "Quokkaflint", "Narwhalspire"):
        assert [f for f in _disk_has(folder, word) if f.startswith("abhify.db")] == [], word


def test_semantic_search_still_finds_what_exists(sem):
    import memory_service as mem
    import semantic_search
    keep = mem.add_memory("I am learning Rust for embedded work", category="goal")
    gone = mem.add_memory("I am learning Rust lifetimes slowly", category="goal")
    semantic_search.search("rust", k=20)
    mem.delete_memory(gone["id"])
    r = semantic_search.search("learning rust embedded", k=20)
    refs = [x["ref"] for x in r["results"] if x["kind"] == "memory"]
    assert str(keep["id"]) in refs and str(gone["id"]) not in refs
    assert r["results"][0]["score"] <= 1.0
