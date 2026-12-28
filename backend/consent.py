"""consent.py: 7.3 M1 unified consent (Personal AI Brain), Windows.

One policy decides which personal sources a module (Assistant, Study, Tasks) may use, and where (on this device / online).
Same rules as frontend/consent.js (Web) and brain/ConsentPolicy.kt (Android); tests/data/consent_cases.json is shared.

* ``allows(cell)`` is read on every request (a revoke applies to the next answer, no restart) and denies by default:
  an undecided (null), missing, unknown or not-offered cell is denied, and so is everything while the consent file is
  unreadable (``status() == "unavailable"``; chat keeps working without personal context and the app says why).
* Windows never sends personal sources online, so no ``.online`` cell is offered here (7.2.1 cloud-prompt rule).
* The global memory switch still wins for memories and Study (7.2.1); per-project memory and per-course ticks still apply.
* First start migrates from the 7.2.1 settings so nothing changes for an existing install; a new install is asked once
  whether the Assistant may use memories (undecided until then).
* ``config/consent.json`` is in every backup (the whole config folder is). Grant changes are appended to
  ``config/consent_audit.jsonl``: time, grant/revoke and the cell, never any content.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any

log = logging.getLogger("abhify.consent")

PLATFORM = "windows"
VERSION = 1

# cell -> platforms that offer it (identical table in consent.js / ConsentPolicy.kt and consent_cases.json)
CELLS: dict[str, tuple[str, ...]] = {
    "assistant.memories.local": ("windows", "android", "web"),
    "assistant.preferences.local": ("windows", "android", "web"),
    "assistant.documents.local": ("windows", "android"),
    "assistant.records.local": ("windows", "android"),
    "study.memories.local": ("windows", "android", "web"),
    "study.projects.local": ("windows", "android"),
    "tasks.documents.local": ("windows", "android"),
    "assistant.memories.online": ("android",),
    "assistant.preferences.online": ("android",),
    "assistant.documents.online": ("android",),
    "assistant.chat_history.online": ("android",),
    "providers.access.online": ("windows", "android"),     # 7.3.2: the master switch for online AI providers
    "voice.recognition.online": ("android",),              # 7.3.2 (A4): Android's standard recognizer may send audio online
    "backup.cloud.online": ("android",),                   # 7.3.2: encrypted backup upload to Google Drive
    "search.semantic.local": ("windows", "android", "web"),  # 7.3.4: local search by meaning over your own material
    "actions.propose.local": ("windows", "android", "web"),  # 7.8: Abhi may propose actions (each one previewed and confirmed)
    "actions.suggest.local": ("windows", "android", "web"),  # 8.0: the local AI model may suggest one action (previewed, confirmed)
    "media.ocr.local": ("windows",),                       # 9.9: Windows OCR reads text in images and scanned PDF pages
    "media.transcripts.local": ("windows", "android", "web"),  # 9.9 (D7): keep transcripts you save (text and times only, never audio)
    "search.transcripts.local": ("windows", "android", "web"),  # 9.9 dev.4 (D11): off until you turn it on
    "live.info.online": ("android",),                              # 10.0 dev.4 (D10): the phone's weather and exchange rates
    "search.image_text.local": ("windows",),  # 9.9 dev.4 (D11): off until you turn it on
    "search.video_scenes.local": ("windows",),  # 9.9 dev.4 (D11): off until you turn it on
}

# Plain-language text for the Privacy Center (what it allows, where it stays, how to turn it off)
LABELS: dict[str, dict[str, str]] = {
    "assistant.memories.local": {"module": "Assistant", "title": "Your saved memories",
                                 "detail": "Relevant memories are added to the Assistant's prompt on this computer. Saving still needs the memory switch."},
    "assistant.preferences.local": {"module": "Assistant", "title": "Your name",
                                    "detail": "The Assistant may address you by the name in Settings. Answer style settings always apply."},
    "assistant.documents.local": {"module": "Assistant", "title": "Your documents",
                                  "detail": "Knowledge and project documents may be searched when you ask about them. Excerpts stay on this computer."},
    "assistant.records.local": {"module": "Assistant", "title": "Your projects and to-dos",
                                "detail": "Project status and open tasks may be used to answer questions about your work."},
    "study.memories.local": {"module": "Study", "title": "Memories you tick for a course",
                             "detail": "Only the goals and notes you tick in a course's Personal context are used, for that course only."},
    "study.projects.local": {"module": "Study", "title": "Projects you tick for a course",
                             "detail": "Only the projects you tick in a course's Personal context are used, for that course only."},
    "tasks.documents.local": {"module": "Tasks", "title": "Documents you pick for a task",
                              "detail": "An AI task reads only the document, project or text you choose for it, nothing else."},
    "search.semantic.local": {"module": "Search", "title": "Local semantic search",
                              "detail": "Indexes your chats, Study lessons, STAR stories and project notes on this computer so you can search by meaning (memories and documents also follow their own permissions). Nothing leaves this computer. Off: the index is not built or used."},
    "actions.propose.local": {"module": "Abhi actions", "title": "Abhi may propose actions",
                              "detail": "When your own words ask for it (for example \"add goal ...\" or \"start focus 25 min\"), Abhi shows a preview of one action for you to confirm. Each action type also has its own switch in Abhi actions; all start off. Every action can be undone. Off: nothing is ever proposed."},
    "actions.suggest.local": {"module": "Abhi actions", "title": "Abhi's AI may suggest actions",
                              "detail": "Only for messages that start like a request (for example \"remind me to call the dentist tomorrow\") and only when no fixed phrase matched: Abhi's AI model on this device suggests one action from your switched-on action types, shown as a preview for you to confirm. The model never runs anything, never saves memories, and nothing is sent online. Needs \"Abhi may propose actions\" too. Off: only fixed phrases are used."},
    "media.ocr.local": {"module": "Images", "title": "Read text in images",
                        "detail": "Windows' own text recognition reads photos, screenshots and scanned PDF pages you choose (Ask about an image, Knowledge uploads, Chat attachments, and PDFs in a watched folder). Everything stays on this computer; nothing is downloaded. Off: images aren't read and scanned pages are skipped."},
    "media.transcripts.local": {"module": "Audio and video", "title": "Keep transcripts you save",
                                "detail": "Transcripts you save or import (text and times only, never the audio) stay in Transcripts on this computer, with sections, search and export. Off: a transcript is shown once and not kept; saved ones stay until you delete them."},
    "search.transcripts.local": {"module": "Search", "title": "Search my transcripts",
        "detail": "Lets local search, research notebooks and the Knowledge Graph find lines in your saved transcripts, with their times. Nothing leaves this computer. Needs \"Local semantic search\" too. Off: transcripts aren't searched or indexed."},
    "search.image_text.local": {"module": "Search", "title": "Search text read from images",
        "detail": "Lets local search and research notebooks find text read from images that you saved to Knowledge (cited as \"image text\"). Needs \"Local semantic search\" and \"Your documents\" too. Off: that text isn't shown in search."},
    "search.video_scenes.local": {"module": "Search", "title": "Search video scenes",
        "detail": "Lets local search find the scene descriptions saved with your video transcripts, with their times. Needs \"Local semantic search\" too. Off: scenes aren't searched or indexed."},
    "providers.access.online": {"module": "Online AI", "title": "Use online AI providers",
                                "detail": "Lets chats use an online model you added (your own key). They receive only your question, earlier answers from online models and public live information; nothing personal. Off: only models on this computer answer."},
}

# 7.3.2: shown as information rows (no switch): features that don't exist here or aren't built yet
INFO_ROWS = [
    {"module": "Backups", "title": "Backups", "detail": "Backups are saved on this computer (or a folder you choose). No backup is sent to an online service."},
    {"module": "Voice", "title": "Speech recognition", "detail": "Speech is transcribed on this computer (Whisper). No audio is sent online."},
]

# Shown as locked rows: what never leaves this computer
NEVER_ONLINE = ["Your memories", "Your documents", "Your projects, tasks and other local records", "Your name",
                "Answers from your local models"]


# --------------------------------------------------------------------------- pure rules (shared cases)
def offered(platform: str = PLATFORM) -> list[str]:
    return [c for c, p in CELLS.items() if platform in p]


def sensitive(cell: str) -> bool:
    """Shown as sensitive in the permission review: anything that can leave the device, memories and documents."""
    return cell.endswith(".online") or cell in ("assistant.memories.local", "assistant.documents.local")


def memory_gated(cell: str) -> bool:
    module, source, _ = cell.split(".")
    return source == "memories" or module == "study"


def migrate(platform: str, existing: bool, legacy: dict[str, Any] | None = None) -> dict[str, bool | None]:
    """Grants that reproduce the 7.2.1 behaviour of [platform]. New installs: memories undecided, nothing personal online."""
    legacy = legacy or {}
    out: dict[str, bool | None] = {}
    for cell in offered(platform):
        if cell == "assistant.memories.local":
            out[cell] = True if existing else None
        elif cell == "assistant.memories.online":
            out[cell] = bool(legacy.get("online_ai_memories", False))
        elif cell == "assistant.documents.online":
            out[cell] = bool(legacy.get("knowledge_online", False))
        elif cell == "assistant.chat_history.online":
            out[cell] = bool(legacy["online_history"]) if "online_history" in legacy else bool(existing)
        elif cell == "assistant.preferences.online":
            out[cell] = bool(existing)
        elif cell == "providers.access.online":
            out[cell] = bool(legacy.get("online_ai_allowed", False)) if platform == "android" else (True if existing else None)
        elif cell in ("voice.recognition.online", "search.semantic.local", "actions.propose.local", "actions.suggest.local", "media.ocr.local", "media.transcripts.local",
                      "search.transcripts.local", "search.image_text.local", "search.video_scenes.local"):
            out[cell] = None                                   # always an explicit yes before first use
        elif cell == "live.info.online":                            # 10.0 dev.4 (D10): an existing phone keeps its live-information setting
            out[cell] = bool(legacy.get("rt_enabled", True)) if existing else None
        elif cell == "backup.cloud.online":
            out[cell] = bool(legacy.get("drive_connected", False)) if existing else False
        else:
            out[cell] = True
    return out


def extend(platform: str, grants: dict[str, Any], existing: bool, legacy: dict[str, Any] | None = None) -> dict[str, Any]:
    """A store from an earlier 7.3 build gains the cells it lacks (with their upgrade rules); existing choices are untouched."""
    base = migrate(platform, existing, legacy)
    return {**grants, **{c: v for c, v in base.items() if c not in grants}}


def allows_in(grants: dict[str, Any] | None, cell: str, memory_on: bool, platform: str = PLATFORM) -> bool:
    if grants is None or platform not in CELLS.get(cell, ()):
        return False
    if memory_gated(cell) and not memory_on:
        return False
    return grants.get(cell) is True


def set_in(grants: dict[str, Any], cell: str, value: bool, now: int, platform: str = PLATFORM) -> tuple[dict[str, Any], dict[str, Any]]:
    if platform not in CELLS.get(cell, ()):
        raise ValueError("That permission isn't available on this device.")
    new = {**grants, cell: bool(value)}
    return new, {"t": int(now), "action": "grant" if value else "revoke", "cell": cell}


def parse(text: str) -> dict[str, Any] | None:
    """The grants of a consent file, or None when it is unreadable (then everything is denied)."""
    try:
        d = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(d, dict) or d.get("version") != VERSION or not isinstance(d.get("grants"), dict):
        return None
    g = d["grants"]
    if any(not isinstance(k, str) or not (v is None or isinstance(v, bool)) for k, v in g.items()):
        return None
    return dict(g)


# --------------------------------------------------------------------------- storage (this computer)
_lock = threading.RLock()


def _path() -> Path:
    import local_file_service as lfs
    return lfs.config_dir() / "consent.json"


def _audit_path() -> Path:
    import local_file_service as lfs
    return lfs.config_dir() / "consent_audit.jsonl"


def _now_ms() -> int:
    return int(time.time() * 1000)


def _memory_on() -> bool:
    import database as db
    return bool(db.get_prefs().get("memory_enabled", True))


def _existing_install() -> bool:
    """7.2.1 data on this computer: setup was completed, or there are memories or conversations."""
    import local_file_service as lfs
    if lfs.load_settings().get("setup_completed"):
        return True
    try:
        import memory_service as mem
        return bool(mem.list_memories()) or bool(mem.list_conversations())
    except Exception:                                   # noqa: BLE001 - a fresh database
        return False


def _write(grants: dict[str, Any]) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": VERSION, "grants": grants, "updated_at": _now_ms()}, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _audit(event: dict[str, Any]) -> None:
    try:
        with _audit_path().open("a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
    except OSError as e:                                # the audit log never blocks a change
        log.warning("consent audit not written: %s", type(e).__name__)


def ensure_initialized() -> str:
    """At app start, before any request: the first 7.3 start decides once between an existing install (7.2.1 behaviour
    kept) and a new one (memories undecided). Returns "created", "kept" or "unavailable"."""
    with _lock:
        p = _path()
        if p.exists():
            grants = load()
            if grants is None:
                return "unavailable"
            more = extend(PLATFORM, grants, existing=True)          # 7.3.2: new cells for a store from an earlier 7.3 build
            if more != grants:
                _write(more)
                _audit({"t": _now_ms(), "action": "extend", "cell": ",".join(sorted(set(more) - set(grants)))})
                return "extended"
            return "kept"
        existing = _existing_install()
        _write(migrate(PLATFORM, existing))
        _audit({"t": _now_ms(), "action": "migrate", "cell": "existing" if existing else "new"})
        return "created"


def load() -> dict[str, Any] | None:
    """Current grants, or None when the file exists but can't be read. A missing file (startup couldn't create it)
    falls back to the 7.2.1 behaviour of an existing install: nothing changes for the user."""
    with _lock:
        p = _path()
        if not p.exists():
            grants = migrate(PLATFORM, existing=True)
            try:
                _write(grants)
                _audit({"t": _now_ms(), "action": "migrate", "cell": "fallback"})
            except OSError as e:
                log.warning("consent file not written: %s", type(e).__name__)
            return grants
        try:
            return parse(p.read_text(encoding="utf-8"))
        except OSError:
            return None


def status() -> str:
    return "ok" if load() is not None else "unavailable"


def allows(cell: str) -> bool:
    """Read on every request: True only when [cell] is granted (and, for memories and Study, the memory switch is on)."""
    return allows_in(load(), cell, _memory_on() if memory_gated(cell) else True)   # the memory switch only matters for memory cells


def set_grant(cell: str, value: bool) -> dict[str, Any]:
    with _lock:
        grants = load()
        if grants is None:
            raise ValueError("Your privacy settings file couldn't be read. Use Reset to start again from safe defaults.")
        grants, event = set_in(grants, cell, value, _now_ms())
        _write(grants)
        _audit(event)
        return view()


def reset() -> dict[str, Any]:
    """Replaces an unreadable file with safe defaults: like a new install (memories undecided)."""
    with _lock:
        _write(migrate(PLATFORM, existing=False))
        _audit({"t": _now_ms(), "action": "reset", "cell": "*"})
        return view()


def undecided() -> list[str]:
    """Offered cells the user hasn't decided yet (a new install: memories), [] when unreadable."""
    grants = load()
    return [] if grants is None else [c for c in offered() if grants.get(c) is None]


