"""9.9 dev.3 (D7): the transcript library on this computer.

A finished transcription (or an imported .srt / .vtt / .txt) can be saved. Only text and times are kept, never audio, and
only while the Privacy Center switch "Keep transcripts you save" (media.transcripts.local) is on. Each saved transcript
offers sections (media_core.sections), search with times, .srt / .vtt / .md export and "Add to Knowledge".

Storage: one JSON file per transcript in data/transcripts/. NOT yet in the Windows backup (BACKUP_INCLUDE; found in the 10.0 audit,
2026-12-28; fix proposed as 9.9.1). No database change,
no network. Deleting a transcript deletes its file; Knowledge copies made with "Add to Knowledge" stay until removed there.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

import consent
import media_core as mc

CELL = "media.transcripts.local"
MAX_SAVED = 1000
MAX_IMPORT_BYTES = 5 * 1024 * 1024
NAME_MAX = 200
IMPORT_EXT = {".srt", ".vtt", ".txt", ".md"}
_ID = re.compile(r"^[a-f0-9]{32}$")
NOT_ALLOWED = ("Keeping transcripts is off. Turn on \"Keep transcripts you save\" in the Privacy Center "
               "(Audio and video) to save transcripts on this computer.")


class NotAllowed(Exception):
    pass


class NotFound(Exception):
    pass


def folder() -> Path:
    import local_file_service as lfs
    return lfs.data_dir() / "transcripts"


def allowed() -> bool:
    return consent.allows(CELL)


def _path(tid: str) -> Path:
    if not _ID.match(str(tid or "")):
        raise NotFound("No such transcript.")
    return folder() / f"{tid}.json"


def _read(p: Path) -> dict[str, Any] | None:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("segments"), list) else None
    except (OSError, ValueError):
        return None


def _write(rec: dict[str, Any]) -> None:
    p = _path(rec["id"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _clean_name(name: str) -> str:
    n = " ".join(str(name or "").split())[:NAME_MAX]
    return n or "Transcript"


def _segments(segs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for s in segs or []:
        text = " ".join(str(s.get("text", "")).split())
        if not text:
            continue
        start = max(0.0, float(s.get("start") or 0))
        out.append({"start": round(start, 2), "end": round(max(start, float(s.get("end") or start)), 2), "text": text})
    return out[: mc.TRANSCRIPT_MAX_SEGMENTS]


def summary(rec: dict[str, Any]) -> dict[str, Any]:
    segs = rec.get("segments") or []
    return {"id": rec["id"], "name": rec.get("name"), "source": rec.get("source"), "format": rec.get("format"),
            "timed": bool(rec.get("timed")), "language": rec.get("language"), "duration": rec.get("duration"),
            "created": rec.get("created"), "segments": len(segs), "scenes": len(rec.get("scenes") or []),
            "preview": " ".join(s["text"] for s in segs[:3])[:160]}


def save(name: str, segments: list[dict[str, Any]], *, source: str, timed: bool = True, fmt: str | None = None,
         language: str | None = None, duration: float | None = None, scenes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Keeps a transcript (text and times only). Raises NotAllowed without the permission, ValueError when empty."""
    if not allowed():
        raise NotAllowed(NOT_ALLOWED)
    segs = _segments(segments)
    if not segs:
        raise ValueError("There is no text to save.")
    if folder().exists() and sum(1 for _ in folder().glob("*.json")) >= MAX_SAVED:
        raise ValueError(f"Transcripts holds at most {MAX_SAVED}. Delete some you no longer need first.")
    if not timed:
        segs = [{**s, "start": 0.0, "end": 0.0} for s in segs]
    dur = float(duration) if duration else (max(s["end"] for s in segs) if timed else 0.0)
    rec = {"schema": 1, "id": uuid.uuid4().hex, "name": _clean_name(name), "source": source if source in ("whisper", "import", "phone") else "import",
           "format": fmt or ("whisper" if source == "whisper" else "text"), "timed": bool(timed), "language": (language or None),
           "duration": round(dur, 2), "created": int(time.time() * 1000), "segments": segs,
           "scenes": [{"start": round(float(x["start"]), 2), "end": round(float(x.get("end", x["start"])), 2), **({"text": str(x["text"])[:300]} if x.get("text") else {})}
                      for x in (scenes or [])][:500]}
    _write(rec)
    return summary(rec)


