"""10.3 P4: voice benchmark metrics, sentence list, clip loader and report (no Whisper is run: the transcriber is faked)."""
import json
import math
import struct
import sys
import unicodedata
import wave
from pathlib import Path

import pytest

import voice_metrics as vm

ROOT = Path(__file__).resolve().parents[2]
CASES = json.loads((Path(__file__).parent / "data" / "voice_metrics_cases.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(ROOT / "packaging" / "voice"))
import voice_bench as vb  # noqa: E402


# ---------------------------------------------------------------- shared cases (the contract for ports)
@pytest.mark.parametrize("case", CASES["normalize"], ids=lambda c: repr(c["text"])[:30])
def test_normalize_cases(case):
    assert vm.normalize(case["text"], case["danda"]) == case["expected"]


@pytest.mark.parametrize("case", CASES["pairs"], ids=lambda c: f"{c['ref'][:15]}|{c['hyp'][:15]}")
def test_wer_cer_cases(case):
    assert vm.normalize(case["ref"]) == case["norm_ref"] and vm.normalize(case["hyp"]) == case["norm_hyp"]
    assert vm.wer(case["ref"], case["hyp"]) == case["wer"]
    assert vm.cer(case["ref"], case["hyp"]) == case["cer"]


def test_aggregate_and_rtf_cases():
    assert vm.aggregate(CASES["aggregate"]["rows"]) == CASES["aggregate"]["expected"]
    for c in CASES["rtf"]:
        assert vm.rtf(c["audio"], c["processing"]) == c["expected"]


# ---------------------------------------------------------------- normalization rules
def test_devanagari_marks_stay_in_words():
    n = vm.normalize("क्या आप हिंदी समझते हैं?")
    assert n.split() == ["क्या", "आप", "हिंदी", "समझते", "हैं"]
    assert any(unicodedata.category(ch).startswith("M") for ch in n)
    assert vm.wer("हिंदी", "हिन्दी")["wer"] == 1.0                     # different spellings are different words


def test_punctuation_rules():
    assert vm.normalize("don't") == "don't" and vm.normalize("'don't'") == "don't"
    assert vm.normalize("scikit-learn") == "scikit learn"
    assert vm.normalize("3.5, 10:30.") == "3.5 10:30"
    assert vm.normalize("मेरा नोट।") == "मेरा नोट" and vm.normalize("मेरा नोट।", danda=False) == "मेरा नोट ।"
    assert vm.normalize("NFD café") == vm.normalize("nfd cafe\u0301")    # NFC on both sides


def test_aggregate_is_corpus_level_not_mean():
    rows = [{"ref": "a", "hyp": "b", "lang": "en"}, {"ref": "a b c d e f g h i j", "hyp": "a b c d e f g h i j", "lang": "en"}]
    agg = vm.aggregate(rows)
    assert agg["overall"]["wer"] == round(1 / 11, 6)                   # the mean of per-clip WERs would be 0.5
    assert set(agg["by_lang"]) == {"en"} and set(agg["by_category"]) == {"unknown"}


# ---------------------------------------------------------------- the sentence list
def test_sentences_schema():
    data = json.loads((ROOT / "packaging" / "voice" / "sentences.json").read_text(encoding="utf-8"))
    ss = data["sentences"]
    assert 30 <= len(ss) <= 45
    assert len({s["id"] for s in ss}) == len(ss)
    for s in ss:
        assert s["lang"] in ("en", "hi", "hinglish") and s["category"] in data["categories"]
        assert s["speed"] in data["variants"]["speed"] and s["noise"] in data["variants"]["noise"]
        assert s["text"].strip() == s["text"] and vm.words(s["text"])
        letters = [ch for ch in s["text"] if unicodedata.category(ch)[0] in "LM"]
        if s["lang"] == "hi":
            assert all("\u0900" <= ch <= "\u097f" for ch in letters), s["id"]
        else:
            assert all(ch.isascii() for ch in letters), s["id"]
    langs = {s["lang"] for s in ss}
    cats = {s["category"] for s in ss}
    assert langs == {"en", "hi", "hinglish"} and cats == set(data["categories"])
    for t in ("PyTorch", "Kubernetes", "LangGraph", "scikit-learn"):
        assert any(t in s["text"] for s in ss)
    assert any(s["text"] == "Abhi, kal ka reminder laga do." for s in ss)


# ---------------------------------------------------------------- clip folder loader
def _wav(path: Path, seconds: float, tone: bool = True, rate: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        n = int(seconds * rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate)) if tone else 0) for i in range(n)))


def _folder(tmp_path: Path) -> Path:
    d = tmp_path / "clips"
    _wav(d / "en-cmd-01-spk1.wav", 1.0)
    (d / "en-cmd-01-spk1.txt").write_text("Abhi, open my notes from yesterday.", encoding="utf-8")
    _wav(d / "hi" / "take7.wav", 0.5, tone=False)
    (d / "hi" / "take7.txt").write_text("मेरी अगली मीटिंग कब है?", encoding="utf-8")
    _wav(d / "odd.wav", 0.25)
    (d / "odd.txt").write_text("free text", encoding="utf-8")
    (d / "odd.json").write_text(json.dumps({"lang": "hinglish", "category": "dictation", "speaker": "S01", "speed": "fast",
                                            "noise": "background", "device": "laptop mic"}), encoding="utf-8")
    _wav(d / "noref.wav", 0.25)
    return d


