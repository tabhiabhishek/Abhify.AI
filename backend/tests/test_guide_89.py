"""8.9 app guide: one guide file and rule on every platform; Friend mode; live settings only for local answers."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import app_guide as g
import intelligence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CASES = json.loads((HERE / "data" / "guide_cases.json").read_text(encoding="utf-8"))


def test_8_9_guide_matches_the_reference_cases_in_python_and_js():
    s = g.sections()
    for c in CASES["questions"]:
        assert [x["title"] for x in g.match(c["q"], s)] == c["want"], c["q"]
    for c in CASES["block"]:
        assert g.block(c["q"], s) == c["want"]
    node = "D:/AndroidDev/node-v22.23.5-win-x64/node.exe"
    import os, shutil
    exe = node if os.path.exists(node) else shutil.which("node")
    if exe:
        r = json.loads(subprocess.run([exe, str(HERE / "js" / "guide_harness.js"), str(HERE / "data")], capture_output=True, text=True, timeout=60).stdout)
        assert r["failed"] == [] and r["passed"] == len(CASES["questions"]) + len(CASES["block"])


def test_8_9_guide_file_is_shared_and_has_only_plain_characters():
    md = (ROOT / "frontend" / "app-guide.md").read_text(encoding="utf-8")
    assert md == (ROOT / "android" / "app" / "src" / "main" / "assets" / "app-guide.md").read_text(encoding="utf-8")
    assert all(ord(ch) < 0x10000 for ch in md)                                      # same slicing in Python, JS and Kotlin


def test_8_9_live_settings_only_for_a_model_on_this_computer(migrated):
    q = "how do I turn on the natural voice in this app?"
    local, cloud = g.for_prompt(q, local=True), g.for_prompt(q, local=False)
    assert "Natural voice" in local and "Current settings on this device:" in local and "personality assistant" in local
    assert "Natural voice" in cloud and "Current settings" not in cloud
    assert g.for_prompt("Tell me a joke", local=True) == ""


def test_8_9_friend_mode_is_one_more_preference(migrated):
    from fastapi.testclient import TestClient
    import main
    assert intelligence.prefs_instruction({}) == ""                                 # defaults: prompts unchanged
    assert intelligence.prefs_instruction({"persona": "friend"}).startswith("\n\nThe user's answer preferences:\nTalk like a warm, caring friend")
    c = TestClient(main.app)
    assert c.get("/preferences").json()["persona"] == "assistant"
    assert c.put("/preferences", json={"persona": "friend"}).json()["persona"] == "friend"
    assert c.put("/preferences", json={"persona": "robot"}).status_code == 422
    assert c.get("/preferences").json()["online_fallback"] is False
