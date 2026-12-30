"""
memory_service.py: conversations and user-controlled personal memory.

Two different things are stored here, on purpose kept apart:

* Conversation history: what was said in each chat thread. Used to give the
  agent short-term context. Can be disabled (`save_history`) and auto-expired
  (`history_retention_days`).
* Personal memories: short facts the USER chose to keep ("I'm preparing for
  ML interviews", "I prefer short answers"). They are only created explicitly
  (memory UI, or "remember that ..." in chat), never silently from every
  sentence. They're editable, deletable, and can be switched off entirely
  (`memory_enabled`).

Relevant memories are retrieved per request with SQLite FTS5 (BM25 ranking),
which works fully offline and keeps personal memory out of the document
vector store.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

import database as db
import textwords

STOPWORDS = set("""a an and are as at be but by can could did do does for from had has have how i if in into is it
its me my of on or our please so tell that the their them then there these they this to was what when where which
who why will with would you your about explain give know show""".split())

CATEGORIES = ("general", "preference", "goal", "weak_topic", "fact")


# --------------------------------------------------------------------------- 7.3.3 memory details (side file; schema unchanged)
# purpose, retention (expires_at), usage (last_used_at, use_count) and where it came from live in data/memory/meta.json next to
# the database, so the SQLite schema stays v7 and 7.2.1 can still open the database (rollback = reinstall 7.2.1). The history
# (data/memory/events.jsonl) records time, action, memory id and module, never the memory's content.
import threading
import time as _time
from pathlib import Path as _Path

_meta_lock = threading.RLock()


def _now_ms() -> int:
    return int(_time.time() * 1000)


def _meta_path() -> _Path:
    import local_file_service as lfs
    return lfs.memory_dir() / "meta.json"


def _events_path() -> _Path:
    import local_file_service as lfs
    return lfs.memory_dir() / "events.jsonl"


def _load_meta() -> dict[str, Any]:
    try:
        d = json.loads(_meta_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}                                  # missing or unreadable: no details, memories still work


def _save_meta(d: dict[str, Any]) -> None:
    pth = _meta_path()
    pth.parent.mkdir(parents=True, exist_ok=True)
    tmp = pth.with_suffix(".tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    tmp.replace(pth)


def _event(action: str, memory_id: int | None, module: str = "") -> None:
    try:
        _events_path().parent.mkdir(parents=True, exist_ok=True)
        with _events_path().open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": _now_ms(), "action": action, "id": memory_id, "module": module}) + "\n")
    except OSError:
        pass                                       # the history never blocks a memory operation


def meta_of(memory_id: int, d: dict[str, Any] | None = None) -> dict[str, Any]:
    d = _load_meta() if d is None else d
    return dict(d.get(str(memory_id)) or {})


def set_meta(memory_id: int, **fields: Any) -> dict[str, Any]:
    with _meta_lock:
        d = _load_meta()
        cur = dict(d.get(str(memory_id)) or {})
        cur.update({k: v for k, v in fields.items()})
        d[str(memory_id)] = cur
        _save_meta(d)
        return cur


def _ms(sqlite_utc: str | None) -> int:
    from datetime import datetime, timezone
    try:
        return int(datetime.strptime(sqlite_utc or "", "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() * 1000)
    except ValueError:
        return 0


def with_details(m: dict[str, Any], d: dict[str, Any] | None = None) -> dict[str, Any]:
    """A memory row plus its 7.3.3 details (times in ms for the review rules)."""
    meta = meta_of(m["id"], d)
    return {**m, "purpose": meta.get("purpose", ""), "expires_at": meta.get("expires_at"), "last_used_at": meta.get("last_used_at"),
            "use_count": int(meta.get("use_count", 0)), "source_detail": meta.get("source_detail") or
            ("added by you" if m.get("source") == "user" else "saved from chat when you asked"),
            "created_ms": _ms(m.get("created_at")), "updated_ms": _ms(m.get("updated_at"))}


def is_expired(m: dict[str, Any], now: int | None = None) -> bool:
    e = m.get("expires_at")
    return e is not None and e < (now or _now_ms())


def record_use(ids: list[int], module: str) -> None:
    """The memories given to a model for one answer: last used time and count (no content)."""
    if not ids:
        return
    with _meta_lock:
        d = _load_meta()
        now = _now_ms()
        for i in ids:
            cur = dict(d.get(str(i)) or {})
            cur["last_used_at"] = now
            cur["use_count"] = int(cur.get("use_count", 0)) + 1
            d[str(i)] = cur
        _save_meta(d)
    for i in ids:
        _event("used", i, module)


def history(memory_id: int) -> list[dict[str, Any]]:
    try:
        lines = _events_path().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("id") == memory_id:
            out.append(e)
    return out[-100:]


def review_state() -> dict[str, Any]:
    """The weekly "What Abhi learned about me" card (memory_review.review over every memory)."""
    import memory_review
    d = _load_meta()
    mems = [with_details(m, d) for m in list_memories()]
    rows = [{"id": m["id"], "content": m["content"], "created_at": m["created_ms"], "updated_at": m["updated_ms"],
             "expires_at": m["expires_at"], "last_used_at": m["last_used_at"]} for m in mems]
    r = memory_review.review(rows, int(d.get("_review_closed_at", 0)), _now_ms())
    by_id = {m["id"]: m for m in mems}
    pick = lambda ids: [by_id[i] for i in ids if i in by_id]                    # noqa: E731
    # 9.6 dev.3: possible contradictions, near-duplicates and (when the user turned it on) never-used memories; suggestions only
    import memory_checks
    found = memory_checks.findings([{"id": m["id"], "content": m["content"], "created_at": m["created_ms"], "updated_at": m["updated_ms"],
                                     "expires_at": m["expires_at"], "last_used_at": m["last_used_at"], "use_count": m["use_count"]} for m in mems],
                                   _now_ms(), set(d.get("_dismissed") or []), int(db.get_prefs().get("memory_unused_review_days") or 0))
    return {**r, "learned_items": pick(r["learned"]), "expiring_items": pick(r["expiring"]), "expired_items": pick(r["expired"]),
            "stale_items": pick(r["stale"]), "duplicate_items": [pick(g) for g in r["duplicates"]],
            "findings": [{**f, "items": pick(f["ids"])} for f in found]}


def dismiss_finding(key: str) -> None:
    """9.6 dev.3: remembered so the same suggestion isn't shown again (the memories themselves are unchanged)."""
    with _meta_lock:
        d = _load_meta()
        keys = [k for k in (d.get("_dismissed") or []) if k != key] + [key]
        d["_dismissed"] = keys[-500:]
        _save_meta(d)


