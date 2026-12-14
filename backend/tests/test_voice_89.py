"""8.9 natural voice (Piper, on request): status, verified downloads, voice choice by language and gender, speaking."""
from __future__ import annotations

import hashlib
import io
import sys
import types
import wave

import natural_voice as nv


def _install_fake(vid):
    """Marks a voice and the engine as installed (files only; no real model)."""
    onnx, js = nv.voice_files(vid)
    onnx.write_bytes(b"x"); js.write_text("{}", encoding="utf-8"); (nv.folder() / f"{vid}.ok").write_text("ok")
    d = nv._engine_dir() / "piper"; d.mkdir(parents=True, exist_ok=True)
    (d / "espeakbridge.pyd").write_bytes(b"x"); (nv._engine_dir() / "ok").write_text("ok")


def test_8_9_nothing_installed_and_no_download_without_a_request(migrated):
    st = nv.status()
    assert st["engine"]["installed"] is False and {v["id"] for v in st["voices"]} == {"hi-female", "hi-male", "en-female", "en-male", "en-gb-male"}   # 8.12: + Jarvis-like style
    assert all(not v["installed"] and v["download"]["state"] == "idle" for v in st["voices"])
    assert all("CC BY" in v["license"] for v in st["voices"]) and st["engine"]["license"] == "GPL-3.0-or-later"
    assert nv.pick("hello", "female") is None


def test_8_9_voice_follows_the_script_and_falls_back(migrated):
    _install_fake("en-female"); _install_fake("hi-male")
    assert nv.pick("Hello there, how are you?", "female") == "en-female"
    assert nv.pick("नमस्ते, आप कैसे हैं?", "female") == "hi-male"                  # Hindi text: Hindi voice, the other gender if needed
    assert nv.pick("Hello", "male", "hi") == "hi-male" and nv.pick("नमस्ते", "female", "en") == "en-female"
    assert nv.pick("Main theek hoon, tum batao", "female") == "en-female"           # Hinglish in Latin letters: English voice


def test_8_9_a_download_that_does_not_match_its_checksum_is_never_used(migrated, monkeypatch):
    class Resp:
        def __init__(self, data): self.data = data
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def raise_for_status(self): pass
        def iter_bytes(self, n): yield self.data
        status = 200
        def read(self, n=-1):
            d, self.data = self.data, b""
            return d
    monkeypatch.setattr(nv, "_open", lambda url, headers: Resp(b"tampered"))          # 8.11.1: urllib (system proxy)
    job = {}
    try:
        nv._fetch("https://example.invalid/x", nv.folder() / "x.onnx", hashlib.sha256(b"real").hexdigest(), job)
        raise AssertionError("accepted a tampered file")
    except ValueError as e:
        assert "checksum" in str(e)
    assert not (nv.folder() / "x.onnx").exists() and not (nv.folder() / "x.onnx.part").exists()


