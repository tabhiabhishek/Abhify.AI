"""7.3.3: the Web app's memory rules (frontend/memory-core.js) against the same cases as memory_review.py, and the Web
memory viewer wiring (this browser's store; expired memories kept but not used in on-device chat)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
CASES = HERE / "data" / "memory_review_cases.json"


def test_web_memory_rules_match_the_shared_cases():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    out = subprocess.run([node, str(HERE / "js" / "memory_harness.js"), str(CASES), str(ROOT / "frontend")],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [], r["failed"]
    c = json.loads(CASES.read_text(encoding="utf-8"))
    assert r["passed"] == len(c["review"]) + len(c["retention"]) + len(c["remember"]) + 1


def test_web_memory_viewer_and_chat_wiring():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "async function memStore()" in app and "od.local.deleteMemory(id)" in app and "od.local.updateMemory(id, f)" in app
    assert "filter((m) => !(m.expires_at && m.expires_at < Date.now()))" in app            # expired kept, not used
    assert "What Abhi learned about you this week" in app and "data-mem-review-done" in app
    od = (ROOT / "frontend" / "ondevice.js").read_text(encoding="utf-8")
    assert "updateMemory: async (id, fields)" in od and "deleteMemory: (id)" in od and "DB_VERSION = 1" in od   # no IndexedDB schema change
    assert "'./memory-core.js'" in (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert 'id="memoryReview"' in (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
