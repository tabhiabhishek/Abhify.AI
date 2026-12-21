"""9.6 dev.2 unified personal context (Windows), the same rules as Android's chat/PersonalContext.kt.

What this computer already knows about the user, added to the *local* prompt only when it is relevant to the question:
  - Home's goals, today's agenda, habits, study and focus lines (hub_core.sections), when the question is about them;
  - the best-matching question and answer from the user's **other chats** (owner decision D2: on by default, with a switch).
(Windows has no saved chat summaries, so that Android source has no counterpart here.)
Ranking: relevance x recency x reliability (the user's own words count fully, a model's answer at 0.6). One budget for
the whole step. Each part used is listed under the answer. Online paths (stream_cloud) never call this, and the text is
added to PERSONAL_TURN so a model-written web query can't repeat it.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any

import textwords

PREF_EARLIER_CHATS = "earlier_chats_context"
TIME_CAP_S = 0.6
MAX_BUDGET = 1200
HEADER = "[Personal context from this computer: use it only if it helps answer this question]"

_STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "was", "were", "what", "how", "why", "when", "for", "on",
         "with", "my", "me", "i", "it", "this", "that", "you", "your", "do", "does", "did", "can", "about", "tell", "please", "kya",
         "hai", "ka", "ki", "ke", "ko", "se", "mein", "aur", "tha", "thi", "क्या", "है", "का", "की", "के", "को", "से", "में", "और"}


def terms(text: str) -> set[str]:
    """Words of 3+ letters (Devanagari marks included, 9.6 B2/B3), without common question words."""
    return {w for w in textwords.words((text or "").lower(), min_len=3) if w not in _STOP}


# ---------------------------------------------------------------- Home topics
_B, _E = r"(?<![^\W\d_])(?<![ऀ-ॿ])", r"(?![ऀ-ॿ])(?![^\W\d_])"
_PERSONAL = re.compile(_B + r"(my|mine|i|i'm|i've|am i|do i|have i|mera|meri|mere|mujhe|maine|मेरा|मेरी|मेरे|मुझे|मैंने)" + _E, re.I)
_TOPICS = {
    "agenda": re.compile(_B + r"(agenda|schedule|calendar|meetings?|appointments?|events? today|plans? (for )?today|आज का (प्लान|शेड्यूल))" + _E, re.I),
    "goals": re.compile(_B + r"(goals?|targets?|milestones?|lakshya|लक्ष्य)" + _E, re.I),
    "habits": re.compile(_B + r"(habits?|streaks?|routines?|aadat|आदतें|आदत)" + _E, re.I),
    "study": re.compile(_B + r"(study|studies|studying|courses?|lessons?|syllabus|padhai|पढ़ाई)" + _E, re.I),
    "focus": re.compile(_B + r"(focus (time|sessions?|minutes)|pomodoros?)" + _E, re.I),
}
_ALWAYS_PERSONAL = {"agenda", "focus"}


def topics(question: str) -> set[str]:
    """The Home sections this question is about: a topic word, plus "my/I/mera..." unless the topic is always personal."""
    personal = bool(_PERSONAL.search(question or ""))
    return {k for k, rx in _TOPICS.items() if rx.search(question or "") and (personal or k in _ALWAYS_PERSONAL)}


def hub_parts(sections: list[dict[str, Any]], wanted: set[str]) -> list[tuple[str, str]]:
    return [(f"your {s['title'].lower()} (Home, on this computer)", "\n".join("- " + i["text"] for i in s["items"]))
            for s in sections if s.get("id") in wanted and s.get("items")]


# ---------------------------------------------------------------- other chats
_NOT_AN_ANSWER = ("Sorry, I couldn't produce an answer.",)
_REMEMBER = re.compile(r"^\s*(please\s+)?remember( that)?\b", re.I)


def age(ms: int) -> str:
    d = ms // 86_400_000
    return "just now" if ms < 3_600_000 else "today" if d < 1 else "yesterday" if d == 1 else f"{d} days ago" if d < 30 else \
        f"{d // 30} month{'s' if d >= 60 else ''} ago"


def rank_chats(question: str, hits: list[dict[str, Any]], now: int, limit: int = 2) -> list[dict[str, Any]]:
    """hits: {conversation_id, title, at (ms), question, answer}. Same rules as Android: at least two shared words (or the
    only word of a one-word question); "remember that ..." turns never (a memory deleted later must not come back through
    the old chat); at most one Q&A per chat."""
    q = terms(question)
    if not q:
        return []
    floor = min(2, len(q))
    ranked = []
    for h in hits:
        if not (h.get("question") or "").strip() or not (h.get("answer") or "").strip() or h["answer"].strip() in _NOT_AN_ANSWER:
            continue
        if _REMEMBER.match(h["question"]):
            continue
        tq = terms(h["question"])
        in_q, in_a = len(tq & q), len((terms(h["answer"]) - tq) & q)
        if in_q + in_a < floor:
            continue
        days = max(0, now - h["at"]) / 86_400_000
        ranked.append({**h, "score": (in_q + 0.6 * in_a) / len(q) / (1 + days / 30)})
    ranked.sort(key=lambda r: -r["score"])
    out, seen = [], set()
    for r in ranked:
        if r["conversation_id"] in seen:
            continue
        seen.add(r["conversation_id"]); out.append(r)
        if len(out) >= limit:
            break
    return out


def chat_part(r: dict[str, Any], now: int) -> tuple[str, str]:
    one = lambda s, n: " ".join(s.split())[:n]
    return (f"earlier chat \"{r['title'][:40]}\" ({age(now - r['at'])})",
            f"The user asked: {one(r['question'], 200)}\nThe answer then: {one(r['answer'], 360)}")


# ---------------------------------------------------------------- one budget
def assemble(hub: list[tuple[str, str]], chats: list[tuple[str, str]], budget: int = MAX_BUDGET, cap: int = 480) -> dict[str, Any]:
    """Everything in one budget, in priority order (asked-about Home sections, then other chats)."""
    b = min(budget, MAX_BUDGET)
    out, used = [], []
    size = 0
    for label, text in hub + chats:
        room = min(cap, b - size - len(label) - 8)
        if room <= 40:
            break
        body = text if len(text) <= room else text[:room].rsplit("\n", 1)[0] + "…"
        out.append(f"[{label}]\n{body}"); used.append(label); size += len(label) + len(body) + 6
    if not out:
        return {"text": "", "labels": []}
    return {"text": "\n\n" + HEADER + "\n\n" + "\n\n".join(out), "labels": ["Earlier chat: " + l[len("earlier chat "):] if l.startswith("earlier chat ")
                                                                           else "Home: " + l.split(" (Home")[0].removeprefix("your ") for l in used]}


# ---------------------------------------------------------------- reading this computer's stores (read-only)
def _ms(sqlite_utc: str | None) -> int:
    try:
        return int(datetime.strptime(sqlite_utc or "", "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() * 1000)
    except ValueError:
        return 0


def earlier_chat_hits(words: set[str], exclude_cid: str, limit: int = 60) -> list[dict[str, Any]]:
    """Q&A pairs from other chats that contain any of [words] (newest first, bounded)."""
    import database as db
    w = sorted(words, key=len, reverse=True)[:6]
    if not w:
        return []
    likes = ["%" + x.replace("%", "").replace("_", "") + "%" for x in w]
    with db.connect() as c:
        rows = c.execute("SELECT m.id, m.conversation_id, m.role, m.content, m.created_at, c.title FROM messages m JOIN conversations c ON c.id = "
                         "m.conversation_id WHERE m.conversation_id <> ? AND (" + " OR ".join("lower(m.content) LIKE ?" for _ in likes) +
                         ") ORDER BY m.id DESC LIMIT ?", (exclude_cid, *likes, limit)).fetchall()
        out = []
        for r in rows[:16]:
            if r["role"] == "user":
                n = c.execute("SELECT role, content FROM messages WHERE conversation_id = ? AND id > ? ORDER BY id LIMIT 1",
                              (r["conversation_id"], r["id"])).fetchone()
                pair = (r["content"], n["content"]) if n and n["role"] == "assistant" else None
            else:
                p = c.execute("SELECT role, content FROM messages WHERE conversation_id = ? AND id < ? ORDER BY id DESC LIMIT 1",
                              (r["conversation_id"], r["id"])).fetchone()
                pair = (p["content"], r["content"]) if p and p["role"] == "user" else None
            if pair:
                out.append({"conversation_id": r["conversation_id"], "title": r["title"], "at": _ms(r["created_at"]),
                            "question": pair[0], "answer": pair[1]})
    seen, uniq = set(), []
    for h in out:
        k = (h["conversation_id"], h["question"])
        if k not in seen:
            seen.add(k); uniq.append(h)
    return uniq


def gather(message: str, rq: str, cid: str, prefs: dict[str, Any], allow_records: bool) -> dict[str, Any]:
    """The step itself (blocking; the caller runs it in a thread with TIME_CAP_S). Never raises."""
    try:
        wanted = topics(message) if allow_records else set()
        hub = []
        if wanted:
            import hub as hub_mod
            import hub_core
            hub = hub_parts(hub_core.sections(hub_mod.inputs()), wanted)
        chats = []
        if prefs.get(PREF_EARLIER_CHATS, True) is not False:
            now = int(time.time() * 1000)
            chats = [chat_part(r, now) for r in rank_chats(rq, earlier_chat_hits(terms(rq), cid), now)]
        return assemble(hub, chats)
    except Exception:                                   # noqa: BLE001 — personal context is optional, never breaks a chat
        return {"text": "", "labels": []}