def close_review() -> None:
    with _meta_lock:
        d = _load_meta()
        d["_review_closed_at"] = _now_ms()
        _save_meta(d)


# --------------------------------------------------------------------------- conversations
def ensure_conversation(conversation_id: str | None, first_message: str = "") -> str:
    cid = conversation_id or uuid.uuid4().hex
    title = (first_message.strip().splitlines() or ["New conversation"])[0][:80] or "New conversation"
    with db.connect() as c:
        c.execute("INSERT OR IGNORE INTO conversations (id, title) VALUES (?, ?)", (cid, title))
    return cid


def add_message(conversation_id: str, role: str, content: str,
                tools: list[str] | None = None, sources: list[str] | None = None, model: str | None = None) -> None:
    """[model]: for assistant messages, the model that actually wrote the answer (7.0)."""
    with db.connect() as c:
        if model is None:                                     # no model to record: the pre-v6 statement (works on any schema)
            c.execute("INSERT INTO messages (conversation_id, role, content, tools, sources) VALUES (?, ?, ?, ?, ?)",
                      (conversation_id, role, content, json.dumps(tools or []), json.dumps(sources or [])))
        else:
            c.execute("INSERT INTO messages (conversation_id, role, content, tools, sources, model) VALUES (?, ?, ?, ?, ?, ?)",
                      (conversation_id, role, content, json.dumps(tools or []), json.dumps(sources or []), model))
        c.execute("UPDATE conversations SET updated_at = datetime('now') WHERE id = ?", (conversation_id,))


