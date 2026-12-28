"""8.11 offline wake word with Vosk (Windows app), an alternative to the built-in Windows recognizer (wakeword.py).

* Downloaded only when the owner presses Download (Settings → Voice → Wake word): the Vosk 0.3.45 Windows package from PyPI
  (14 MB; only its four DLLs are kept, none of its Python code is used) and the small English model from alphacephei.com
  (41 MB, the same file and checksum as the Android app). Each file's SHA-256 is checked before anything is unpacked.
* Recognition runs in this process through libvosk's C API (ctypes) with a grammar that holds ONLY the wake phrases plus
  "[unk]", so ordinary speech never matches a phrase by force.
* Audio: the open Abhify page sends its microphone audio (16 kHz mono, browser echo cancellation on) over a local WebSocket
  while the page is visible and the wake word is on. The audio is recognised in memory and dropped; nothing is stored,
  logged or sent anywhere. Pausing, turning the wake word off, hiding the page or closing it stops the microphone.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

import local_file_service as lfs

FILES = {
    "engine": {"url": "https://files.pythonhosted.org/packages/c0/4c/deb0861f7da9696f8a255f1731bb73e9412cca29c4b3888a3fcb2a930a59/vosk-0.3.45-py3-none-win_amd64.whl",
               "sha256": "6994ddc68556c7e5730c3b6f6bad13320e3519b13ce3ed2aa25a86724e7c10ac", "bytes": 13997596, "label": "Vosk 0.3.45 engine (Apache-2.0)"},
    "model": {"url": "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
              "sha256": "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498", "bytes": 41205931, "label": "Small English model 0.15 (Apache-2.0)"},
}
DLLS = ("libvosk.dll", "libgcc_s_seh-1.dll", "libstdc++-6.dll", "libwinpthread-1.dll")
RATE = 16000
CONF = {"low": 0.85, "medium": 0.7, "high": 0.55}           # minimum average word confidence (same names as wakeword.SENSITIVITY)
_dl: dict[str, Any] = {"state": "idle"}
_lock = threading.Lock()


def home() -> Path:
    return lfs.root() / "vosk"


def installed() -> bool:
    return all((home() / "lib" / d).is_file() for d in DLLS) and (home() / "model" / "am" / "final.mdl").is_file()


def status() -> dict[str, Any]:
    return {"installed": installed(), "download": dict(_dl), "mb": round(sum(f["bytes"] for f in FILES.values()) / 1048576),
            "files": [{"label": f["label"], "mb": round(f["bytes"] / 1048576, 1), "source": f["url"].split("/")[2]} for f in FILES.values()]}


# --------------------------------------------------------------------------- download (on request only)
def _fetch(url: str, sha: str, dest: Path, key: str, opener=None) -> None:
    import urllib.request
    if opener is None:                                   # 10.0 dev.4 (D9): checked and logged before it starts
        import privacy_firewall as pf
        pf.egress("downloads", url)
    h = hashlib.sha256(); n = 0
    with (opener or urllib.request.urlopen)(url, timeout=60) as r, open(dest, "wb") as f:
        while True:
            b = r.read(1 << 16)
            if not b:
                break
            h.update(b); f.write(b); n += len(b)
            _dl.update({"file": key, "done": _dl.get("base", 0) + n})
    if h.hexdigest() != sha:
        dest.unlink(missing_ok=True)
        raise ValueError(f"The downloaded {key} file didn't match its published checksum, so it wasn't installed. Try again.")


def _unpack(whl: Path, model_zip: Path, target: Path) -> None:
    lib = target / "lib"; lib.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(whl) as z:
        for d in DLLS:
            with z.open(f"vosk/{d}") as src, open(lib / d, "wb") as out:
                shutil.copyfileobj(src, out)
    model = target / "model"; model.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(model_zip) as z:
        if sum(i.file_size for i in z.infolist()) > 200 * 1048576:
            raise ValueError("The model archive is larger than expected, so it wasn't unpacked.")
        for i in z.infolist():
            rel = i.filename.split("/", 1)[1] if "/" in i.filename else ""
            if not rel or i.is_dir():
                continue
            out = (model / rel).resolve()
            if model.resolve() not in out.parents:                    # no path outside the model folder (zip slip)
                raise ValueError("The model archive has an unsafe path, so it wasn't unpacked.")
            out.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, open(out, "wb") as f:
                shutil.copyfileobj(src, f)


def download(opener=None) -> dict[str, Any]:
    """Starts the download in the background (status() reports progress). Owner-confirmed by the caller."""
    with _lock:
        if _dl.get("state") == "downloading":
            return status()
        _dl.clear(); _dl.update({"state": "downloading", "done": 0, "total": sum(f["bytes"] for f in FILES.values()), "base": 0})

    def run() -> None:
        tmp = home() / ".download"
        try:
            shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
            whl, mz = tmp / "vosk.whl", tmp / "model.zip"
            _fetch(FILES["engine"]["url"], FILES["engine"]["sha256"], whl, "engine", opener)
            _dl["base"] = FILES["engine"]["bytes"]
            _fetch(FILES["model"]["url"], FILES["model"]["sha256"], mz, "model", opener)
            stage = tmp / "unpacked"
            _unpack(whl, mz, stage)
            for part in ("lib", "model"):                               # replace only after everything checked out
                shutil.rmtree(home() / part, ignore_errors=True)
                shutil.move(str(stage / part), str(home() / part))
            _dl.update({"state": "done", "done": _dl["total"]})
        except Exception as e:  # noqa: BLE001 - reported to the page
            _dl.update({"state": "error", "error": str(e) if isinstance(e, ValueError) else f"The download failed ({type(e).__name__}). Check the internet connection and try again."})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    threading.Thread(target=run, name="vosk-download", daemon=True).start()
    return status()


def remove() -> dict[str, Any]:
    """Deletes the engine and model. A DLL already loaded in this run can't be deleted on Windows: then it goes at the next start."""
    shutil.rmtree(home(), ignore_errors=True)
    out = status()
    if home().exists():
        out["note"] = "Some files are in use and will be removed after Abhify.AI restarts."
        (home() / ".remove").write_text("1", encoding="utf-8")
    return out


