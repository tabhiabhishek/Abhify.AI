"""10.0 dev.1: the command center's intent rules (approved plan 2.2, D4/D5). The reference; ported to
frontend/intent-core.js and Android intel/IntentCore.kt, all pinned by backend/tests/data/intent_cases.json.

Fixed rules only (the local model is used later, behind "Abhi's AI may suggest actions"). Nothing is sent anywhere.
classify(text, destinations) returns one of:
  {"intent": "open", "target": <destination id>}                      "open my calendar", "show transcripts", "calendar kholo"
  {"intent": "search", "query": str, "scope": "documents"|"notes"|"all"}  "find documents about RAG", "where did I note the wifi password"
  {"intent": "task", "request": str}                                   "start an AI task to summarise this week's news"
  {"intent": "project", "name": str}                                   "create a project called Thesis"
  {"intent": "study_plan", "topic": str, "days": int}                  "create a learning plan for MLOps for the next month"
or None (a normal chat message). Questions ("how do I open settings?") are never commands.
Open and search only read, so they may run at once (D4); the others are proposals the user confirms.
"""
from __future__ import annotations

import re
from typing import Any

MAX_LEN = 200                                   # longer messages are never commands
_PUNCT = re.compile(r"[\s.!?,;:]+$")
_POLITE = re.compile(r"^(?:(?:hey |hi |ok |okay )?abhi[, ]+)?(?:please |pls |kindly )?(?:can you |could you |would you |will you )?(?:please )?")
_QUESTION = re.compile(r"^(?:how|what|why|when|which|who|is|are|does|do|did|should|can i|could i|where (?:is|are|can|do))\b")
_OPEN = re.compile(r"^(?:open|show(?: me)?|go to|goto|take me to|launch|switch to|bring up)\s+(?:my |the |me )?(.+?)(?:\s+(?:page|screen|tab|section))?$")
_OPEN_HI = re.compile(r"^(?:mera |meri |mere )?(.+?)\s+(?:kholo|khol do|dikhao|dikha do|par jao|pe jao)$")
_SEARCH = re.compile(r"^(?:find|search(?: for)?|look for|look up)\s+(.+)$")
_WHERE = re.compile(r"^where did i (?:note|save|write|put|keep)\s+(.+)$")
_SCOPE = re.compile(r"^(?:(?:my |the )?(documents?|files?|pdfs?|notes?)\s+(?:about|on|for|with|mentioning)\s+)(.+)$")
_TASK = re.compile(r"^(?:start|run|create|make|begin)\s+(?:an? )?(?:new )?(?:ai )?task(?:\s+(?:to|that|for)\s+|\s*:\s*)(.+)$")
_PROJECT = re.compile(r"^(?:create|start|make|new|add)\s+(?:a |an )?(?:new )?project(?:\s+(?:called|named|for|:))?\s+(.+)$")
_PLAN = re.compile(r"^(?:create|make|build|give me|prepare)\s+(?:me )?(?:a |an )?(?:new )?(?:learning|study)\s+plan\s+(?:for|on|about|to learn)\s+(.+)$")
_SPAN = re.compile(r"^(.+?)\s+(?:for|over|in)\s+(?:the\s+)?(?:next\s+)?(a|one|two|three|four|six|\d{1,3})?\s*(day|days|week|weeks|month|months)$")
_NUM = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "six": 6}
_UNIT = {"day": 1, "days": 1, "week": 7, "weeks": 7, "month": 30, "months": 30}
PLAN_DAYS = 30                                   # a study plan without a span covers a month


def _norm(text: str) -> str:
    t = " ".join(str(text or "").lower().replace("’", "'").split())
    t = _PUNCT.sub("", t)
    return _POLITE.sub("", t, count=1).strip()


def _target(words: str, destinations: list[dict[str, Any]]) -> str | None:
    """The destination whose word, label or id equals [words] (after dropping my/the); the longest word wins."""
    w = re.sub(r"^(?:my|the|me)\s+", "", words.strip())
    best, size = None, 0
    for d in destinations:
        names = [str(d.get("id", "")).replace("_", " "), str(d.get("label", "")).lower(), *[str(x).lower() for x in d.get("words") or []]]
        for n in names:
            if n and n == w and len(n) > size:
                best, size = d["id"], len(n)
    return best


def _clean(s: str) -> str:
    return " ".join(s.strip().strip("\"'").split())


def classify(text: str, destinations: list[dict[str, Any]]) -> dict[str, Any] | None:
    raw = str(text or "")
    if not raw.strip() or len(raw) > MAX_LEN or "\n" in raw.strip():
        return None
    t = _norm(raw)
    if not t or _QUESTION.match(t):
        return None
    m = _OPEN.match(t) or _OPEN_HI.match(t)
    if m:
        target = _target(m.group(1), destinations)
        if target:
            return {"intent": "open", "target": target}
    m = _WHERE.match(t)
    if m:
        return {"intent": "search", "query": _clean(raw_case(raw, m.group(1))), "scope": "notes"}
    m = _SEARCH.match(t)
    if m:
        q = m.group(1)
        scope = "all"
        s = _SCOPE.match(q)
        if s:
            kind, q = s.group(1), s.group(2)
            scope = "notes" if kind.startswith("note") else "documents"
        q = _clean(raw_case(raw, q))
        return {"intent": "search", "query": q, "scope": scope} if q else None
    m = _TASK.match(t)
    if m and _clean(m.group(1)):
        return {"intent": "task", "request": _clean(raw_case(raw, m.group(1)))}
    m = _PROJECT.match(t)
    if m and _clean(m.group(1)):
        return {"intent": "project", "name": _clean(raw_case(raw, m.group(1)))}
    m = _PLAN.match(t)
    if m:
        topic, days = m.group(1), PLAN_DAYS
        s = _SPAN.match(topic)
        if s:
            n = s.group(2)
            count = int(n) if n and n.isdigit() else _NUM.get(n or "a", 1)
            topic, days = s.group(1), max(1, min(365, count * _UNIT[s.group(3)]))
        topic = _clean(raw_case(raw, topic))
        return {"intent": "study_plan", "topic": topic, "days": days} if topic else None
    return None


_GUIDE = re.compile(r"^(?:how (?:do|can|should) i|how to|where (?:is|are|do i find|can i find)|where's|what is|what's|what does)\b")


def guide_target(text: str, destinations: list[dict[str, Any]]) -> str | None:
    """For a question about using the app ("how do I add a goal?", "where is the calendar?"): the page it is about, so the
    answer can carry an Open button. The longest page word found as whole words wins; None when no page is named."""
    raw = str(text or "")
    if not raw.strip() or len(raw) > MAX_LEN:
        return None
    t = _norm(raw)
    if not _GUIDE.match(t):
        return None
    padded = f" {re.sub(r'[^a-z0-9& ]+', ' ', t)} "
    best, size = None, 0
    for d in destinations:
        for n in [str(d.get("label", "")).lower(), *[str(x).lower() for x in d.get("words") or []]]:
            n = " ".join(re.sub(r"[^a-z0-9& ]+", " ", n).split())
            if len(n) >= 4 and f" {n} " in padded and len(n) > size:
                best, size = d["id"], len(n)
            elif len(n) >= 4 and n.endswith("s") and f" {n[:-1]} " in padded and len(n) - 1 > size:   # "a goal" finds Goals
                best, size = d["id"], len(n) - 1
    return best


def raw_case(raw: str, lowered: str) -> str:
    """The user's own capitals for a name ("Thesis", not "thesis"): the same characters found in the original text."""
    i = raw.lower().rfind(lowered)
    return raw[i:i + len(lowered)] if i >= 0 else lowered
