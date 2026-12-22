"""memory_checks.py: 9.6 dev.3 memory intelligence for Windows (same rules as frontend/memory-checks.js and Android's
MemoryKit / MemoryReview; shared cases in tests/data/memory_checks_cases.json, run on all three platforms).

Everything here only SUGGESTS. Nothing is merged, replaced, deleted or saved without the user's choice:

* ``remember_block()``: "remember that ..." in chat is not saved silently when it looks sensitive, is already saved, or may
  contradict a saved memory. The reason is shown to the user instead.
* ``findings()``: possible contradictions, near-duplicates and (only when the user turned the setting on) memories never
  used in an answer for N days. "Keep both" is remembered by a stable key and not suggested again.
* ``why_useful()``: one short line per memory in the list.
* ``correction()`` / ``correction_note()`` / ``correction_offer()``: "no, I meant ..." is used by the answer at once, and
  Abhi *offers* to update a saved memory that still says the old thing. It never changes the memory itself.
"""
from __future__ import annotations

import re
from typing import Any, Callable

import textwords

DAY = 86_400_000

# --------------------------------------------------------------------------- words and near-duplicates (MemoryKit.similar)
_STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "i", "me", "my", "you", "your", "what", "how", "why", "it",
         "for", "on", "with", "this", "that", "be", "do", "does", "can", "should", "about", "please"}


def terms(s: str) -> set[str]:
    return {w for w in textwords.words((s or "").lower(), min_len=2, extra="+#") if w not in _STOP}


def _bare(s: str) -> str:
    return (s or "").lower().strip().rstrip(".।")