def test_8_9_speak_route_returns_wav_or_a_clear_409(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    assert c.post("/voice/natural/speak", json={"text": "hi"}).status_code == 409          # nothing downloaded
    assert c.get("/voice/natural").json()["engine"]["installed"] is False
    _install_fake("en-female")

    class FakeVoice:
        def synthesize_wav(self, text, w, syn_config=None):
            w.setframerate(22050); w.setsampwidth(2); w.setnchannels(1); w.writeframes(b"\0\0" * 2205)
    fake = types.ModuleType("piper"); fake.PiperVoice = types.SimpleNamespace(load=lambda *a, **k: FakeVoice())
    fake.SynthesisConfig = lambda **k: k
    monkeypatch.setitem(sys.modules, "piper", fake)
    nv._loaded.clear()
    r = c.post("/voice/natural/speak", json={"text": "Hello, I'm Abhi.", "gender": "male"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.headers["x-voice"] == "en-female"
    assert wave.open(io.BytesIO(r.content)).getnframes() == 2205
    assert c.delete("/voice/natural/en-female").json()["voices"][2]["installed"] is False
    assert c.post("/voice/natural/download/xx").status_code == 404


def test_8_9_online_fallback_only_when_switched_on_allowed_and_nothing_was_shown(migrated, monkeypatch):
    import asyncio
    import agent
    import consent
    import database as db
    import providers
    providers.save_router(ask=False)        # 9.0: with "Ask before sending online" on (default) there is no automatic fallback
    import providers
    state = {"tokens_first": False}

    async def broken_local(*a, **k):
        if state["tokens_first"]:
            yield {"type": "token", "text": "Hel"}
        raise ConnectionError("Ollama isn't reachable")
        yield  # pragma: no cover

    async def fake_cloud(message, cid, model, focus="auto", regenerate=False, refresh_live=False, route_note=None):
        yield {"type": "token", "text": "Hi from the cloud"}
        yield {"type": "done", "answer": "Hi from the cloud", "model": model, "model_notice": route_note}

    monkeypatch.setattr(agent, "_stream_agent", broken_local)
    monkeypatch.setattr(agent, "stream_cloud", fake_cloud)
    monkeypatch.setattr(providers, "cloud_models", lambda: [{"id": "@groq:llama-3.3", "provider": "groq", "provider_title": "Groq", "model": "llama-3.3"}])

    async def collect(**kw):
        return [ev async for ev in agent.stream_agent("hello", None, **kw)]

    def fails(**kw):
        try:
            asyncio.run(collect(**kw)); return False
        except ConnectionError:
            return True

    assert fails()                                                             # off by default: the error is shown as before
    db.set_prefs(online_fallback=True)
    consent.set_grant("providers.access.online", False)
    assert fails()                                                             # online providers not allowed
    consent.set_grant("providers.access.online", True)
    evs = asyncio.run(collect())
    assert evs[-1]["model"] == "@groq:llama-3.3" and "Groq (llama-3.3) answered online" in evs[-1]["model_notice"]
    assert "isn't reachable" in evs[-1]["model_notice"]
    assert fails(project_id="p1")                                              # never for project chats
    state["tokens_first"] = True
    assert fails()                                                             # text already shown: no mixed answer
    monkeypatch.setattr(providers, "cloud_models", lambda: [])
    state["tokens_first"] = False
    assert fails()                                                             # no provider connected


def test_8_11_1_download_retries_resumes_and_names_the_reason(migrated, monkeypatch):
    import io
    import urllib.error
    real = b"0123456789" * 1000
    calls = []

    class R(io.BytesIO):
        def __init__(self, data, status):
            super().__init__(data); self.status = status

    def flaky(url, headers):
        calls.append(headers.get("Range"))
        if len(calls) == 1:                                   # first attempt: half the file, then the connection drops
            raise urllib.error.URLError(OSError("[WinError 10060] timed out"))
        start = int(headers["Range"].split("=")[1].rstrip("-")) if headers.get("Range") else 0
        return R(real[start:], 206 if start else 200)
    monkeypatch.setattr(nv, "_open", flaky)
    monkeypatch.setattr(nv.time, "sleep", lambda s: None)
    dest = nv.folder() / "v.onnx"
    dest.with_name("v.onnx.part").write_bytes(real[:4000])     # a partial file from before
    job = {}
    nv._fetch("https://huggingface.co/x/v.onnx", dest, hashlib.sha256(real).hexdigest(), job)
    assert dest.read_bytes() == real and calls == ["bytes=4000-", "bytes=4000-"]          # resumed, not restarted

    def dns(url, headers):
        raise urllib.error.URLError(OSError("[Errno 11001] getaddrinfo failed"))
    monkeypatch.setattr(nv, "_open", dns)
    try:
        nv._fetch("https://huggingface.co/x/w.onnx", nv.folder() / "w.onnx", "0" * 64, {})
        raise AssertionError("no error")
    except ConnectionError as e:
        assert "huggingface.co couldn't be found (DNS)" in str(e) and "Import" in str(e)
    assert "didn't answer in time" in nv.why(TimeoutError("timed out"), "https://pypi.org/x")
    assert "secure connection to cdn.hf.co" in nv.why(OSError("SSL: CERTIFICATE_VERIFY_FAILED"), "https://cdn.hf.co/x")


def test_8_11_1_import_accepts_only_published_files(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    r = c.post("/voice/natural/import", files={"file": ("random.onnx", b"not a voice", "application/octet-stream")})
    assert r.status_code == 400 and "doesn't match" in r.json()["detail"]
    onnx_bytes, json_bytes = b"fake-onnx-model", b'{"audio": {}}'
    monkeypatch.setitem(nv.VOICES, "en-female", {**nv.VOICES["en-female"], "sha256": hashlib.sha256(onnx_bytes).hexdigest(),
                                                 "json_sha256": hashlib.sha256(json_bytes).hexdigest()})
    d = nv._engine_dir() / "piper"; d.mkdir(parents=True, exist_ok=True)                     # engine present
    (d / "espeakbridge.pyd").write_bytes(b"x"); (nv._engine_dir() / "ok").write_text("ok")
    r = c.post("/voice/natural/import", files={"file": ("a.onnx", onnx_bytes, "application/octet-stream")})
    assert r.status_code == 200 and "English (UK)" in r.json()["matched"] and not nv.voice_installed("en-female")   # one of two files
    r = c.post("/voice/natural/import", files={"file": ("a.onnx.json", json_bytes, "application/json")})
    assert r.status_code == 200 and nv.voice_installed("en-female")
    v = next(x for x in r.json()["status"]["voices"] if x["id"] == "en-female")
    assert v["installed"] and v["urls"][0].startswith("https://huggingface.co/rhasspy/piper-voices/")


def test_8_12_a_chosen_voice_is_used_for_its_language(migrated):
    _install_fake("en-gb-male"); _install_fake("en-male"); _install_fake("hi-female")
    assert nv.pick("Good evening, all systems normal.", "male", "auto", "en-gb-male") == "en-gb-male"
    assert nv.pick("नमस्ते", "female", "auto", "en-gb-male") == "hi-female"            # Hindi text: the chosen English voice isn't forced
    assert nv.pick("Hello", "male") == "en-male"                                      # no choice: as before
    assert "Jarvis-like" in nv.VOICES["en-gb-male"]["label"] and nv.VOICES["en-gb-male"]["license"] == "CC BY-SA 4.0"
