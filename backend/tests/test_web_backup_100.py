"""10.0 dev.5 (D11): the Web app's backup file, in Node (Web Crypto): it round-trips everything, refuses a wrong
passphrase, a short passphrase, a changed file and a newer version, and holds no readable data."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_the_backup_file_round_trips_and_protects_the_data():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    mod = json.dumps((ROOT / "frontend" / "web-backup.js").resolve().as_uri())
    script = f"""const m = await import({mod});
const local = {{ 'abhify.study.v1': '{{"courses":{{"c":1}}}}', 'abhify.transcripts.v1': '{{"items":[]}}', 'abhify_theme': 'dark' }};
const idb = {{ messages: [{{ id: 1, cid: 'a', role: 'user', content: 'Explain RAG' }}], memories: [{{ id: 7, content: 'Prefers short answers' }}] }};
const obj = m.collect(local, idb, 1000);
const text = await m.encrypt(obj, 'correct horse battery');
const back = await m.decrypt(text, 'correct horse battery');
const err = async (f) => {{ try {{ await f(); return null; }} catch (e) {{ return e.message; }} }};
const env = JSON.parse(text); const bad = {{ ...env, data: env.data.slice(0, -4) + 'AAAA' }};
console.log(JSON.stringify({{ same: JSON.stringify(back) === JSON.stringify(obj), plainVisible: text.includes('Explain RAG') || text.includes('short answers'),
  wrong: await err(() => m.decrypt(text, 'wrong passphrase!')), short: await err(() => m.encrypt(obj, 'short')),
  changed: await err(() => m.decrypt(JSON.stringify(bad), 'correct horse battery')), newer: await err(() => m.decrypt(JSON.stringify({{ ...env, version: 99 }}), 'x')),
  notBackup: await err(() => m.decrypt('{{"a":1}}', 'x')), env: Object.keys(env) }}));"""
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["same"] and not r["plainVisible"]
    assert r["wrong"] == "The passphrase is wrong, or the file was changed." and r["changed"] == r["wrong"]
    assert "at least 10" in r["short"] and "newer version" in r["newer"] and "isn't an Abhify" in r["notBackup"]
    assert r["env"] == ["format", "version", "kdf", "rounds", "salt", "iv", "data"]


def test_it_is_offered_in_the_web_app_only():
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "if (PLATFORM === 'web') {                                                   // 10.0 dev.5 (D11)" in app
    assert "'./web-backup.js'" in (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    src = (ROOT / "frontend" / "web-backup.js").read_text(encoding="utf-8")
    assert "fetch(" not in src and "await exportBackup(safety?.pass || pass, 'before-restore'" in src   # nothing sent; current data saved first