def similar(a: str, b: str) -> bool:
    """Near-duplicates: the same text, one contains the other, or >= 70% of words shared."""
    na, nb = _bare(a), _bare(b)
    if na == nb or (len(na) > 12 and na in nb) or (len(nb) > 12 and nb in na):
        return True
    ta, tb = terms(a), terms(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= 0.7


def duplicate_of(content: str, items: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((m for m in items if similar(content, m["content"])), None)


# --------------------------------------------------------------------------- contradictions (MemoryReview.slot)
def _norm(v: str) -> str:
    v = v.lower().strip().strip(".,;!\"'।")
    for p in ("a ", "an ", "the "):
        if v.startswith(p):
            v = v[len(p):]
    return v.strip()


_LEAD = re.compile(r"^(?:the user(?:'s)?|user(?:'s)?|i am|i'm|i|my|he|she|they)\s+", re.I)
_HI_TAIL = r"(?:\s+(?:hoon|hun|hu|hoo|hai|h|हूँ|हूं|हैं|है))?"
_PATTERNS: list[tuple[re.Pattern, Callable[[re.Match], tuple[str, str, str | None]]]] = [
    (re.compile(r"^(preferred|favou?rite|main|primary|current|target|dream|native) ([a-z][a-z ]{1,30}?)\s*(?:is|:|=|-)\s*(.+)$", re.I),
     lambda m: (f"{m[1].lower().replace('favourite', 'favorite')} {m[2].lower().strip()}", _norm(m[3]), None)),
    (re.compile(r"^(?:lives|live|living|is based|based) in (.+)$", re.I), lambda m: ("lives in", _norm(m[1]), None)),
    (re.compile(r"^(?:works|work|working) (?:at|for) (.+)$", re.I), lambda m: ("works at", _norm(m[1]), None)),
    (re.compile(r"^(?:is |am )?(?:works|work|working) as (.+)$", re.I), lambda m: ("works as", _norm(m[1]), None)),
    (re.compile(r"^name is (.+)$", re.I), lambda m: ("name", _norm(m[1]), None)),
    (re.compile(r"^uses (.+?) for (.+)$", re.I), lambda m: (f"uses for {_norm(m[2])}", _norm(m[1]), None)),
    # 9.6 dev.3: Hinglish and Hindi ("main Pune mein rehta hoon", "मैं पुणे में रहता हूँ", "mera naam Ravi hai", ...)
    (re.compile(r"^(?:main|mai|mein|मैं)\s+(.+?)\s+(?:mein|me|mai|में)\s+(?:rehta|rehti|rahta|rahti|रहता|रहती)" + _HI_TAIL + "$", re.I),
     lambda m: ("lives in", _norm(m[1]), None)),
    (re.compile(r"^(?:main|mai|mein|मैं)\s+(.+?)\s+(?:mein|me|mai|par|pe|में|पर)\s+(?:kaam|kam|naukri|काम|नौकरी)\s+(?:karta|karti|करता|करती)" + _HI_TAIL + "$", re.I),
     lambda m: ("works at", _norm(m[1]), None)),
    (re.compile(r"^(?:mera|meri|मेरा)\s+(?:naam|नाम)\s+(.+?)\s+(?:hai|h|है)$", re.I), lambda m: ("name", _norm(m[1]), None)),
    (re.compile(r"^(?:mera|meri|मेरा|मेरी)\s+(?:favourite|favorite|pasandida|pasandeeda|पसंदीदा)\s+(\S+)\s+(.+?)\s+(?:hai|h|है)$", re.I),
     lambda m: (f"favorite {m[1].lower()}", _norm(m[2]), None)),
    (re.compile(r"^(?:prefers|prefer|likes|like) (.+?)(?: (?:over|to|rather than|instead of) (.+))?$", re.I),
     lambda m: ("prefers", _norm(m[1]), _norm(m[2]) if m[2] else None)),
]


def slot(content: str) -> tuple[str, str, str | None] | None:
    """(key, value, against): "Preferred framework: Flask" -> ("preferred framework", "flask", None)."""
    c = _LEAD.sub("", (content or "").strip().rstrip(".।"), count=1).strip()
    for rx, f in _PATTERNS:
        m = rx.fullmatch(c)
        if m:
            return f(m)
    return None


def _deva(v: str) -> bool:
    return any("ऀ" <= ch <= "ॿ" for ch in v)


def contradicts(a: str, b: str, related: Callable[[str, str], bool] = lambda x, y: False) -> bool:
    """Same slot, different values. Bare preferences only when opposite ("A over B" / "B over A") or [related]."""
    x, y = slot(a), slot(b)
    if not x or not y or x[0] != y[0] or x[1] == y[1] or similar(x[1], y[1]):
        return False
    if _deva(x[1]) != _deva(y[1]):                    # "Pune" vs "पुणे": can't tell without transliteration, so never flagged
        return False
    if x[0] != "prefers":
        return True
    return x[1] == y[2] or y[1] == x[2] or related(x[1], y[1])


def conflict_with(content: str, items: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((m for m in items if contradicts(content, m["content"])), None)


# --------------------------------------------------------------------------- sensitive content (MemoryKit.sensitive)
def _luhn(s: str) -> bool:
    d = [int(c) for c in s if c.isdigit()]
    if not 13 <= len(d) <= 19:
        return False
    total, alt = 0, False
    for n in reversed(d):
        if alt:
            n *= 2
            if n > 9:
                n -= 9
        total += n
        alt = not alt
    return total % 10 == 0


def sensitive(text: str) -> list[str]:
    out = []
    if re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text):
        out.append("email address")
    if any(10 <= sum(c.isdigit() for c in m.group(1)) <= 13 and not _luhn(m.group(1))
           for m in re.finditer(r"(?<!\d)(\+?\d[\d\s-]{8,}\d)(?!\d)", text)):
        out.append("phone number")
    if any(_luhn(m.group(0)) for m in re.finditer(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", text)):
        out.append("card number")
    if re.search(r"(?<!\d)\d{4}\s?\d{4}\s?\d{4}(?!\d)", text):
        out.append("ID number (12 digits)")
    if re.search(r"\b[A-Z]{5}\d{4}[A-Z]\b", text):
        out.append("PAN number")
    if re.search(r"(?i)\b(password|passcode|pin|otp|cvv)\b", text):
        out.append("password or PIN")
    if re.search(r"(?i)\b(diagnos|medical|disease|medication|religion|caste|sexual|bank account|account number|ifsc)", text):
        out.append("health/financial/personal-category detail")
    return out


def remember_block(content: str, items: list[dict[str, Any]]) -> str | None:
    """Why "remember that ..." is NOT saved (shown to the user), or None to save it."""
    sens = sensitive(content)
    if sens:
        return f"Not saved to memory: it seems to contain a sensitive detail ({', '.join(sens)}). Add it in Memory yourself if you really want to."
    d = duplicate_of(content, items)
    if d:
        return f"Already in memory: \"{d['content'][:80]}\". Nothing new was saved."
    c = conflict_with(content, items)
    if c:
        return f"Not saved to memory: it may contradict \"{c['content'][:80]}\". Open Memory to keep both or replace it."
    return None


# --------------------------------------------------------------------------- review findings
def pair_key(kind: str, ids: list[Any]) -> str:
    return kind + ":" + "|".join(sorted(str(i) for i in ids))


def findings(items: list[dict[str, Any]], now: int, dismissed: set[str] | frozenset[str] = frozenset(),
             unused_days: int = 0) -> list[dict[str, Any]]:
    """What may need the user's attention: [{kind, ids, reason, key}], conflicts first. Items need id, content,
    created_at (ms), use_count and, optionally, last_used_at and expires_at. [unused_days] 0 = the unused check is off."""
    out: list[dict[str, Any]] = []
    ms = sorted(items, key=lambda m: -(m.get("updated_at") or m.get("created_at") or 0))
    for i, a in enumerate(ms):
        for b in ms[i + 1:]:
            if contradicts(a["content"], b["content"]):
                out.append({"kind": "conflict", "ids": [a["id"], b["id"]], "reason": f"Same topic ({slot(a['content'])[0]}), different answers."})
            elif similar(a["content"], b["content"]):
                out.append({"kind": "duplicate", "ids": [a["id"], b["id"]], "reason": "Almost the same text."})
    if unused_days > 0:
        for m in ms:
            gone = m.get("expires_at") is not None and m["expires_at"] < now
            if not gone and not m.get("use_count") and not m.get("last_used_at") and (m["created_at"] if m.get("created_at") is not None else now) < now - unused_days * DAY:
                out.append({"kind": "unused", "ids": [m["id"]], "reason": f"Never used in an answer in {unused_days}+ days. Keep it, or delete it if it no longer helps."})
    order = {"conflict": 0, "duplicate": 1, "unused": 2}
    out = [{**f, "key": pair_key(f["kind"], f["ids"])} for f in out]
    return sorted((f for f in out if f["key"] not in dismissed), key=lambda f: order[f["kind"]])


# --------------------------------------------------------------------------- why it's useful
_CATEGORY_WHY = {
    "preference": "Shapes how Abhi answers you.", "preferences": "Shapes how Abhi answers you.",
    "goal": "Keeps answers aimed at your goals.", "learning goals": "Keeps answers aimed at your goals.",
    "career goals": "Keeps answers aimed at your goals.",
    "weak_topic": "Lets Abhi spend more time on topics you find hard.",
    "fact": "Saves you repeating it.", "personal facts": "Saves you repeating it.",
    "professional profile": "Helps with job, interview and CV answers.",
    "technical skills": "Lets Abhi match explanations to what you already know.",
    "active projects": "Gives answers about your projects the right background.",
    "corrections": "Stops Abhi repeating a mistake you corrected.",
}


def why_useful(m: dict[str, Any], now: int) -> str:
    """One line for the memory list: the user's own purpose first, then how it was used, then what it is for."""
    if (m.get("purpose") or "").strip():
        return "Why: " + m["purpose"].strip()
    n = int(m.get("use_count") or 0)
    if n:
        return f"Helped {n} answer{'s' if n != 1 else ''}."
    return _CATEGORY_WHY.get(str(m.get("category") or "").lower(), "Not used in an answer yet.")


# --------------------------------------------------------------------------- in-chat corrections
_CORRECTION = [
    # "no, I mean X" / "sorry, I meant X" / "actually I meant X" / "what I meant was X" / "correction: X"
    re.compile(r"^\s*(?:(?:no|nope|nah|sorry|oops)[\s,.!]+(?:actually[\s,]+)?(?:i\s+meant|i\s+mean)"
               r"|(?:actually[\s,]+)?i\s+meant|what\s+i\s+meant\s+(?:was|is)|correction\s*:)\s+(.+)$", re.I | re.S),
    # "nahi, mera matlab X tha" / "mera matlab X tha" (a bare "matlab" is just "meaning": "iska matlab kya hai")
    re.compile(r"^\s*(?:(?:nahi|nahin|nai|na)[\s,.!]+(?:mera\s+)?|mera\s+)matlab\s+(.+?)(?:\s+(?:tha|thi|hai|h))?\s*[.!?]*$", re.I | re.S),
    re.compile(r"^\s*(?:(?:नहीं|ना)[\s,.!।]+(?:मेरा\s+)?|मेरा\s+)मतलब\s+(.+?)(?:\s+(?:था|थी|है))?\s*[.!?।]*$", re.S),
]
CORRECTION_NOTE = ("The user is correcting something said earlier in this chat. Use the corrected version from now on, say "
                   "briefly that you've taken it into account, and don't repeat the earlier mistake.")


def correction(text: str) -> str | None:
    """The corrected part of "no, I meant X" / "mera matlab X tha" / "मेरा मतलब X था"; None for anything else."""
    for rx in _CORRECTION:
        m = rx.match(text or "")
        if m and len(m.group(1).strip()) >= 2:
            return m.group(1).strip().rstrip(".!?।").strip()
    return None


def correction_note(text: str) -> str | None:
    return CORRECTION_NOTE if correction(text) else None


def correction_offer(text: str, previous_user: str, items: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A saved memory that may still hold what the user just corrected: it contradicts the correction, or it shares a word
    with the earlier message that the correction does not (the old detail). None when nothing matches."""
    fixed = correction(text)
    if not fixed:
        return None
    for m in items:
        if contradicts(fixed, m["content"]):
            return m
    old = terms(previous_user or "") - terms(fixed)
    new = terms(fixed)
    for m in items:
        mt = terms(m["content"])
        if mt and len(old & mt) / len(mt) >= 0.5 and not new <= mt:     # mostly about the old detail, without the new one
            return m
    return None


def offer_note(m: dict[str, Any]) -> str:
    return (f"You corrected something that your memory still has: \"{m['content'][:80]}\". "
            "Edit it in Memory, or say \"remember that …\" with the right version. Nothing was changed.")
