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
* 10.4.0-dev.2 (P0, deletion means deletion): the index keeps only vectors and ids (kind, reference, hash, model), never
  the text of a chat or memory and never a chat title: previews and titles always come from the sources, so a deleted
  item has no text left in the index. ``remove()`` works whatever the permissions say (it used to be skipped while
  semantic search was off), ``prune()`` drops what is no longer permitted or no longer exists (at start, and when a
  permission or the memory switch is turned off) and needs no embedding model. Indexes made before 10.4.0-dev.2 kept the
  text (``abhify_personal_v1``); ``purge_legacy()`` drops them at start and compacts Chroma's database file (Chroma's own
  delete leaves deleted text in the file until it is compacted). A marker file makes an interrupted purge finish at the
  next start.
"""
from __future__ import annotations

import hashlib
import logging
import math
import re
import shutil
import sqlite3
import threading
import urllib.parse
from typing import Any

import textwords

log = logging.getLogger("abhify.semantic")

COLLECTION = "abhify_personal_v2"            # 10.4.0-dev.2: vectors and ids only (no text, no titles)
LEGACY_COLLECTIONS = ("abhify_personal_v1",)  # 7.3.4-10.4.0-dev.1: stored the text next to the vectors; purged at start
PURGE_MARK = ".semantic-purge-pending"        # in the Chroma folder while a purge is unfinished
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


def _collection(create: bool = True):
    """(the raw Chroma collection, the embedding model). Vectors are computed here with the local model (_embedder), so the
    collection needs no embedding function and stores no text. With create=False: (None, model) when there is no index yet
    (a delete or a prune never creates one)."""
    import knowledge
    model = knowledge.configured_embed_model()
    client = knowledge.client()
    if create:
        return client.get_or_create_collection(COLLECTION, embedding_function=None), model
    try:
        return client.get_collection(COLLECTION, embedding_function=None), model
    except Exception:                                          # noqa: BLE001 - no index yet: nothing to remove
        return None, model


def _index_names() -> set[str] | None:
    """The collections in Chroma's file, read with a short read-only SQLite connection that is closed at once: no Chroma
    client is opened, so data/chroma stays free (a backup restore must be able to move it aside on Windows). set() when
    there is no file; None when it can't be read (then Chroma itself is asked)."""
    import local_file_service as lfs
    db = lfs.chroma_dir() / "chroma.sqlite3"
    if not db.exists():
        return set()
    try:
        con = sqlite3.connect("file:" + urllib.parse.quote(db.as_posix()) + "?mode=ro", uri=True, timeout=5)
        try:
            return {r[0] for r in con.execute("SELECT name FROM collections")}
        finally:
            con.close()
    except Exception:                                          # noqa: BLE001 - unknown layout or busy: ask Chroma
        return None


def _no_index() -> bool:
    names = _index_names()
    return names is not None and COLLECTION not in names


def _reset_index() -> None:
    import knowledge
    try:
        knowledge.client().delete_collection(COLLECTION)
    except Exception:                                          # noqa: BLE001 - already gone
        pass


def _relevance(distance: float) -> float:
    """The same score as before 10.4.0-dev.2 (LangChain's relevance for Chroma's default L2 space)."""
    return 1.0 - float(distance) / math.sqrt(2)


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
        emb = _embedder(model) if add else None
        for start in range(0, len(add), 64):
            batch = add[start:start + 64]
            vectors = emb.embed_documents([_chunk(items[i]["text"]) for i in batch])
            # 10.4.0-dev.2 (P0): vectors and ids only; no text, no title (they come from the sources when shown)
            store.add(ids=batch, embeddings=vectors,
                      metadatas=[{"kind": items[i]["kind"], "ref": items[i]["ref"], "item": i, "hash": fp[i], "model": model} for i in batch])
        return {"indexed": len(items), "added": len(add), "removed": len([i for i in stale if i not in items]), "model": model}


def remove(kind: str, item_id: str) -> None:
    """Called when an item is deleted: it leaves the index immediately (conversations remove all their messages).
    10.4.0-dev.2 (P0): whatever the permissions say (semantic search may be off now and on again later), and without
    creating an index when there is none."""
    with _lock:
        try:
            if _no_index():                                    # nothing indexed: Chroma isn't even opened
                return
            store, _ = _collection(create=False)
            if store is None:
                return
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


def prune() -> dict[str, Any]:
    """10.4.0-dev.2 (P0): drop what may no longer be in the index, without the embedding model (nothing is added): the
    whole index when semantic search is off; otherwise every entry whose source is gone (deleted, also behind the app's
    back or by an interrupted delete) or whose permission was revoked (memories, projects, transcripts...). Run at start
    and when a permission or the memory switch is turned off."""
    with _lock:
        if _no_index():                                        # nothing indexed: Chroma isn't even opened
            return {"removed": 0}
        allowed = _allowed()
        store, _ = _collection(create=False)
        if store is None:
            return {"removed": 0}
        if not allowed["search"]:
            n = len(store.get(include=[]).get("ids") or [])
            _reset_index()
            return {"removed": n, "dropped": True}
        items = _items(allowed)
        gone = [i for i in (store.get(include=[]).get("ids") or []) if i not in items]
        if gone:
            store.delete(ids=gone)
        return {"removed": len(gone)}