def cleanup_at_start() -> None:
    if (home() / ".remove").exists():
        shutil.rmtree(home(), ignore_errors=True)


# --------------------------------------------------------------------------- recognition (libvosk C API)
_api: Any = None
_model: Any = None


def _lib() -> Any:
    global _api
    if _api is None:
        lib = home() / "lib"
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(str(lib))
        a = ctypes.CDLL(str(lib / "libvosk.dll"))
        a.vosk_set_log_level.argtypes = [ctypes.c_int]
        a.vosk_model_new.restype = ctypes.c_void_p; a.vosk_model_new.argtypes = [ctypes.c_char_p]
        a.vosk_recognizer_new_grm.restype = ctypes.c_void_p; a.vosk_recognizer_new_grm.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_char_p]
        a.vosk_recognizer_set_words.argtypes = [ctypes.c_void_p, ctypes.c_int]
        a.vosk_recognizer_accept_waveform.restype = ctypes.c_int; a.vosk_recognizer_accept_waveform.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        for f in ("vosk_recognizer_result", "vosk_recognizer_final_result", "vosk_recognizer_partial_result"):
            getattr(a, f).restype = ctypes.c_char_p; getattr(a, f).argtypes = [ctypes.c_void_p]
        a.vosk_recognizer_free.argtypes = [ctypes.c_void_p]
        a.vosk_model_find_word.restype = ctypes.c_int; a.vosk_model_find_word.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        a.vosk_set_log_level(-1)
        _api = a
    return _api


def _load_model() -> Any:
    global _model
    if _model is None:
        m = _lib().vosk_model_new(str(home() / "model").encode("utf-8"))
        if not m:
            raise RuntimeError("The Vosk model couldn't be loaded. Remove it and download it again.")
        _model = m
    return _model


_ASPIRATED = (("bh", "bb"), ("bh", "b"), ("dh", "d"), ("th", "t"), ("kh", "k"), ("gh", "g"), ("ph", "f"), ("jh", "j"), ("chh", "ch"), ("aa", "a"), ("ee", "i"), ("oo", "u"))
_ENDINGS = (("i", ("y", "ie", "ee", "i")), ("y", ("i", "ie", "ai", "y")), ("a", ("ah", "a")), ("u", ("oo", "u")))


def _variants(word: str) -> list[str]:
    """Spellings that sound like [word] (Indian names written in English: Abhi → abby, abi; Dhruv → druv). Pure."""
    out = [word]
    for src, dst in _ASPIRATED:
        out += [v.replace(src, dst) for v in out if src in v]
    ordered = []                                                   # the English spelling of the ending first: abby before abi
    for v in out:
        for end, alts in _ENDINGS:
            if v.endswith(end):
                ordered += [v[: -len(end)] + a for a in alts]
        ordered.append(v)
    return list(dict.fromkeys(ordered))


