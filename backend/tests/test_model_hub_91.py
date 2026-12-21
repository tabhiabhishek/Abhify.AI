"""9.1 Model Hub (Windows): the publisher-strength labels are the same in the hub (app.js HUB_TRAITS) and in the adaptive
pick (adaptive_core._TRAITS), and installed models show the speed MEASURED on this computer (numbers only, never guessed)."""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

import adaptive_core as ac

ROOT = Path(__file__).parent.parent.parent
APP = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")


def _fn(name):
    m = re.search(r"^function " + name + r"\(.*?^}", APP, re.S | re.M)
    assert m, name
    return m.group(0)


def test_hub_traits_equal_the_adaptive_pick_traits():
    m = re.search(r"const HUB_TRAITS = (\[.*?\]);", APP, re.S)
    assert m
    pairs = json.loads(m.group(1).replace("'", '"'))
    assert [tuple(p) for p in pairs] == list(ac._TRAITS)


def test_installed_models_show_measured_speed_only():
    assert "api('/models/speed'" in _fn("openModelLib") and "state.modelSpeed" in _fn("openModelLib")
    assert "hubMeasured((state.modelSpeed || {})[x.name])" in _fn("renderModelLib")
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    js = _fn("hubMeasured") + "\nconsole.log(JSON.stringify([hubMeasured(null), hubMeasured({tps: 0, answers: 2}), " \
        "hubMeasured({tps: 18.4, first_s: 0.9, answers: 1}), hubMeasured({tps: 7, answers: 3})]));"
    f = Path(tempfile.mkdtemp()) / "t.js"
    f.write_text(js, encoding="utf-8")
    out = json.loads(subprocess.run([node, str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60).stdout.strip())
    assert out[0] == "" and out[1] == ""                                         # nothing measured: nothing shown
    assert out[2] == "Measured here: 18.4 tokens/s · first words after 0.9 s · 1 answer"
    assert out[3] == "Measured here: 7 tokens/s · first words after – s · 3 answers"
