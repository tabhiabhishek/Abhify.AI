"""10.3 P5/P6/P7: what a request means, how sure the app is, what it will do, and what a follow-up refers to.
The reference; ported to frontend/assist-core.js and Android intel/AssistCore.kt, all pinned by
backend/tests/data/assist_cases.json. Typed and spoken text use the same rules. Fixed rules only, nothing is sent anywhere.

understand(text, destinations, ctx) extends the 10.0 command center (intent_core, unchanged) with:
- categories: conversation, knowledge, web_search, open_page, open_app, create_note, create_task, personal_search,
  personal_data, media, system, unsupported, ai_task, project, study_plan;
- a confidence (0-1). Below CLARIFY_BELOW an action is not run: the app asks the short `clarify` question instead;
- a `preview` for actions: what was understood, what will happen, which item, whether confirmation is needed (P6).
  Deleting is never done by the assistant (owner decision 2026-12-29): it finds the item and opens it.
resolve_followup(q, prev_question, prev_answer) finds what "which one / the second one / it" points to (P7).
"""
from __future__ import annotations

import re
from typing import Any

import intent_core as ic

CLARIFY_BELOW = 0.6
MAX_LEN = 200

_WAKE = r"^(?:(?:hey|hi|hello|ok|okay)[\s,!.]+)?(?:{names})(?:[\s,!.:;?-]+)(?=\S)"
_SMALL = re.compile(r"^(?:hi|hello|hey|namaste|good (?:morning|afternoon|evening|night)|thanks|thank you(?: so much)?|ok|okay|cool|great|nice|bye|see you)$")
_PERSONAL = re.compile(r"\b(?:my|mine|our|i (?:saved|wrote|noted|stored|uploaded|added|kept)|notes?|documents?|docs|files?|pdfs?|chats?|"
                       r"conversations?|memories|memory|transcripts?|projects?|meri|mera|mere)\b")
_WEB = re.compile(r"\b(?:latest|today'?s?|news|currently|current|right now|live|prices?|weather|scores?|stocks?|on the (?:web|internet)|online|"
                  r"google|internet|this week'?s?|yesterday'?s?)\b")
_KNOW = re.compile(r"^(?:what|who|how|why|when|which|the meaning of|meaning of|definition of|define)\b|\b(?:capital|population|meaning|definition|"
                   r"history|inventor|author|formula) of\b")
_WEB_CMD = re.compile(r"^(?:search|look up|look for|find)\s+(?:on\s+)?(?:the\s+)?(?:web|internet|online|google)\s+(?:for\s+)?(.+)$|^google\s+(.+)$|"
                      r"^(?:search|look up)\s+(.+?)\s+(?:on|in)\s+(?:the\s+)?(?:web|internet|google)$")
_KINDS = {"note": "note", "notes": "note", "task": "task", "tasks": "task", "to-do": "task", "todo": "task", "to do": "task", "reminder": "task",
          "reminders": "task", "memory": "memory", "memories": "memory", "chat": "chat", "chats": "chat", "conversation": "chat",
          "conversations": "chat", "document": "document", "documents": "document", "file": "document", "files": "document",
          "project": "project", "projects": "project", "goal": "goal", "goals": "goal", "habit": "habit", "habits": "habit",
          "event": "event", "events": "event"}
