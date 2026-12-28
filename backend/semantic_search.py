"""semantic_search.py: 7.3.4 local semantic search over the user's own material (Windows).

Additive: reuses the existing Chroma engine and the configured local embedding model (knowledge.py), in its own collection
(``abhify_personal_v1``). The existing keyword search (/search) and the Knowledge index are unchanged; documents are searched
through the Knowledge index, never copied.

* Sources: conversations (messages), memories, Study lessons, STAR stories, project notes; documents via Knowledge.
* Permissions (read on every search): ``search.semantic.local`` must be granted; each source also needs its own permission
  (memories: assistant.memories.local + memory switch, documents: assistant.documents.local, project notes: assistant.records.local).
  Expired memories are not indexed. Nothing is ever sent online: embeddings come from the local model (Ollama).
* Consistency: every search reconciles the index with the sources (changed items re-embedded, deleted items removed), and
  deletes also call ``remove()``. A damaged index is dropped and rebuilt (it is derived data, never the user's data).
* Without the embedding model (Ollama not running) results come from keyword ranking and say so (``method: "keyword"``).
"""
from __future__ import annotations

import hashlib
import logging
import threading
from typing import Any

import textwords

log = logging.getLogger("abhify.semantic")

COLLECTION = "abhify_personal_v1"
KINDS = ("conversation", "memory", "lesson", "story", "project", "document", "transcript", "video_scene", "image_text")   # 9.9 dev.4 (D11): + media kinds
WINDOW_CHARS, WINDOW_SECONDS, MAX_TRANSCRIPT_ITEMS = 600, 60.0, 3000
MAX_MESSAGES = 4000
_lock = threading.RLock()


def _words(text: str) -> set[str]:
    """Lowercased words of 2+ characters; 9.6 (B3): Hindi words stay whole (was [a-z0-9] only)."""
    return set(textwords.words(text.lower()))


# --------------------------------------------------------------------------- sources (permission-aware)
def _allowed() -> dict[str, bool]:
    import consent
    import database as db
    on = consent.allows("search.semantic.local")
    mem_on = bool(db.get_prefs().get("memory_enabled", True))
    return {"search": on,
            "conversation": on,
            "memory": on and mem_on and consent.allows("assistant.memories.local"),
            "lesson": on, "story": on,
            "project": on and consent.allows("assistant.records.local"),
            "document": on and consent.allows("assistant.documents.local"),
            # 9.9 dev.4 (D11): each media kind has its own permission, off until you turn it on
            "transcript": on and consent.allows("search.transcripts.local"),
            "video_scene": on and consent.allows("search.video_scenes.local"),
            "image_text": on and consent.allows("search.image_text.local") and consent.allows("assistant.documents.local")}


def _items(allowed: dict[str, bool]) -> dict[str, dict[str, Any]]:
    """id -> {kind, ref, title, text}: what may be indexed right now."""
    import database as db
    out: dict[str, dict[str, Any]] = {}
    if allowed["conversation"]:
        with db.connect() as c:
            rows = c.execute("SELECT m.id, m.conversation_id, m.role, m.content, c.title FROM messages m JOIN conversations c "
                             "ON c.id = m.conversation_id ORDER BY m.id DESC LIMIT ?", (MAX_MESSAGES,)).fetchall()
        for r in rows:
            out[f"conversation:{r['id']}"] = {"kind": "conversation", "ref": r["conversation_id"], "title": r["title"] or "Chat",
                                              "text": f"{'You' if r['role'] == 'user' else 'Abhi'}: {r['content']}"}
    if allowed["memory"]:
        import memory_service as mem
        d = mem._load_meta()
        for m in mem.list_memories():
            if not mem.is_expired(mem.with_details(m, d)):
                out[f"memory:{m['id']}"] = {"kind": "memory", "ref": str(m["id"]), "title": f"Memory ({m['category']})", "text": m["content"]}
    if allowed["lesson"] or allowed["story"]:
        import study
        sd = study.load()
        if allowed["lesson"]:
            for key, e in (sd.get("lessons") or {}).items():
                out[f"lesson:{key}"] = {"kind": "lesson", "ref": key, "title": e.get("title") or "Lesson", "text": e.get("markdown") or ""}
        if allowed["story"]:
            for s in sd.get("stories") or []:
                body = " ".join(str(s.get(f, "")) for f in ("situation", "task", "action", "result"))
                out[f"story:{s['id']}"] = {"kind": "story", "ref": s["id"], "title": s.get("title") or "Story", "text": f"{s.get('title', '')}. {body}"}
    if allowed["project"]:
        import projects
        for p in projects.list_projects(include_archived=False):
            st = p.get("status") or {}
            text = " ".join([p.get("instructions") or "", st.get("objective") or "", st.get("current") or "", " ".join(st.get("next") or [])])
            if text.strip():
                out[f"project:{p['id']}"] = {"kind": "project", "ref": p["id"], "title": f"Project: {p['name']}", "text": text}
    if allowed.get("transcript") or allowed.get("video_scene"):
        out.update(_media_items(allowed))
    return {k: v for k, v in out.items() if v["text"].strip()}


