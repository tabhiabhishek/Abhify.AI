"""8.5 Personal Knowledge Graph ("Connections"), Windows / desktop side.

Read-only and local: it reads your own chats, lessons, stories, research notebooks and, each behind its Privacy Center switch,
projects, documents and memories (memories also only while memory is on) on this computer, and links items that share distinctive words with os_core.relate (the same rule as frontend/os-core.js
relate and Android OsCore.relate). Nothing is stored, indexed or sent anywhere; each call recomputes from what is there now.
"""
from __future__ import annotations

from typing import Any

import os_core

MAX_CHATS = 150          # most recent chats
MAX_DOCS = 30            # documents in the knowledge base
CHARS = 3000             # text per item that is compared


def _safe(fn) -> list[dict[str, Any]]:
    try:
        return fn()
    except Exception:    # one unavailable source (for example, the document index is not built) never breaks the others
        return []


def _chats() -> list[dict[str, Any]]:
    import database as db
    with db.connect() as c:
        convs = c.execute("SELECT id, title FROM conversations ORDER BY updated_at DESC LIMIT ?", (MAX_CHATS,)).fetchall()
        out = []
        for r in convs:
            msgs = c.execute("SELECT content FROM messages WHERE conversation_id = ? AND role = 'user' ORDER BY id DESC LIMIT 12",
                             (r["id"],)).fetchall()
            text = " ".join(m["content"] for m in msgs)[:CHARS]
            if text.strip():
                out.append({"id": f"conversation:{r['id']}", "kind": "conversation", "ref": r["id"], "title": r["title"] or "Chat", "text": text})
    return out


def _memories() -> list[dict[str, Any]]:
    import consent
    import database as db
    import memory_service as mem
    if not db.get_prefs().get("memory_enabled", True) or not consent.allows("assistant.memories.local"):
        return []
    d = mem._load_meta()
    return [{"id": f"memory:{m['id']}", "kind": "memory", "ref": str(m["id"]), "title": f"Memory ({m['category']})", "text": m["content"][:CHARS]}
            for m in mem.list_memories() if not mem.is_expired(mem.with_details(m, d))]


def _study() -> list[dict[str, Any]]:
    import study
    sd = study.load()
    out = [{"id": f"lesson:{k}", "kind": "lesson", "ref": k, "title": e.get("title") or "Lesson", "text": (e.get("markdown") or "")[:CHARS]}
           for k, e in (sd.get("lessons") or {}).items()]
    for s in sd.get("stories") or []:
        body = " ".join(str(s.get(f, "")) for f in ("situation", "task", "action", "result"))
        out.append({"id": f"story:{s['id']}", "kind": "story", "ref": s["id"], "title": s.get("title") or "Story", "text": body[:CHARS]})
    return out


def _projects() -> list[dict[str, Any]]:
    import consent
    import projects
    if not consent.allows("assistant.records.local"):
        return []
    out = []
    for p in projects.list_projects(include_archived=False):
        st = p.get("status") or {}
        text = " ".join([p.get("instructions") or "", st.get("objective") or "", st.get("current") or "", " ".join(st.get("next") or [])])
        out.append({"id": f"project:{p['id']}", "kind": "project", "ref": p["id"], "title": f"Project: {p['name']}", "text": f"{p['name']} {text}"[:CHARS]})
    return out


def _research() -> list[dict[str, Any]]:
    import research
    out = []
    for n in research._data()["notebooks"]:
        pins = " ".join(f"{p.get('title') or ''} {p.get('excerpt') or ''}" for p in n.get("pins", []))
        text = " ".join([n.get("question") or "", n.get("notes") or "", pins])
        out.append({"id": f"research:{n['id']}", "kind": "research", "ref": n["id"], "title": f"Research: {n.get('title') or 'Notebook'}", "text": text[:CHARS]})
    return out


def _documents() -> list[dict[str, Any]]:
    import consent
    import knowledge
    if not consent.allows("assistant.documents.local"):
        return []
    out = []
    for name in knowledge.list_sources()[:MAX_DOCS]:
        text = knowledge.document_text(name, CHARS) or ""
        out.append({"id": f"document:{name}", "kind": "document", "ref": name, "title": name, "text": text})
    return out


SOURCES = {"conversation": _chats, "memory": _memories, "study": _study, "project": _projects, "research": _research, "document": _documents}


def items() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for fn in SOURCES.values():
        out += _safe(fn)
    return [it for it in out if (it.get("text") or "").strip() or it.get("title")]


def connections(focus: str | None = None, limit: int = os_core.MAX_LINKS) -> dict[str, Any]:
    """Links between your items. With focus (an item id such as "project:abc"), only that item's links."""
    its = items()
    if focus:
        res = os_core.relate(its, 10 ** 6)                     # every link, then this item's (none lost to the global cut)
        links = [l for l in res["links"] if focus in (l["a"], l["b"])][:limit]
        used = {x for l in links for x in (l["a"], l["b"])}
        res = {"links": links, "items": {k: v for k, v in res["items"].items() if k in used}}
    else:
        res = os_core.relate(its, limit)
    refs = {it["id"]: it.get("ref") for it in its}
    for k, v in res["items"].items():
        v["ref"] = refs.get(k)
    counts: dict[str, int] = {}
    for it in its:
        counts[it["kind"]] = counts.get(it["kind"], 0) + 1
    return {**res, "scanned": len(its), "counts": counts, "focus": focus}
