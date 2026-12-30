"""10.1 (D3, owner): the Web app's backup file. New files use 600,000 rounds and files from 10.0 (310,000) still open; the
round count is bounded; the file is opened again before it is downloaded; the connection to a computer (address, token)
is never in a backup; a restore never sets it, the privacy choices or the privacy logs; restore shows what it holds first."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _node(script: str) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    mod = json.dumps((ROOT / "frontend" / "web-backup.js").resolve().as_uri())
    out = subprocess.run([node, "--input-type=module", "-e", f"const m = await import({mod});\n" + script],
                         capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


LEGACY = """
// the 10.0 writer, kept here byte for byte in behaviour: 310,000 rounds
const b64 = (u8) => { let s = ''; for (const x of u8) s += String.fromCharCode(x); return btoa(s); };
async function legacy(obj, pass) {
  const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(pass), 'PBKDF2', false, ['deriveKey']);
  const k = await crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: 310000 }, base, { name: 'AES-GCM', length: 256 }, false, ['encrypt']);
  const data = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, k, new TextEncoder().encode(JSON.stringify(obj)));
  return JSON.stringify({ format: m.ENCRYPTED, version: 1, kdf: 'PBKDF2-SHA-256', rounds: 310000, salt: b64(salt), iv: b64(iv), data: b64(new Uint8Array(data)) });
}
const err = async (f) => { try { await f(); return null; } catch (e) { return e.message; } };
"""


def test_rounds_legacy_files_and_bounds():
    r = _node(LEGACY + """
const obj = m.collect({ 'abhify.study.v1': '{"c":1}' }, { messages: [{ id: 1, content: 'hi' }] }, 5);
const text = await m.encryptChecked(obj, 'correct horse battery');
const env = JSON.parse(text);
const old = await legacy(obj, 'correct horse battery');
const oldBack = await m.decrypt(old, 'correct horse battery');
const bounds = [];
for (const n of [1, 99999, 5000001, 1e12, 'x']) bounds.push(await err(() => m.decrypt(JSON.stringify({ ...env, rounds: n }), 'correct horse battery')));
console.log(JSON.stringify({ rounds: env.rounds, oldSame: JSON.stringify(oldBack) === JSON.stringify(obj), bounds }));""")
    assert r["rounds"] == 600000 and r["oldSame"]
    assert all(b and "safe range" in b for b in r["bounds"])


def test_the_connection_and_privacy_choices_are_never_exported_or_restored():
    r = _node("""
const local = { abhify_api: 'http://192.168.1.5:8000', abhify_token: 'SECRET-TOKEN', abhify_user: '{"name":"x"}',
  abhify_consent_v1: '{"online":true}', abhify_online_voice_ok: '1', abhify_privacy_activity_v1: '[]',
  'abhify.study.v1': '{"c":1}', abhify_theme: 'dark', other_site_key: 'x' };
const obj = m.collect(local, {}, 5);
const crafted = { ...obj, local: { ...local, abhify_api: 'http://evil.example', abhify_token: 'stolen' } };
console.log(JSON.stringify({ exported: Object.keys(obj.local), info: m.inspect(crafted),
  restorable: Object.keys(crafted.local).filter(m.restorable) }));""")
    assert "abhify_api" not in r["exported"] and "abhify_token" not in r["exported"] and "abhify_user" not in r["exported"]
    assert sorted(r["restorable"]) == ["abhify.study.v1", "abhify_theme"]
    assert r["info"]["settings"] == 2 and r["info"]["skipped"] == 7


def test_the_page_checks_then_asks_before_restoring():
    src = (ROOT / "frontend" / "web-backup.js").read_text(encoding="utf-8")
    assert "const text = await encryptChecked(" in src                      # opened again before the download
    imp = src.split("export async function importBackup")[1].split("\n}\n")[0]
    # 10.4.0-dev.3: the backup of this browser first, then one IndexedDB transaction, then the saved items (only restorable ones)
    assert "restorable(k)" in imp and imp.index("await exportBackup(") < imp.index("writeIdbAtomic(") < imp.index("applySettings(")
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    web = app.split("if (PLATFORM === 'web') {                                                   // 10.0 dev.5 (D11)")[1].split("\n  }\n")[0]
    assert web.index("previewBackup(") < web.index("confirm(") < web.index("importBackup(")