def _media_items(allowed: dict[str, bool]) -> dict[str, dict[str, Any]]:
    """9.9 dev.4: saved transcripts as windows of lines (about a minute or 600 characters each, with the start time) and
    the described scenes of saved videos. Titles are the shared citation ("lecture.mp4, 12:40")."""
    import media_core as mc
    import transcripts
    out: dict[str, dict[str, Any]] = {}
    for t in transcripts.items():
        try:
            rec = transcripts.get(t["id"])
        except transcripts.NotFound:
            continue
        timed = bool(rec.get("timed"))
        if allowed.get("transcript"):
            win: list[dict[str, Any]] = []
            for seg in rec["segments"] + [None]:
                full = win and (seg is None or len(" ".join(x["text"] for x in win)) >= WINDOW_CHARS
                                or (timed and seg["start"] - win[0]["start"] >= WINDOW_SECONDS))
                if full:
                    start = win[0]["start"] if timed else None
                    ref = f"{rec['id']}@{int(start or 0)}" if timed else rec["id"]
                    out[f"transcript:{ref}:{len(out)}"] = {"kind": "transcript", "ref": ref, "start": start,
                        "title": mc.cite({"name": rec["name"], "kind": "transcript", "start": start}),
                        "text": " ".join(x["text"] for x in win)}
                    win = []
                if seg is not None:
                    win.append(seg)
        if allowed.get("video_scene"):
            for k, sc in enumerate(rec.get("scenes") or []):
                if sc.get("text"):
                    out[f"video_scene:{rec['id']}:{k}"] = {"kind": "video_scene", "ref": f"{rec['id']}@{int(sc['start'])}", "start": sc["start"],
                        "title": mc.cite({"name": rec["name"], "kind": "video_scene", "start": sc["start"]}), "text": sc["text"]}
        if len(out) >= MAX_TRANSCRIPT_ITEMS:
            break
    return out


IMAGE_TEXT_MARK = "(image text)"                             # the name Ask about an image gives a saved reading


def _when(item: dict[str, Any]) -> dict[str, Any]:
    """A transcript line or scene carries its time, so the result can open there and be cited with it."""
    return {"start": item["start"]} if item.get("start") is not None else {}


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _chunk(text: str, size: int = 900) -> str:
    return text[:size]


# --------------------------------------------------------------------------- index
_EMBEDDERS: dict[tuple[str, Any], Any] = {}


def _embedder(model: str):
    """One embeddings client per model (creating one costs ~2 s the first time; a query then takes ~50 ms)."""
    import knowledge
    key = (model, knowledge.embeddings_factory)              # a replaced factory (tests, a model change) gets a new client
    if key not in _EMBEDDERS:
        _EMBEDDERS.clear()
        _EMBEDDERS[key] = knowledge.embeddings_factory(model)
    return _EMBEDDERS[key]


def _collection():
    import knowledge
    from langchain_chroma import Chroma
    model = knowledge.configured_embed_model()
    return Chroma(client=knowledge.client(), collection_name=COLLECTION, embedding_function=_embedder(model)), model


def _reset_index() -> None:
    import knowledge
    try:
        knowledge.client().delete_collection(COLLECTION)
    except Exception:                                          # noqa: BLE001 - already gone
        pass


def sync(allowed: dict[str, bool] | None = None) -> dict[str, Any]:
    """Bring the index in line with the sources: add/update changed items, remove deleted or no longer permitted ones."""
    allowed = allowed or _allowed()
    with _lock:
        items = _items(allowed) if allowed["search"] else {}
        store, model = _collection()
        try:
            have = store.get(include=["metadatas"])
        except Exception as e:                                 # noqa: BLE001 - damaged index: rebuild from the sources
            log.warning("semantic index unreadable (%s): rebuilding", type(e).__name__)
            _reset_index()
            store, model = _collection()
            have = store.get(include=["metadatas"])
        current = {i: (m or {}).get("hash") for i, m in zip(have.get("ids") or [], have.get("metadatas") or [])}
        fp = {i: _hash(model + "\n" + it["text"]) for i, it in items.items()}      # changes when the text or the model changes
        stale = [i for i in current if i not in items or current[i] != fp[i]]
        if stale:
            store.delete(ids=stale)
        add = [i for i in items if i not in current or i in stale]
        for start in range(0, len(add), 64):
            batch = add[start:start + 64]
            store.add_texts([_chunk(items[i]["text"]) for i in batch], ids=batch,
                            metadatas=[{"kind": items[i]["kind"], "ref": items[i]["ref"], "item": i, "title": items[i]["title"][:200],
                                        "hash": fp[i], "model": model} for i in batch])
        return {"indexed": len(items), "added": len(add), "removed": len([i for i in stale if i not in items]), "model": model}


