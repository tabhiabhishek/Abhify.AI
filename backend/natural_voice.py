"""8.9 natural voice (Windows / desktop): Piper neural text-to-speech on this computer.

Owner decision (8.9): delivered ON REQUEST, never inside the installer. Settings → Voice → Natural voice shows each voice
with its licence and size; Download fetches the Piper engine (GPL-3.0 wheel from PyPI) and the chosen voice (Hugging Face
rhasspy/piper-voices) straight to <data>/voices, verifies every file's SHA-256, and only then uses it. Speaking runs fully
on this computer (onnxruntime, already part of the app); the text never leaves it. Nothing downloads without a tap.
"""
from __future__ import annotations

import hashlib
import shutil
import io
import logging
import re
import sys
import threading
import time
import wave
import zipfile
from pathlib import Path
from typing import Any

import local_file_service as lfs

log = logging.getLogger(__name__)

ENGINE = {"file": "piper_tts-1.3.0-cp39-abi3-win_amd64.whl", "bytes": 13_826_773, "license": "GPL-3.0-or-later",
          "sha256": "dc6b5be4e15f3c0f4a6067b515bc6202ddf3e2b0c6cbd6c8bdeccab2453c89c7",
          "url": "https://files.pythonhosted.org/packages/10/a5/d782d469fc19db9bf19f1725d4a6ef77d2413515b61f5017340688f5d093/piper_tts-1.3.0-cp39-abi3-win_amd64.whl"}
HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
VOICES: dict[str, dict[str, Any]] = {
    "hi-female": {"name": "Priyamvada", "lang": "hi", "gender": "female", "label": "Hindi · female", "path": "hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium",
                  "license": "CC BY-NC-SA 4.0 (personal, non-commercial use)", "bytes": 63_516_050,
                  "sha256": "aa63bcf2cd493b55a450f280e23cf77f03afc9af7015e6e5acd43b652f166c88",
                  "json_sha256": "5efc0ccf7529f3528996d46e0fac1f969f681d44a8e55bfa6236ff8841b5d52d"},
    "hi-male": {"name": "Pratham", "lang": "hi", "gender": "male", "label": "Hindi · male", "path": "hi/hi_IN/pratham/medium/hi_IN-pratham-medium",
                "license": "CC BY-NC-SA 4.0 (personal, non-commercial use)", "bytes": 63_516_050,
                "sha256": "169964b0871667f6793416d4b35e97357a68ba1ad01df8580c28048989ee7693",
                "json_sha256": "b68edd2cd7950dd436314013b7cd12e9699e5a3f6fe5af5af94294cf6aa7b9fd"},
    "en-female": {"name": "Alba", "lang": "en", "gender": "female", "label": "English (UK) · female", "path": "en/en_GB/alba/medium/en_GB-alba-medium",
                  "license": "CC BY 4.0", "bytes": 63_221_984,
                  "sha256": "1f9da809b6da1ef4190bb5dd6cce4f4af803274539e9cf9e0693085150bac3d7",
                  "json_sha256": "ed4b1f015a8aae5eb26d4bdeed7b712c660f5698a0dd954aa6df9c8be60b900b"},
    "en-male": {"name": "Ryan", "lang": "en", "gender": "male", "label": "English (US) · male", "path": "en/en_US/ryan/medium/en_US-ryan-medium",
                "license": "CC BY-NC-SA 4.0 (personal, non-commercial use)", "bytes": 63_221_984,
                "sha256": "33b53106e049f68a51f014e4fa10bf5a04e0f7d6668692dc05228cc4554c1d71",
                "json_sha256": "d29061675e660113d51f81650e922134d94cab750271f9ce2bcb05121f925a60"},
    # 8.12 (owner): a calm British male voice, offered as a "Jarvis-like" style (not a copy of any actor's voice)
    "en-gb-male": {"name": "Northern English male", "lang": "en", "gender": "male", "label": "English (UK) · male · calm, Jarvis-like style",
                   "path": "en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium",
                   "license": "CC BY-SA 4.0", "bytes": 63_221_984,
                   "sha256": "41199d55776c142c151e018cf77bea80ca5f01b7b834f81cd781df5b751bf2fb",
                   "json_sha256": "0159d481609238e47e31114496d004b86d7b49d1f95a81adfb6e5ff758d99013"},
}
MAX_CHARS = 1200
_lock = threading.RLock()
_loaded: dict[str, Any] = {}
_jobs: dict[str, dict[str, Any]] = {}          # voice id -> {state, done, total, error}

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_LATIN = re.compile(r"[A-Za-z]")


def folder() -> Path:
    p = lfs.data_dir() / "voices"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _engine_dir() -> Path:
    return folder() / "piper-1.3.0"


def engine_installed() -> bool:
    return (_engine_dir() / "piper" / "espeakbridge.pyd").is_file() and (_engine_dir() / "ok").is_file()


def voice_files(vid: str) -> tuple[Path, Path]:
    base = folder() / Path(VOICES[vid]["path"]).name
    return base.with_suffix(".onnx"), Path(str(base) + ".onnx.json")