_KIND_RE = r"(?:to-do|todo|to do|reminders?|notes?|tasks?|memories|memory|chats?|conversations?|documents?|files?|projects?|goals?|habits?|events?)"
_DELETE = re.compile(r"^(?:delete|remove|erase|clear|wipe|trash|get rid of)\s+(.*)$")
_DELETE_HI = re.compile(r"^(.*?)\s*(?:delete kar do|delete karo|hata do|hatao|mita do|mitao)$")
_KIND_IN = re.compile(r"^(?:(?:my|the|this|that|all|all my|all the|a)\s+)*(.*?)\b(" + _KIND_RE + r")\b\s*(?:(?:about|called|named|on|for|titled|with)\s+)?(.*)$")
_NOTE = re.compile(r"^(?:(?:create|make|add|write|take|save)\s+(?:a\s+)?(?:new\s+|quick\s+)?note|note down|jot down)(?:\s*(?::|that|saying|to say|about)\s*|\s+)?(.*)$")
_NOTE_HI = re.compile(r"^(.+?)\s+(?:note karo|note kar lo|likh lo|likho)$")
_TODO = re.compile(r"^(?:add|create|make|set|put)\s+(?:a\s+|an\s+)?(?:new\s+)?(reminder|task|to-do|todo|to do)(?:\s+(?:to|for|that|about|:))?\s*(.*)$")
_REMIND = re.compile(r"^remind me (?:to |about |that )?(.+)$")
_TODO_HI = re.compile(r"^(.+?)\s+(?:ka|ki|ke)\s+(?:reminder|task)\s+(?:laga do|lagao|set karo|bana do|banao)$|^(.+?)\s+yaad dila(?:na| dena| do)$")
_WHEN = re.compile(r"\s*\b(today|tonight|tomorrow(?: morning| evening| night)?|kal|aaj|this (?:morning|afternoon|evening)|next week|"
                   r"on (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|(?:at|by) \d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b")
_MEDIA = re.compile(r"^(?:play|pause|resume|stop|skip|next|previous|shuffle)\b.*\b(?:music|songs?|tracks?|playlist|album|spotify|youtube music)\b|"
                    r"^(?:pause|resume)$|^(?:next|previous|skip)(?: (?:song|track))?$|^(?:volume|turn the volume|turn volume)\b|\b(?:gaana|gaane|music) (?:bajao|chalao|band karo|roko)$")
_APP = re.compile(r"^(?:open|launch|start|run)\s+(?:the\s+)?(.+?)(\s+app)?$|^(.+?)\s+(?:app\s+)?(?:kholo|khol do|chalao)$")
_SYSTEM = re.compile(r"^(?:shut ?down|restart|reboot|turn (?:on|off)|switch (?:on|off)|enable|disable)\b.*\b(?:computer|pc|laptop|phone|wi-?fi|bluetooth|"
                     r"airplane mode|flight mode|hotspot|location|gps|brightness)\b|^(?:shut ?down|restart|reboot)$|^(?:lock|sleep)\s+(?:the\s+)?(?:computer|pc|screen|phone)$")
_UNSUPPORTED = re.compile(r"^(?:call|phone|dial|ring|text|sms|whatsapp|email|e-mail|send (?:a |an )?(?:message|email|text|sms|whatsapp))\b|"
                          r"^(?:book|order|buy|pay|purchase|transfer)\b")
_QUESTION = re.compile(r"^(?:how|what|why|when|which|who|whom|whose|is|are|was|were|does|do|did|should|can|could|would|will|where|kya|kaise|kyun|kyon|kab|kahan|kaun)\b")


def strip_wake(text: str, names: list[str] | None = None) -> str:
    """The request without "Abhi," / "Hey Abhify!" / the user's own assistant name in front (any punctuation)."""
    t = " ".join(str(text or "").split())
    alts = sorted({n.strip().lower() for n in ["abhi", "abhify", *(names or [])] if n and n.strip()}, key=len, reverse=True)
    rx = re.compile(_WAKE.format(names="|".join(re.escape(a) for a in alts)), re.I)
    return rx.sub("", t, count=1).strip()


def _low(t: str) -> str:
    return re.sub(r"[\s.!?,;:]+$", "", t.lower().replace("’", "'")).strip()


def _polite(t: str) -> str:
    return re.sub(r"^(?:please |pls |kindly )?(?:can you |could you |would you |will you )?(?:please )?", "", t).strip()


def _quote(s: str, n: int = 80) -> str:
    s = " ".join(s.split()).strip(" \"'")
    return s[:n]


def _result(cat: str, conf: float, text: str, **extra: Any) -> dict[str, Any]:
    r: dict[str, Any] = {"category": cat, "confidence": round(conf, 2), "text": text, "clarify": None, "preview": None}
    r.update(extra)
    return r


