"""integrity.py: 9.6 dev.4 start-up integrity check for Windows. READ-ONLY: it reports, it never repairs, moves or deletes.

Checks: the database answers SQLite's quick_check (opened read-only) at the expected schema version; the settings, consent,
memory and model-health files are readable JSON when they exist; the data folders exist. The report holds names and short
reasons only (never file contents); paths are relative to the data folder.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

LAST: dict[str, Any] = {}


def _item(name: str, ok: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _database(path: Path, expected: int) -> list[dict[str, Any]]:
    if not path.exists():
        return [_item("Database", True, "not created yet (a new install)")]
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=5)     # read-only: nothing can change
        try:
            res = [r[0] for r in conn.execute("PRAGMA quick_check(5)")]
            version = conn.execute("PRAGMA user_version").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error as e:
        return [_item("Database", False, f"couldn't be opened ({type(e).__name__}). Restore a backup from System → Backups if this continues.")]
    out = [_item("Database", res == ["ok"], "quick check passed" if res == ["ok"] else
                 "SQLite reports damage: " + "; ".join(str(r)[:80] for r in res[:3]) + ". Nothing was changed; restore a backup if answers fail.")]
    if version and expected and version != expected:
        out.append(_item("Database version", version < expected, f"v{version} (this app expects v{expected})"))
    return out


def _json_file(name: str, path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        json.loads(path.read_text(encoding="utf-8"))
        return _item(name, True, "readable")
    except (OSError, ValueError) as e:
        return _item(name, False, f"not readable ({type(e).__name__}); the app uses its defaults for it. Nothing was changed.")


def check() -> dict[str, Any]:
    import database as db
    import local_file_service as lfs
    items: list[dict[str, Any]] = []
    try:
        items += _database(Path(lfs.db_path()), db.SCHEMA_VERSION)
    except Exception as e:                                       # noqa: BLE001 - a report, never a crash
        items.append(_item("Database", False, f"check failed ({type(e).__name__})"))
    for name, p in (("Settings", lfs.config_dir() / "settings.json"), ("Privacy choices", lfs.config_dir() / "consent.json"),
                    ("Memory details", lfs.memory_dir() / "meta.json"), ("Model health", lfs.config_dir() / "model_health.json")):
        r = _json_file(name, p)
        if r:
            items.append(r)
    for name, p in (("Data folder", lfs.data_dir()), ("Config folder", lfs.config_dir())):
        items.append(_item(name, p.is_dir(), "present" if p.is_dir() else "missing (created again when needed)"))
    report = {"ok": all(i["ok"] for i in items), "checked_at": int(time.time()), "items": items,
              "problems": sum(1 for i in items if not i["ok"])}
    LAST.clear(); LAST.update(report)
    return report


def last() -> dict[str, Any]:
    return dict(LAST) if LAST else check()
