"""8.11 voice interruption (barge-in): the Web detector matches the reference cases; the Windows/Web wiring stops the voice,
cancels what is still to be read, keeps the conversation and listens; the microphone uses echo cancellation."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DATA = HERE / "data"


def test_8_11_reference_cases_are_current():
    sys.path.insert(0, str(HERE))
    import make_barge_cases as m
    saved = json.loads((DATA / "barge_cases.json").read_text(encoding="utf-8"))
    assert [c["expect"] for c in saved["cases"]] == [m.run(v) for v in m.CASES.values()]
    by = {c["name"]: c["expect"] for c in saved["cases"]}
    assert "barge" not in by["silence"] and "barge" not in by["short_cough"]           # a cough or a click never interrupts
    assert by["user_talks"].index("barge") == 14                                       # 300 ms after speech starts (8 x 50 ms calibration)
    assert "barge" not in by["echo_leak_learnt"][:18]                                  # echo that leaks through is learnt, not heard


def test_8_11_web_detector_matches_the_reference():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    out = subprocess.run([node, str(HERE / "js" / "barge_harness.js"), str(DATA), str(ROOT / "frontend")], capture_output=True, text=True,
                         encoding="utf-8", timeout=60, env=dict(os.environ))
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [] and r["passed"] == 8


def test_8_11_windows_and_web_wiring():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "echoCancellation: true, noiseSuppression: true" in app                     # the browser's echo canceller is on
    assert "function startBargeIn()" in app and "function stopBargeIn()" in app
    assert "reader.stop();" in app[app.index("function startBargeIn()"):app.index("function stopBargeIn()")]   # pending speech is cancelled
    # 8.13 (owner: two-way voice): every spoken answer can be interrupted, not only in Hands-free conversation
    assert "if (reader.state === 'playing' && reader.owner === 'voice') startBargeIn(); else if (!voice.bargeRec) stopBargeIn();" in app   # 8.13: kept while capturing
    assert "setVoicePhase('interrupted')" in app
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'id="setBargeIn"' in html
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert "'./voice-core.js'" in sw
    src = (ROOT / "frontend" / "voice-core.js").read_text(encoding="utf-8")
    assert "http://" not in src and "https://" not in src and "fetch(" not in src       # no audio or network in the rule
