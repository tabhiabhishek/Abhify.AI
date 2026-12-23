"""9.9 dev.1 (Windows): the image models join the model-fit rule (fits / too big for this computer, one recommendation),
the question picks the installed image model, the disk check knows their real sizes, and the Model Hub labels them as
image models."""
import base64
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 32).decode()
ALL = ["moondream:1.8b", "granite3.2-vision:2b", "qwen2.5vl:3b", "gemma3:4b"]


def test_the_question_picks_the_image_model():
    import vision
    assert vision.pick([], "anything") is None
    assert vision.pick(ALL, "What does this chart show?") == "granite3.2-vision:2b"           # charts, tables, documents
    assert vision.pick(ALL, "Read the error message in this screenshot") == "qwen2.5vl:3b"     # text and screenshots
    assert vision.pick(ALL, "Who is in this photo?") == "qwen2.5vl:3b"                         # best all-round
    assert vision.pick(["moondream:1.8b", "gemma3:4b"], "Summarise this table") == "moondream:1.8b"   # then the preference order
    assert vision.pick(["llava:7b", "moondream:1.8b"], "hi") == "moondream:1.8b"               # known models before unknown ones
    assert vision.pick(["llava:7b"], "hi") == "llava:7b"
    fits = {"qwen2.5vl:3b": False, "granite3.2-vision:2b": True}
    assert vision.pick(["qwen2.5vl:3b", "granite3.2-vision:2b"], "read this", fits) == "granite3.2-vision:2b"   # too big: skipped
    assert vision.pick(["qwen2.5vl:3b"], "read this", fits) == "qwen2.5vl:3b"                 # ... unless it is the only one


def _status(monkeypatch, installed, dev):
    import asyncio
    import system_service as system
    import vision

    async def st():
        return {"reachable": True, "models": [{"name": n} for n in installed]}
    monkeypatch.setattr(system, "ollama_status", st)
    monkeypatch.setattr(vision, "device", lambda: dev)
    return asyncio.run(vision.status())


def test_status_says_which_models_fit_this_computer(monkeypatch):
    s = _status(monkeypatch, [], {"ram_gb": 8.0, "vram_gb": 0, "disk_free_gb": 100.0})
    fit = {m["name"]: m["fit"] for m in s["models"]}
    assert fit["moondream:1.8b"] == {"fits": True, "comfortable": True, "where": "cpu", "reason": "Runs in memory (8 GB)."}   # 3.2 + 4 <= 8
    assert fit["gemma3:4b"] == {"fits": True, "comfortable": False, "where": "cpu",                                        # 4.9 + 2 <= 8 < 4.9 + 4
                                "reason": "Runs in memory (8 GB); other apps may slow down while it runs."}
    assert s["recommended"] == "granite3.2-vision:2b"                   # qwen2.5vl fits but not comfortably; granite does (3.9 + 4 <= 8)
    tight = _status(monkeypatch, [], {"ram_gb": 6.0, "vram_gb": 0, "disk_free_gb": 100.0})
    t = {m["name"]: m["fit"] for m in tight["models"]}
    assert t["gemma3:4b"]["reason"] == "Needs about 6.9 GB of memory; this device has 6 GB." and tight["recommended"] == "granite3.2-vision:2b"
    big = _status(monkeypatch, [], {"ram_gb": 32.0, "vram_gb": 0, "disk_free_gb": 100.0})
    assert big["recommended"] == "qwen2.5vl:3b" and all(m["fit"]["comfortable"] for m in big["models"])
    small = _status(monkeypatch, [], {"ram_gb": 4.0, "vram_gb": 0, "disk_free_gb": 100.0})
    assert small["recommended"] is None                                 # nothing that doesn't fit is ever recommended
    full = _status(monkeypatch, ["qwen2.5vl:3b"], {"ram_gb": 32.0, "vram_gb": 0, "disk_free_gb": 1.0})
    f = {m["name"]: m["fit"] for m in full["models"]}
    assert f["qwen2.5vl:3b"]["fits"] and not f["gemma3:4b"]["fits"] and "free disk space" in f["gemma3:4b"]["reason"]
    assert full["recommended"] == "qwen2.5vl:3b"                        # installed: no disk needed


