"""8.9 app guide: Abhi answers questions about the app itself from frontend/app-guide.md (the same file on Windows, Web and
Android). A question about the app gets the 1-2 best-matching sections added to the prompt. Pure rules, checked against
backend/tests/data/guide_cases.json (same rule as frontend/app-guide.js and Android intel/AppGuide.kt).

Windows also adds a short read-only line of live settings (personality, memory, default model, adaptive switches, routines)
for questions answered by a model on this computer; never for a cloud model.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

GUIDE = Path(__file__).resolve().parent.parent / "frontend" / "app-guide.md"
MAX_SECTIONS = 2
MAX_CHARS = 1800
# Words that say the question is about the app (English, Hindi in Latin letters)
INTENT = ("abhify", "what can you do", "this app", "the app", "app me", "app mein", "in the app", "setting", "settings", "feature", "how do i",
          "how to", "how can i", "where is", "where do i", "where can i", "turn on", "turn off", "enable", "disable", "kaise", "kahan",
          "kahaan", "kaha", "chalu")     # not "abhi": every message to Abhi has it, and in Hindi it means "now"
_WORD = re.compile(r"[a-z0-9]+")


def parse(md: str) -> list[dict[str, Any]]:
    out, cur = [], None
    for line in md.splitlines():
        if line.startswith("## "):
            cur = {"title": line[3:].strip(), "keys": [], "text": ""}
            out.append(cur)
        elif cur is not None and line.startswith("keys:"):
            cur["keys"] = [k.strip().lower() for k in line[5:].split(",") if k.strip()]
        elif cur is not None and line.strip():
            cur["text"] = (cur["text"] + " " + line.strip()).strip()
    return out


def _has(q: str, words: set[str], phrase: str) -> bool:
    """[phrase] appears in q as whole words (one word, or a phrase of several)."""
    return phrase in words if " " not in phrase and "-" not in phrase else f" {phrase} " in f" {q} "


def match(question: str, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Up to MAX_SECTIONS sections for a question about the app ([] otherwise). A section scores one point per key found;
    with an app-intent word a score of 1 is enough, without one it needs 2. Ties keep the guide's order."""
    q = " ".join(_WORD.findall(str(question or "").lower()))
    words = set(q.split())
    intent = any(_has(q, words, w) for w in INTENT)
    scored = []
    for i, s in enumerate(sections):
        score = sum(1 for k in s["keys"] if _has(q, words, " ".join(_WORD.findall(k))))
        if score >= (1 if intent else 2):
            scored.append((-score, i, s))
    scored.sort(key=lambda t: (t[0], t[1]))
    return [s for _, _, s in scored[:MAX_SECTIONS]]


def block(question: str, sections: list[dict[str, Any]], state: str = "") -> str:
    hits = match(question, sections)
    if not hits:
        return ""
    body = "\n".join(f"## {s['title']}\n{s['text']}" for s in hits)
    text = ("\n\nAbout this app (the Abhify.AI guide; use it for questions about the app and point to where things are):\n" + body)[:MAX_CHARS]
    return text + (f"\nCurrent settings on this device: {state}" if state else "")


@lru_cache(maxsize=1)
def sections() -> list[dict[str, Any]]:
    try:
        return parse(GUIDE.read_text(encoding="utf-8"))
    except OSError:
        return []


def live_state() -> str:
    """Read-only, short: what the user would see in Settings (no content of chats, memories or documents)."""
    try:
        import database as db
        import system_service
        p = db.get_prefs()
        parts = [f"personality {p.get('persona', 'assistant')}", f"memory {'on' if p.get('memory_enabled', True) else 'off'}",
                 f"default model {system_service.active_models()['llm']}",
                 f"pick best model per question {'on' if p.get('adaptive_model') else 'off'}",
                 f"size context to model {'on' if p.get('adaptive_context') else 'off'}"]
        try:
            import routines_service
            parts.append(f"{len(routines_service.list_all())} routine(s)")
        except Exception:
            pass
        return "; ".join(parts) + "."
    except Exception:
        return ""


def for_prompt(question: str, local: bool) -> str:
    """The guide block for one question; live settings only for a model on this computer."""
    secs = sections()
    if not match(question, secs):
        return ""
    return block(question, secs, live_state() if local else "")