def import_text(name: str, data: bytes) -> dict[str, Any]:
    """Saves an imported .srt / .vtt / .txt / .md transcript."""
    ext = Path(str(name or "")).suffix.lower()
    if ext not in IMPORT_EXT:
        raise ValueError("Choose a subtitle or transcript file: .srt, .vtt, .txt or .md.")
    if len(data) > MAX_IMPORT_BYTES:
        raise ValueError(f"The file is larger than {MAX_IMPORT_BYTES // (1024 * 1024)} MB.")
    text = _decode(data)
    t = mc.parse_transcript(text)
    if not t["segments"]:
        raise ValueError("No text was found in this file.")
    return save(Path(name).stem or name, t["segments"], source="import", timed=t["timed"], fmt=t["format"])


def _decode(b: bytes) -> str:
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16")
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def items() -> list[dict[str, Any]]:
    if not folder().exists():
        return []
    out = [summary(r) for r in (_read(p) for p in folder().glob("*.json")) if r and _ID.match(str(r.get("id", "")))]
    return sorted(out, key=lambda r: r.get("created") or 0, reverse=True)


def get(tid: str) -> dict[str, Any]:
    rec = _read(_path(tid))
    if not rec:
        raise NotFound("No such transcript.")
    rec["sections"] = mc.sections(rec["segments"]) if rec.get("timed") else []
    return rec


def search(tid: str, query: str) -> list[dict[str, Any]]:
    return mc.search(get(tid)["segments"], query)


def rename(tid: str, name: str) -> dict[str, Any]:
    rec = get(tid)
    rec.pop("sections", None)
    rec["name"] = _clean_name(name)
    _write(rec)
    return summary(rec)


def delete(tid: str) -> bool:
    p = _path(tid)
    if not p.exists():
        raise NotFound("No such transcript.")
    p.unlink()
    return True


def markdown(rec: dict[str, Any]) -> str:
    """Readable Markdown: a header and outline, then one "[mm:ss] text" line per segment (imports back as timed text)."""
    segs = rec["segments"]
    if not rec.get("timed"):
        return f"# Transcript: {rec['name']}\n\n" + "\n\n".join(s["text"] for s in segs) + "\n"
    secs = rec.get("sections") if "sections" in rec else mc.sections(segs)
    head = f"# Transcript: {rec['name']}\n\n_Length {mc.clock(rec.get('duration') or 0)} · language {rec.get('language') or 'unknown'}_\n\n"
    outline = ("_Sections: " + " · ".join(f"{s['time']} {s['title']}" for s in secs) + "_\n\n") if len(secs) > 1 else ""
    scenes = rec.get("scenes") or []
    sc = ("_Scenes: " + " · ".join(f"{mc.clock(x['start'])}{(' ' + x['text']) if x.get('text') else ''}" for x in scenes) + "_\n\n") if scenes else ""
    return head + outline + sc + "\n".join(f"[{mc.clock(s['start'])}] {s['text']}" for s in segs) + "\n"


def export(tid: str, fmt: str) -> tuple[str, str, str]:
    """(file name, media type, text) for "srt", "vtt" or "md". Subtitles need a timed transcript."""
    rec = get(tid)
    base = re.sub(r'[\\/:*?"<>|]+', " ", rec["name"]).strip()[:80] or "transcript"
    if fmt in ("srt", "vtt"):
        if not rec.get("timed"):
            raise ValueError("This transcript has no times, so it can be exported as .md only.")
        return (f"{base}.{fmt}", "application/x-subrip" if fmt == "srt" else "text/vtt",
                mc.to_srt(rec["segments"]) if fmt == "srt" else mc.to_vtt(rec["segments"]))
    if fmt == "md":
        return f"{base} (transcript).md", "text/markdown", markdown(rec)
    raise ValueError("Export as srt, vtt or md.")
