"""10.0: the 9.9 plan's media firewall check, and model downloads in the outbound log (D9)."""
import json
from pathlib import Path

import privacy_firewall as pf

ROOT = Path(__file__).resolve().parents[2]


def test_media_sources_are_private_on_every_platform():
    for st in ("transcript", "image", "audio"):
        assert st in pf.PRIVATE_SOURCES
        d = pf.decide([pf.ContextItem("user_message", "Summarise this"), pf.ContextItem(st, "Invoice 42")], [])
        assert not d.allowed and d.classification == pf.PRIVATE
    js = (ROOT / "frontend" / "privacy-core.js").read_text(encoding="utf-8")
    kt = (ROOT / "android/app/src/main/java/ai/abhify/android/privacy/PrivacyFirewall.kt").read_text(encoding="utf-8")
    for st in ("transcript", "image", "audio"):
        assert f"'{st}'" in js and f'"{st}"' in kt
    names = {c["name"] for c in json.loads((ROOT / "backend/tests/data/firewall_cases.json").read_text(encoding="utf-8"))["cases"]}
    assert {"media_transcript", "media_image_text", "media_audio"} <= names


def test_whisper_download_passes_the_gate(monkeypatch, tmp_path):
    import local_file_service as lfs
    import transcribe
    monkeypatch.setattr(lfs, "logs_dir", lambda: tmp_path)
    monkeypatch.setattr(transcribe, "_download", dict(transcribe._download))   # 10.5.0 (B-T1): the "error" state stays in this test
    seen = []
    monkeypatch.setattr(pf, "egress", lambda purpose, url, **k: seen.append((purpose, url)) or (_ for _ in ()).throw(pf.PrivacyBlocked(pf.Decision(False, pf.PUBLIC, ["X"]), purpose, "h")))
    transcribe._run_download("base")
    assert seen == [("downloads", "https://huggingface.co/Systran/faster-whisper-base")]
    assert transcribe._download["state"] == "error"
    assert pf.egress_ok("downloads", "https://huggingface.co/Systran/faster-whisper-base")


def test_ollama_pull_is_in_the_outbound_log(monkeypatch, tmp_path):
    import asyncio
    import local_file_service as lfs
    import system_service as ss
    monkeypatch.setattr(lfs, "logs_dir", lambda: tmp_path)
    ss.PULLS["fake:1b"] = {"model": "fake:1b", "status": "downloading", "completed": 0, "total": 0, "message": ""}

    class Boom:
        def __init__(self, *a, **k): raise ss.httpx.ConnectError("no ollama")
    monkeypatch.setattr(ss.httpx, "AsyncClient", Boom)
    asyncio.run(ss._pull_worker("fake:1b"))
    rows = pf.egress_activity(5)
    assert rows and rows[0]["purpose"] == "downloads" and rows[0]["destination"] == "registry.ollama.ai"
    ss.PULLS.pop("fake:1b", None)