def voice_installed(vid: str) -> bool:
    onnx, js = voice_files(vid)
    return onnx.is_file() and js.is_file() and (folder() / f"{vid}.ok").is_file()


def status() -> dict[str, Any]:
    return {"engine": {"installed": engine_installed(), "bytes": ENGINE["bytes"], "license": ENGINE["license"], "source": "pypi.org (piper-tts 1.3.0)",
                       "url": ENGINE["url"]},
            "voices": [{"id": k, **{x: v[x] for x in ("name", "label", "lang", "gender", "license", "bytes")}, "installed": voice_installed(k),
                        "download": dict(_jobs.get(k) or {"state": "idle"}), "source": "huggingface.co/rhasspy/piper-voices",
                        "urls": [HF + v["path"] + ".onnx", HF + v["path"] + ".onnx.json"],               # 8.11.1: for Import (browser download)
                        "have": {"onnx": voice_files(k)[0].is_file(), "json": voice_files(k)[1].is_file()}} for k, v in VOICES.items()]}


# --------------------------------------------------------------------------- download (on request, verified)
def _open(url: str, headers: dict[str, str]):
    """8.11.1: urllib, which uses the Windows proxy settings (httpx ignored them, so downloads failed behind a proxy)."""
    import urllib.request
    import privacy_firewall as pf
    pf.egress("downloads", url)                          # 10.0 dev.4 (D9): checked and logged before it starts
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Abhify.AI", **headers}), timeout=60)


def why(e: BaseException | None, url: str) -> str:
    """One plain sentence for a failed download, naming the host (no paths, no secrets)."""
    from urllib.parse import urlparse
    host = urlparse(url).hostname or "the download site"
    t = f"{type(e).__name__} {e}" if e else ""
    low = t.lower()
    if "getaddrinfo" in low or "11001" in low or "name or service" in low or "nodename" in low:
        r = f"{host} couldn't be found (DNS); this network may block it"
    elif "timed out" in low or "10060" in low or "timeout" in low:
        r = f"{host} didn't answer in time"
    elif "10061" in low or "refused" in low:
        r = f"the connection to {host} was refused (a firewall or proxy may block it)"
    elif "ssl" in low or "certificate" in low:
        r = f"the secure connection to {host} failed (a proxy or antivirus may be intercepting it)"
    elif "http error" in low or "httperror" in low:
        r = f"{host} answered {getattr(e, 'code', '')}".strip()
    else:
        r = f"no connection to {host}"
    return (f"The download failed: {r}. Try again, try another network, or download the files in your browser and use Import below.")


