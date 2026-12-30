"""10.3 P1: Personal Vocabulary on this computer (data/voice_vocab.json; in backups, never synced or sent anywhere).
Rules in vocab_core (shared with the Web app and the phone). Each entry gets a short id so it can be edited or deleted."""
from __future__ import annotations

import json
import os
import secrets
import threading
from typing import Any

import local_file_service as lfs
import vocab_core as vc

_LOCK = threading.Lock()


def path():
    return lfs.data_dir() / "voice_vocab.json"


def load() -> list[dict[str, Any]]:
    p = path()
    try:
        raw = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else []
    except (OSError, ValueError):
        raw = []
    out, seen = [], set()
    for e in raw if isinstance(raw, list) else []:
        c, _ = vc.validate(e if isinstance(e, dict) else {})
        if not c:
            continue
        key = " ".join(vc.words(c["term"]))
        if key in seen:
            continue
        seen.add(key)
        eid = str(e.get("id") or "")[:16] or secrets.token_hex(4)
        out.append({"id": eid, **c})
    return out[:vc.MAX_ENTRIES]


def _save(entries: list[dict[str, Any]]) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _check(entries: list[dict[str, Any]], c: dict[str, Any], skip_id: str | None = None) -> None:
    key = " ".join(vc.words(c["term"]))
    if any(" ".join(vc.words(e["term"])) == key and e["id"] != skip_id for e in entries):
        raise ValueError(f'"{c["term"]}" is already in your vocabulary.')


def add(entry: dict[str, Any]) -> dict[str, Any]:
    c, err = vc.validate(entry)
    if err:
        raise ValueError(err)
    with _LOCK:
        entries = load()
        if len(entries) >= vc.MAX_ENTRIES:
            raise ValueError(f"Your vocabulary is full ({vc.MAX_ENTRIES} entries). Delete one first.")
        _check(entries, c)
        item = {"id": secrets.token_hex(4), **c}
        _save(entries + [item])
        return item


def update(eid: str, entry: dict[str, Any]) -> dict[str, Any]:
    c, err = vc.validate(entry)
    if err:
        raise ValueError(err)
    with _LOCK:
        entries = load()
        if not any(e["id"] == eid for e in entries):
            raise KeyError(eid)
        _check(entries, c, skip_id=eid)
        item = {"id": eid, **c}
        _save([item if e["id"] == eid else e for e in entries])
        return item


def delete(eid: str) -> bool:
    with _LOCK:
        entries = load()
        kept = [e for e in entries if e["id"] != eid]
        if len(kept) == len(entries):
            return False
        _save(kept)
        return True


def hint_terms() -> tuple[str, ...]:
    """The terms given to the local speech model as a hint (Whisper "hotwords" on the more accurate models)."""
    try:
        return tuple(vc.hint_terms(load()))
    except Exception:  # noqa: BLE001 - a hint is optional; never stop transcription for it
        return ()
