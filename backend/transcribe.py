"""
transcribe.py: Faster-Whisper speech recognition on this computer (the private, local voice engine).

The frontend records audio with MediaRecorder and posts it here; nothing leaves the computer.

7.1: the model is loaded ONLY from the local cache (local_files_only). Before, the first transcription on a computer
without the model silently downloaded it (about 145 MB for "base") from Hugging Face, and offline it failed with a raw
library error. Now status() says whether the model is installed and download() fetches it only when the user presses
Download (with the size shown). The model is loaded lazily on first use and reused afterwards. On machines with an
NVIDIA GPU it runs on CUDA (float16); otherwise on the CPU (int8).
"""
from __future__ import annotations

import io
import logging
import threading
import time

from config import get_settings

log = logging.getLogger(__name__)

_model = None
_lock = threading.Lock()
_device = None
# Download sizes of the official faster-whisper conversions (Systran/faster-whisper-*, model.bin + tokenizer), in MB.
SIZES_MB = {"tiny": 75, "base": 145, "small": 484, "medium": 1530, "large-v3": 3090}
_download = {"state": "idle", "error": None, "started": None, "finished": None}
_loaded_name = None
# 8.13 (owner: "on the laptop it doesn't recognise my voice as accurately as my phone"): the speech model can be chosen.
# "base" stays the default (fast everywhere); "small" understands accents and names much better; "medium" is the most
# accurate but slow without an NVIDIA GPU. Each is downloaded only when the user presses Download (size shown first).
CHOICES = ("base", "small", "medium")
CHOICE_INFO = {"base": "Standard: fast on any computer", "small": "More accurate: better with accents and names (recommended)",
               "medium": "Most accurate: slow without an NVIDIA graphics card"}
# 8.13: Whisper is told the app's names, so "Abhify" and "Abhi" are written correctly (not "Apathy", "Of high"). Measured on
# English, Indian names, technical terms, Hindi and Hinglish (8.13 report): "base" does best with a short prompt (hotwords make
# it invent text on Hinglish); "small"/"medium" do best with hotwords (a prompt makes them drop a leading "Abhi,").
NAME_PROMPT = "Abhify, Abhi."
HOTWORDS = "Abhify Abhi PyTorch TensorFlow scikit-learn"


def hint_options(name: str, personal: tuple[str, ...] = ()) -> dict:
    """The name hint for a model (pure, tested). 10.2 (owner: "desktop doesn't hear me as accurately as the phone"): the
    more accurate models also get the user's own saved name, so it is written correctly. "base" keeps its short prompt
    (8.13 measurements: hotwords make it invent text)."""
    if name in ("tiny", "base"):
        return {"initial_prompt": NAME_PROMPT}
    extra = " ".join(w for w in personal if w and w.lower() not in HOTWORDS.lower().split())
    return {"hotwords": f"{HOTWORDS} {extra}".strip()[:HOTWORDS_MAX]}


HOTWORDS_MAX = 400            # 10.3: Whisper's prompt budget is small; the user's vocabulary is cut to fit
# 10.3 (experimental, not yet measured with real clips): "Hinglish" asks Whisper for Hindi in Latin letters by giving it
# an example in that style. Only on the more accurate models (base invents text with long prompts, 8.13).
HINGLISH_PROMPT = "Haan, main kal subah office jaunga. Kya aap mujhe reminder bhej sakte ho? Theek hai, thank you."


def language_options(name: str, language: str | None) -> tuple[str | None, dict]:
    """(Whisper's language, extra options) for the app's speech language. Pure (tested)."""
    if language == "hinglish":
        return "hi", ({"initial_prompt": HINGLISH_PROMPT} if name not in ("tiny", "base") else {})
    return language, {}


PERSONAL_MAX = 40