def test_load_clips_folder(tmp_path):
    clips, skipped = vb.load_clips(_folder(tmp_path))
    by = {c["id"]: c for c in clips}
    assert set(by) == {"en-cmd-01-spk1", "take7", "odd"}
    assert by["en-cmd-01-spk1"]["sentence_id"] == "en-cmd-01" and by["en-cmd-01-spk1"]["lang"] == "en"
    assert by["en-cmd-01-spk1"]["category"] == "command" and by["en-cmd-01-spk1"]["audio_s"] == 1.0
    assert by["take7"]["lang"] == "hi" and by["take7"]["ref"] == "मेरी अगली मीटिंग कब है?"     # language from the folder
    assert by["odd"]["lang"] == "hinglish" and by["odd"]["speaker"] == "S01" and by["odd"]["noise"] == "background"
    assert all(c["kind"] == "real" for c in clips)
    assert [s["id"] for s in skipped] == ["noref"]


def test_load_clips_manifest(tmp_path):
    d = tmp_path / "m"
    _wav(d / "a.wav", 0.5)
    (d / "manifest.json").write_text(json.dumps({"clips": [
        {"audio": "a.wav", "ref": "Kubernetes cluster ka status check karna hai.", "sentence_id": "hl-tec-02", "speaker": "S02"},
        {"audio": "missing.wav", "ref": "x"}]}), encoding="utf-8")
    clips, skipped = vb.load_clips(d)
    assert len(clips) == 1 and clips[0]["lang"] == "hinglish" and clips[0]["category"] == "technical"
    assert skipped == [{"id": "missing", "reason": "audio file not found"}]


# ---------------------------------------------------------------- benchmark loop with a fake transcriber + report
class FakeRunner:
    name, device, compute = "fake", "cpu", "int8"

    def __init__(self, answers):
        self.answers = answers
        self.loaded = False

    def load(self):
        self.loaded = True

    def transcribe(self, audio, language):
        return {"text": self.answers[Path(audio).stem], "latency_s": 0.2, "first_segment_s": 0.1, "detected_language": "en",
                "language_probability": 0.9, "speech_s": 1.0, "dropped": 0, "duration_s": 1.0}


class NoSampler:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def summary(self):
        return {"cpu_pct_mean": 50.0, "rss_peak_process_mb": 300.0, "gpu": "not available"}


def _result(runs, counts, kinds, synth=None):
    machine = {"platform": "Test OS", "cpu": "Test CPU", "cores_physical": 4, "cores_logical": 8, "ram_gb": 16.0,
               "gpu": "not available (no nvidia-smi)", "python": "3.x", "faster_whisper": "test"}
    return {"label": "t", "started": "2026-12-29 10:00", "machine": machine, "dataset_kinds": kinds, "clip_counts": counts,
            "skipped": [], "synthetic_info": synth, "models": [{"model": "fake", "installed": True, "where": "test"},
                                                                {"model": "medium", "installed": False, "reason": "not installed"}],
            "runs": runs}


def test_bench_and_report_real(tmp_path):
    clips, _ = vb.load_clips(_folder(tmp_path))
    answers = {"en-cmd-01-spk1": "Abhi open my notes from yesterday", "take7": "मेरी अगली मीटिंग कब है", "odd": "free text pi torch"}
    vocab = [{"term": "PyTorch", "sounds_like": ["pi torch"], "lang": "en"}]
    run = vb.bench_model(FakeRunner(answers), clips, None, vocab, sampler_cls=NoSampler)
    assert run["load_s"] >= 0 and len(run["clips"]) == 3
    by = {c["id"]: c for c in run["clips"]}
    assert by["en-cmd-01-spk1"]["wer"] == 0.0 and by["en-cmd-01-spk1"]["rtf"] == 0.2
    assert by["odd"]["wer"] == 1.0 and by["odd"]["hyp_vocab"] == "free text PyTorch" and by["odd"]["wer_vocab"] == 0.5
    run["summary"] = vb.summarize_run(run)
    assert "synthetic" not in run["summary"] and run["summary"]["real"]["overall"]["ref_words"] == 13
    assert run["summary"]["real"]["with_vocab"]["overall"]["errors"] == 1
    md = vb.render_report(_result([run], {"real": {"en": 1, "hi": 1, "hinglish": 1}}, ["real"]))
    assert "Dataset kind: **REAL**" in md and "Missing:" not in md and "SYNTHETIC" not in md
    assert "medium: not installed" in md and "## Accuracy on REAL speech" in md and "vocabulary correction" in md


def test_report_synthetic_only_says_missing(tmp_path):
    d = tmp_path / "syn"
    _wav(d / "en-qst-01-sapi-x.wav", 1.0)
    clip = {"id": "en-qst-01-sapi-x", "audio": str(d / "en-qst-01-sapi-x.wav"), "ref": "What is the weather going to be like tomorrow morning?",
            "kind": "synthetic", "sentence_id": "en-qst-01", "lang": "en", "category": "question", "audio_s": 1.0}
    run = vb.bench_model(FakeRunner({"en-qst-01-sapi-x": "What is the weather going to be like tomorrow morning?"}), [clip], "en",
                         sampler_cls=NoSampler)
    run["summary"] = vb.summarize_run(run)
    assert "real" not in run["summary"] and run["summary"]["synthetic"]["overall"]["wer"] == 0.0
    md = vb.render_report(_result([run], {"synthetic": {"en": 1}}, ["synthetic"],
                                  {"english_voices": ["Voice A"], "hindi": "not available", "hinglish": "not synthesized"}))
    assert "Dataset kind: **SYNTHETIC**" in md
    assert vb.MISSING_REAL in md and "not representative of real speech" in md
    real_section = md.split("## Accuracy on REAL speech")[1].split("##")[0]
    assert "Missing:" in real_section and "%" not in real_section       # no number appears as a real-speech result
