"""10.3 P1: Personal Vocabulary, the shared rules (the reference; ported to frontend/vocab-core.js and Android
voice/VocabCore.kt, all pinned by backend/tests/data/vocab_cases.json).

An entry is a word or phrase the speech recognizer often gets wrong: {"term": "PyTorch", "sounds_like": ["pie torch"],
"lang": "en" | "hi" | "hinglish"}. The list stays on the device that holds it (never synced, never sent anywhere).

It is used in two honest ways, and the app says which one happened:
- as a HINT to recognizers that accept one (Whisper "hotwords"/prompt on Windows, Android biasing strings): hint_terms();
- as a CORRECTION after recognition (every engine): correct(). Only whole words that equal a "sounds like" phrase of
  exactly one entry are replaced; a phrase claimed by two entries, or that is itself another entry's term, is left alone
  and reported as skipped; a term written in other capitals is re-capitalised. Every change is listed, with the text as
  heard kept, so nothing is replaced silently. Common words can't be a "sounds like" phrase (they would change meaning).
"""
from __future__ import annotations

import unicodedata
from typing import Any

MAX_ENTRIES = 200
MAX_TEXT = 60                 # a term or a "sounds like" phrase
MAX_SOUNDS = 5
MAX_WORDS = 6                 # words in one phrase
LANGS = ("en", "hi", "hinglish")
HINT_LIMIT = 30               # terms given to a recognizer as a hint (Whisper's prompt budget is small)

# A "sounds like" phrase made only of these would change ordinary sentences: refused when the entry is saved.
COMMON = frozenset("""
a an the and or but if so to of in on at by for with from up down out over into is am are was were be been being do does
did have has had i me my mine you your he she it its we us our they them their this that these those what which who whom
whose when where why how not no yes ok okay please thanks thank hi hello hey open close show find search play stop start
go get make take call send note notes task tasks one two three four five six seven eight nine ten all any some more most
very just only also then there here now today tomorrow yesterday time new old good bad
hai hain tha thi the ho hoga kya kyun kaise kab kahan kaun ka ki ke ko se me mein main mera meri mere tum aap hum yeh ye
woh wo vo aur ya par pe na nahi nahin haan ji abhi bas kuch sab ek do teen karo kar kare raha rahi
है हैं था थी का की के को से में मैं मेरा मेरी तुम आप हम यह वह और या पर नहीं हाँ जी अभी कुछ सब एक दो
""".split())


def _squash(s: Any) -> str:
    return " ".join(str(s or "").split())


def _word_char(ch: str) -> bool:
    """Letters, marks (Devanagari vowel signs) and digits make words; everything else separates them."""
    return unicodedata.category(ch)[0] in "LMN"


def segments(text: str) -> list[tuple[str, bool]]:
    """The text as alternating runs: (run, is_word)."""
    out: list[tuple[str, bool]] = []
    for ch in str(text or ""):
        w = _word_char(ch)
        if out and out[-1][1] == w:
            out[-1] = (out[-1][0] + ch, w)
        else:
            out.append((ch, w))
    return out


def words(text: str) -> list[str]:
    return [s.lower() for s, w in segments(text) if w]


