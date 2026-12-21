"""9.6 (B3): one word splitter for keyword matching that keeps Hindi words whole.

Devanagari vowel signs and virama (ा ि ु े ् …) are Unicode *marks*, not letters, so `\\w`, `[a-z0-9]` and
`[^\\W_]` cut "समझना" into pieces or drop it. Here a word is a run of letters (L*), marks (M*) and digits (N*),
plus any `extra` characters (e.g. "+#.-" for "c++", "c#", "node.js").
"""
from __future__ import annotations

import unicodedata


def words(text: str, min_len: int = 2, extra: str = "") -> list[str]:
    """Words of `text` in order (not lowercased), at least `min_len` characters long."""
    out: list[str] = []
    cur: list[str] = []
    for ch in text:
        if unicodedata.category(ch)[0] in "LMN" or ch in extra:
            cur.append(ch)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return [w for w in out if len(w) >= min_len]
