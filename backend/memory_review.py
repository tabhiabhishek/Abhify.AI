"""memory_review.py: 7.3.3 personal memory management rules (pure; shared cases in tests/data/memory_review_cases.json,
same rules as frontend/memory-core.js for the Web app; Android has its own MemoryReview.kt with the same weekly logic).

* ``review()``: the weekly "What Abhi learned about me" card: due at most once in 7 days and only when there is something to
  show (new this week, expiring within 14 days, expired, unused for 90 days, duplicates). Nothing is changed by it.
* ``retention()``: the user's choice: unchanged / keep forever / keep N days. Nothing expires unless the user sets it, and an
  expired memory is only left out of answers (never deleted automatically).
* ``is_remember_request()``: memories are created only when the user explicitly asks ("remember that…").
"""
from __future__ import annotations

import re
from typing import Any

DAY = 86_400_000
_PUNCT = re.compile(r"[^\w\s]")
_REMEMBER = re.compile(
    r"^\s*(?:please\s+)?(?:remember(?:\s+that)?\b|don'?t\s+forget\b|note\s+(?:that|down)\b|keep\s+in\s+mind\b|save\s+(?:this|that)\b)", re.I)


def norm(text: str) -> str:
    return " ".join(_PUNCT.sub(" ", (text or "").lower()).split())


def is_remember_request(text: str) -> bool:
    """True only for an explicit request to remember ("What do you remember about me?" is a question, not a request)."""
    return bool(_REMEMBER.search(text or ""))


def retention(current: int | None, days: int | None, now: int) -> int | None:
    if days is None:
        return current
    if days <= 0:
        return None
    return now + days * DAY


def expired(m: dict[str, Any], now: int) -> bool:
    e = m.get("expires_at")
    return e is not None and e < now


def review(memories: list[dict[str, Any]], last_closed: int, now: int, stale_days: int = 90) -> dict[str, Any]:
    since = max(last_closed or 0, now - 7 * DAY)
    learned = [m["id"] for m in sorted(memories, key=lambda m: -m["created_at"]) if m["created_at"] >= since]
    expiring = [m["id"] for m in memories if m.get("expires_at") is not None and now <= m["expires_at"] <= now + 14 * DAY]
    gone = [m["id"] for m in memories if expired(m, now)]
    stale = [m["id"] for m in memories if not expired(m, now) and (m.get("last_used_at") or m["updated_at"]) < now - stale_days * DAY]
    groups: dict[str, list[int]] = {}
    for m in sorted(memories, key=lambda m: m["id"]):
        groups.setdefault(norm(m["content"]), []).append(m["id"])
    duplicates = [ids for ids in groups.values() if len(ids) > 1]
    something = bool(learned or expiring or gone or stale or duplicates)
    return {"due": (now - (last_closed or 0)) >= 7 * DAY and something, "learned": learned, "expiring": expiring,
            "expired": gone, "stale": stale, "duplicates": duplicates}