def remove(kind: str, item_id: str) -> None:
    """Called when an item is deleted: it leaves the index immediately (conversations remove all their messages)."""
    with _lock:
        try:
            store, _ = _collection()
            if kind == "conversation_every":                      # 8.9: "delete all conversations"
                got = store.get(where={"kind": "conversation"}, include=[])
                if got.get("ids"):
                    store.delete(ids=got["ids"])
            elif kind == "conversation_all":
                got = store.get(where={"$and": [{"kind": "conversation"}, {"ref": item_id}]}, include=[])
                if got.get("ids"):
                    store.delete(ids=got["ids"])
            else:
                store.delete(ids=[f"{kind}:{item_id}"])
        except Exception as e:                                 # noqa: BLE001 - the next search reconciles anyway
            log.info("semantic remove skipped: %s", type(e).__name__)


def reindex() -> dict[str, Any]:
    with _lock:
        _reset_index()
        return sync()


def status() -> dict[str, Any]:
    allowed = _allowed()
    try:
        store, model = _collection()
        n = len(store.get(include=[]).get("ids") or [])
    except Exception:                                          # noqa: BLE001
        n, model = 0, None
    return {"allowed": allowed["search"], "sources": {k: v for k, v in allowed.items() if k != "search"}, "indexed": n, "model": model}


# --------------------------------------------------------------------------- search
def _preview(text: str, query: str, n: int = 220) -> str:
    words = _words(query)
    low = text.lower()
    pos = min((low.find(w) for w in words if low.find(w) >= 0), default=0)
    start = max(0, pos - 60)
    return ("…" if start else "") + " ".join(text[start:start + n].split()) + ("…" if len(text) > start + n else "")


def _keyword(items: dict[str, dict[str, Any]], query: str, k: int) -> list[tuple[str, float]]:
    q = _words(query)
    scored = []
    for i, it in items.items():
        w = _words(it["text"])
        s = len(q & w) / (len(q) or 1)
        if s > 0:
            scored.append((i, s))
    return sorted(scored, key=lambda x: -x[1])[:k]


def search(query: str, kinds: list[str] | None = None, k: int = 10) -> dict[str, Any]:
    query = (query or "").strip()
    allowed = _allowed()
    if not allowed["search"]:
        return {"allowed": False, "results": [], "method": None,
                "message": "Local semantic search is off. Turn it on in Settings → Privacy Center."}
    if len(query) < 2:
        return {"allowed": True, "results": [], "method": None}
    want = [x for x in (kinds or list(KINDS)) if x in KINDS and allowed.get(x)]
    items = _items(allowed)
    results: list[dict[str, Any]] = []
    method = "semantic"
    try:
        sync(allowed)
        store, _ = _collection()
        where = {"kind": {"$in": [w for w in want if w != "document"]}} if [w for w in want if w != "document"] else None
        hits = store.similarity_search_with_relevance_scores(query, k=k, filter=where) if where else []
        for doc, score in hits:
            md = doc.metadata or {}
            src = md.get("item")
            if src not in items:                              # deleted or no longer permitted since: never shown
                continue
            results.append({"id": src, "kind": md.get("kind"), "ref": md.get("ref"), "title": md.get("title"),
                            "preview": _preview(items[src]["text"], query), "score": round(float(score), 3), **_when(items[src])})
    except Exception as e:                                    # noqa: BLE001 - no embedding model: keyword ranking, said so
        log.info("semantic search unavailable (%s): keyword ranking", type(e).__name__)
        method = "keyword"
        pool = {i: it for i, it in items.items() if it["kind"] in want}
        results = [{"id": i, "kind": items[i]["kind"], "ref": items[i]["ref"], "title": items[i]["title"],
                    "preview": _preview(items[i]["text"], query), "score": round(s, 3), **_when(items[i])} for i, s in _keyword(pool, query, k)]
    if "document" in want or "image_text" in want:            # documents through the existing Knowledge index (not copied)
        try:
            import knowledge
            import media_core as mc
            for d in knowledge.search(query, k=4):
                src = d.metadata.get("source", "document")
                page = d.metadata.get("page")
                if IMAGE_TEXT_MARK in src:                     # 9.9 dev.4: text read from an image, saved to Knowledge
                    if "image_text" in want:
                        results.append({"id": f"image_text:{src}", "kind": "image_text", "ref": src, "title": mc.cite({"name": src, "kind": "image_text"}),
                                        "preview": _preview(d.page_content, query), "score": None})
                    continue
                if "document" not in want:
                    continue
                results.append({"id": f"document:{src}:{page}", "kind": "document", "ref": src,
                                "title": f"{src}" + (f", page {page + 1}" if isinstance(page, int) else ""),
                                "preview": _preview(d.page_content, query), "score": None})
        except Exception as e:                                # noqa: BLE001 - no documents or no embedding model
            log.info("document search skipped: %s", type(e).__name__)
    return {"allowed": True, "method": method, "results": results[: k + 4],
            "note": None if method == "semantic" else "Ranked by matching words: the local embedding model isn't available (start Ollama for search by meaning)."}
