"""storage_service.py: 9.6 dev.5 Windows Storage page.

* ``usage()``: sizes per category of the data folder (plus the Ollama models folder, shown and never touched here).
* ``preview(kind)`` / ``clean(kind, confirm)``: the only cleanups offered, each previewed first and run only with confirm=True:
    - "logs": the rotated app logs (abhify.log.1 … .3). Never the current log and never the privacy activity log.
    - "temp": leftover temporary files in cache/. Never a pending restore (cache/restore-staging), never chat files younger than
      24 hours, never anything changed in the last 2 minutes (it may still be in use).
* ``delete_backup(name, confirm)``: one backup at a time, by exact name, only inside data/backups.
Nothing else is ever deleted from here: the database, documents, memories, settings, search index and models are shown only.
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

IN_USE_S = 120
CHAT_FILES_KEEP_S = 24 * 3600
_ROTATED = re.compile(r"^abhify\.log\.\d+$")
_BACKUP = re.compile(r"^abhify-[A-Za-z0-9._-]+$")


def _size(p: Path) -> int:
    try:
        if p.is_file():
            return p.stat().st_size
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())
    except OSError:
        return 0


def usage() -> dict[str, Any]:
    import local_file_service as lfs
    root = lfs.root()
    db = lfs.db_path()
    db_bytes = sum(_size(Path(str(db) + s)) for s in ("", "-wal", "-shm"))
    logs = lfs.logs_dir()
    privacy = logs / "privacy_activity.jsonl"
    cats = [
        {"id": "database", "label": "Conversations, memories and records", "bytes": db_bytes, "protected": True,
         "what": "The database: chats, memories, projects, tasks, study and career records"},
        {"id": "documents", "label": "Documents", "bytes": _size(lfs.documents_dir()), "protected": True,
         "what": "Uploaded files and deleted documents kept 7 days for undo"},
        {"id": "index", "label": "Search index", "bytes": _size(lfs.chroma_dir()), "protected": True,
         "what": "The document search index (Knowledge → Rebuild makes it again)"},
        {"id": "memory", "label": "Memory details", "bytes": _size(lfs.memory_dir()), "protected": True,
         "what": "Purpose, retention and use counts of memories, and their history (no content)"},
        {"id": "backups", "label": "Backups", "bytes": _size(lfs.backups_dir()), "protected": False,
         "what": "Backups made on this computer (delete one at a time below)"},
        {"id": "settings", "label": "Settings", "bytes": _size(lfs.config_dir()), "protected": True, "what": "Your preferences and privacy choices"},
        {"id": "logs", "label": "Logs", "bytes": _size(logs) - _size(privacy), "protected": False,
         "what": "App logs (no personal text); old rotated logs can be cleaned"},
        {"id": "privacy_log", "label": "Privacy activity log", "bytes": _size(privacy), "protected": True,
         "what": "What the Privacy Firewall allowed or blocked: kept, never cleaned from here"},
        {"id": "temp", "label": "Temporary files", "bytes": _size(lfs.cache_dir()), "protected": False,
         "what": "Files Abhify can make again; a pending restore and recent chat files are always kept"},
    ]
    known = sum(c["bytes"] for c in cats)
    total = _size(root)
    cats.append({"id": "other", "label": "Other", "bytes": max(0, total - known), "protected": True, "what": "Anything else in the data folder: shown, never deleted"})
    models = None
    try:
        import system_service as system
        d = system.ollama_models_dir()
        models = {"label": "AI models (managed by Ollama)", "bytes": _size(d), "protected": True, "what": "Remove models in Model setup"}
    except Exception:                                                     # noqa: BLE001 - a size is optional
        pass
    return {"total": total, "categories": cats, "models": models, "backups": lfs.list_backups(),
            "cleanups": [preview("logs"), preview("temp")]}


def _candidates(kind: str, now: float | None = None) -> list[Path]:
    import local_file_service as lfs
    now = now or time.time()

    def old_enough(f: Path) -> bool:
        try:
            return now - f.stat().st_mtime > IN_USE_S
        except OSError:
            return False
    if kind == "logs":
        return [f for f in lfs.logs_dir().glob("abhify.log.*") if f.is_file() and _ROTATED.match(f.name) and old_enough(f)]
    if kind == "temp":
        cache = lfs.cache_dir().resolve()
        out = []
        if not cache.exists():
            return out
        for f in cache.rglob("*"):
            if not f.is_file() or f.is_symlink():
                continue
            rel = f.resolve().relative_to(cache).parts
            if rel and rel[0] == "restore-staging":                       # a restore waiting for the next start
                continue
            if rel and rel[0] == "chat_files":
                try:
                    if now - f.stat().st_mtime < CHAT_FILES_KEEP_S:
                        continue
                except OSError:
                    continue
            if old_enough(f):
                out.append(f)
        return out
    raise ValueError("Unknown cleanup.")


def preview(kind: str) -> dict[str, Any]:
    import local_file_service as lfs
    files = _candidates(kind)
    title = {"logs": "Old app logs", "temp": "Temporary files"}[kind]
    keeps = {"logs": "Kept: the current log and the privacy activity log.",
             "temp": "Kept: a restore waiting for the next start, chat files from the last 24 hours, anything in use."}[kind]
    root = lfs.root()
    return {"kind": kind, "title": title, "files": len(files), "bytes": sum(_size(f) for f in files), "keeps": keeps,
            "sample": [str(f.relative_to(root)) for f in files[:5]]}


def clean(kind: str, confirm: bool) -> dict[str, Any]:
    if not confirm:
        raise ValueError("Preview first, then confirm to clean.")
    deleted, freed, failed = 0, 0, 0
    for f in _candidates(kind):                                           # the same rules as the preview, checked again now
        try:
            n = f.stat().st_size
            f.unlink()
            deleted += 1; freed += n
        except OSError:
            failed += 1
    return {"kind": kind, "deleted": deleted, "bytes": freed, "failed": failed}


def delete_backup(name: str, confirm: bool) -> dict[str, Any]:
    """One backup, by its exact file name, only directly inside data/backups (no paths, no patterns)."""
    import local_file_service as lfs
    if not confirm:
        raise ValueError("Confirm to delete this backup.")
    if not _BACKUP.match(name or "") or "/" in name or "\\" in name or ".." in name:
        raise ValueError("Unknown backup.")
    base = lfs.backups_dir().resolve()
    p = (base / name).resolve()
    if p.parent != base or not p.is_file():
        raise ValueError("Unknown backup.")
    n = p.stat().st_size
    p.unlink()
    return {"deleted": name, "bytes": n}
