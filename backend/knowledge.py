"""
knowledge.py: the local document knowledge base (ChromaDB + Ollama embeddings).

Documents come from two places, stored in ONE active Chroma collection
(`knowledge_base`, the collection created in v1.0.0):
  * uploads:  files added through the app (originals kept in <data>/documents/uploads)
  * watcher:  files in the watched knowledge folder (see folder_watcher.py)

Every chunk carries `path_key` (document identity) and `sha256` (content
version) metadata. Chunk ids are `<source>-<key hash>-<content hash>-<n>`.

Update policy (never lose working content):
  1. new chunks are embedded and ADDED first;
  2. only after that succeeds are the old chunks of the same document deleted.
  If embedding fails, the previous version stays searchable.

Embedding-model safety:
  The model that built the active collection is recorded in settings
  (`knowledge.index_embed_model`). If the configured embedding model differs,
  the index is "rebuild required": searches return nothing rather than mixing
  incompatible vectors, and `rebuild_index()` builds a NEW collection, validates
  it, and only then switches over (the old collection is kept).

Personal memories are deliberately NOT stored here (see memory_service.py).
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

import chromadb
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

import database as db
import local_file_service as lfs
from config import get_settings
import net_tls  # 10.2: one shared TLS context (see net_tls.py)

log = logging.getLogger(__name__)

DEFAULT_COLLECTION = "knowledge_base"          # name kept from v1.0.0 so existing vectors stay usable
INDEX_LOCK = threading.RLock()                 # serialises writes from uploads, the watcher and rebuilds
splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)

# 10.1 (E2): an embedding call that gets no answer for 10 minutes stops (connect 10 s); no cap on a long but working call.
EMBED_TIMEOUT = {"connect": 10.0, "read": 600.0, "write": 120.0, "pool": 10.0}

# Tests swap this for deterministic fake embeddings (no Ollama needed).
def _ollama_embeddings(model: str) -> Any:
    import ollama_location                       # 10.4.0-dev.2 (H2): your documents and memories are embedded on this computer only
    ollama_location.refuse(model, "Indexing your documents and memories")
    return OllamaEmbeddings(model=model, base_url=get_settings().ollama_base_url,
                            client_kwargs={"timeout": __import__("httpx").Timeout(**EMBED_TIMEOUT), "verify": net_tls.context()})


embeddings_factory: Callable[[str], Any] = _ollama_embeddings


# --------------------------------------------------------------------------- collection / model bookkeeping
def _ksettings() -> dict:
    return lfs.load_settings()["knowledge"]


def active_collection() -> str:
    return _ksettings().get("collection") or DEFAULT_COLLECTION


def configured_embed_model() -> str:
    from system_service import active_models
    return active_models()["embed"]


def index_embed_model() -> str | None:
    return _ksettings().get("index_embed_model")


def adopt_index_model_if_unset() -> None:
    """Record which model built the collection. v1/M1 collections predate this field:
    they were built with the configured model, so adopt it once."""
    if index_embed_model() is None:
        lfs.update_settings(knowledge={"index_embed_model": configured_embed_model()})


def rebuild_required() -> bool:
    m = index_embed_model()
    return m is not None and m != configured_embed_model()


@lru_cache
def _client(path: str) -> chromadb.api.ClientAPI:
    # Telemetry off explicitly: nothing about the user's index leaves the device (offline-first, dev.6).
    return chromadb.PersistentClient(path=path, settings=chromadb.config.Settings(anonymized_telemetry=False))


def client() -> chromadb.api.ClientAPI:
    return _client(str(lfs.chroma_dir()))


@lru_cache
def _store(collection: str, model: str, chroma_path: str) -> Chroma:
    return Chroma(client=_client(chroma_path), collection_name=collection, embedding_function=embeddings_factory(model))


def get_vectorstore(collection: str | None = None, model: str | None = None) -> Chroma:
    """The active store, embedding with the model that built it (so queries match the vectors)."""
    collection = collection or active_collection()
    model = model or index_embed_model() or configured_embed_model()
    return _store(collection, model, str(lfs.chroma_dir()))


def reset_caches() -> None:
    _store.cache_clear()
    _client.cache_clear()


get_vectorstore.cache_clear = reset_caches     # keeps system_service._reset_model_caches() working


# --------------------------------------------------------------------------- parsing helpers
def pdf_pages(path: Path) -> list[Document]:
    """One Document per PDF page (0-based page numbers). 9.9: scanned pages are read with Windows OCR when the Privacy
    Center allows it ("Read text in images"); their metadata says ocr=True. Without the permission they are skipped."""
    import ocr_service
    texts = [page.extract_text() or "" for page in PdfReader(str(path)).pages]
    read = ocr_service.ocr_pdf_pages(Path(path).read_bytes(), texts) if ocr_service.scanned_pages(texts) else {}
    docs = []
    for i, text in enumerate(texts):
        if i in read:
            docs.append(Document(page_content=read[i], metadata={"page": i, "ocr": True}))
        elif text.strip():
            docs.append(Document(page_content=text, metadata={"page": i}))
    return docs


def _key_hash(path_key: str) -> str:
    return hashlib.sha1(path_key.encode("utf-8")).hexdigest()[:12]


# --------------------------------------------------------------------------- write path
EMBED_BATCH = 64       # 8.13: a 16 MB file (~20,000 chunks) sent to Ollama in one request crashed its embedding runner


def _add_in_batches(store, chunks: list, ids: list[str], batch: int = EMBED_BATCH, progress=None) -> None:
    """Embeds and stores chunks [batch] at a time; a failed batch is retried once (Ollama restarts a crashed runner). If it
    still fails, the chunks already added for this version are removed again, so a half-indexed copy never stays behind."""
    import time as _t
    added: list[str] = []
    try:
        for i in range(0, len(chunks), batch):
            part, pids = chunks[i:i + batch], ids[i:i + batch]
            try:
                store.add_documents(part, ids=pids)
            except Exception:  # noqa: BLE001 - one retry, then the error goes to the caller
                _t.sleep(2)
                store.add_documents(part, ids=pids)
            added += pids
            if progress:
                progress(len(added), len(chunks))
    except Exception:
        if added:
            try:
                store._collection.delete(ids=added)
            except Exception:  # noqa: BLE001 - the original error matters more
                log.warning("Could not remove a partly indexed version")
        raise


def replace_document(source: str, path_key: str, display: str, sha: str, docs: list[Document],
                     store: Chroma | None = None, progress=None) -> int:
    """Index `docs` as the new version of a document, then drop its older chunks. Returns chunk count."""
    store = store or get_vectorstore()
    for d in docs:
        d.metadata.update(source=display, path_key=path_key, sha256=sha, origin=source)
    chunks = [c for c in splitter.split_documents(docs) if c.page_content.strip()]
    if not chunks:
        return 0
    prefix = f"{source}-{_key_hash(path_key)}"
    ids = [f"{prefix}-{sha[:16]}-{i}" for i in range(len(chunks))]
    with INDEX_LOCK:
        _add_in_batches(store, chunks, ids, progress=progress)   # 1) add new version (raises on embed failure, nothing half-added)
        old = store._collection.get(where={"path_key": path_key}, include=[])["ids"]
        stale = [i for i in old if i not in set(ids)]
        if stale:
            store._collection.delete(ids=stale)               # 2) only now remove the previous version
    return len(chunks)


def remove_document(path_key: str, store: Chroma | None = None) -> int:
    store = store or get_vectorstore()
    with INDEX_LOCK:
        ids = store._collection.get(where={"path_key": path_key}, include=[])["ids"]
        if ids:
            store._collection.delete(ids=ids)
    return len(ids)


def move_document(old_key: str, new_key: str, new_display: str, source: str = "watcher") -> int:
    """Rename/move: copy existing vectors under the new identity (no re-embedding), then delete the old ids."""
    store = get_vectorstore()
    with INDEX_LOCK:
        got = store._collection.get(where={"path_key": old_key}, include=["embeddings", "documents", "metadatas"])
        if not got["ids"]:
            return 0
        prefix = f"{source}-{_key_hash(new_key)}"
        new_ids, metas = [], []
        for i, (oid, meta) in enumerate(zip(got["ids"], got["metadatas"])):
            new_ids.append(f"{prefix}-{meta.get('sha256', '')[:16]}-{i}")
            metas.append({**meta, "path_key": new_key, "source": new_display})
        store._collection.add(ids=new_ids, embeddings=got["embeddings"], documents=got["documents"], metadatas=metas)
        store._collection.delete(ids=got["ids"])
    return len(new_ids)


# --------------------------------------------------------------------------- uploads
def _safe_name(name: str) -> str:
    name = Path(name).name
    return re.sub(r"[^A-Za-z0-9._ -]", "_", name)[:120] or "upload"


UPLOAD_TYPES = {".pdf", ".txt", ".md", ".markdown", ".docx", ".pptx", ".xlsx"}     # 10.5.0 (X1): + Word, PowerPoint, Excel


def upload_docs(path: Path) -> list[Document]:
    """An uploaded file's text: PDF pages, Office parts (10.5.0, X1: the chat files readers, with their size and zip
    limits) or plain text. Also used to re-read uploads when the index is rebuilt."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return pdf_pages(path)
    if ext in {".docx", ".pptx", ".xlsx"}:
        import chat_files
        try:
            parts = chat_files.extract(path.name, path.read_bytes())["parts"]
        except chat_files.FileError:
            return []
        return [Document(page_content=p["text"], metadata={"ref": p["ref"]}) for p in parts]
    return [Document(page_content=path.read_bytes().decode("utf-8", errors="ignore"))]