def _provenance(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per cell: who set the current value and when ("you", "previous version", "new install default", "reset")."""
    out: dict[str, dict[str, Any]] = {}
    for e in events:
        if e.get("action") in ("grant", "revoke"):
            out[e["cell"]] = {"set_by": "you", "changed_at": e.get("t")}
        elif e.get("action") == "migrate":
            label = "new install default" if e.get("cell") == "new" else "kept from the previous version"
            out = {c: {"set_by": label, "changed_at": e.get("t")} for c in offered()}
        elif e.get("action") == "reset":
            out = {c: {"set_by": "reset to safe defaults", "changed_at": e.get("t")} for c in offered()}
        elif e.get("action") == "extend":
            for c in str(e.get("cell", "")).split(","):
                if c:
                    out[c] = {"set_by": "added in this version", "changed_at": e.get("t")}
    return out


def view() -> dict[str, Any]:
    """What the Privacy Center shows (7.3.2: provenance, sensitivity and recent changes for the permission review)."""
    grants = load()
    memory_on = _memory_on()
    events = audit_log(500)
    prov = _provenance(events)
    cells = []
    for cell in offered():
        value = None if grants is None else grants.get(cell)
        cells.append({"id": cell, **LABELS[cell], "value": value, "effective": allows_in(grants, cell, memory_on),
                      "needs_memory_switch": memory_gated(cell), "sensitive": sensitive(cell),
                      **prov.get(cell, {"set_by": "kept from the previous version", "changed_at": None})})
    week = _now_ms() - 30 * 86_400_000
    recent = [e for e in events if e.get("action") in ("grant", "revoke") and (e.get("t") or 0) >= week][-10:]
    return {"platform": PLATFORM, "status": "ok" if grants is not None else "unavailable", "memory_on": memory_on,
            "cells": cells, "undecided": [c["id"] for c in cells if grants is not None and c["value"] is None],
            "never_online": NEVER_ONLINE, "info": INFO_ROWS, "recent_changes": list(reversed(recent))}


def audit_log(limit: int = 50) -> list[dict[str, Any]]:
    try:
        lines = _audit_path().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines[-limit:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out