def personal_words() -> tuple[str, ...]:
    """10.2: the user's saved name (Settings → Personalization) as a hint for the local speech model, only when the
    assistant may use preferences (consent). It stays on this computer: speech recognition is local."""
    try:
        import consent
        import database as db
        if not consent.allows("assistant.preferences.local"):
            return ()
        name = " ".join(str(dict(db.get_prefs()).get("user_name") or "").split())[:PERSONAL_MAX]
        name = "".join(ch for ch in name if ch.isalpha() or ch in " -'")
        return tuple(w for w in name.split() if len(w) > 1)
    except Exception:  # noqa: BLE001 - a hint is optional; never stop transcription for it
        return ()


def _choice_file():
    import local_file_service as lfs
    return lfs.config_dir() / "speech.json"


def model_name() -> str:
    """The chosen speech model (Settings -> Voice), else the configured default."""
    try:
        import json
        name = json.loads(_choice_file().read_text(encoding="utf-8")).get("model")
        if name in CHOICES:
            return name
    except Exception:  # noqa: BLE001 - no choice saved yet
        pass
    return get_settings().whisper_model


def set_model(name: str) -> dict:
    """Saves the chosen speech model (nothing is downloaded here). The loaded model is replaced on the next use."""
    global _model, _loaded_name
    if name not in CHOICES:
        raise ValueError(f"Choose one of: {', '.join(CHOICES)}.")
    import json
    f = _choice_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"model": name}), encoding="utf-8")
    with _lock:
        if _loaded_name != name:
            _model, _loaded_name = None, None
    if _download["state"] in ("done", "error"):
        _download.update(state="idle", error=None)
    return status()


class NotInstalled(RuntimeError):
    """The speech model isn't on this computer yet (the user hasn't downloaded it)."""


def _repo(name: str) -> str:
    return name if "/" in name else f"Systran/faster-whisper-{name}"


def library_available() -> bool:
    try:
        import faster_whisper  # noqa: F401  (heavy import only to check it exists)
        return True
    except Exception:  # noqa: BLE001 - a broken install is "not available", never a crash
        return False


def model_installed(name: str | None = None) -> bool:
    """True when the model files are in the local cache (checked without any network access)."""
    name = name or model_name()
    try:
        from faster_whisper.utils import download_model
        download_model(name, local_files_only=True)
        return True
    except Exception:  # noqa: BLE001 - missing snapshot, no cache folder, ...
        return False


def status() -> dict:
    name = model_name()
    lib = library_available()
    installed = lib and model_installed(name)
    return {"engine": "faster-whisper", "available": lib, "model": name, "installed": installed,
            "loaded": _model is not None, "device": _device, "download_mb": SIZES_MB.get(name),
            "source": f"huggingface.co/{_repo(name)}", "download": dict(_download),
            "ready": bool(lib and installed),
            "choices": [{"model": c, "mb": SIZES_MB[c], "label": CHOICE_INFO[c], "installed": bool(lib and model_installed(c))} for c in CHOICES]}


def _run_download(name: str) -> None:
    try:
        import privacy_firewall as pf
        pf.egress("downloads", f"https://huggingface.co/{_repo(name)}")      # 10.0 (D9): checked and logged before it starts
        from faster_whisper.utils import download_model
        download_model(name)
        _download.update(state="done", finished=time.time())
        log.info("Whisper '%s' downloaded", name)
    except Exception as e:  # noqa: BLE001 - reported to the UI
        _download.update(state="error", error=f"The download failed ({type(e).__name__}). Check the internet connection and try again.",
                         finished=time.time())
        log.warning("Whisper download failed: %s", type(e).__name__)


def download() -> dict:
    """Starts the user-approved download of the configured model (one at a time). Returns the status."""
    name = model_name()
    if not library_available():
        raise RuntimeError("The speech recognition library isn't installed in this copy of Abhify.AI.")
    if model_installed(name):
        _download.update(state="done", error=None)
        return status()
    if _download["state"] != "downloading":
        _download.update(state="downloading", error=None, started=time.time(), finished=None)
        threading.Thread(target=_run_download, args=(name,), name="whisper-download", daemon=True).start()
    return status()


