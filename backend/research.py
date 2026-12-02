"""research.py: 7.7 Knowledge & Research Intelligence on this computer: research notebooks.

A notebook holds a question, sources pinned from your own material (found with the existing local search: chats, memories,
lessons, STAR stories, projects, and Knowledge documents, each still behind its own permission), your notes, and a brief
the LOCAL model drafts from the pinned sources only. Every claim in the brief must cite a pinned source ([S1]); the app
shows uncited claims and citations to sources that don't exist (research_core.check). Nothing is sent online: briefs use
the local Ollama model only (a cloud chat model choice falls back to the local default, as Study does).

Additive: one new JSON file (data/notebooks.json, in every backup), no database change, no network.
"""
from __future__ import annotations

import threading
import uuid
from typing import Any

import hub_core
import productivity
import research_core as rc

_lock = threading.RLock()
EMPTY = {"schema": 1, "notebooks": []}


def _data() -> dict[str, Any]:
    d = productivity._load("notebooks.json", EMPTY)
    d.setdefault("notebooks", [])
    return d


def _today() -> int:
    import hub
    return hub_core.today(productivity._now(), hub.local_offset())


def _view(nb: dict[str, Any]) -> dict[str, Any]:
    t = _today()
    return {**nb, "pins": [{**p, "n": i + 1, "freshness": rc.freshness(p.get("day"), t)} for i, p in enumerate(nb.get("pins", []))]}


def notebooks() -> list[dict[str, Any]]:
    return [{"id": n["id"], "title": n["title"], "question": n.get("question", ""), "sources": len(n.get("pins", [])),
             "has_brief": bool(n.get("brief")), "updated_at": n.get("updated_at")} for n in _data()["notebooks"]]


def get(nb_id: str) -> dict[str, Any]:
    nb = next((n for n in _data()["notebooks"] if n["id"] == nb_id), None)
    if not nb:
        raise KeyError(nb_id)
    return _view(nb)


def save(body: dict[str, Any], nb_id: str | None = None) -> dict[str, Any]:
    with _lock:
        d = _data()
        now = productivity._now()
        keep = {k: v for k, v in body.items() if k in ("title", "question", "notes")}
        if nb_id:
            old = next((n for n in d["notebooks"] if n["id"] == nb_id), None)
            if not old:
                raise KeyError(nb_id)
            nb = rc.validate_notebook({**old, **keep, "updated_at": now})
            d["notebooks"] = [nb if n["id"] == nb_id else n for n in d["notebooks"]]
        else:
            if len(d["notebooks"]) >= rc.MAX_NOTEBOOKS:
                raise ValueError(f"You can keep up to {rc.MAX_NOTEBOOKS} notebooks.")
            nb = rc.validate_notebook({"pins": [], "brief": None, **keep, "id": f"n-{uuid.uuid4().hex[:10]}", "created_at": now, "updated_at": now})
            d["notebooks"].append(nb)
        productivity._save("notebooks.json", d)
        return _view(nb)


def delete(nb_id: str) -> bool:
    with _lock:
        d = _data()
        n = len(d["notebooks"])
        d["notebooks"] = [x for x in d["notebooks"] if x["id"] != nb_id]
        if len(d["notebooks"]) == n:
            return False
        productivity._save("notebooks.json", d)
        return True


def _update(nb_id: str, fn) -> dict[str, Any]:
    with _lock:
        d = _data()
        nb = next((n for n in d["notebooks"] if n["id"] == nb_id), None)
        if not nb:
            raise KeyError(nb_id)
        fn(nb)
        nb["updated_at"] = productivity._now()
        productivity._save("notebooks.json", d)
        return _view(nb)


def pin(nb_id: str, source: dict[str, Any]) -> dict[str, Any]:
    def f(nb):
        nb["pins"] = rc.add_pin(nb.get("pins", []), source)["pins"]
    return _update(nb_id, f)


def unpin(nb_id: str, index: int) -> dict[str, Any]:
    def f(nb):
        pins = nb.get("pins", [])
        if not 0 <= index < len(pins):
            raise ValueError("No such source.")
        nb["pins"] = pins[:index] + pins[index + 1:]
        if nb.get("brief"):                                   # numbering changed: the old brief is kept but marked stale
            nb["brief"]["stale"] = True
    return _update(nb_id, f)


def search(query: str) -> dict[str, Any]:
    """Candidates to pin, from the existing local search (each source behind its own permission; nothing new indexed)."""
    import semantic_search
    r = semantic_search.search(query, None, k=12)
    return {"allowed": r.get("allowed", True), "method": r.get("method"), "message": r.get("message"),
            "results": [{"kind": x["kind"], "ref": str(x.get("ref") or x.get("id")), "title": x.get("title") or "", "excerpt": x.get("preview") or ""}
                        for x in r.get("results", []) if x.get("kind") in rc.KINDS]}


async def draft(nb_id: str, model: str | None) -> dict[str, Any]:
    """The local model drafts a brief from the pinned sources only; the citation check is stored with it."""
    import study
    nb = get(nb_id)
    if not nb["pins"]:
        raise ValueError("Pin at least one source first.")
    if not (nb.get("question") or "").strip():
        raise ValueError("Write the question first.")
    try:
        text = (await study._text(rc.prompt(nb["question"], nb["pins"], nb.get("notes", "")), model)).strip()
    except study.StudyError as e:
        raise RuntimeError(str(e)) from e
    if not text:
        raise RuntimeError("The local model returned an empty brief. Try again.")
    brief = {"text": text[:6000], "at": productivity._now(), "check": rc.check(text, len(nb["pins"])), "stale": False, "sources": len(nb["pins"])}

    def f(x):
        x["brief"] = brief
    return _update(nb_id, f)
