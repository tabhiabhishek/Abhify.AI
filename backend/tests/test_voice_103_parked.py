"""Written in 10.2, parked, adopted in 10.3 (owner: "desktop doesn't listen to my voice as accurately as mobile"): the more accurate local speech models get
the user's saved name as a hint (only with the preferences consent); Whisper's echo of that hint is never a request; how
sure Whisper was is returned; after a few unsure clips on Standard the app offers More accurate once (nothing downloads
unless the user agrees). Speech stays on this computer."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
APP = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")


def test_saved_name_is_a_hint_for_the_accurate_models_only():
    import transcribe as tr
    assert tr.hint_options("base", ("Ravi",)) == {"initial_prompt": "Abhify, Abhi."}     # base: unchanged (8.13 measurements)
    assert tr.hint_options("small", ("Ravi", "Kumar"))["hotwords"].endswith("Ravi Kumar")
    assert tr.hint_options("medium", ("abhi",))["hotwords"] == tr.HOTWORDS                # no duplicate of an app name
    assert tr.hint_options("small") == {"hotwords": tr.HOTWORDS}


def test_echo_of_the_hint_with_the_name_is_dropped_but_real_requests_stay():
    import transcribe as tr
    assert tr.drop_prompt_echo("Abhify Abhi PyTorch TensorFlow scikit-learn Ravi", ("Ravi",)) == ""
    assert tr.drop_prompt_echo("Ravi, open my study plan", ("Ravi",)) == "Ravi, open my study plan"


def test_personal_words_follow_consent_and_are_cleaned(migrated, monkeypatch):
    import consent
    import database as db
    import transcribe as tr
    db.set_prefs(user_name="  Ravi  <Kumar>; 123 ")
    monkeypatch.setattr(consent, "allows", lambda k: True)
    assert tr.personal_words() == ("Ravi", "Kumar")
    monkeypatch.setattr(consent, "allows", lambda k: False)
    assert tr.personal_words() == ()


def test_confidence_is_returned():
    src = (ROOT / "backend" / "transcribe.py").read_text(encoding="utf-8")
    assert '"confidence": confidence,' in src


@pytest.mark.skipif(not (shutil.which("node") or Path("D:/AndroidDev/node-v22.23.5-win-x64/node.exe").exists()), reason="node")
def test_unsure_clips_lead_to_one_offer_on_standard_only():
    node = shutil.which("node") or "D:/AndroidDev/node-v22.23.5-win-x64/node.exe"
    js = r"""
const fs = require('fs'), vm = require('vm'); const src = fs.readFileSync(process.argv[2], 'utf8');
const i = src.indexOf('\nfunction suggestAccurate('); let k = src.indexOf('{', src.indexOf(')', i)), d = 0;
for (; k < src.length; k++) { if (src[k] === '{') d++; else if (src[k] === '}' && --d === 0) break; }
const ctx = { Boolean, UNSURE_LIMIT: 3 }; vm.createContext(ctx); vm.runInContext(src.slice(i, k + 1), ctx);
const base = { model: 'base' }, en = { text: 'open news', language: 'en' };
console.log(JSON.stringify([ctx.suggestAccurate(base, en, null, 2), ctx.suggestAccurate(base, en, null, 3),
  ctx.suggestAccurate(base, en, '1', 5), ctx.suggestAccurate({ model: 'small' }, en, null, 5)]));"""
    f = Path(tempfile.mkdtemp()) / "s.js"
    f.write_text(js, encoding="utf-8")
    out = subprocess.run([node, str(f), str(ROOT / "frontend" / "app.js")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert json.loads(out.stdout.strip()) == [False, True, False, False]
    assert "const UNSURE_BELOW = -0.75, UNSURE_LIMIT = 3;" in APP and "Setting the language you speak in Settings → Voice also helps." in APP