def alikes(word: str, known, limit: int = 3) -> list[str]:
    """Up to [limit] spellings of [word] the model knows: single words first, else two known pieces ("abhify" → "abby fi")."""
    singles = [v for v in _variants(word) if known(v)][:limit]
    if singles:
        return singles
    for k in range(len(word) - 2, 1, -1):                            # the longest known first part: "abby fi", not "ab hifi"
        a = [v for v in _variants(word[:k]) if known(v)][:2]
        b = [v for v in _variants(word[k:]) if known(v)][:3] if a else []
        if a and b:
            return [f"{x} {y}" for x in a for y in b][:limit]
    return []


def sound_alike(word: str, known) -> str | None:
    """The best known spelling of [word] (one word, or two known pieces), or None. [known](w) -> bool."""
    r = alikes(word, known, 1)
    return r[0] if r else None


def spoken_forms(phrases: list[str], known, limit: int = 4) -> dict[str, list[str]]:
    """{phrase: up to [limit] spellings the recogniser listens for}; [] when a word has no known sound-alike. Real voices say a
    name in slightly different ways, so a few close spellings are all accepted (each still has to be the whole phrase)."""
    out: dict[str, list[str]] = {}
    for p in phrases:
        forms = [""]
        for w in norm(p).split():
            opts = [w] if known(w) else alikes(w, known)
            forms = [f"{f} {o}".strip() for f in forms for o in opts][:limit]
        out[p] = forms if norm(p) and forms != [""] else []
    return out


def spoken(phrases: list[str], known) -> dict[str, str | None]:
    """{phrase: the main spelling the recogniser listens for}; None when a word has no known sound-alike. Pure given [known]."""
    return {p: (f[0] if f else None) for p, f in spoken_forms(phrases, known).items()}


def known_word(w: str) -> bool:
    return _lib().vosk_model_find_word(_load_model(), w.encode("utf-8")) >= 0


def unknown_words(phrases: list[str]) -> list[str]:
    """Words of the phrases the model can't recognise (its vocabulary is fixed; such a word would never be heard)."""
    m = _load_model()
    return sorted({w for p in phrases for w in norm(p).split() if _lib().vosk_model_find_word(m, w.encode("utf-8")) < 0})


def norm(s: str) -> str:
    return re.sub(r"[^a-z' ]+", " ", (s or "").lower()).strip()


def match(result: dict[str, Any], phrases: list[str], min_conf: float) -> str | None:
    """The wake phrase in a Vosk result, or None. Pure (tested without the engine). The result's text must contain a whole
    phrase, and the words of that phrase must average at least [min_conf] when Vosk reports confidences."""
    text = " " + norm(result.get("text", "")) + " "
    for p in phrases:
        n = norm(p)
        if not n or f" {n} " not in text:
            continue
        words = [w for w in result.get("result") or [] if w.get("word") in n.split()]
        conf = sum(w.get("conf", 1.0) for w in words) / len(words) if words else 1.0
        if conf >= min_conf:
            return p
    return None


class Session:
    """One page's microphone stream: feed() 16-bit PCM; returns the detected phrase or None."""

    def __init__(self, phrases: list[str], sensitivity: str = "medium") -> None:
        self.phrases = phrases
        self.min_conf = CONF.get(sensitivity, 0.7)
        self.forms = {f: p for p, fs in spoken_forms(phrases, known_word).items() for f in fs}   # what is heard → the phrase the user set
        if not self.forms:
            raise ValueError("None of the wake phrases can be recognised by the Vosk English model. Choose another name.")
        grammar = json.dumps(sorted(self.forms) + ["[unk]"])
        self.rec = _lib().vosk_recognizer_new_grm(_load_model(), float(RATE), grammar.encode("utf-8"))
        _lib().vosk_recognizer_set_words(self.rec, 1)
        self.ms = 0.0

    def feed(self, pcm: bytes) -> str | None:
        t0 = time.perf_counter()
        a = _lib()
        done = a.vosk_recognizer_accept_waveform(self.rec, pcm, len(pcm))
        out = json.loads((a.vosk_recognizer_result(self.rec) if done else b"{}") or b"{}")
        self.ms += (time.perf_counter() - t0) * 1000
        hit = match(out, list(self.forms), self.min_conf) if done else None
        return self.forms.get(hit) if hit else None

    def close(self) -> None:
        if self.rec:
            _lib().vosk_recognizer_free(self.rec); self.rec = None