def _load():
    global _model, _device, _loaded_name
    with _lock:
        name = model_name()
        if _model is not None and _loaded_name in (None, name):
            return _model
        _model = None
        s = get_settings()
        if not model_installed(name):
            raise NotInstalled(f"The local speech model (Whisper {name}, about {SIZES_MB.get(name, '?')} MB) "
                               "isn't installed yet. Download it in Settings → Voice, or choose the browser's speech recognition.")
        from faster_whisper import WhisperModel   # heavy import: only when needed
        attempts = [("cuda", "float16"), ("cpu", "int8")] if s.whisper_device == "auto" else \
                   [(s.whisper_device, "float16" if s.whisper_device == "cuda" else "int8")]
        last = None
        for device, compute in attempts:
            try:
                _model = WhisperModel(name, device=device, compute_type=compute, local_files_only=True)
                _device, _loaded_name = device, name
                log.info("Whisper '%s' loaded on %s (%s)", name, device, compute)
                return _model
            except Exception as e:  # no CUDA runtime, etc.
                last = e
                log.warning("Whisper on %s failed: %s", device, e)
        raise RuntimeError(f"Could not load Whisper: {last}")


def unload() -> bool:
    """8.13: frees the speech model's memory (no Abhify.AI window is open). It loads again on the next voice request."""
    global _model, _loaded_name
    with _lock:
        had = _model is not None
        _model, _loaded_name = None, None
    if had:
        import gc
        gc.collect()
    return had


# 7.1.0: Whisper is known to "hear" these on silence or noise. Kept only when the clip really contains speech.
HALLUCINATIONS = {"thank you", "thank you.", "thanks for watching", "thanks for watching!", "thank you for watching", "you", "bye", "bye.",
                  "bye-bye", "so", "okay", "oh", "hmm", "uh", "subtitles by the amara.org community", "please subscribe", ".", "...", "♪"}
MIN_SPEECH_S = 0.3


def keep_segment(text: str, no_speech_prob: float, avg_logprob: float) -> bool:
    """A segment is speech unless Whisper itself says it's probably not (silence/noise), or it's a known silence phrase
    with low confidence. Pure (tested)."""
    t = text.strip()
    if not t:
        return False
    if no_speech_prob > 0.6 and avg_logprob < -0.8:
        return False
    if t.lower().strip(" !?.,") in {h.strip(" !?.,") for h in HALLUCINATIONS} and (no_speech_prob > 0.3 or avg_logprob < -0.6):
        return False
    return True


HINT_MAX_S = 6.0          # 8.7: a clip this short may be re-run in the language of your earlier voice turns
HINT_MIN_PROB = 0.7


def _words(t: str) -> list[str]:
    return "".join(ch for ch in t.lower() if ch.isalnum() or ch == " ").split()


def drop_prompt_echo(text: str, personal: tuple[str, ...] = ()) -> str:
    """8.13: Whisper can repeat its name hint on a clip without speech ("Abhify, Abhi."); that is never a request. Pure.
    10.2: also the hint with the user's name added to it."""
    w = _words(text)
    with_name = _words(" ".join((HOTWORDS, *personal)))
    if w and (w in (_words(NAME_PROMPT), _words(HOTWORDS), with_name) or set(w) <= {"abhify", "abhi"}):
        return ""                                            # 8.13: only the hint's names (e.g. "Abhify.") is never a request
    return text


def use_hint(detected: str | None, prob: float | None, duration: float, hint: str | None, language: str | None) -> bool:
    """8.7 better voice turns: Whisper often guesses the wrong language on a short clip ("yes", "next one"). When you did
    not choose a language, the clip is short, the guess is unsure and differs from the language of your previous voice turns
    (the hint), the clip is transcribed once more in that language. Pure (tested)."""
    if language or not hint or not detected or detected == hint:
        return False
    return duration <= HINT_MAX_S and (prob if prob is not None else 1.0) < HINT_MIN_PROB


