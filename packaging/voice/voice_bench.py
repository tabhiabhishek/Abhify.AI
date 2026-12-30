"""10.3 P4: local voice benchmark for the Windows speech engine (faster-whisper), per model and device.

Measures, per model: load time, per-clip latency, real-time factor, time to the first segment, process CPU %, peak RAM,
GPU use (nvidia-smi, when present), and WER/CER per clip, per language and per category (backend/voice_metrics.py).

Two kinds of data, always reported separately:
  REAL       --clips DIR: recordings of a person reading packaging/voice/sentences.json, each with its exact reference
             transcript (folder format in docs/VOICE_BENCHMARK.md). This is the only accuracy result that counts.
  SYNTHETIC  --synthetic: Windows' own text-to-speech voices (System.Speech) read the English sentences (Hindi only if a
             Hindi voice is installed). Good for speed/RAM; its WER/CER is NOT representative of real speech.

Nothing is downloaded: models are loaded with local_files_only from the Hugging Face cache; a model that is not on this
PC is reported as "not installed". The real Abhify.AI data folder is never used (a throw-away ABHIFY_DATA_DIR is set).
Each model/device run happens in its own child process, so load time and peak RAM are not mixed between models.

  python packaging/voice/voice_bench.py --synthetic --models base,small --device cpu,auto
  python packaging/voice/voice_bench.py --clips D:/voice-clips --models small --language auto --vocab my_vocab.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BACKEND = ROOT / "backend"
SENTENCES = HERE / "sentences.json"
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".oga", ".opus", ".flac", ".webm", ".aac", ".wma"}
LANGS = ("en", "hi", "hinglish")
KNOWN_MODELS = ("tiny", "base", "small", "medium", "large-v3")
MISSING_REAL = "Missing: real recorded English/Hindi/Hinglish clips (no --clips folder given). No accuracy result for real speech exists yet."
SYNTH_LABEL = "SYNTHETIC voice (Windows System.Speech) - not representative of real speech; NOT an accuracy result"

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
import voice_metrics as vm  # noqa: E402  (pure, no dependencies)


# --------------------------------------------------------------------------- sentences and clips
def load_sentences(path: Path = SENTENCES) -> list[dict[str, Any]]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["sentences"]


def audio_seconds(path: Path) -> float | None:
    """Length of a clip: wave header for .wav, else PyAV (already in the app's environment) if it is importable."""
    p = Path(path)
    try:
        if p.suffix.lower() == ".wav":
            with wave.open(str(p), "rb") as w:
                return round(w.getnframes() / float(w.getframerate()), 3)
    except (wave.Error, EOFError, OSError):
        pass
    try:
        import av
        with av.open(str(p)) as c:
            return round(float(c.duration) / 1_000_000, 3) if c.duration else None
    except Exception:  # noqa: BLE001 - unknown length is reported, not fatal
        return None


def _meta_for(clip_id: str, sidecar: dict[str, Any], folder_lang: str | None, by_id: dict[str, dict]) -> dict[str, Any]:
    sid = sidecar.get("sentence_id") or next((s for s in sorted(by_id, key=len, reverse=True) if clip_id == s or clip_id.startswith(s + "-") or clip_id.startswith(s + "_")), None)
    sent = by_id.get(sid or "", {})
    return {
        "sentence_id": sid,
        "lang": sidecar.get("lang") or sent.get("lang") or folder_lang or "unknown",
        "category": sidecar.get("category") or sent.get("category") or "unknown",
        "speed": sidecar.get("speed") or "unknown",
        "noise": sidecar.get("noise") or "unknown",
        "speaker": sidecar.get("speaker") or "unknown",
        "device": sidecar.get("device") or "unknown",
        "recorded_at": sidecar.get("recorded_at"),
    }


def load_clips(folder: Path, sentences: list[dict[str, Any]] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """REAL clips from a folder: <id>.<audio> + <id>.txt (exact reference, UTF-8) + optional <id>.json, at any depth
    (clips/<lang>/<id>.wav works too), and/or a manifest.json [{"audio", "ref", ...}]. Returns (clips, skipped)."""
    folder = Path(folder)
    by_id = {s["id"]: s for s in (sentences if sentences is not None else load_sentences())}
    clips: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    seen: set[Path] = set()
    man = folder / "manifest.json"
    if man.exists():
        entries = json.loads(man.read_text(encoding="utf-8-sig"))
        entries = entries.get("clips", []) if isinstance(entries, dict) else entries
        for e in entries:
            audio = (folder / str(e.get("audio", ""))).resolve()
            ref = e.get("ref")
            if ref is None and e.get("ref_file"):
                rf = folder / e["ref_file"]
                ref = rf.read_text(encoding="utf-8-sig").strip() if rf.exists() else None
            cid = e.get("id") or audio.stem
            if not audio.is_file():
                skipped.append({"id": cid, "reason": "audio file not found"})
                continue
            if ref is None:
                skipped.append({"id": cid, "reason": "no reference transcript"})
                continue
            seen.add(audio)
            clips.append({"id": cid, "audio": str(audio), "ref": str(ref).strip(), "kind": "real",
                          **_meta_for(cid, e, None, by_id)})
    for audio in sorted(folder.rglob("*")):
        if not audio.is_file() or audio.suffix.lower() not in AUDIO_EXT or audio.resolve() in seen:
            continue
        txt = audio.with_suffix(".txt")
        if not txt.exists():
            skipped.append({"id": audio.stem, "reason": "no <id>.txt reference transcript next to the audio"})
            continue
        ref = txt.read_text(encoding="utf-8-sig").strip()
        side = audio.with_suffix(".json")
        sidecar = {}
        if side.exists():
            try:
                sidecar = json.loads(side.read_text(encoding="utf-8-sig"))
            except json.JSONDecodeError:
                skipped.append({"id": audio.stem, "reason": "metadata .json is not valid JSON (metadata ignored)"})
        folder_lang = audio.parent.name if audio.parent.name in LANGS else None
        clips.append({"id": audio.stem, "audio": str(audio.resolve()), "ref": ref, "kind": "real",
                      **_meta_for(audio.stem, sidecar, folder_lang, by_id)})
    for c in clips:
        c["audio_s"] = audio_seconds(Path(c["audio"]))
    return clips, skipped


# --------------------------------------------------------------------------- synthetic clips (Windows System.Speech)
def _ps(script: str, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, text=True, encoding="utf-8", timeout=timeout)


def sapi_voices() -> list[dict[str, str]]:
    """Installed System.Speech voices [{"name", "culture"}]; [] when not on Windows or unavailable."""
    if os.name != "nt":
        return []
    r = _ps("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo.Name + '|' + $_.VoiceInfo.Culture.Name }; $s.Dispose()", 60)
    out = []
    for line in (r.stdout or "").splitlines():
        if "|" in line:
            n, c = line.strip().split("|", 1)
            out.append({"name": n, "culture": c})
    return out


def synthetic_clips(sentences: list[dict[str, Any]], work: Path, voices: list[dict[str, str]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Generates 16 kHz mono 16-bit WAVs: every English sentence with every en-* voice, Hindi sentences with every hi-*
    voice (if any). Hinglish is not synthesized (an English voice reading romanized Hindi is not meaningful)."""
    work.mkdir(parents=True, exist_ok=True)
    en_v = [v for v in voices if v["culture"].lower().startswith("en")]
    hi_v = [v for v in voices if v["culture"].lower().startswith("hi")]
    jobs = []
    for s in sentences:
        for v in (en_v if s["lang"] == "en" else hi_v if s["lang"] == "hi" else []):
            tag = "sapi-" + v["name"].replace("Microsoft ", "").replace(" Desktop", "").replace(" ", "").lower()
            cid = f"{s['id']}-{tag}"
            jobs.append({"id": cid, "path": str(work / f"{cid}.wav"), "text": s["text"], "voice": v["name"], "sentence": s, "speaker": tag})
    info = {"voices": voices, "english_voices": [v["name"] for v in en_v], "hindi_voices": [v["name"] for v in hi_v],
            "hindi": "synthesized" if hi_v else "not available: no Hindi (hi-IN) System.Speech voice is installed",
            "hinglish": "not synthesized (no meaningful synthetic voice for romanized Hindi)"}
    if not jobs:
        return [], info
    jf = work / "jobs.json"
    jf.write_text(json.dumps([{k: j[k] for k in ("path", "text", "voice")} for j in jobs], ensure_ascii=False), encoding="utf-8")
    script = ("Add-Type -AssemblyName System.Speech; "
              f"$jobs = Get-Content -Raw -Encoding UTF8 -LiteralPath '{jf}' | ConvertFrom-Json; "
              "$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono); "
              "foreach ($j in $jobs) { $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SelectVoice($j.voice); "
              "$s.SetOutputToWaveFile($j.path, $fmt); $s.Speak($j.text); $s.Dispose() }")
    r = _ps(script)
    if r.returncode != 0:
        raise RuntimeError(f"System.Speech synthesis failed: {(r.stderr or '')[-400:]}")
    clips = []
    for j in jobs:
        s = j["sentence"]
        clips.append({"id": j["id"], "audio": j["path"], "ref": s["text"], "kind": "synthetic", "sentence_id": s["id"],
                      "lang": s["lang"], "category": s["category"], "speed": "tts-default", "noise": "none (clean TTS)",
                      "speaker": j["speaker"], "device": "System.Speech", "recorded_at": None,
                      "audio_s": audio_seconds(Path(j["path"]))})
    return clips, info


# --------------------------------------------------------------------------- machine facts
def nvidia_smi(args: list[str], timeout: float = 5) -> str | None:
    try:
        r = subprocess.run(["nvidia-smi", *args], capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def machine() -> dict[str, Any]:
    import psutil
    cpu = platform.processor()
    if os.name == "nt":
        try:
            cpu = _ps("(Get-CimInstance Win32_Processor | Select-Object -First 1).Name", 30).stdout.strip() or cpu
        except Exception:  # noqa: BLE001
            pass
    gpu = nvidia_smi(["--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"])
    try:
        import faster_whisper
        fw = faster_whisper.__version__
    except Exception:  # noqa: BLE001
        fw = "not installed"
    return {"platform": f"{platform.system()} {platform.release()} ({platform.version()})", "cpu": cpu,
            "cores_logical": psutil.cpu_count(), "cores_physical": psutil.cpu_count(logical=False),
            "ram_gb": round(psutil.virtual_memory().total / 1024 ** 3, 1), "gpu": gpu or "not available (no nvidia-smi)",
            "python": platform.python_version(), "faster_whisper": fw}


def resolve_model(name: str, extra_cache: str | None = None) -> dict[str, Any]:
    """Where a model's files are on this PC, checked WITHOUT network access: the cache the app would use (HF_HOME or the
    default), then the default user cache (~/.cache/huggingface/hub) when HF_HOME points elsewhere, then --hf-cache."""
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    try:
        from faster_whisper.utils import download_model
    except Exception:  # noqa: BLE001
        return {"model": name, "installed": False, "reason": "faster-whisper is not installed"}
    tries: list[tuple[str | None, str]] = [(None, f"app cache (HF_HOME={os.environ.get('HF_HOME') or 'default'})")]
    default = Path.home() / ".cache" / "huggingface" / "hub"
    if os.environ.get("HF_HOME"):
        tries.append((str(default), f"default user cache {default}"))
    if extra_cache:
        tries.append((extra_cache, f"--hf-cache {extra_cache}"))
    for cache, where in tries:
        try:
            path = download_model(name, local_files_only=True, cache_dir=cache)
            return {"model": name, "installed": True, "path": path, "where": where,
                    "app_would_find_it": cache is None}
        except Exception:  # noqa: BLE001 - not in this cache
            continue
    return {"model": name, "installed": False, "reason": "not installed (not in any local cache; nothing was downloaded)"}


# --------------------------------------------------------------------------- resource sampling
class Sampler:
    """Samples this process's CPU % and RSS (psutil) and, if nvidia-smi exists, GPU utilisation and memory."""

    def __init__(self, interval: float = 0.1, gpu: bool = True):
        import psutil
        self.p = psutil.Process()
        self.interval = interval
        self.gpu = gpu and nvidia_smi(["-L"]) is not None
        self.cpu: list[float] = []
        self.rss: list[float] = []
        self.gpu_util: list[float] = []
        self.gpu_mem: list[float] = []
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def _cpu_loop(self):
        self.p.cpu_percent(None)
        while not self._stop.wait(self.interval):
            self.cpu.append(self.p.cpu_percent(None))
            self.rss.append(self.p.memory_info().rss / 1024 ** 2)

    def _gpu_loop(self):
        while not self._stop.is_set():
            out = nvidia_smi(["--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"], 3)
            if out:
                try:
                    u, m = out.splitlines()[0].split(",")
                    self.gpu_util.append(float(u))
                    self.gpu_mem.append(float(m))
                except ValueError:
                    pass
            self._stop.wait(0.5)

    def __enter__(self):
        self._threads = [threading.Thread(target=self._cpu_loop, daemon=True)]
        if self.gpu:
            self._threads.append(threading.Thread(target=self._gpu_loop, daemon=True))
        for t in self._threads:
            t.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        for t in self._threads:
            t.join(5)

    def summary(self) -> dict[str, Any]:
        import psutil
        ncpu = psutil.cpu_count() or 1
        mi = self.p.memory_info()
        peak = getattr(mi, "peak_wset", None)                    # Windows: the true process peak working set
        out = {"cpu_pct_mean": round(statistics.mean(self.cpu), 1) if self.cpu else None,
               "cpu_pct_max": round(max(self.cpu), 1) if self.cpu else None,
               "cpu_cores_busy_mean": round(statistics.mean(self.cpu) / 100, 2) if self.cpu else None,
               "cpu_pct_of_machine_mean": round(statistics.mean(self.cpu) / ncpu, 1) if self.cpu else None,
               "rss_peak_sampled_mb": round(max(self.rss), 1) if self.rss else None,
               "rss_peak_process_mb": round(peak / 1024 ** 2, 1) if peak else None}
        if self.gpu:
            out["gpu"] = {"util_pct_mean": round(statistics.mean(self.gpu_util), 1) if self.gpu_util else None,
                          "util_pct_max": max(self.gpu_util) if self.gpu_util else None,
                          "mem_used_mb_max": max(self.gpu_mem) if self.gpu_mem else None,
                          "note": "whole-GPU figures from nvidia-smi (other programs included)"}
        else:
            out["gpu"] = "not available"
        return out


# --------------------------------------------------------------------------- the transcriber (same options as the app)
class WhisperRunner:
    """faster-whisper with backend/transcribe.py's decode options: beam_size=5, vad_filter=True,
    condition_on_previous_text=False, without_timestamps=True, plus hint_options(name) (prompt for tiny/base, hotwords
    for small/medium), keep_segment() to drop silence hallucinations, drop_prompt_echo(), and no text when the speech
    after VAD is under MIN_SPEECH_S. Not replicated: the 8.7 re-run in the previous turn's language (needs chat history)."""

    def __init__(self, name: str, path: str, device: str):
        self.name, self.path, self.want = name, path, device
        self.model = None
        self.device = self.compute = None

    def load(self) -> None:
        from faster_whisper import WhisperModel
        attempts = {"auto": [("cuda", "float16"), ("cpu", "int8")], "cuda": [("cuda", "float16")], "cpu": [("cpu", "int8")]}[self.want]
        last = None
        for dev, comp in attempts:
            try:
                self.model = WhisperModel(self.path, device=dev, compute_type=comp, local_files_only=True)
                self.device, self.compute = dev, comp
                return
            except Exception as e:  # noqa: BLE001 - no CUDA runtime etc.
                last = e
        raise RuntimeError(f"could not load {self.name} on {self.want}: {last}")

    def transcribe(self, audio: str, language: str | None) -> dict[str, Any]:
        import transcribe as tr                                   # backend/transcribe.py, imported read-only
        opts = dict(beam_size=5, vad_filter=True, condition_on_previous_text=False, without_timestamps=True, **tr.hint_options(self.name))
        t0 = time.perf_counter()
        gen, info = self.model.transcribe(audio, language=language, **opts)
        first = None
        segs = []
        for s in gen:
            if first is None:
                first = time.perf_counter() - t0
            segs.append(s)
        total = time.perf_counter() - t0
        speech_s = float(getattr(info, "duration_after_vad", info.duration) or 0.0)
        kept = [s.text.strip() for s in segs if tr.keep_segment(s.text, getattr(s, "no_speech_prob", 0.0), getattr(s, "avg_logprob", 0.0))]
        text = tr.drop_prompt_echo(" ".join(kept).strip()) if speech_s >= tr.MIN_SPEECH_S else ""
        return {"text": text, "latency_s": round(total, 4), "first_segment_s": round(first, 4) if first is not None else None,
                "detected_language": info.language, "language_probability": round(float(info.language_probability or 0), 3),
                "speech_s": round(speech_s, 2), "dropped": len(segs) - len(kept), "duration_s": round(float(info.duration or 0), 3)}


def bench_model(runner: Any, clips: list[dict[str, Any]], language: str | None, vocab: list | None = None,
                sampler_cls: Any = Sampler) -> dict[str, Any]:
    """Loads the model, transcribes every clip, samples resources. `runner` has load() and transcribe(audio, language)."""
    import psutil
    proc = psutil.Process()
    rss0 = proc.memory_info().rss / 1024 ** 2
    t0 = time.perf_counter()
    runner.load()
    load_s = time.perf_counter() - t0
    rss_loaded = proc.memory_info().rss / 1024 ** 2
    rows = []
    with sampler_cls() as smp:
        for c in clips:
            r = runner.transcribe(c["audio"], language)
            audio_s = c.get("audio_s") or r.get("duration_s")
            row = {k: c.get(k) for k in ("id", "kind", "sentence_id", "lang", "category", "speed", "noise", "speaker", "ref")}
            row.update(hyp=r["text"], audio_s=audio_s, latency_s=r["latency_s"], first_segment_s=r.get("first_segment_s"),
                       rtf=vm.rtf(audio_s, r["latency_s"]), detected_language=r.get("detected_language"),
                       language_probability=r.get("language_probability"), speech_s=r.get("speech_s"), dropped=r.get("dropped"))
            w, ch = vm.wer(c["ref"], r["text"]), vm.cer(c["ref"], r["text"])
            row.update(wer=w["wer"], cer=ch["cer"], word_errors=w["errors"], ref_words=w["ref_words"])
            if vocab is not None:
                import vocab_core
                fixed = vocab_core.correct(r["text"], vocab)
                row.update(hyp_vocab=fixed["text"], vocab_changes=fixed["changes"], wer_vocab=vm.wer(c["ref"], fixed["text"])["wer"])
            rows.append(row)
    res = smp.summary()
    res.update(rss_before_load_mb=round(rss0, 1), rss_after_load_mb=round(rss_loaded, 1))
    return {"model": runner.name, "device": runner.device, "compute": runner.compute, "load_s": round(load_s, 3),
            "clips": rows, "resources": res}


def summarize_run(run: dict[str, Any]) -> dict[str, Any]:
    """Speed and accuracy summaries, kept per data kind (real / synthetic), never mixed."""
    rows = run.get("clips") or []
    out: dict[str, Any] = {}
    lat = [r["latency_s"] for r in rows]
    fs = [r["first_segment_s"] for r in rows if r.get("first_segment_s") is not None]
    tot_audio = sum(r["audio_s"] or 0 for r in rows)
    out["speed"] = {"clips": len(rows), "audio_s_total": round(tot_audio, 2),
                    "latency_median_s": round(statistics.median(lat), 3) if lat else None,
                    "latency_p90_s": round(sorted(lat)[max(0, int(len(lat) * 0.9 + 0.5) - 1)], 3) if lat else None,
                    "latency_first_clip_s": round(lat[0], 3) if lat else None,
                    "first_segment_median_s": round(statistics.median(fs), 3) if fs else None,
                    "rtf_overall": vm.rtf(tot_audio, sum(lat)) if lat else None,
                    "rtf_median": round(statistics.median([r["rtf"] for r in rows if r.get("rtf") is not None]), 4) if rows else None}
    for kind in ("real", "synthetic"):
        sel = [r for r in rows if r.get("kind") == kind]
        if not sel:
            continue
        acc = vm.aggregate([{"ref": r["ref"], "hyp": r["hyp"], "lang": r["lang"], "category": r["category"]} for r in sel])
        if any("hyp_vocab" in r for r in sel):
            acc["with_vocab"] = vm.aggregate([{"ref": r["ref"], "hyp": r.get("hyp_vocab", r["hyp"]), "lang": r["lang"],
                                               "category": r["category"]} for r in sel])
        out[kind] = acc
    return out


# --------------------------------------------------------------------------- report
def _f(v: Any, nd: int = 2) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def _pct(v: Any) -> str:
    return "-" if v is None else f"{v * 100:.1f}%"


def _acc_table(title: str, runs: list[dict[str, Any]], kind: str) -> list[str]:
    lines = [title, "", "| Model | Device | Clips | WER | CER | Ref words | S / I / D |", "|---|---|---|---|---|---|---|"]
    for r in runs:
        a = r["summary"].get(kind)
        if not a:
            continue
        o = a["overall"]
        lines.append(f"| {r['model']} | {r['device']} | {o['clips']} | {_pct(o['wer'])} | {_pct(o['cer'])} | {o['ref_words']} | "
                     f"{o['subs']} / {o['ins']} / {o['dels']} |")
        if a.get("with_vocab"):
            v = a["with_vocab"]["overall"]
            lines.append(f"| {r['model']} + vocabulary correction | {r['device']} | {v['clips']} | {_pct(v['wer'])} | {_pct(v['cer'])} | "
                         f"{v['ref_words']} | {v['subs']} / {v['ins']} / {v['dels']} |")
    lines += ["", "By language and category:", "", "| Model | Device | Group | Clips | WER | CER |", "|---|---|---|---|---|---|"]
    for r in runs:
        a = r["summary"].get(kind)
        if not a:
            continue
        for gk, label in (("by_lang", "lang"), ("by_category", "category")):
            for g, o in a[gk].items():
                lines.append(f"| {r['model']} | {r['device']} | {label}={g} | {o['clips']} | {_pct(o['wer'])} | {_pct(o['cer'])} |")
    return lines + [""]


def render_report(result: dict[str, Any]) -> str:
    m = result["machine"]
    kinds = result["dataset_kinds"]
    dataset = " + ".join(k.upper() for k in kinds) if kinds else "NONE"
    L = ["# Abhify.AI voice benchmark (Windows, faster-whisper)", "",
         f"- Run: {result['started']} ({result['label']})",
         f"- Platform: {m['platform']}", f"- CPU: {m['cpu']} ({m['cores_physical']} cores / {m['cores_logical']} threads)",
         f"- RAM: {m['ram_gb']} GB", f"- GPU: {m['gpu']}", f"- Python {m['python']}, faster-whisper {m['faster_whisper']}",
         f"- Dataset kind: **{dataset}**"]
    for kind in ("real", "synthetic"):
        cnt = result["clip_counts"].get(kind)
        if cnt:
            L.append(f"- {kind.upper()} clips per language: " + ", ".join(f"{k}: {v}" for k, v in sorted(cnt.items())))
    L.append("- Models: " + "; ".join(
        f"{x['model']}: installed ({x.get('where')})" if x["installed"] else f"{x['model']}: {x['reason']}" for x in result["models"]))
    if "real" not in kinds:
        L += ["", f"> **{MISSING_REAL}**"]
    if "synthetic" in kinds:
        s = result.get("synthetic_info") or {}
        L += ["", f"> **{SYNTH_LABEL}.** Voices: {', '.join(s.get('english_voices') or []) or 'none'}. "
                  f"Hindi: {s.get('hindi', '-')}. Hinglish: {s.get('hinglish', '-')}."]
    if result.get("skipped"):
        L += ["", "Skipped clips: " + "; ".join(f"{x['id']} ({x['reason']})" for x in result["skipped"])]
    L += ["", "## Speed and resources", "",
          "| Model | Device | Compute | Load s | Clips | Median latency s | p90 s | First clip s | First segment (median) s | RTF | "
          "Peak RAM MB | CPU % (mean, of one core) | GPU |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in result["runs"]:
        if r.get("error"):
            L.append(f"| {r['model']} | {r.get('device_requested')} | - | - | - | - | - | - | - | - | - | - | error: {r['error']} |")
            continue
        sp, rs = r["summary"]["speed"], r["resources"]
        g = rs.get("gpu")
        gtxt = "not available" if not isinstance(g, dict) else f"util mean {_f(g.get('util_pct_mean'), 0)}% / max {_f(g.get('util_pct_max'), 0)}%, mem max {_f(g.get('mem_used_mb_max'), 0)} MB"
        if isinstance(g, dict) and r["device"] == "cpu":
            gtxt = "not used by this run (whole card: " + gtxt + ")"
        L.append(f"| {r['model']} | {r['device']} | {r['compute']} | {_f(r['load_s'])} | {sp['clips']} | {_f(sp['latency_median_s'], 3)} | "
                 f"{_f(sp['latency_p90_s'], 3)} | {_f(sp['latency_first_clip_s'], 3)} | {_f(sp['first_segment_median_s'], 3)} | "
                 f"{_f(sp['rtf_overall'], 3)} | {_f(rs.get('rss_peak_process_mb') or rs.get('rss_peak_sampled_mb'), 0)} | "
                 f"{_f(rs.get('cpu_pct_mean'), 0)} | {gtxt} |")
    L += ["", "Latency = whole clip from the transcribe call to the last segment (model already loaded); RTF = total processing "
              "seconds / total audio seconds; peak RAM = the benchmark process's peak working set (model + audio + Python).", ""]
    ok = [r for r in result["runs"] if not r.get("error")]
    L += ["## Accuracy on REAL speech", ""]
    if "real" in kinds:
        L += _acc_table("Corpus-level WER/CER (all errors / all reference words or characters):", ok, "real")
    else:
        L += [MISSING_REAL, ""]
    if "synthetic" in kinds:
        L += ["## Synthetic voice WER/CER (synthetic voice — not representative of real speech)", "",
              "These numbers only show that the pipeline works end to end. Clean, evenly paced TTS is far easier than a "
              "person speaking; do NOT compare them with real-speech results or use them to choose a model.", ""]
        L += _acc_table("Corpus-level WER/CER on synthetic clips:", ok, "synthetic")
    L += ["## Per clip", "", "| Model | Device | Clip | Kind | Lang | Latency s | RTF | WER | Reference | Recognized |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in ok:
        for c in r["clips"]:
            hyp = (c["hyp"] or "").replace("|", "/")
            L.append(f"| {r['model']} | {r['device']} | {c['id']} | {c['kind']} | {c['lang']} | {_f(c['latency_s'], 3)} | "
                     f"{_f(c['rtf'], 3)} | {_pct(c['wer'])} | {c['ref'].replace('|', '/')} | {hyp} |")
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------- orchestration
def _worker(job_file: str) -> None:
    job = json.loads(Path(job_file).read_text(encoding="utf-8"))
    runner = WhisperRunner(job["model"], job["path"], job["device"])
    try:
        res = bench_model(runner, job["clips"], job["language"], job.get("vocab"))
    except Exception as e:  # noqa: BLE001 - reported in the table
        res = {"model": job["model"], "error": f"{type(e).__name__}: {e}"[:300]}
    res["device_requested"] = job["device"]
    Path(job["out"]).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


def load_vocab(path: str | None) -> list | None:
    if not path:
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return data.get("entries", data.get("vocabulary", [])) if isinstance(data, dict) else data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clips", help="folder of REAL clips (<id>.wav + <id>.txt [+ <id>.json], or manifest.json)")
    ap.add_argument("--synthetic", action="store_true", help="also generate SYNTHETIC clips with Windows System.Speech")
    ap.add_argument("--models", default="base,small,medium")
    ap.add_argument("--device", default="auto", help="auto|cpu|cuda, or a comma list (each is a separate run)")
    ap.add_argument("--language", default="auto", choices=["auto", "en", "hi"])
    ap.add_argument("--vocab", help="JSON vocabulary (list of entries or {'entries': [...]}) for vocab_core.correct")
    ap.add_argument("--hf-cache", help="an extra Hugging Face hub cache folder to look for models in (read-only)")
    ap.add_argument("--max-clips", type=int, default=0, help="use only the first N clips (0 = all)")
    ap.add_argument("--label", default="")
    ap.add_argument("--out", default=str(ROOT / "build" / "voice-bench"))
    ap.add_argument("--keep-work", action="store_true", help="keep the temp folder (synthetic WAVs, job files)")
    ap.add_argument("--_worker", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a._worker:
        _worker(a._worker)
        return 0
    os.environ["HF_HUB_OFFLINE"] = "1"                                  # nothing is ever downloaded
    work = Path(tempfile.mkdtemp(prefix="abhify-voice-bench-"))
    os.environ["ABHIFY_DATA_DIR"] = str(work / "AbhifyAI")             # never the real data folder
    if not a.clips and not a.synthetic:
        ap.error("give --clips DIR and/or --synthetic")
    sentences = load_sentences()
    clips: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    synth_info = None
    if a.clips:
        real, skipped = load_clips(Path(a.clips), sentences)
        clips += real
    if a.synthetic:
        print("Generating synthetic clips with System.Speech ...", flush=True)
        voices = sapi_voices()
        syn, synth_info = synthetic_clips(sentences, work / "synthetic", voices)
        clips += syn
    if a.max_clips:
        clips = clips[: a.max_clips]
    counts: dict[str, dict[str, int]] = {}
    for c in clips:
        counts.setdefault(c["kind"], {}).setdefault(c["lang"], 0)
        counts[c["kind"]][c["lang"]] += 1
    vocab = load_vocab(a.vocab)
    models = [resolve_model(n.strip(), a.hf_cache) for n in a.models.split(",") if n.strip()]
    devices = [d.strip() for d in a.device.split(",") if d.strip()]
    result: dict[str, Any] = {"label": a.label or "voice-bench", "started": time.strftime("%Y-%m-%d %H:%M"), "machine": machine(),
                              "dataset_kinds": sorted(counts), "clip_counts": counts, "skipped": skipped,
                              "synthetic_info": synth_info, "models": models, "language": a.language,
                              "vocab": a.vocab, "runs": []}
    for m in models:
        if not m["installed"]:
            print(f"{m['model']}: {m['reason']}", flush=True)
            continue
        for dev in devices:
            print(f"{m['model']} on {dev}: {len(clips)} clips ...", flush=True)
            job = {"model": m["model"], "path": m["path"], "device": dev, "language": None if a.language == "auto" else a.language,
                   "clips": clips, "vocab": vocab, "out": str(work / f"run-{m['model']}-{dev}.json")}
            jf = work / f"job-{m['model']}-{dev}.json"
            jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            subprocess.run([sys.executable, str(Path(__file__).resolve()), "--_worker", str(jf)], env=env, check=False)
            try:
                run = json.loads(Path(job["out"]).read_text(encoding="utf-8"))
            except FileNotFoundError:
                run = {"model": m["model"], "error": "the benchmark process ended without a result", "device_requested": dev}
            if not run.get("error"):
                run["summary"] = summarize_run(run)
            result["runs"].append(run)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "report.md").write_text(render_report(result), encoding="utf-8")
    print(f"Wrote {out / 'report.md'} and {out / 'results.json'}")
    if a.keep_work:
        print(f"Work folder kept: {work}")
    else:
        import shutil
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