def _preview(understood: str, action: str, resource: str | None, confirm: bool) -> dict[str, Any]:
    return {"understood": understood, "action": action, "resource": resource, "confirm": confirm}


def _search_kind(raw: str, low: str, q: str, scope: str) -> dict[str, Any]:
    if scope != "all" or low.startswith("where did i"):
        return _result("personal_search", 0.95, raw, query=q, scope=scope,
                       preview=_preview(f'Search your {"notes" if scope == "notes" else "documents" if scope == "documents" else "things"} for "{q}"',
                                        "Searching on this device", scope, False))
    ql = q.lower()
    if _PERSONAL.search(ql):
        return _result("personal_search", 0.9, raw, query=q, scope="all",
                       preview=_preview(f'Search your own things for "{q}"', "Searching on this device", "all", False))
    if _WEB.search(ql):
        return _result("web_search", 0.85, raw, query=q,
                       preview=_preview(f'Look up "{q}" on the web', "Web search (asks first if web search is off)", None, False))
    if _KNOW.search(ql):
        return _result("knowledge", 0.75, raw, query=q)
    return _result("personal_search", 0.5, raw, query=q, scope="all",
                   clarify={"question": f'Should I search your own notes and documents for "{q}", or answer it?',
                            "options": [{"id": "personal_search", "label": "Search my notes & files"},
                                        {"id": "knowledge", "label": "Answer it"},
                                        {"id": "web_search", "label": "Search the web"}]})


def _delete(raw: str, rest: str) -> dict[str, Any]:
    m = _KIND_IN.match(rest.strip())
    if not m:
        return _result("personal_data", 0.4, raw, op="delete", kind=None, target="",
                       clarify={"question": "What should I find for you to delete? I can find a note, task, memory, chat, document or project and open it; "
                                            "you delete it yourself.", "options": []})
    before, kind_word, after = m.group(1).strip(), m.group(2), m.group(3).strip()
    kind = _KINDS[kind_word]
    target = _quote(" ".join(x for x in (before, after) if x))
    every = bool(re.match(r"^(?:all|every|everything)\b", rest.strip())) or kind_word.endswith("s") and not target
    what = f'the {kind} matching "{target}"' if target else (f"all your {kind_word}" if every else f"the {kind}")
    return _result("personal_data", 0.9 if target else 0.7, raw, op="delete", kind=kind, target=target, every=every,
                   preview=_preview(f"Delete {what}", "I'll find it and open it so you can delete it yourself. I don't delete anything.",
                                    kind, True))


