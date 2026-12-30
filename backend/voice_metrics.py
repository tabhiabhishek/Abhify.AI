"""10.3 P4: speech-recognition accuracy metrics (the reference; pure, no dependencies). Pinned by
backend/tests/data/voice_metrics_cases.json so JS/Kotlin ports can reproduce the same numbers later.

Scoring normalization (applied to the reference AND the recognizer's text before counting words/characters):
  1. Unicode NFC (Devanagari letters + vowel signs composed the same way on both sides); zero-width joiner/non-joiner
     and other format characters (category Cf, e.g. U+200C/U+200D, BOM) are dropped.
  2. Lowercase (str.lower; Devanagari has no case and is unchanged).
  3. Apostrophes ’ ‘ ʼ ` ´ ′ become ' ; the hyphens U+2010/U+2011 become - .
  4. Word characters are Unicode letters, marks and numbers (categories L*, M*, N*), so Devanagari vowel signs
     (matras, virama, anusvara: category M) stay inside their word.
  5. An apostrophe between two word characters stays in the word ("don't", "abhi's"); anywhere else it is removed.
  6. A hyphen between two word characters is turned into a space ("scikit-learn" -> "scikit learn"): speech has no
     hyphen and recognizers write "scikit-learn" / "scikit learn" interchangeably, so a spelling convention is not
     counted as two errors. Elsewhere it is removed.
  7. "." "," ":" between two digits stay ("3.5", "10:30", "1,000"): numbers are left as written; "five" and "5" are
     different words (no number normalization, it would hide real errors and is language-specific).
  8. The Devanagari danda । and double danda ॥ are removed like any punctuation (danda=True, the default); with
     danda=False each danda is kept as its own token.
  9. Every other character (punctuation, symbols such as & + @ #, quotes, brackets) becomes a space; spaces collapse.

WER = (S + D + I) / N over words, CER the same over characters (Unicode code points of the normalized text, single
spaces included). S/D/I come from one minimum-edit alignment; when several alignments have the same cost, the backtrace
(from the end) prefers match/substitution, then deletion, then insertion, so the split is deterministic across ports.
An empty reference gives 0.0 when the hypothesis is empty too, else 1.0 (every hypothesis word is an insertion).
"""
from __future__ import annotations

import unicodedata
from typing import Any, Iterable, Sequence

APOSTROPHES = "\u2019\u2018\u02bc`\u00b4\u2032"
HYPHENS = "\u2010\u2011"
DANDAS = "\u0964\u0965"
NUM_JOINERS = ".,:"


def _word(ch: str) -> bool:
    return bool(ch) and unicodedata.category(ch)[0] in "LMN"


def _digit(ch: str) -> bool:
    return bool(ch) and unicodedata.category(ch) == "Nd"


