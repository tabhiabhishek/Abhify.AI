"""9.0 Model Hub online discovery (owner's 9.2 list): read-only Hugging Face search with a fake transport (no network), fit
estimates for this computer, community labelling, the privacy firewall on the search words, and no automatic downloads."""
import asyncio

import httpx
import pytest


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def fake_hf(monkeypatch, migrated):
    import model_discovery as md
    seen = []

    def handler(req):
        seen.append(str(req.url))
        if req.url.path == "/api/models":
            return httpx.Response(200, json=[
                {"id": "someone/Qwen2.5-Coder-7B-GGUF", "downloads": 1200, "likes": 9, "tags": ["gguf", "license:apache-2.0"]},
                {"id": "corp/gated-GGUF", "gated": "manual", "tags": []},
                {"id": "bad id with spaces", "tags": []}])
        if req.url.path.endswith("/tree/main"):
            return httpx.Response(200, json=[
                {"path": "model-Q4_K_M.gguf", "size": 4_683_000_000, "lfs": {"oid": "a" * 64, "size": 4_683_000_000}},
                {"path": "model-Q8_0.gguf", "size": 8_100_000_000, "lfs": {"oid": "b" * 64, "size": 8_100_000_000}},
                {"path": "mmproj-F16.gguf", "size": 600_000_000}, {"path": "README.md", "size": 10}])
        return httpx.Response(404)
    monkeypatch.setattr(md, "_transport", httpx.MockTransport(handler))
    return seen


def test_search_lists_public_gguf_repos_labelled_as_community(fake_hf):
    import model_discovery as md
    rows = run(md.search("qwen coder"))
    assert [r["repo"] for r in rows] == ["someone/Qwen2.5-Coder-7B-GGUF"]                      # gated and malformed left out
    assert rows[0]["license"] == "apache-2.0" and "not verified by Abhify" in rows[0]["trust"]
    assert "search=qwen+coder" in fake_hf[0] or "search=qwen%20coder" in fake_hf[0]


def test_files_have_checksums_ollama_names_and_fit_estimates(fake_hf):
    import model_discovery as md
    diag = {"ram": {"total_gb": 12}, "gpus": []}                                             # 8 GB usable
    files = run(md.files("someone/Qwen2.5-Coder-7B-GGUF", diag))
    assert [f["file"] for f in files] == ["model-Q4_K_M.gguf", "model-Q8_0.gguf"]                # projector and readme left out
    q4, q8 = files
    assert q4["ollama_name"] == "hf.co/someone/Qwen2.5-Coder-7B-GGUF:Q4_K_M" and q4["sha256"] == "a" * 64
    assert q4["fits"] is True and q4["mode"] == "CPU" and "estimate" in q4["why"]
    assert q8["fits"] is False                                                                 # needs about 10 GB > 8 GB usable
    with pytest.raises(ValueError):
        run(md.files("../etc/passwd", diag))


def test_fit_prefers_the_gpu_when_it_has_room():
    import model_discovery as md
    assert md.fit(4.7, {"ram": {"total_gb": 8}, "gpus": [{"vram_gb": 12, "driver": True}]})["mode"] == "GPU"
    assert md.fit(4.7, {"ram": {"total_gb": 8}, "gpus": []})["fits"] is False


def test_search_words_pass_the_privacy_firewall(fake_hf):
    import model_discovery as md
    import privacy_firewall as pf
    with pytest.raises(pf.PrivacyBlocked):
        run(md.search("riya.test@example.com models"))
    assert fake_hf == []                                                                       # nothing left


def test_discovery_never_downloads_and_the_page_confirms():
    from pathlib import Path
    root = Path(__file__).parent.parent.parent
    src = (root / "backend" / "model_discovery.py").read_text(encoding="utf-8")
    assert "pull" not in src.split('"""', 2)[2] and "/api/pull" not in src
    app = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "not verified by Abhify). Ollama checks each file's digest" in app and "confirm: true" in app