def conversation_model(conversation_id: str | None) -> str | None:
    """7.0: the model chosen for this conversation (None = it follows the global default)."""
    if not conversation_id:
        return None
    with db.connect() as c:
        row = c.execute("SELECT model FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    return (row["model"] or None) if row else None


def set_conversation_model(conversation_id: str, model: str | None) -> None:
    """7.0: remembers [model] for this conversation (None = follow the default again). Creates the row if needed."""
    with db.connect() as c:
        c.execute("INSERT OR IGNORE INTO conversations (id, title) VALUES (?, 'New conversation')", (conversation_id,))
        c.execute("UPDATE conversations SET model = ? WHERE id = ?", (model, conversation_id))


def recent_messages(conversation_id: str, limit: int = 12) -> list[dict[str, Any]]:
    """Last `limit` messages of a conversation, oldest first."""
    with db.connect() as c:
        rows = c.execute("SELECT role, content, tools, sources, model, created_at FROM messages WHERE conversation_id = ? "
                         "ORDER BY id DESC LIMIT ?", (conversation_id, limit)).fetchall()
    return [{**dict(r), "tools": json.loads(r["tools"] or "[]"), "sources": json.loads(r["sources"] or "[]")}
            for r in reversed(rows)]


def drop_last_exchange(conversation_id: str, user_text: str) -> bool:
    """6.1 Regenerate: remove the conversation's last question/answer pair, only when the last two saved messages are exactly
    [user: user_text, assistant: ...]. Returns True when they were removed. Nothing else is touched."""
    with db.connect() as c:
        rows = c.execute("SELECT id, role, content FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT 2",
                         (conversation_id,)).fetchall()
        if len(rows) != 2 or rows[0]["role"] != "assistant" or rows[1]["role"] != "user" or rows[1]["content"] != user_text:
            return False
        c.execute("DELETE FROM messages WHERE id IN (?, ?)", (rows[0]["id"], rows[1]["id"]))
    return True


def list_conversations(limit: int = 50) -> list[dict[str, Any]]:
    with db.connect() as c:
        return [dict(r) for r in c.execute(
            "SELECT c.id, c.title, c.created_at, c.updated_at, c.model, COUNT(m.id) AS messages FROM conversations c "
            "LEFT JOIN messages m ON m.conversation_id = c.id GROUP BY c.id ORDER BY c.updated_at DESC LIMIT ?",
            (limit,))]


def page_conversations(limit: int = 50, offset: int = 0, q: str | None = None) -> tuple[list[dict[str, Any]], int]:
    """10.1 (E1, owner: "fix the Windows 50-chat limit"): one page of conversations, newest first, and how many there are.
    Stable order (updated_at, then id) so paging never skips or repeats a chat; [q] filters titles (as plain text)."""
    where, args = "", []
    if q and q.strip():
        where = "WHERE c.title LIKE ? ESCAPE '\\'"
        args.append("%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    with db.connect() as c:
        total = c.execute(f"SELECT COUNT(*) FROM conversations c {where}", args).fetchone()[0]
        rows = [dict(r) for r in c.execute(
            "SELECT c.id, c.title, c.created_at, c.updated_at, c.model, COUNT(m.id) AS messages FROM conversations c "
            f"LEFT JOIN messages m ON m.conversation_id = c.id {where} GROUP BY c.id ORDER BY c.updated_at DESC, c.id DESC LIMIT ? OFFSET ?",
            (*args, limit, offset))]
    return rows, total


def delete_conversation(conversation_id: str) -> bool:
    _forget_in_search("conversation_all", conversation_id)          # 7.3.4: its messages leave the semantic index
    return _delete_conversation(conversation_id)


def _delete_conversation(conversation_id: str) -> bool:
    with db.connect() as c:
        gone = c.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,)).rowcount > 0
    db.scrub_after_delete()                                           # 10.4.0-dev.2 (P0)
    return gone


def delete_all_conversations() -> int:
    _forget_in_search("conversation_every", "*")                    # 8.9: the semantic index forgets them at once too
    with db.connect() as c:
        n = c.execute("DELETE FROM conversations").rowcount
    db.scrub_after_delete()                                           # 10.4.0-dev.2 (P0)
    return n