def understand(text: str, destinations: list[dict[str, Any]], ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    """See the module doc. ctx: {"names": [the assistant's name], "apps": [{"id","label","words"}], "media": bool}."""
    ctx = ctx or {}
    raw0 = str(text or "")
    if not raw0.strip():
        return _result("conversation", 1.0, "")
    raw = strip_wake(raw0, ctx.get("names"))
    low = _polite(_low(raw))
    if not low:
        return _result("conversation", 1.0, raw)
    if len(raw) > MAX_LEN or "\n" in raw.strip():
        return _result("conversation", 0.9, raw)
    if _SMALL.match(low):
        return _result("conversation", 0.95, raw)
    m = _DELETE.match(low)
    if m:
        return _delete(raw, m.group(1))
    m = _DELETE_HI.match(low)
    if m and m.group(1):
        return _delete(raw, m.group(1))
    if _UNSUPPORTED.match(low):
        return _result("unsupported", 0.8, raw, reason="I can't call, message, book or pay for things from Abhify.AI.")
    if _SYSTEM.search(low):
        return _result("system", 0.85, raw, supported=False, reason="I can't change your device's system settings. You can do that in its own settings.")
    if _MEDIA.search(low):
        if ctx.get("media"):
            return _result("media", 0.85, raw, preview=_preview(f'Music: "{_quote(raw)}"', "Using your music app", "music", False))
        return _result("unsupported", 0.8, raw, reason="Music control is only available in the phone app.")
    m = _WEB_CMD.match(low)
    if m:
        q = _quote(ic.raw_case(raw, next(g for g in m.groups() if g)))
        return _result("web_search", 0.95, raw, query=q,
                       preview=_preview(f'Look up "{q}" on the web', "Web search (asks first if web search is off)", None, False))
    hit = ic.classify(raw, destinations)
    if hit:
        kind = hit["intent"]
        if kind == "open":
            label = next((d.get("label") or d["id"] for d in destinations if d.get("id") == hit["target"]), hit["target"])
            return _result("open_page", 0.95, raw, target=hit["target"], intent=hit,
                           preview=_preview(f"Open {label}", f"Opening {label}", hit["target"], False))
        if kind == "search":
            r = _search_kind(raw, low, hit["query"], hit["scope"])
            r["intent"] = hit if r["category"] == "personal_search" else None
            return r
        names = {"task": ("ai_task", "Start an AI task", hit.get("request")), "project": ("project", "Create a project", hit.get("name")),
                 "study_plan": ("study_plan", "Make a study plan", hit.get("topic"))}
        cat, what, arg = names[kind]
        return _result(cat, 0.9, raw, intent=hit, preview=_preview(f'{what}: "{arg}"', "Shown for you to check and start", None, True))
    m = _APP.match(low)
    if m:
        name = (m.group(1) or m.group(3) or "").strip()
        name = re.sub(r"^(?:my|the)\s+", "", name)
        for a in ctx.get("apps") or []:
            if name and name in [str(a.get("label", "")).lower(), str(a.get("id", "")).lower(), *[str(w).lower() for w in a.get("words") or []]]:
                return _result("open_app", 0.9, raw, app=a["id"],
                               preview=_preview(f'Open {a.get("label") or a["id"]}', f'Opening {a.get("label") or a["id"]}', a["id"], False))
        if m.group(2) or m.group(3):
            return _result("unsupported", 0.75, raw, reason=f'I can\'t open "{_quote(name, 40)}" from Abhify.AI on this device.')
    m = _NOTE.match(low) or _NOTE_HI.match(low)
    if m:
        body = _quote(ic.raw_case(raw, (m.group(1) or "").strip()), 160)
        if not body:
            return _result("create_note", 0.5, raw, body="", clarify={"question": "What should the note say?", "options": []})
        return _result("create_note", 0.9, raw, body=body, preview=_preview(f'A note: "{body}"', "Shown for you to confirm before it is saved", "note", True))
    m = _TODO.match(low)
    hi = _TODO_HI.match(low) if not m else None
    rem = _REMIND.match(low) if not (m or hi) else None
    if m or hi or rem:
        body = (m.group(2) if m else (hi.group(1) or hi.group(2)) if hi else rem.group(1)) or ""
        w = _WHEN.search(body)
        when = w.group(1) if w else None
        title = _quote(ic.raw_case(raw, _WHEN.sub("", body).strip(" ,") if w else body.strip()), 120)
        if not title:
            return _result("create_task", 0.5, raw, title="", when=when, clarify={"question": "What should the reminder be about?", "options": []})
        label = f'"{title}"' + (f" · {when}" if when else "")
        return _result("create_task", 0.9, raw, title=title, when=when,
                       preview=_preview(f"A reminder: {label}", "Shown for you to confirm before it is saved", "task", True))
    if _QUESTION.match(low) or raw.rstrip().endswith("?"):
        if _PERSONAL.search(low):
            return _result("conversation", 0.8, raw, personal=True)
        return _result("knowledge", 0.8 if not _WEB.search(low) else 0.7, raw, fresh=bool(_WEB.search(low)))
    return _result("conversation", 0.6, raw)


def needs_clarify(r: dict[str, Any]) -> bool:
    return bool(r.get("clarify")) or (r.get("category") not in ("conversation", "knowledge") and r.get("confidence", 1) < CLARIFY_BELOW)


# --------------------------------------------------------------------------- P7 follow-ups
_ORD = {"first": 0, "1st": 0, "pehla": 0, "pehle": 0, "second": 1, "2nd": 1, "doosra": 1, "dusra": 1, "doosre": 1, "third": 2, "3rd": 2,
        "teesra": 2, "tisra": 2, "fourth": 3, "4th": 3, "fifth": 4, "5th": 4, "last": -1, "aakhri": -1, "akhri": -1}
_ORD_RE = re.compile(r"\b(?:the\s+)?(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|last)\s+(?:one|option|model|item|choice)\b|"
                     r"\b(pehla|pehle|doosra|dusra|doosre|teesra|tisra|aakhri|akhri)\s+wal[aei]\b|\b(?:number|option|no\.?)\s*(\d{1,2})\b")
_WHICH = re.compile(r"^(?:which one|which of (?:them|these|those)|which|kaunsa|kaun sa|kaun si|kaunsi)\b(.*)$")
_WHICH_ONE = re.compile(r"^(?:which one|which of (?:them|these|those)|kaunsa wala|kaun sa wala|kaunsi wali)\b")
_PRON = re.compile(r"\b(?:it|its|that|this|those|these|they|them|the same|ye|yeh|woh|wo|iska|uska|isko|usko)\b")
_ITEM = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+(.+?)\s*$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")


def referents(answer: str, limit: int = 10) -> list[str]:
    """The items an answer listed (bullets or numbers; else two or more bold names), short."""
    out: list[str] = []
    for line in str(answer or "").splitlines():
        m = _ITEM.match(line)
        if m:
            item = _BOLD.sub(r"\1", m.group(1))
            item = re.split(r"\s+[—–-]\s+|:\s", item, maxsplit=1)[0].strip(" *_`")
            if item and item not in out:
                out.append(item[:60])
    if not out:
        bold = []
        for b in _BOLD.findall(str(answer or "")):
            b = b.strip(" :")
            if b and b not in bold:
                bold.append(b[:60])
        out = bold if len(bold) >= 2 else []
    return out[:limit]


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " or " + items[-1]


def resolve_followup(q: str, prev_question: str | None, prev_answer: str | None) -> dict[str, Any]:
    """{"follow_up", "items", "pick" (the item an ordinal names), "rewritten" (a self-contained question, shown to the user
    before an online model gets it), "ambiguous" (ask "which one do you mean?")}."""
    t = " ".join(str(q or "").split())
    low = _low(t)
    items = referents(prev_answer or "")
    r: dict[str, Any] = {"follow_up": False, "items": items, "pick": None, "rewritten": None, "ambiguous": False}
    if not low:
        return r
    o = _ORD_RE.search(low)
    w = _WHICH.match(low)
    short = len(low.split()) <= 6
    if not (o or (w and (items or prev_question)) or _WHICH_ONE.match(low) or (short and _PRON.search(low))):
        return r
    if not prev_question and not items:
        if o or _WHICH_ONE.match(low):                            # "the second one" with nothing before it: ask
            r.update(follow_up=True, ambiguous=True)
        return r                                                  # "is it raining?" as a first message: a normal question
    r["follow_up"] = True
    if o:
        word = (o.group(1) or o.group(2) or "").lower()
        idx = (int(o.group(3)) - 1) if o.group(3) else _ORD[word]
        if not items or not (-len(items) <= idx < len(items)):
            r["ambiguous"] = True
            return r
        pick = items[idx]
        r["pick"] = pick
        r["rewritten"] = (t[:o.start()] + pick + t[o.end():]).strip()
        return r
    if w and items:
        rest = w.group(1).strip()
        r["rewritten"] = f"Which {rest + ': ' if rest else 'one: '}{_join(items)}?".replace("?:", ":").replace(" :", ":")
        return r
    topic = _quote(prev_question or "", 120)
    r["rewritten"] = f'{t} (about: "{topic}")' if topic else None
    r["ambiguous"] = not topic
    return r
