"""research_core.py: 7.7 Knowledge & Research Intelligence rules (pure). Same rules as frontend/research-core.js (Web) and
Android workspace/ResearchCore.kt; shared cases in tests/data/research_cases.json.

Research notebooks: a question, pinned sources from your own material (documents, memories, lessons, STAR stories, chats,
projects, notes), your notes, and a short brief drafted by the LOCAL model from the pinned sources only.
- Sources are numbered S1..Sn in pin order. The brief must cite them as [S1] or [S1, S3].
- check(): every sentence that makes a claim (4+ words) needs a citation; a citation to a source that doesn't exist is
  invalid. Nothing is rewritten: the app shows what is uncited or invalid.
- freshness(): how old a source is, in words (never guessed: no date means "date unknown").
Days are epoch days, as in hub_core.
"""
from __future__ import annotations

import re
from typing import Any

import hub_core as hc

KINDS = ("document", "memory", "lesson", "story", "conversation", "project", "note", "transcript", "video_scene", "image_text")   # 9.9 dev.4
KIND_TEXT = {"document": "document", "memory": "memory", "lesson": "lesson", "story": "STAR story", "conversation": "chat",
             "project": "project", "note": "note", "transcript": "transcript", "video_scene": "video scene", "image_text": "image text"}
MAX_PINS, MAX_EXCERPT, MAX_NOTES, MAX_NOTEBOOKS = 30, 1200, 10000, 100
CLAIM_WORDS = 4
CITE = re.compile(r"\[S(\d{1,3}(?:\s*,\s*S?\d{1,3})*)\]")
SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def _squash(s: Any) -> str:
    return " ".join(str(s or "").split())


def validate_pin(p: dict[str, Any]) -> dict[str, Any]:
    kind = str(p.get("kind") or "")
    if kind not in KINDS:
        raise ValueError("Unknown source type.")
    ref = _squash(p.get("ref"))[:200]
    if not ref:
        raise ValueError("A source needs a reference.")
    day = p.get("day")
    return {"kind": kind, "ref": ref, "title": _squash(p.get("title"))[:160] or KIND_TEXT[kind],
            "excerpt": str(p.get("excerpt") or "").strip()[:MAX_EXCERPT], "day": int(day) if isinstance(day, (int, float)) and not isinstance(day, bool) else None}


def add_pin(pins: list[dict], pin: dict[str, Any]) -> dict[str, Any]:
    """Adds a source once (same kind and ref = the same source). Returns {pins, added}."""
    p = validate_pin(pin)
    if any(x["kind"] == p["kind"] and x["ref"] == p["ref"] for x in pins):
        return {"pins": list(pins), "added": False}
    if len(pins) >= MAX_PINS:
        raise ValueError(f"A notebook holds up to {MAX_PINS} sources.")
    return {"pins": [*pins, p], "added": True}


def validate_notebook(nb: dict[str, Any]) -> dict[str, Any]:
    title = _squash(nb.get("title"))
    if not title:
        raise ValueError("Give the notebook a title.")
    pins = nb.get("pins") or []
    if len(pins) > MAX_PINS:
        raise ValueError(f"A notebook holds up to {MAX_PINS} sources.")
    return {**nb, "title": title[:120], "question": str(nb.get("question") or "").strip()[:500],
            "notes": str(nb.get("notes") or "")[:MAX_NOTES], "pins": [validate_pin(p) for p in pins]}


def freshness(day: int | None, today: int) -> str:
    if day is None:
        return "date unknown"
    n = today - int(day)
    if n <= 0:
        return "today"
    if n == 1:
        return "yesterday"
    if n < 14:
        return f"{n} days ago"
    if n < 60:
        return f"{n // 7} weeks ago"
    if n < 365:
        return f"{n // 30} months ago"
    return "over a year ago"


def prompt(question: str, pins: list[dict], notes: str = "") -> str:
    """The exact text sent to the LOCAL model (identical on every platform)."""
    lines = ["Answer the question using ONLY the numbered sources below. After every sentence that uses a source, cite it "
             "with its number in square brackets, like [S1] or [S1, S2]. If the sources don't answer the question, say so "
             "plainly. Do not use outside knowledge. Keep it under 250 words.", "", f"Question: {_squash(question)}", "", "Sources:"]
    for i, p in enumerate(pins, 1):
        lines.append(f"[S{i}] ({KIND_TEXT.get(p['kind'], p['kind'])}) {p['title']}: {_squash(p.get('excerpt'))}")
    if _squash(notes):
        lines += ["", "My notes (not a source, don't cite):", str(notes).strip()[:2000]]
    return "\n".join(lines)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SPLIT.split(str(text or "")) if s.strip()]


def check(text: str, n_sources: int) -> dict[str, Any]:
    """Which sources the brief cites, citations to sources that don't exist, and claim sentences without a citation."""
    cited: set[int] = set()
    invalid: set[int] = set()
    uncited: list[int] = []
    claims = 0
    for i, s in enumerate(sentences(text)):
        nums = [int(x) for m in CITE.finditer(s) for x in re.findall(r"\d+", m.group(1))]
        words = len(CITE.sub(" ", s).split())
        for n in nums:
            (cited if 1 <= n <= n_sources else invalid).add(n)
        if words >= CLAIM_WORDS:
            claims += 1
            if not any(1 <= n <= n_sources for n in nums):
                uncited.append(i)
    return {"cited": sorted(cited), "invalid": sorted(invalid), "uncited": uncited, "claims": claims,
            "coverage": hc.pct(claims - len(uncited), claims) if claims else 100,
            "unused": [n for n in range(1, n_sources + 1) if n not in cited],
            "ok": not invalid and not uncited and claims > 0}