def validate(entry: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """A cleaned entry, or None and a short reason the user can act on."""
    term = _squash(entry.get("term"))[:MAX_TEXT]
    if not words(term):
        return None, "Type the word or phrase as it should be written."
    raw = entry.get("sounds_like") or []
    if isinstance(raw, str):
        raw = raw.split(",")
    sounds: list[str] = []
    for s in raw:
        s = _squash(s)[:MAX_TEXT]
        w = words(s)
        if not w:
            continue
        if len(w) > MAX_WORDS:
            return None, f'"{s}" is too long: use at most {MAX_WORDS} words.'
        if w == words(term):
            continue                                              # the term itself: re-capitalised anyway
        if all(x in COMMON for x in w):
            return None, f'"{s}" is a common word, so correcting it could change what you meant.'
        if " ".join(w) not in [" ".join(words(x)) for x in sounds]:
            sounds.append(s)
    lang = entry.get("lang") if entry.get("lang") in LANGS else "en"
    return {"term": term, "sounds_like": sounds[:MAX_SOUNDS], "lang": lang}, None


def clean_list(entries: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Valid entries only, one per term (the first wins), at most MAX_ENTRIES."""
    out, seen = [], set()
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        c, _ = validate(e)
        key = " ".join(words(c["term"])) if c else None
        if c and key not in seen:
            seen.add(key)
            out.append(c)
        if len(out) >= MAX_ENTRIES:
            break
    return out


def hint_terms(entries: list[dict[str, Any]] | None, limit: int = HINT_LIMIT) -> list[str]:
    """The terms to give a recognizer as a hint, in the user's order."""
    return [e["term"] for e in clean_list(entries)][:limit]


def _tables(entries: list[dict[str, Any]]) -> tuple[dict[tuple, set[str]], dict[tuple, str]]:
    sounds: dict[tuple, set[str]] = {}
    terms: dict[tuple, str] = {}
    for e in entries:
        terms.setdefault(tuple(words(e["term"])), e["term"])
        for s in e["sounds_like"]:
            sounds.setdefault(tuple(words(s)), set()).add(e["term"])
    return sounds, terms


def correct(text: str, entries: list[dict[str, Any]] | None) -> dict[str, Any]:
    """{"text": corrected, "heard": the text as recognized, "changes": [{"from", "to", "kind": "sounds_like"|"case"}],
    "skipped": [{"from", "options": [terms]}]}. Phrases match whole words separated only by spaces; longest first."""
    heard = str(text or "")
    es = clean_list(entries)
    result: dict[str, Any] = {"text": heard, "heard": heard, "changes": [], "skipped": []}
    if not es or not heard.strip():
        return result
    sounds, terms = _tables(es)
    longest = max([len(k) for k in sounds] + [len(k) for k in terms] + [1])
    segs = segments(heard)
    widx = [i for i, (_, w) in enumerate(segs) if w]
    out: list[str] = []
    pos = 0                                                       # next segment to copy
    i = 0
    while i < len(widx):
        hit = None
        for n in range(min(longest, len(widx) - i), 0, -1):
            span = widx[i:i + n]
            if any(not segs[k][0].isspace() for a, b in zip(span, span[1:]) for k in range(a + 1, b)):
                continue                                          # only spaces may separate a phrase's words
            key = tuple(segs[k][0].lower() for k in span)
            if key in sounds or key in terms:
                hit = (n, span, key)
                break
        if not hit:
            i += 1
            continue
        n, span, key = hit
        said = "".join(s for s, _ in segs[span[0]:span[-1] + 1])
        options = set(sounds.get(key, set()))
        if key in terms:
            options.add(terms[key])
        if len(options) > 1:
            result["skipped"].append({"from": said, "options": sorted(options, key=str.lower)})
        else:
            to = next(iter(options))
            if said != to:
                out.append("".join(s for s, _ in segs[pos:span[0]]))
                out.append(to)
                pos = span[-1] + 1
                result["changes"].append({"from": said, "to": to, "kind": "case" if key in terms else "sounds_like"})
        i += n
    out.append("".join(s for s, _ in segs[pos:]))
    result["text"] = "".join(out)
    return result


def explain(result: dict[str, Any]) -> str | None:
    """One line for the screen: what was changed after recognition, or what was left alone."""
    parts = [f'"{c["from"]}" → "{c["to"]}"' for c in result.get("changes") or []]
    skips = [f'"{s["from"]}" (could be {" or ".join(s["options"])})' for s in result.get("skipped") or []]
    if not parts and not skips:
        return None
    line = ("Corrected after recognition with your vocabulary: " + ", ".join(parts) + ".") if parts else ""
    if skips:
        line += (" " if line else "") + "Left as heard: " + ", ".join(skips) + "."
    return line
