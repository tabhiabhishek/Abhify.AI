"""8.7 multimodal: transcribe an audio or video file with the local speech model, and better short voice turns."""
from __future__ import annotations

from types import SimpleNamespace

import transcribe as tr


def test_8_7_language_hint_only_for_short_unsure_clips_in_another_language():
    assert tr.use_hint("nl", 0.4, 1.5, "en", None) is True                 # "yes" heard as Dutch, unsure: re-run in English
    assert tr.use_hint("nl", 0.95, 1.5, "en", None) is False               # sure of it: keep
    assert tr.use_hint("nl", 0.4, 9.0, "en", None) is False                # long clip: Whisper's own guess
    assert tr.use_hint("en", 0.4, 1.5, "en", None) is False                # same language
    assert tr.use_hint("nl", 0.4, 1.5, None, None) is False                # no earlier turn
    assert tr.use_hint("nl", 0.4, 1.5, "en", "de") is False                # you chose a language: never overridden


def test_8_7_transcript_markdown_has_timestamps():
    md = tr.transcript_markdown("talk.mp4", [{"start": 0, "end": 2, "text": "Hello."}, {"start": 3725.4, "end": 3730, "text": "Bye."}], "en", 3730)
    assert md.startswith("# Transcript: talk.mp4\n\n_Length 1:02:10 · language en")
    assert "[00:00] Hello.\n[1:02:05] Bye." in md
    assert "_No speech was recognised._" in tr.transcript_markdown("x.wav", [], None, 0)


class _Seg(SimpleNamespace):
    pass


class _FakeModel:
    def __init__(self):
        self.calls = []

    def transcribe(self, src, language=None, **kw):
        self.calls.append((src if isinstance(src, str) else "bytes", language))
        if isinstance(src, str):
            assert open(src, "rb").read() == b"fake-mp4-bytes"           # the uploaded file, read from the temp copy
            segs = [_Seg(start=0.0, end=1.5, text=" Kubernetes autoscaling. ", no_speech_prob=0.01, avg_logprob=-0.2),
                    _Seg(start=2.0, end=3.0, text=" Thank you. ", no_speech_prob=0.9, avg_logprob=-1.2)]   # silence phrase: dropped
            return iter(segs), SimpleNamespace(language="en", duration=3.0, language_probability=0.99)
        lang = language or "nl"
        return iter([_Seg(start=0, end=1, text="ja" if lang == "nl" else "yes", no_speech_prob=0.0, avg_logprob=-0.1)]), \
            SimpleNamespace(language=lang, duration=1.2, duration_after_vad=1.0, language_probability=0.45 if language is None else 1.0)


def test_8_7_media_route_transcribes_and_removes_its_temp_copy(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import local_file_service as lfs
    import main
    fake = _FakeModel()
    monkeypatch.setattr(tr, "_load", lambda: fake)
    c = TestClient(main.app)
    r = c.post("/media/transcribe", files={"file": ("talk.mp4", b"fake-mp4-bytes", "video/mp4")}).json()
    assert r["text"] == "Kubernetes autoscaling." and r["segments"] == [{"start": 0.0, "end": 1.5, "text": "Kubernetes autoscaling."}]
    assert r["markdown"].startswith("# Transcript: talk.mp4") and fake.calls[0][1] is None
    assert list((lfs.cache_dir() / "media").iterdir()) == []                # temporary copy removed
    assert c.post("/media/transcribe", files={"file": ("notes.pdf", b"x", "application/pdf")}).status_code == 415
    assert c.post("/media/transcribe", files={"file": ("empty.mp3", b"", "audio/mpeg")}).status_code == 400

    def missing():
        raise tr.NotInstalled("not installed")
    monkeypatch.setattr(tr, "_load", missing)
    assert c.post("/media/transcribe", files={"file": ("a.mp3", b"x", "audio/mpeg")}).status_code == 409


def test_8_7_short_voice_turn_uses_the_earlier_language(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    fake = _FakeModel()
    monkeypatch.setattr(tr, "_load", lambda: fake)
    c = TestClient(main.app)
    r = c.post("/transcribe", files={"file": ("s.webm", b"aud", "audio/webm")}, data={"hint": "en"}).json()
    assert r["text"] == "yes" and r["language"] == "en" and r["hinted"] is True and fake.calls == [("bytes", None), ("bytes", "en")]
    r = c.post("/transcribe", files={"file": ("s.webm", b"aud", "audio/webm")}).json()
    assert r["text"] == "ja" and r["hinted"] is False                     # no earlier turn: Whisper's own guess


def test_8_8_review_unknown_language_code_is_a_clear_400(migrated):
    from fastapi.testclient import TestClient
    import main
    r = TestClient(main.app).post("/media/transcribe", files={"file": ("a.mp3", b"x", "audio/mpeg")}, data={"language": "xx1"})
    assert r.status_code == 400 and "language code" in r.json()["detail"]