def normalize(text: Any, danda: bool = True) -> str:
    """The text as it is scored (see the module doc for the rules). Pure."""
    s = unicodedata.normalize("NFC", str(text or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Cf").lower()
    for a in APOSTROPHES:
        s = s.replace(a, "'")
    for h in HYPHENS:
        s = s.replace(h, "-")
    out: list[str] = []
    n = len(s)
    for i, ch in enumerate(s):
        prev = s[i - 1] if i > 0 else ""
        nxt = s[i + 1] if i + 1 < n else ""
        if _word(ch):
            out.append(ch)
        elif ch == "'" and _word(prev) and _word(nxt):
            out.append(ch)
        elif ch in NUM_JOINERS and _digit(prev) and _digit(nxt):
            out.append(ch)
        elif ch in DANDAS and not danda:
            out.append(f" {ch} ")
        else:
            out.append(" ")                          # hyphens, punctuation, symbols, whitespace
    return " ".join("".join(out).split())


def words(text: Any, danda: bool = True) -> list[str]:
    return normalize(text, danda).split()


def align(ref: Sequence[str], hyp: Sequence[str]) -> dict[str, int]:
    """Minimum edit alignment counts {"hits", "subs", "ins", "dels"} (Levenshtein, deterministic tie-break)."""
    r, h = len(ref), len(hyp)
    d = [[0] * (h + 1) for _ in range(r + 1)]
    for i in range(r + 1):
        d[i][0] = i
    for j in range(h + 1):
        d[0][j] = j
    for i in range(1, r + 1):
        for j in range(1, h + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            d[i][j] = min(d[i - 1][j - 1] + cost, d[i - 1][j] + 1, d[i][j - 1] + 1)
    hits = subs = ins = dels = 0
    i, j = r, h
    while i > 0 or j > 0:
        if i > 0 and j > 0 and d[i][j] == d[i - 1][j - 1] + (0 if ref[i - 1] == hyp[j - 1] else 1):
            if ref[i - 1] == hyp[j - 1]:
                hits += 1
            else:
                subs += 1
            i, j = i - 1, j - 1
        elif i > 0 and d[i][j] == d[i - 1][j] + 1:
            dels += 1
            i -= 1
        else:
            ins += 1
            j -= 1
    return {"hits": hits, "subs": subs, "ins": ins, "dels": dels}


def _rate(errors: int, n: int, hyp_n: int) -> float:
    if n == 0:
        return 0.0 if hyp_n == 0 else 1.0
    return round(errors / n, 6)


def wer(ref: Any, hyp: Any, danda: bool = True) -> dict[str, Any]:
    """Word error rate with its counts: {"wer", "subs", "ins", "dels", "hits", "errors", "ref_words", "hyp_words"}."""
    rw, hw = words(ref, danda), words(hyp, danda)
    c = align(rw, hw)
    errors = c["subs"] + c["ins"] + c["dels"]
    return {"wer": _rate(errors, len(rw), len(hw)), **c, "errors": errors, "ref_words": len(rw), "hyp_words": len(hw)}


def cer(ref: Any, hyp: Any, danda: bool = True) -> dict[str, Any]:
    """Character error rate over the normalized text (code points, single spaces included):
    {"cer", "subs", "ins", "dels", "hits", "errors", "ref_chars", "hyp_chars"}."""
    rc, hc = list(normalize(ref, danda)), list(normalize(hyp, danda))
    c = align(rc, hc)
    errors = c["subs"] + c["ins"] + c["dels"]
    return {"cer": _rate(errors, len(rc), len(hc)), **c, "errors": errors, "ref_chars": len(rc), "hyp_chars": len(hc)}


def rtf(seconds_audio: float | None, seconds_processing: float | None) -> float | None:
    """Real-time factor: processing seconds per second of audio (below 1.0 = faster than real time). None if unknown."""
    try:
        a, p = float(seconds_audio), float(seconds_processing)
    except (TypeError, ValueError):
        return None
    if a <= 0 or p < 0:
        return None
    return round(p / a, 4)


def _group(rows: Iterable[dict[str, Any]], danda: bool) -> dict[str, Any]:
    t = {"clips": 0, "ref_words": 0, "hyp_words": 0, "subs": 0, "ins": 0, "dels": 0, "hits": 0,
         "ref_chars": 0, "hyp_chars": 0, "char_errors": 0}
    for row in rows:
        w = wer(row.get("ref"), row.get("hyp"), danda)
        c = cer(row.get("ref"), row.get("hyp"), danda)
        t["clips"] += 1
        for k in ("ref_words", "hyp_words", "subs", "ins", "dels", "hits"):
            t[k] += w[k]
        t["ref_chars"] += c["ref_chars"]
        t["hyp_chars"] += c["hyp_chars"]
        t["char_errors"] += c["errors"]
    errors = t["subs"] + t["ins"] + t["dels"]
    t["errors"] = errors
    t["wer"] = _rate(errors, t["ref_words"], t["hyp_words"]) if t["clips"] else None
    t["cer"] = _rate(t["char_errors"], t["ref_chars"], t["hyp_chars"]) if t["clips"] else None
    return t


def aggregate(rows: Sequence[dict[str, Any]], danda: bool = True) -> dict[str, Any]:
    """Corpus-level scores: WER = all word errors / all reference words (not the mean of per-clip WERs), CER likewise.
    rows: [{"ref", "hyp", "lang"?, "category"?}]. Returns {"overall", "by_lang", "by_category"}."""
    rows = list(rows)
    out: dict[str, Any] = {"overall": _group(rows, danda), "by_lang": {}, "by_category": {}}
    for key, field in (("by_lang", "lang"), ("by_category", "category")):
        names = sorted({str(r.get(field) or "unknown") for r in rows})
        out[key] = {n: _group([r for r in rows if str(r.get(field) or "unknown") == n], danda) for n in names}
    return out
