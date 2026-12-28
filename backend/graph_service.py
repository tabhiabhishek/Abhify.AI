"""8.5 Personal Knowledge Graph ("Connections"), Windows / desktop side. 9.2 Phase 3 adds dates, recorded links (facts the
app already stores: a chat or document in a project, a goal for a project), goals as a source, the graph view's search and
filters (os_core.graph, same rules as the Web and Android apps) and your corrections (confirm, hide, add your own link) in
<data>/graph_corrections.json, which only ever holds item ids and your notes; corrections whose item was deleted are removed.

Read-only and local (apart from your corrections): it reads your own chats, lessons, stories, research notebooks and, each behind its Privacy Center switch,
projects, documents and memories (memories also only while memory is on) on this computer, and links items that share distinctive words with os_core.relate (the same rule as frontend/os-core.js
relate and Android OsCore.relate). Nothing is stored, indexed or sent anywhere; each call recomputes from what is there now.
"""
from __future__ import annotations

from typing import Any

import threading

import local_file_service as lfs
import os_core

MAX_CHATS = 150          # most recent chats
MAX_DOCS = 30            # documents in the knowledge base
CHARS = 3000             # text per item that is compared
_lock = threading.Lock()


def _ms(v: Any) -> int | None:
    """An item's date in ms: ms numbers as they are; SQLite "YYYY-MM-DD HH:MM:SS" (UTC) or ISO text converted; else None."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return int(v)
    if isinstance(v, str) and v:
        from datetime import datetime, timezone
        try:
            d = datetime.fromisoformat(v.replace(" ", "T", 1).replace("Z", "+00:00"))
        except ValueError:
            return None
        return int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp() * 1000)
    return None


def _safe(fn) -> list[dict[str, Any]]:
    try:
        return fn()
    except Exception:    # one unavailable source (for example, the document index is not built) never breaks the others
        return []


def _chats() -> list[dict[str, Any]]:
    import database as db
    with db.connect() as c:
        convs = c.execute("SELECT id, title, updated_at FROM conversations ORDER BY updated_at DESC LIMIT ?", (MAX_CHATS,)).fetchall()
        out = []
        for r in convs:
            msgs = c.execute("SELECT content FROM messages WHERE conversation_id = ? AND role = 'user' ORDER BY id DESC LIMIT 12",
                             (r["id"],)).fetchall()
            text = " ".join(m["content"] for m in msgs)[:CHARS]
            if text.strip():
                out.append({"id": f"conversation:{r['id']}", "kind": "conversation", "ref": r["id"], "title": r["title"] or "Chat", "text": text,
                            "at": _ms(r["updated_at"])})
    return out


def _memories() -> list[dict[str, Any]]:
    import consent
    import database as db
    import memory_service as mem
    if not db.get_prefs().get("memory_enabled", True) or not consent.allows("assistant.memories.local"):
        return []
    d = mem._load_meta()
    return [{"id": f"memory:{m['id']}", "kind": "memory", "ref": str(m["id"]), "title": f"Memory ({m['category']})", "text": m["content"][:CHARS],
             "at": _ms(m.get("updated_at") or m.get("created_at"))}
            for m in mem.list_memories() if not mem.is_expired(mem.with_details(m, d))]


def _study() -> list[dict[str, Any]]:
    import consent                                  # 10.0 dev.4 (D6): behind "Your projects and to-dos", like projects and goals
    if not consent.allows("assistant.records.local"):
        return []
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
        out.append({"id": f"project:{p['id']}", "kind": "project", "ref": p["id"], "title": f"Project: {p['name']}", "text": f"{p['name']} {text}"[:CHARS],
                    "at": _ms(p.get("updated_at")), "_documents": list(p.get("documents") or []), "_conversations": list(p.get("conversations") or [])})
    return out


def _research() -> list[dict[str, Any]]:
    import consent                                  # 10.0 dev.4 (D6): behind "Your projects and to-dos", like projects and goals
    if not consent.allows("assistant.records.local"):
        return []
    import research
    out = []
    for n in research._data()["notebooks"]:
        pins = " ".join(f"{p.get('title') or ''} {p.get('excerpt') or ''}" for p in n.get("pins", []))
        text = " ".join([n.get("question") or "", n.get("notes") or "", pins])
        out.append({"id": f"research:{n['id']}", "kind": "research", "ref": n["id"], "title": f"Research: {n.get('title') or 'Notebook'}", "text": text[:CHARS],
                    "at": _ms(n.get("updated_at"))})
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


def _transcripts() -> list[dict[str, Any]]:
    """9.9 dev.4: saved transcripts join the graph, behind "Search my transcripts" (search.transcripts.local)."""
    import consent
    import transcripts
    if not consent.allows("search.transcripts.local"):
        return []
    out = []
    for t in transcripts.items()[:MAX_DOCS]:
        rec = transcripts.get(t["id"])
        out.append({"id": f"transcript:{t['id']}", "kind": "transcript", "ref": t["id"], "title": f"Transcript: {t['name']}",
                    "text": " ".join(s["text"] for s in rec["segments"])[:CHARS], "at": _ms(t.get("created"))})
    return out


def _goals() -> list[dict[str, Any]]:
    """9.2: your goals (behind the same Privacy Center switch as projects). A goal linked to a project's next action is a
    recorded link to that project."""
    import consent
    import hub
    if not consent.allows("assistant.records.local"):
        return []
    out = []
    for g in hub.goals():
        if g.get("status") == "archived":
            continue
        ms = " ".join(m.get("title") or "" for m in g.get("milestones") or [])
        links = [{"to": f"project:{x['ref']}", "rel": "for_project"} for x in g.get("links") or [] if x.get("kind") == "project_next" and x.get("ref")]
        out.append({"id": f"goal:{g['id']}", "kind": "goal", "ref": g["id"], "title": f"Goal: {g.get('title') or ''}",
                    "text": f"{g.get('title') or ''} {g.get('why') or ''} {ms}"[:CHARS], "at": _ms(g.get("updated_at") or g.get("created_at")), "links": links})
    return out


SOURCES = {"conversation": _chats, "memory": _memories, "study": _study, "project": _projects, "research": _research, "document": _documents,
           "goal": _goals, "transcript": _transcripts}


def items() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for fn in SOURCES.values():
        out += _safe(fn)
    out = [it for it in out if (it.get("text") or "").strip() or it.get("title")]
    # 9.2 recorded links: a project lists its chats and documents; the link is put on the chat or document ("is part of")
    by = {it["id"]: it for it in out}
    for p in [it for it in out if it["kind"] == "project"]:
        for ref in [f"conversation:{c}" for c in p.pop("_conversations", [])] + [f"document:{d}" for d in p.pop("_documents", [])]:
            if ref in by:
                by[ref].setdefault("links", []).append({"to": p["id"], "rel": "in_project"})
    for p in out:
        p.pop("_conversations", None); p.pop("_documents", None)
    return out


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


# --------------------------------------------------------------------------- 9.2 Phase 3: the graph view and your corrections
def _corr_file():
    return lfs.data_dir() / "graph_corrections.json"


def load_corrections() -> dict[str, list]:
    import json
    try:
        return os_core.clean_corrections(json.loads(_corr_file().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return os_core.clean_corrections(None)


def _save(c: dict[str, list]) -> None:
    import json
    f = _corr_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_bytes(json.dumps(os_core.clean_corrections(c), ensure_ascii=False, indent=1).encode("utf-8"))
    tmp.replace(f)


def graph(q: str = "", kinds: list[str] | None = None, since: int | None = None, until: int | None = None, focus: str | None = None,
          limit: int = os_core.GRAPH_MAX) -> dict[str, Any]:
    """The graph view: links of every kind with search and filters. Corrections pointing at deleted items are removed here."""
    its = items()
    with _lock:
        res = os_core.graph(its, load_corrections(), q, kinds, since, until, focus, max(1, min(int(limit), 200)))
        if res["pruned"]:
            _save(res["corrections"])
    refs = {it["id"]: it.get("ref") for it in its}
    for k, v in res["items"].items():
        v["ref"] = refs.get(k)
    counts: dict[str, int] = {}
    for it in its:
        counts[it["kind"]] = counts.get(it["kind"], 0) + 1
    return {**res, "scanned": len(its), "sources": counts, "focus": focus}


def item_list() -> list[dict[str, Any]]:
    """Every item that can be linked (id, kind, title, date), for "Link two items" and "Related to". Local only."""
    return [{"id": it["id"], "kind": it["kind"], "title": it.get("title"), "at": it.get("at")} for it in items()]


OPS = ("confirm", "unconfirm", "hide", "unhide", "add", "remove", "import_hidden")


def correct(op: str, a: str = "", b: str = "", note: str = "", keys: list[str] | None = None) -> dict[str, list]:
    """Your correction of one link. "add" needs two existing items; "import_hidden" takes the links hidden in 8.9 (keys)."""
    if op not in OPS:
        raise ValueError("Unknown correction.")
    with _lock:
        c = load_corrections()
        if op == "import_hidden":
            c["hidden"] += [str(k) for k in (keys or [])][:500]
        else:
            a, b = str(a or ""), str(b or "")
            if not a or not b or a == b:
                raise ValueError("Choose two different items.")
            k = os_core.pair_key(a, b)
            if op == "add":
                ids = {it["id"] for it in items()}
                if a not in ids or b not in ids:
                    raise ValueError("One of these items no longer exists.")
                c["added"] = [x for x in c["added"] if os_core.pair_key(x["a"], x["b"]) != k] + [{"a": a, "b": b, "note": str(note or "")}]
                c["hidden"] = [h for h in c["hidden"] if h != k]
            elif op == "remove":
                c["added"] = [x for x in c["added"] if os_core.pair_key(x["a"], x["b"]) != k]
            elif op == "confirm":
                c["confirmed"].append(k)
                c["hidden"] = [h for h in c["hidden"] if h != k]
            elif op == "unconfirm":
                c["confirmed"] = [h for h in c["confirmed"] if h != k]
            elif op == "hide":
                c["hidden"].append(k)
                c["confirmed"] = [h for h in c["confirmed"] if h != k]
            elif op == "unhide":
                c["hidden"] = [h for h in c["hidden"] if h != k]
        _save(c)
        return load_corrections()
