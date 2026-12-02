"""7.3 M1: the Web app's consent rules (frontend/consent.js) in Node against the shared consent cases (same file as the
Python and Kotlin ports), its browser store, and Web Study's personal context."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
CASES = HERE / "data" / "consent_cases.json"


def test_web_consent_matches_the_shared_cases():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    out = subprocess.run([node, str(HERE / "js" / "consent_harness.js"), str(CASES), str(ROOT / "frontend")],
                         capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert out.stdout.strip(), out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [], r["failed"]
    c = json.loads(CASES.read_text(encoding="utf-8"))
    assert r["passed"] >= len(c["migrate"]) + len(c["allows"]) + len(c["set"]) + len(c["parse"]) + 20, r


def test_web_consent_module_is_standalone():
    src = (ROOT / "frontend" / "consent.js").read_text(encoding="utf-8")
    for banned in ("fetch(", "XMLHttpRequest", "http://", "https://", "import "):
        assert banned not in src, banned


def test_web_app_wires_consent_into_on_device_chat_and_study():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "cm.allows('assistant.memories.local')" in app and "cm.allows('assistant.preferences.local')" in app
    assert "useName ? displayName() : ''" in app
    assert "ensureInitialized(PRE_EXISTING_DATA)" in app
    ui = (ROOT / "frontend" / "study-ui.js").read_text(encoding="utf-8")
    assert "allows: async (cell)" in ui and "return false" in ui
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert "'./consent.js'" in sw
