"""10.3 (P4) Benchmark clips recorded in the app (Settings → Voice → Record benchmark clips), Windows.

A speaker reads one of the fixed sentences (voice_sentences.json, the same list as packaging/voice/sentences.json) and the
clip is saved with its EXACT reference: the sentence, or what the speaker says they actually said when it differed. Nothing
here recognizes or "fixes" a reference. The folder is the benchmark's clip format (docs/VOICE_BENCHMARK.md):
    data/voice-bench/clips/<lang>/<id>.webm + <id>.txt (reference) + <id>.json (metadata)
Speakers are pseudonymous (S01…S99). Clips stay on this computer: never uploaded, synced or put in backups (BACKUP_EXCLUDED),
and the user deletes them here."""
from __future__ import annotations

import json
import re
import secrets
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

import local_file_service as lfs

SENTENCES_FILE = Path(__file__).resolve().parent / "voice_sentences.json"
LANGS = ("en", "hi", "hinglish")
SPEEDS = ("normal", "fast", "slow")
NOISES = ("quiet", "background")
MAX_BYTES = 8 * 1024 * 1024                       # a 60 s webm/opus clip is far smaller
MAX_REF = 300
SPEAKER = re.compile(r"^S\d{2}$")
CLIP_ID = re.compile(r"^[a-z]{2,8}-[a-z]{2,10}-\d{2}-S\d{2}-(?:normal|fast|slow)-(?:quiet|background)-[0-9a-f]{6}$")
AUDIO_EXT = {"audio/webm": ".webm", "audio/ogg": ".ogg", "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mp4": ".m4a"}
_LOCK = threading.Lock()


def folder() -> Path:
    return lfs.data_dir() / "voice-bench" / "clips"


def sentences() -> list[dict[str, Any]]:
    return json.loads(SENTENCES_FILE.read_text(encoding="utf-8"))["sentences"]


def save(audio: bytes, content_type: str, sentence_id: str, reference: str, speaker: str, speed: str = "normal",
         noise: str = "quiet") -> dict[str, Any]:
    """Saves one clip with its exact reference. ValueError with a plain message when something is not right."""
    s = next((x for x in sentences() if x["id"] == sentence_id), None)
    if not s:
        raise ValueError("Unknown sentence.")
    ref = " ".join(str(reference or "").split())
    if not ref:
        raise ValueError("Type what was said: the reference can't be empty.")
    if len(ref) > MAX_REF:
        raise ValueError(f"The reference is too long (at most {MAX_REF} characters).")
    if not SPEAKER.match(speaker or ""):
        raise ValueError("Use a speaker code such as S01 (no names).")
    if speed not in SPEEDS or noise not in NOISES:
        raise ValueError("Unknown speed or noise setting.")
    ext = AUDIO_EXT.get((content_type or "").split(";")[0].strip().lower())
    if not ext:
        raise ValueError("Unsupported audio format.")
    if not audio or len(audio) > MAX_BYTES:
        raise ValueError("The recording is empty or too large.")
    lang = s["lang"]
    cid = f"{sentence_id}-{speaker}-{speed}-{noise}-{secrets.token_hex(3)}"
    meta = {"sentence_id": sentence_id, "lang": lang, "category": s.get("category"), "speed": speed, "noise": noise,
            "speaker": speaker, "device": "Abhify.AI Windows app", "recorded_at": datetime.now().isoformat(timespec="minutes"),
            "edited_reference": ref != s["text"]}
    d = folder() / lang
    with _LOCK:
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{cid}{ext}").write_bytes(audio)
        (d / f"{cid}.txt").write_text(ref + "\n", encoding="utf-8")
        (d / f"{cid}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"id": cid, **meta, "reference": ref}


def summary() -> dict[str, Any]:
    """How many clips per language (and the folder, to give to the benchmark tool)."""
    counts = {k: 0 for k in LANGS}
    clips: list[dict[str, Any]] = []
    for lang in LANGS:
        d = folder() / lang
        if not d.is_dir():
            continue
        for txt in sorted(d.glob("*.txt")):
            if not CLIP_ID.match(txt.stem):
                continue
            counts[lang] += 1
            clips.append({"id": txt.stem, "lang": lang, "reference": txt.read_text(encoding="utf-8").strip()[:MAX_REF]})
    return {"folder": str(folder()), "counts": counts, "total": sum(counts.values()), "clips": clips[-50:]}


def delete(cid: str) -> bool:
    """Deletes one clip (audio, reference, metadata) that this app recorded."""
    if not CLIP_ID.match(cid or ""):
        return False
    gone = False
    with _LOCK:
        for lang in LANGS:
            for f in (folder() / lang).glob(f"{cid}.*") if (folder() / lang).is_dir() else ():
                if f.suffix in {".txt", ".json", *AUDIO_EXT.values()}:
                    f.unlink(); gone = True
    return gone