def _fetch(url: str, dest: Path, sha256: str, job: dict[str, Any], tries: int = 3) -> None:
    """Downloads with up to [tries] attempts, resuming a partial file; the SHA-256 is checked before the file is used."""
    import urllib.error
    tmp = dest.with_name(dest.name + ".part")
    last: BaseException | None = None
    for attempt in range(tries):
        have = tmp.stat().st_size if tmp.exists() else 0
        try:
            with _open(url, {"Range": f"bytes={have}-"} if have else {}) as r:
                resumed = have > 0 and getattr(r, "status", 200) == 206
                if not resumed:
                    job["done"] = max(0, job.get("done", 0) - have)
                with open(tmp, "ab" if resumed else "wb") as f:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk); job["done"] = job.get("done", 0) + len(chunk)
            last = None
            break
        except urllib.error.HTTPError as e:
            if e.code == 416 and have:                      # already complete
                last = None
                break
            last = e
            if e.code in (403, 404):
                break
        except (OSError, ValueError) as e:                  # URLError, timeouts, resets
            last = e
        if attempt < tries - 1:
            time.sleep(1.5 * (attempt + 1))
    if last is not None:
        raise ConnectionError(why(last, url))
    h = hashlib.sha256()
    with open(tmp, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    if h.hexdigest() != sha256:
        tmp.unlink(missing_ok=True)
        raise ValueError(f"{dest.name} did not match its published checksum, so it was not used.")
    tmp.replace(dest)


def import_file(src: Path) -> dict[str, Any]:
    """8.11.1: a file the owner downloaded in the browser (engine wheel, a voice .onnx or its .onnx.json). It is accepted only
    if its SHA-256 matches one of the published files below, then installed like a download. Returns {"matched", "status"}."""
    h = hashlib.sha256()
    with open(src, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    digest = h.hexdigest()
    with _lock:
        if digest == ENGINE["sha256"]:
            whl = folder() / ENGINE["file"]
            shutil.copyfile(src, whl)
            _install_engine({})
            matched = "the Piper engine"
        else:
            hit = next(((k, ext) for k, v in VOICES.items() for ext, d in ((".onnx", v["sha256"]), (".onnx.json", v["json_sha256"])) if d == digest), None)
            if not hit:
                raise ValueError("This file doesn't match any of the published natural-voice files (checked by SHA-256), so it wasn't used.")
            k, ext = hit
            onnx, js = voice_files(k)
            shutil.copyfile(src, onnx if ext == ".onnx" else js)
            matched = f"{VOICES[k]['label']} ({'voice' if ext == '.onnx' else 'settings file'})"
        for k, v in VOICES.items():                           # a voice is ready when both files and the engine are there
            onnx, js = voice_files(k)
            if engine_installed() and onnx.is_file() and js.is_file() and not (folder() / f"{k}.ok").is_file():
                (folder() / f"{k}.ok").write_text(v["sha256"], encoding="utf-8")
                _jobs.pop(k, None)
    return {"matched": matched, "status": status()}


def _install_engine(job: dict[str, Any]) -> None:
    if engine_installed():
        return
    whl = folder() / ENGINE["file"]
    if not (whl.is_file() and hashlib.sha256(whl.read_bytes()).hexdigest() == ENGINE["sha256"]):
        _fetch(ENGINE["url"], whl, ENGINE["sha256"], job)
    d = _engine_dir()
    with zipfile.ZipFile(whl) as z:                      # a wheel is a zip: only the package itself is extracted
        for m in z.namelist():
            if m.startswith("piper/") and ".." not in m:
                z.extract(m, d)
    (d / "ok").write_text(ENGINE["sha256"], encoding="utf-8")


def _run(vid: str) -> None:
    job = _jobs[vid]
    try:
        v = VOICES[vid]
        _install_engine(job)
        onnx, js = voice_files(vid)
        if not js.is_file():                                 # 8.11.1: a file already imported (verified) isn't downloaded again
            _fetch(HF + v["path"] + ".onnx.json", js, v["json_sha256"], job)
        if not onnx.is_file():
            _fetch(HF + v["path"] + ".onnx", onnx, v["sha256"], job)
        (folder() / f"{vid}.ok").write_text(v["sha256"], encoding="utf-8")
        job.update(state="done", finished=time.time())
        log.info("Natural voice %s installed", vid)
    except Exception as e:                               # reported to the UI; nothing half-installed is used
        job.update(state="error", error=str(e)[:300] if isinstance(e, (ValueError, ConnectionError)) else why(e, HF))


def download(vid: str) -> dict[str, Any]:
    if vid not in VOICES:
        raise KeyError(vid)
    with _lock:
        if voice_installed(vid) and engine_installed():
            return status()
        if (_jobs.get(vid) or {}).get("state") != "downloading":
            total = VOICES[vid]["bytes"] + (0 if engine_installed() else ENGINE["bytes"])
            _jobs[vid] = {"state": "downloading", "done": 0, "total": total, "error": None, "started": time.time()}
            threading.Thread(target=_run, args=(vid,), name=f"voice-{vid}", daemon=True).start()
    return status()


def remove(vid: str) -> dict[str, Any]:
    """Deletes one downloaded voice (its own files only); the engine stays for the other voices."""
    if vid not in VOICES:
        raise KeyError(vid)
    with _lock:
        _loaded.pop(vid, None)
        for p in (*voice_files(vid), folder() / f"{vid}.ok"):
            p.unlink(missing_ok=True)
    return status()


# --------------------------------------------------------------------------- speaking (on this computer)
def pick(text: str, gender: str, lang: str = "auto", voice: str | None = None) -> str | None:
    """The installed voice for this text: the language asked for, or for Auto the text's own script (Devanagari → Hindi,
    otherwise English), in the chosen gender, falling back to the other gender, then the other language. Pure on inputs
    (installed set read from disk)."""
    want = lang if lang in ("hi", "en") else ("hi" if len(_DEVANAGARI.findall(text)) > len(_LATIN.findall(text)) / 3 else "en")
    if voice in VOICES and voice_installed(voice) and VOICES[voice]["lang"] == want:   # 8.12: the voice the owner chose, for its language
        return voice
    other_l = "en" if want == "hi" else "hi"
    other_g = "male" if gender == "female" else "female"
    for l, g in ((want, gender), (want, other_g), (other_l, gender), (other_l, other_g)):
        vid = f"{l}-{g}"
        if vid in VOICES and voice_installed(vid):
            return vid
    return None


def _voice(vid: str):
    with _lock:
        if vid in _loaded:
            return _loaded[vid]
        if not engine_installed() or not voice_installed(vid):
            raise FileNotFoundError("This natural voice isn't downloaded yet. Download it in Settings → Voice.")
        d = str(_engine_dir())
        if d not in sys.path:
            sys.path.insert(0, d)
        from piper import PiperVoice                       # the downloaded engine
        onnx, js = voice_files(vid)
        while len(_loaded) >= 2:                           # at most two voices in memory (~70 MB each): a Hindi and an English one
            _loaded.pop(next(iter(_loaded)))
        _loaded[vid] = PiperVoice.load(str(onnx), config_path=str(js))
        return _loaded[vid]


def speak(text: str, vid: str, rate: float = 1.0) -> bytes:
    """WAV audio of [text] in voice [vid]. Blocking: call via a thread."""
    text = " ".join(str(text or "").split())[:MAX_CHARS]
    if not text:
        raise ValueError("Nothing to read.")
    voice = _voice(vid)
    from piper import SynthesisConfig
    cfg = SynthesisConfig(length_scale=max(0.6, min(1.6, 1.0 / max(0.5, float(rate or 1.0)))))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        voice.synthesize_wav(text, w, syn_config=cfg)
    return buf.getvalue()