def purge_expired_history() -> int:
    """Delete conversations older than the retention setting (0 = keep forever)."""
    days = int(db.get_prefs().get("history_retention_days") or 0)
    if days <= 0:
        return 0
    with db.connect() as c:
        old = [r[0] for r in c.execute("SELECT id FROM conversations WHERE updated_at < datetime('now', ?)", (f"-{days} days",))]
    for cid in old:                                                   # 8.9: expired chats leave the semantic index too
        _forget_in_search("conversation_all", cid)
    with db.connect() as c:
        n = c.execute("DELETE FROM conversations WHERE updated_at < datetime('now', ?)", (f"-{days} days",)).rowcount
    if n:
        db.scrub_after_delete()                                       # 10.4.0-dev.2 (P0)
    return n


# --------------------------------------------------------------------------- memories
def _clean(content: str) -> str:
    content = " ".join(content.split())
    if not content:
        raise ValueError("Memory text cannot be empty")
    if len(content) > 500:
        raise ValueError("Keep memories short (max 500 characters)")
    return content


def add_memory(content: str, category: str = "general", source: str = "user", pinned: bool = False) -> dict[str, Any]:
    if category not in CATEGORIES:
        category = "general"
    content = _clean(content)
    with db.connect() as c:
        dup = c.execute("SELECT id FROM memories WHERE lower(content) = lower(?)", (content,)).fetchone()
        if dup:
            return get_memory(dup["id"])
        mid = c.execute("INSERT INTO memories (content, category, source, pinned) VALUES (?, ?, ?, ?)",
                        (content, category, source, int(pinned))).lastrowid
    _event("created", mid, "settings" if source == "user" else "assistant")          # 7.3.3 history (no content)
    return get_memory(mid)


def get_memory(memory_id: int) -> dict[str, Any] | None:
    with db.connect() as c:
        r = c.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
    return dict(r) if r else None


def list_memories() -> list[dict[str, Any]]:
    with db.connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM memories ORDER BY pinned DESC, updated_at DESC")]


def update_memory(memory_id: int, content: str | None = None, category: str | None = None,
                  pinned: bool | None = None) -> dict[str, Any] | None:
    sets, args = [], []
    if content is not None:
        sets.append("content = ?"); args.append(_clean(content))
    if category is not None:
        sets.append("category = ?"); args.append(category if category in CATEGORIES else "general")
    if pinned is not None:
        sets.append("pinned = ?"); args.append(int(pinned))
    if not sets:
        return get_memory(memory_id)
    with db.connect() as c:
        n = c.execute(f"UPDATE memories SET {', '.join(sets)}, updated_at = datetime('now') WHERE id = ?",
                      (*args, memory_id)).rowcount
    if n:
        _event("edited", memory_id, "settings")
    return get_memory(memory_id) if n else None


def set_details(memory_id: int, purpose: str | None = None, keep_days: int | None = None) -> dict[str, Any] | None:
    """7.3.3: the purpose (why it is kept) and retention (None = unchanged, 0 = keep forever, N = N days from now)."""
    import memory_review
    if get_memory(memory_id) is None:
        return None
    fields: dict[str, Any] = {}
    if purpose is not None:
        fields["purpose"] = " ".join(purpose.split())[:200]
    if keep_days is not None:
        fields["expires_at"] = memory_review.retention(meta_of(memory_id).get("expires_at"), int(keep_days), _now_ms())
    if fields:
        set_meta(memory_id, **fields)
        _event("details", memory_id, "settings")
    return with_details(get_memory(memory_id))


def delete_memory(memory_id: int) -> bool:
    with db.connect() as c:
        gone = c.execute("DELETE FROM memories WHERE id = ?", (memory_id,)).rowcount > 0
    if gone:                                     # 7.3.3: details dropped, history keeps only "deleted" (no content)
        with _meta_lock:
            d = _load_meta()
            if d.pop(str(memory_id), None) is not None:
                _save_meta(d)
        _event("deleted", memory_id, "settings")
        _forget_in_search("memory", memory_id)
        db.scrub_after_delete()                                       # 10.4.0-dev.2 (P0)
    return gone