def add_upload(data: bytes, filename: str, progress=None) -> dict:
    """Index an uploaded file once. Returns {filename, chunks, duplicate}."""
    if rebuild_required():
        raise RuntimeError("The knowledge index must be rebuilt for the new embedding model before adding files.")
    adopt_index_model_if_unset()
    name = _safe_name(filename)
    sha = hashlib.sha256(data).hexdigest()
    existing = db.find_document_by_hash(sha)
    if existing:
        return {"filename": name, "chunks": existing["chunks"], "duplicate": True, "already_as": existing["path"]}
    lfs.uploads_dir().mkdir(parents=True, exist_ok=True)
    stored = lfs.uploads_dir() / f"{sha[:12]}-{name}"
    stored.write_bytes(data)                                  # keep the original for rebuilds
    docs = upload_docs(stored)
    n = replace_document("upload", name, name, sha, docs, progress=progress)
    db.save_document("upload", name, path=name, sha256=sha, size=len(data), chunks=n,
                     status="indexed" if n else "failed", error=None if n else "No extractable text",
                     embed_model=index_embed_model(), indexed_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
    log.info("Indexed upload (%d chunks)", n)                 # no file names or contents in logs
    return {"filename": name, "chunks": n, "duplicate": False}


# --------------------------------------------------------------------------- 8.13 background uploads with progress
# A large document takes minutes to embed (16 MB ≈ 5 min); the upload returns at once with a job and the page shows its
# progress while you keep working. Jobs live in memory only (the document itself is saved by add_upload as before).
UPLOAD_JOBS: dict[str, dict] = {}


def start_upload_job(data: bytes, filename: str) -> dict:
    import uuid
    jid = uuid.uuid4().hex[:12]
    job = {"id": jid, "filename": _safe_name(filename), "state": "indexing", "done": 0, "total": 0, "chunks": None,
           "duplicate": False, "error": None, "exc": None, "started": time.time(), "finished": None}
    UPLOAD_JOBS[jid] = job

    def progress(done: int, total: int) -> None:
        job.update(done=done, total=total)

    def run() -> None:
        try:
            r = add_upload(data, filename, progress=progress)
            job.update(state="done" if r["chunks"] else "error", chunks=r["chunks"], duplicate=r.get("duplicate", False),
                       error=None if r["chunks"] else "No text could be extracted (scanned PDFs: turn on \"Read text in images\" in Privacy Center)")
        except Exception as e:  # noqa: BLE001 - reported to the page
            job.update(state="error", exc=e, error=str(e))
        job["finished"] = time.time()
        for k in [k for k, j in UPLOAD_JOBS.items() if j["finished"] and time.time() - j["finished"] > 3600]:
            UPLOAD_JOBS.pop(k, None)                                    # finished jobs are forgotten after an hour
    threading.Thread(target=run, name="knowledge-upload", daemon=True).start()
    return public_job(job)


def public_job(job: dict) -> dict:
    pct = round(100 * job["done"] / job["total"]) if job["total"] else (100 if job["state"] == "done" else 0)
    return {k: job[k] for k in ("id", "filename", "state", "done", "total", "chunks", "duplicate", "error")} | {"percent": pct}


TRASH_DAYS = 7


def trash_dir():
    return lfs.documents_dir() / "trash"


def delete_upload(name: str) -> dict:
    """7.2.1: deletes a document added through the app. Its chunks leave the search index at once, its record and every
    project reference are removed, and the original file is moved to <data>/documents/trash/<date>/ for TRASH_DAYS days
    (then purged at startup). Nothing about the content is logged. Raises KeyError when no such upload exists."""
    import shutil
    import projects
    doc = db.get_document("upload", name)
    if not doc:
        raise KeyError(name)
    store = get_vectorstore()
    with INDEX_LOCK:
        ids = store._collection.get(where={"$and": [{"path_key": name}, {"origin": "upload"}]}, include=[])["ids"]
        if ids:
            store._collection.delete(ids=ids)
    db.delete_document("upload", name)
    moved = 0
    sha = (doc.get("sha256") or "")[:12]
    original = lfs.uploads_dir() / f"{sha}-{name}"
    if sha and original.exists():
        day = trash_dir() / time.strftime("%Y-%m-%d")
        day.mkdir(parents=True, exist_ok=True)
        shutil.move(str(original), str(day / original.name))
        moved = 1
    unlinked = 0
    for p in projects.list_projects(include_archived=True):
        if name in (p.get("documents") or []):
            projects.remove_document(p["id"], name)
            unlinked += 1
    log.info("Deleted an upload (%d chunks)", len(ids))
    return {"deleted": name, "chunks_removed": len(ids), "file_in_trash": bool(moved), "projects_updated": unlinked,
            "trash_days": TRASH_DAYS}


def purge_trash(now: float | None = None) -> int:
    """Removes trash day-folders older than TRASH_DAYS (run at startup). Returns the number of files removed."""
    import shutil
    from datetime import datetime
    root = trash_dir()
    if not root.exists():
        return 0
    now = now or time.time()
    removed = 0
    for day in root.iterdir():
        try:
            age = now - datetime.strptime(day.name, "%Y-%m-%d").timestamp()
        except ValueError:
            continue
        if day.is_dir() and age > TRASH_DAYS * 86400:
            removed += sum(1 for f in day.rglob("*") if f.is_file())
            shutil.rmtree(day, ignore_errors=True)
    return removed


# --------------------------------------------------------------------------- read path
def search(query: str, k: int = 4) -> list[Document]:
    """Similarity search. [] when empty, or when the index needs a rebuild (never mix models)."""
    if rebuild_required() or count() == 0:
        return []
    return get_vectorstore().similarity_search(query, k=k)


def count() -> int:
    try:
        return get_vectorstore()._collection.count()
    except Exception:
        return 0


def list_sources() -> list[str]:
    if count() == 0:
        return []
    metas = get_vectorstore()._collection.get(include=["metadatas"])["metadatas"]
    return sorted({m.get("source", "unknown") for m in metas if m})


def document_text(source: str, limit: int = 12_000) -> str | None:
    """The indexed text of one document (by its display name), chunks in order; None if it isn't indexed (Task Runner)."""
    if count() == 0:
        return None
    got = get_vectorstore()._collection.get(where={"source": source}, include=["documents", "metadatas"])
    if not got["ids"]:
        return None
    parts = sorted(zip(got["ids"], got["documents"], got["metadatas"]),
                   key=lambda x: ((x[2] or {}).get("page", 0), int(x[0].rsplit("-", 1)[-1]) if x[0].rsplit("-", 1)[-1].isdigit() else 0))
    out, total = [], 0
    for _, text, _ in parts:
        if total >= limit:
            break
        out.append(text); total += len(text)
    return "\n".join(out)[:limit]


# --------------------------------------------------------------------------- rebuild for a new embedding model
REBUILD: dict[str, Any] = {"status": "idle"}


def rebuild_index(extract: Callable[[dict], list[Document]] | None = None) -> dict[str, Any]:
    """Re-embed every tracked document into a NEW collection with the configured model.

    The active collection keeps serving until the new one is complete and validated;
    then settings switch atomically. On any failure the old index stays active.
    """
    from document_indexer import extract_for_rebuild
    extract = extract or extract_for_rebuild
    new_model = configured_embed_model()
    slug = re.sub(r"[^a-z0-9]+", "-", new_model.lower()).strip("-")[:30]
    new_name = f"{DEFAULT_COLLECTION}-{slug}-{int(time.time())}"
    docs = [d for d in db.list_documents() if d["status"] == "indexed"]
    REBUILD.update(status="running", model=new_model, collection=new_name, total=len(docs), done=0, error=None)
    store = _store(new_name, new_model, str(lfs.chroma_dir()))
    expected = 0
    try:
        with INDEX_LOCK:
            for d in docs:
                parts = extract(d)
                expected += replace_document(d["source"], d["path_key"], d["path"], d["sha256"], parts, store=store)
                REBUILD["done"] += 1
            got = store._collection.count()
            if got != expected:
                raise RuntimeError(f"validation failed: expected {expected} chunks, found {got}")
            if expected:
                store.similarity_search("test", k=1)          # the new model really answers queries
            k = _ksettings()
            prev = [c for c in k.get("previous_collections", []) if c != new_name] + [k.get("collection") or DEFAULT_COLLECTION]
            lfs.update_settings(knowledge={"collection": new_name, "index_embed_model": new_model,
                                           "previous_collections": prev})
        with db.connect() as c:
            c.execute("UPDATE documents SET embed_model = ? WHERE status = 'indexed'", (new_model,))
        REBUILD.update(status="done", chunks=expected)
        log.info("Rebuilt knowledge index with %s (%d chunks)", new_model, expected)
    except Exception as e:
        REBUILD.update(status="failed", error=str(e)[:300])
        try:
            client().delete_collection(new_name)               # discard the half-built index
        except Exception:
            pass
        log.warning("Knowledge rebuild failed; previous index still active: %s", type(e).__name__)
    return dict(REBUILD)


def delete_previous_collections() -> list[str]:
    """Free disk space by removing collections superseded by a rebuild (explicit user action)."""
    k = _ksettings()
    removed = []
    for name in k.get("previous_collections", []):
        if name == active_collection():
            continue
        try:
            client().delete_collection(name)
            removed.append(name)
        except Exception:
            pass
    lfs.update_settings(knowledge={"previous_collections": []})
    return removed