def transcribe(audio: bytes, language: str | None = None, hint: str | None = None) -> dict:
    """Transcribe an audio clip (webm/ogg/wav/mp3...). Blocking: call via a thread.
    7.1.0: when the clip holds no speech (silence, a muted or wrong microphone), the text is empty and `speech` is False,
    so the app says the microphone didn't pick up a voice instead of acting on words Whisper invented."""
    model = _load()
    import voice_vocab
    vocab = voice_vocab.hint_terms()                                      # 10.3 P1: the user's own words
    personal = personal_words() + vocab
    name = _loaded_name or model_name()
    language, lang_opts = language_options(name, language)
    opts = dict(beam_size=5, vad_filter=True, condition_on_previous_text=False, without_timestamps=True,
                **hint_options(name, personal))   # 8.13; 10.2: + the user's saved name; 10.3: + vocabulary
    opts.update(lang_opts)
    segments, info = model.transcribe(io.BytesIO(audio), language=language, **opts)
    segs = list(segments)
    hinted = False
    if use_hint(info.language, getattr(info, "language_probability", None), float(info.duration or 0.0), hint, language):
        segments, info2 = model.transcribe(io.BytesIO(audio), language=hint, **opts)
        segs, hinted = list(segments), True
        info2.language_probability = getattr(info, "language_probability", None)
        info = info2
    speech_s = float(getattr(info, "duration_after_vad", info.duration) or 0.0)
    kept_segs = [s for s in segs if keep_segment(s.text, getattr(s, "no_speech_prob", 0.0), getattr(s, "avg_logprob", 0.0))]
    kept = [s.text.strip() for s in kept_segs]
    text = drop_prompt_echo(" ".join(kept).strip(), personal) if speech_s >= MIN_SPEECH_S else ""
    # 10.2: how sure Whisper was (mean log-probability of the kept text; about -0.3 is clear, below -0.75 is unsure)
    confidence = round(sum(float(getattr(s, "avg_logprob", 0.0) or 0.0) for s in kept_segs) / len(kept_segs), 3) if kept_segs and text else None
    return {"text": text, "language": info.language, "duration": round(info.duration, 2), "speech": speech_s >= MIN_SPEECH_S,
            "speech_seconds": round(speech_s, 2), "dropped": len(segs) - len(kept),
            "language_probability": round(float(getattr(info, "language_probability", 0.0) or 0.0), 3), "hinted": hinted,
            "confidence": confidence,
            # 10.3: was the user's vocabulary given to the model as a hint? (only the more accurate models take one)
            "vocab_hint": bool(vocab) and "hotwords" in opts}


# --------------------------------------------------------------------------- 8.7 transcribe an audio or video file
MEDIA_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wma",
             ".mp4", ".m4v", ".mkv", ".mov", ".webm", ".avi", ".wmv", ".mpeg", ".mpg", ".3gp"}
MEDIA_MAX_MB = 1024


def stamp(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 3600:d}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def transcript_markdown(name: str, segments: list[dict], language: str | None, duration: float) -> str:
    """The transcript as Markdown with a timestamp per segment. Pure (tested)."""
    head = f"# Transcript: {name}\n\n_Length {stamp(duration)} · language {language or 'unknown'} · transcribed on this computer (Whisper)_\n\n"
    body = "\n".join(f"[{stamp(s['start'])}] {s['text']}" for s in segments) or "_No speech was recognised._"
    return head + body + "\n"


def transcribe_media(path: str, name: str, language: str | None = None) -> dict:
    """A whole audio or video file (the sound track of a video) on this computer. Blocking: call via a thread."""
    model = _load()
    segments, info = model.transcribe(path, language=language, beam_size=5, vad_filter=True, condition_on_previous_text=False)
    segs = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments
            if keep_segment(s.text, getattr(s, "no_speech_prob", 0.0), getattr(s, "avg_logprob", 0.0))]
    duration = float(info.duration or 0.0)
    return {"name": name, "language": info.language, "duration": round(duration, 2), "segments": segs,
            "text": " ".join(s["text"] for s in segs).strip(), "markdown": transcript_markdown(name, segs, info.language, duration)}