def _forget_in_search(kind: str, item_id: Any) -> None:
    """7.3.4: a deleted item leaves the local semantic index at once. 10.4.0-dev.2 (P0): also while semantic search is off
    (before, nothing happened then, and the item stayed in the index until search was turned on again). The index keeps no
    text since 10.4.0-dev.2; an index that doesn't exist yet is not created."""
    try:
        import semantic_search                   # 10.4.0-dev.2 (P0): also while semantic search is off (it may be on again later)
        semantic_search.remove(kind, str(item_id))
    except Exception:                            # noqa: BLE001 - search must never block a delete
        pass


def delete_all_memories() -> int:
    with db.connect() as c:
        ids = [r[0] for r in c.execute("SELECT id FROM memories")]
        n = c.execute("DELETE FROM memories").rowcount
    with _meta_lock:
        d = _load_meta()
        _save_meta({k: v for k, v in d.items() if k.startswith("_")})
    for i in ids:
        _event("deleted", i, "settings")
        _forget_in_search("memory", i)
    if n:
        db.scrub_after_delete()                                       # 10.4.0-dev.2 (P0)
    return n


def _fts_query(text: str) -> str | None:
    words = [w.lower() for w in textwords.words(text, extra="+#.-")]          # 9.6 (B3): Hindi words stay whole
    terms = [w.strip(".-") for w in words if w not in STOPWORDS and len(w.strip(".-")) > 2]
    terms = list(dict.fromkeys(terms))[:12]
    return " OR ".join(f'"{t}"*' for t in terms) if terms else None   # quoted = no FTS syntax injection


SMALL_MEMORY = 8          # with this few memories, using all of them is cheap and avoids missed recalls


def search_memories(text: str, limit: int = 4, fallback_recent: bool = False) -> list[dict[str, Any]]:
    """Memories relevant to `text` (stemmed FTS5 + BM25), plus all pinned ones.

    With `fallback_recent`, return the most recent memories when nothing matches
    (used by the agent's search_memory tool for questions like "what are my goals?").
    """
    out: dict[int, dict[str, Any]] = {}
    with db.connect() as c:
        for r in c.execute("SELECT * FROM memories WHERE pinned = 1 ORDER BY updated_at DESC LIMIT 5"):
            out[r["id"]] = dict(r)
        q = _fts_query(text)
        matched = False
        if q:
            for r in c.execute("SELECT m.* FROM memories_fts f JOIN memories m ON m.id = f.rowid "
                               "WHERE memories_fts MATCH ? ORDER BY bm25(memories_fts) LIMIT ?", (q, limit)):
                out.setdefault(r["id"], dict(r)); matched = True
        if fallback_recent and not matched:
            for r in c.execute("SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?", (SMALL_MEMORY,)):
                out.setdefault(r["id"], dict(r))
    return list(out.values())


def usable(mems: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The memories an answer may use: expired ones are kept (and shown in Memory) but never used (7.3.3).
    9.6: shared by every answer path (memory_context and the model's search_memory tool, which used to skip it)."""
    d = _load_meta()
    return [m for m in mems if not is_expired(with_details(m, d))]


def count_memories() -> int:
    with db.connect() as c:
        return c.execute("SELECT COUNT(*) FROM memories").fetchone()[0]


def memory_context(text: str) -> str:
    """Short block appended to the system prompt; '' when memory is disabled/empty."""
    if not db.get_prefs().get("memory_enabled", True):
        return ""
    # Few memories: include them all (cheap, and recall never misses). Many: only relevant ones.
    mems = usable(list_memories() if count_memories() <= SMALL_MEMORY else search_memories(text))
    if not mems:
        return ""
    record_use([m["id"] for m in mems], "assistant")
    lines = "\n".join(f"- ({m['category']}) {m['content']}" for m in mems)
    return ("\n\nThings the user asked you to remember (use only when relevant; never invent new ones):\n" + lines)
