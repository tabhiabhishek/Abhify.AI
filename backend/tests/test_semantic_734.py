"""7.3.4 local semantic search (Windows): permission gating, permission-aware sources, source references and previews,
deletion consistency (hook and reconcile), damaged-index recovery, keyword fallback without the embedding model, the
existing keyword /search unchanged, Knowledge documents searched in place. Fake local embeddings: no Ollama, no network."""
import pytest


@pytest.fixture
def sem(kb):
    import consent
    consent.set_grant("search.semantic.local", True)
    yield kb


def _plant():
    import memory_service as mem
    import projects
    import study
    cid = mem.ensure_conversation(None, "kubernetes question")
    mem.add_message(cid, "user", "How do I scale pods in kubernetes clusters automatically?")
    mem.add_message(cid, "assistant", "Use the horizontal pod autoscaler with CPU metrics.")
    m = mem.add_memory("I am learning kubernetes for my platform job", category="goal")
    p = projects.create("Cluster Ops", "Document the kubernetes autoscaling runbook")
    with study._lock:
        d = study.load()
        d["lessons"]["c-x/l1"] = {"title": "Pods and autoscaling", "markdown": "## In simple words\nKubernetes pods scale with autoscalers."}
        d["stories"].append({"id": "s-1", "title": "Scaled the cluster", "situation": "Traffic spike", "task": "Keep latency low",
                             "action": "Configured kubernetes autoscaling", "result": "No outage"})
        study.save(d)
    return cid, m, p


def test_off_until_the_user_allows_it(kb):
    import semantic_search
    _plant()
    r = semantic_search.search("kubernetes autoscaling")
    assert r["allowed"] is False and r["results"] == [] and "Privacy Center" in r["message"]
    assert semantic_search.status()["allowed"] is False


def test_finds_every_source_with_references_and_previews(sem):
    import semantic_search
    cid, m, p = _plant()
    r = semantic_search.search("kubernetes autoscaling", k=20)
    assert r["allowed"] and r["method"] == "semantic"
    kinds = {x["kind"] for x in r["results"]}
    assert {"conversation", "memory", "lesson", "story", "project"} <= kinds
    conv = next(x for x in r["results"] if x["kind"] == "conversation")
    assert conv["ref"] == cid and conv["preview"] and conv["title"]
    assert next(x for x in r["results"] if x["kind"] == "memory")["ref"] == str(m["id"])
    assert next(x for x in r["results"] if x["kind"] == "project")["ref"] == p["id"]


def test_filters_by_kind(sem):
    import semantic_search
    _plant()
    r = semantic_search.search("kubernetes", kinds=["memory"], k=20)
    assert r["results"] and {x["kind"] for x in r["results"]} == {"memory"}


def test_each_source_follows_its_own_permission(sem):
    import consent
    import semantic_search
    _plant()
    consent.set_grant("assistant.memories.local", False)
    consent.set_grant("assistant.records.local", False)
    kinds = {x["kind"] for x in semantic_search.search("kubernetes autoscaling", k=20)["results"]}
    assert "memory" not in kinds and "project" not in kinds and "conversation" in kinds
    consent.set_grant("search.semantic.local", False)                       # revoke: nothing on the next request
    assert semantic_search.search("kubernetes")["results"] == []


def test_deleted_items_never_come_back(sem):
    import memory_service as mem
    import semantic_search
    cid, m, _ = _plant()
    semantic_search.search("kubernetes", k=20)                                # index built
    mem.delete_memory(m["id"])
    mem.delete_conversation(cid)
    r = semantic_search.search("kubernetes autoscaling", k=20)
    assert not any(x["kind"] in ("memory", "conversation") for x in r["results"])
    mem.add_memory("Another kubernetes memory", category="fact")
    with __import__("database").connect() as c:                             # deleted behind the app's back: reconcile removes it
        c.execute("DELETE FROM memories")
    assert not any(x["kind"] == "memory" for x in semantic_search.search("kubernetes", k=20)["results"])


def test_expired_memories_are_not_indexed(sem):
    import memory_service as mem
    import semantic_search
    m = mem.add_memory("Expired kubernetes note", category="fact")
    mem.set_meta(m["id"], expires_at=1)
    assert not any(x["kind"] == "memory" for x in semantic_search.search("kubernetes", k=20)["results"])


def test_damaged_index_is_rebuilt(sem, monkeypatch):
    import semantic_search
    _plant()
    semantic_search.search("kubernetes", k=10)
    calls = {"n": 0}
    real = semantic_search._collection

    def flaky():
        store, model = real()
        if calls["n"] == 0:
            calls["n"] += 1
            class Broken:
                def get(self, **k): raise RuntimeError("index corrupted")
            return Broken(), model
        return store, model
    monkeypatch.setattr(semantic_search, "_collection", flaky)
    out = semantic_search.sync()
    assert out["indexed"] >= 5


def test_keyword_fallback_without_the_embedding_model(sem):
    import knowledge
    import semantic_search
    FakeEmbeddings = knowledge.embeddings_factory               # the fake the app uses (pytest loads conftest as its own module)
    _plant()
    FakeEmbeddings.fail_with = ConnectionError("Ollama is not running")
    try:
        r = semantic_search.search("kubernetes autoscaling", k=10)
    finally:
        FakeEmbeddings.fail_with = None
    assert r["method"] == "keyword" and r["results"] and "embedding model" in r["note"]


def test_documents_are_searched_through_knowledge_not_copied(sem):
    import knowledge
    import semantic_search
    knowledge.add_upload(b"The kubernetes runbook explains autoscaling in detail.", "runbook.txt")
    r = semantic_search.search("kubernetes autoscaling runbook", kinds=["document"], k=5)
    assert any(x["kind"] == "document" and x["ref"] == "runbook.txt" for x in r["results"])
    store, _ = semantic_search._collection()
    assert not any(md.get("kind") == "document" for md in store.get(include=["metadatas"])["metadatas"])


def test_api_and_existing_keyword_search_unchanged(sem):
    from fastapi.testclient import TestClient
    import main
    _plant()
    c = TestClient(main.app)
    assert c.get("/search/semantic/status").json()["allowed"] is True
    j = c.get("/search/semantic", params={"q": "kubernetes autoscaling", "types": "memory,lesson"}).json()
    assert j["allowed"] and {x["kind"] for x in j["results"]} <= {"memory", "lesson"}
    assert c.post("/search/semantic/reindex").json()["indexed"] >= 5
    kw = c.get("/search", params={"q": "kubernetes"}).json()               # the existing universal search still works
    assert "groups" in kw and kw["total"] >= 1


def test_searches_reuse_one_embeddings_client(sem, monkeypatch):
    """Creating an Ollama embeddings client costs ~2 s; it is created once per model, not on every search."""
    import knowledge
    import semantic_search
    _plant()
    made = []
    real = knowledge.embeddings_factory

    def counting(model):
        made.append(model)
        return real(model)
    monkeypatch.setattr(knowledge, "embeddings_factory", counting)
    assert semantic_search.search("kubernetes autoscaling", k=5)["method"] == "semantic"
    first = len(made)                                    # this index's client (+ the Knowledge index's own, cached there)
    for q in ("pods", "runbook", "cluster"):
        assert semantic_search.search(q, k=5)["method"] == "semantic"
    assert 1 <= first <= 2 and len(made) == first        # later searches create no new client