def test_ask_uses_the_picked_model(migrated, monkeypatch):
    import httpx
    from fastapi.testclient import TestClient
    import main
    import system_service as system
    import vision

    async def st():
        return {"reachable": True, "models": [{"name": "moondream:1.8b"}, {"name": "granite3.2-vision:2b"}]}
    monkeypatch.setattr(system, "ollama_status", st)
    monkeypatch.setattr(vision, "device", lambda: {"ram_gb": 16.0, "vram_gb": 0, "disk_free_gb": 50.0})
    sent = []

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json):
            sent.append(json["model"])
            return httpx.Response(200, json={"message": {"content": "ok"}})
    monkeypatch.setattr(vision.httpx, "AsyncClient", FakeClient)
    c = TestClient(main.app)
    assert c.post("/vision/ask", json={"image": PNG, "question": "What does this bar chart show?"}).json()["model"] == "granite3.2-vision:2b"
    assert c.post("/vision/ask", json={"image": PNG, "question": "Who is this?"}).json()["model"] == "granite3.2-vision:2b"   # preference order
    assert c.post("/vision/ask", json={"image": PNG, "question": "Who?", "model": "moondream:1.8b"}).json()["model"] == "moondream:1.8b"
    st_json = c.get("/vision/status").json()
    assert st_json["device"] == {"ram_gb": 16.0, "vram_gb": 0, "disk_free_gb": 50.0} and "fit" in st_json["models"][0]


def test_device_reads_this_computer_without_writing(monkeypatch):
    import system_service as system
    import vision
    monkeypatch.setattr(system, "detect_gpus", lambda: [{"vram_gb": 6.0}, {"vram_gb": 12.0}])
    d = vision.device()
    assert d["vram_gb"] == 12.0 and d["ram_gb"] > 0 and (d["disk_free_gb"] is None or d["disk_free_gb"] >= 0)
    monkeypatch.setattr(system, "detect_gpus", lambda: [])
    assert vision.device()["vram_gb"] == 0


def test_the_disk_check_knows_image_model_sizes():
    import system_service as system
    import vision
    for m in vision.MODELS:
        assert abs(system.estimate_download_gb(m["name"]) - m["download_bytes"] / 1024 ** 3) < 1e-9
    assert system.estimate_download_gb("some-unknown:7b") == 5.0                   # unchanged for unknown models


def test_image_models_are_labelled_vision_everywhere():
    import adaptive_core as ac
    for n in ("qwen2.5vl:3b", "moondream:1.8b", "granite3.2-vision:2b", "llava:7b"):
        assert "vision" in ac.model_traits(n), n
    assert ac.model_traits("qwen2.5:7b") == ["multilingual"]                         # the text model is unchanged
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "['qwen2.5vl', 'vision'], ['moondream', 'vision']" in app


def test_the_panel_shows_the_fit():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    src = (ROOT / "frontend" / "vision-ui.js").resolve().as_uri()
    script = f"""
globalThis.PLATFORM = 'desktop'; globalThis.esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c]);
const m = await import({json.dumps(src)});
const ok = {{fits: true, comfortable: true, where: 'cpu', reason: 'Runs in memory (16 GB).'}};
const no = {{fits: false, comfortable: false, where: null, reason: 'Needs about 6.9 GB of memory; this device has 4 GB.'}};
console.log(JSON.stringify([m.fitLine({{name: 'a', fit: ok}}, 'a'), m.fitLine({{name: 'b', fit: ok}}, 'a'), m.fitLine({{name: 'c', fit: no}}, null), m.fitLine({{name: 'd'}}, null)]));
"""
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    a, b, c, d = json.loads(out.stdout.strip().splitlines()[-1])
    assert "Recommended for this computer" in a and "Fits this computer: Runs in memory (16 GB)." in b
    assert "Too big for this computer." in c and "6.9 GB" in c and d == ""
