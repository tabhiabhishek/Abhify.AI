"""10.1 (D1/D2, owner): security headers on everything the Windows app serves; the CSP allows exactly the page's own inline
start-up scripts (by hash) and no inline handlers; the standalone Web copy carries its own <meta> policy."""
import base64
import hashlib
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web_headers

ROOT = Path(__file__).resolve().parents[2]
INDEX = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


@pytest.fixture
def client(migrated, monkeypatch):
    import main
    import system_service as system

    async def no_ollama():
        return {"reachable": False, "url": "x", "version": None, "models": []}
    monkeypatch.setattr(system, "ollama_status", no_ollama)
    monkeypatch.setattr(system, "internet_available", lambda: False)
    with TestClient(main.app) as c:
        yield c


@pytest.mark.parametrize("path", ["/", "/app.js", "/styles.css", "/health", "/does-not-exist.json"])
def test_headers_on_pages_files_and_api(client, path):
    r = client.get(path)
    csp = r.headers["Content-Security-Policy"]
    for part in ("default-src 'self'", "object-src 'none'", "frame-ancestors 'none'", "base-uri 'self'", "connect-src 'self'"):
        assert part in csp, (path, part)
    assert "'unsafe-eval'" not in csp and "script-src 'self' 'sha256-" in csp and "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer" and "camera=()" in r.headers["Permissions-Policy"]


def test_refusals_from_the_guard_carry_the_headers_too(client):
    import main
    r = TestClient(main.app, client=("192.168.1.42", 50000)).get("/memory")
    assert r.status_code in (401, 403) and "Content-Security-Policy" in r.headers


def test_the_hashes_are_exactly_the_inline_scripts():
    inline = re.findall(r"<script>(.*?)</script>", INDEX, re.S)
    assert len(inline) == 3                                               # the theme and the opening scripts; 10.4: Home's reserved shape
    want = [f"'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'" for s in inline]
    assert web_headers.inline_script_hashes(INDEX) == want
    assert all(h in web_headers.headers_for(ROOT / "frontend")["Content-Security-Policy"] for h in want)


def test_no_inline_event_handlers_reach_the_page():
    """CSP refuses inline handlers (onerror=, onclick=). The page and the scripts never put one into the live page."""
    assert not re.search(r"<[a-z][^>]*\son[a-z]+=", INDEX)                                # none in index.html
    for f in (ROOT / "frontend").glob("*.js"):
        src = f.read_text(encoding="utf-8")
        for m in re.finditer(r"\bon(error|click|load|change|input|submit)=\"", src):
            line = src[src.rfind("\n", 0, m.start()) + 1: src.find("\n", m.start())]
            # the only one left is the progress report's Print button, which is removed before the report is shown
            assert f.name == "study-ui.js" and 'onclick="print()"' in line, (f.name, line.strip()[:120])
    study = (ROOT / "frontend" / "study-ui.js").read_text(encoding="utf-8")
    assert ".replace('<button onclick=\"print()\">Print or save as PDF</button>', '')" in study


def test_the_standalone_meta_policy():
    tag = web_headers.meta_tag(INDEX)
    assert tag.startswith('<meta http-equiv="Content-Security-Policy" content="')
    assert "'wasm-unsafe-eval'" in tag and "https://huggingface.co" in tag and "frame-ancestors" not in tag
    assert all(h in tag for h in web_headers.inline_script_hashes(INDEX))
    mk = (ROOT / "packaging" / "release" / "make_release.py").read_text(encoding="utf-8")
    assert "web_headers.meta_tag(idx)" in mk and "X-Frame-Options: DENY" in mk