def _vacuum_chroma() -> None:
    """Compacts Chroma's database file so deleted rows are really gone from the disk (Chroma's delete only marks them).
    Plain SQLite VACUUM on the file; Chroma keeps working (checked with chromadb 1.5.9). Raises when the file is busy."""
    import local_file_service as lfs
    db = lfs.chroma_dir() / "chroma.sqlite3"
    if not db.exists():
        return
    con = sqlite3.connect(str(db), timeout=60)
    try:
        con.execute("VACUUM")
    finally:
        con.close()


_SEGMENT_DIR = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _remove_orphan_segment_dirs() -> list[str]:
    """Chroma keeps each collection's vectors in a folder named after its segment id. When a collection is dropped while
    its files are still open (Windows), that folder can stay behind, with whatever it held. Removes the folders no
    collection uses any more; returns the ones that couldn't be removed yet (still open), to try again at the next start.
    Only id-named folders inside the Chroma folder that Chroma itself no longer lists are touched."""
    import local_file_service as lfs
    root = lfs.chroma_dir()
    db = root / "chroma.sqlite3"
    if not db.exists():
        return []
    con = sqlite3.connect("file:" + urllib.parse.quote(db.as_posix()) + "?mode=ro", uri=True, timeout=30)
    try:
        live = {r[0] for r in con.execute("SELECT id FROM segments")}
    finally:
        con.close()
    left = []
    for d in root.iterdir():
        if d.is_dir() and _SEGMENT_DIR.match(d.name) and d.name not in live:
            shutil.rmtree(d, ignore_errors=True)
            if d.exists():
                left.append(d.name)
    return left


def _release_chroma() -> None:
    """Closes Chroma's client so the files of dropped collections can be removed (Windows keeps open files). Only used by
    the start-up purge, before searches or the Knowledge watcher use Chroma; the next use opens a new client."""
    import gc
    import knowledge
    knowledge.reset_caches()
    try:
        from chromadb.api.shared_system_client import SharedSystemClient
        SharedSystemClient.clear_system_cache()
    except Exception:                                          # noqa: BLE001 - older chromadb: folders go at the next start
        pass
    gc.collect()


def purge_legacy() -> dict[str, Any]:
    """10.4.0-dev.2 (P0): indexes made before 10.4.0-dev.2 kept the text of chats and memories (and chat titles) next to
    the vectors, and Chroma kept deleted text in its file. At start: drop those collections and compact the file. The
    Knowledge index (your documents) in the same file is not touched. A marker file makes an interrupted purge finish at
    the next start. The new index is rebuilt from the sources by the next search, without text."""
    import knowledge
    import local_file_service as lfs
    mark = lfs.chroma_dir() / PURGE_MARK
    with _lock:
        names = _index_names()
        if names is not None and not (set(LEGACY_COLLECTIONS) & names) and not mark.exists():
            return {"purged": False}                           # nothing old: Chroma isn't even opened
        client = knowledge.client()
        names = {getattr(c, "name", c) for c in client.list_collections()}
        old = [n for n in LEGACY_COLLECTIONS if n in names]
        if not old and not mark.exists():
            return {"purged": False}
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.write_text("purge pending: " + ",".join(old or ["(resume)"]), encoding="utf-8")
        for n in old:
            client.delete_collection(n)
        _vacuum_chroma()
        _release_chroma()                                      # Windows: files of a dropped collection stay open until then
        left = _remove_orphan_segment_dirs()
        if left:                                               # still open: the marker makes the next start finish it
            log.info("semantic index: %d old folder(s) still in use; removed at the next start", len(left))
            return {"purged": False, "pending": len(left), "collections": old}
        mark.unlink()
        log.info("semantic index: %d old index(es) with text removed and the file compacted", len(old))
        return {"purged": True, "collections": old}


def status() -> dict[str, Any]:
    allowed = _allowed()
    try:
        store, model = _collection(create=False)
        n = len(store.get(include=[]).get("ids") or []) if store is not None else 0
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
        store, model = _collection()
        where = {"kind": {"$in": [w for w in want if w != "document"]}} if [w for w in want if w != "document"] else None
        hits = []
        if where:
            got = store.query(query_embeddings=[_embedder(model).embed_query(query)], n_results=k, where=where,
                              include=["metadatas", "distances"])
            hits = list(zip((got.get("metadatas") or [[]])[0], (got.get("distances") or [[]])[0]))
        for md, dist in hits:
            md = md or {}
            src = md.get("item")
            if src not in items:                              # deleted or no longer permitted since: never shown
                continue
            results.append({"id": src, "kind": md.get("kind"), "ref": md.get("ref"), "title": items[src]["title"],
                            "preview": _preview(items[src]["text"], query), "score": round(_relevance(dist), 3), **_when(items[src])})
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
