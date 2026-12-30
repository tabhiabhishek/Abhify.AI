"""10.4.0-dev.3: the Personal Recovery Kit of the Web app (frontend/recovery-kit.js, web-backup.js), run in Node.
Synthetic data; TEST-ONLY keys from tests/data/recovery_kit_cases.json. One named test per owner requirement (§13) that
applies to the Web app."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CASES = json.loads((Path(__file__).parent / "data" / "recovery_kit_cases.json").read_text(encoding="utf-8"))
KEY, OTHER = CASES["keys"][0], CASES["keys"][1]


def _node(script: str) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    rk = json.dumps((ROOT / "frontend" / "recovery-kit.js").resolve().as_uri())
    wb = json.dumps((ROOT / "frontend" / "web-backup.js").resolve().as_uri())
    head = (f"const rk = await import({rk});\nconst wb = await import({wb});\n"
            f"const KEY = {json.dumps(KEY)}, OTHER = {json.dumps(OTHER)};\n"
            "const err = async (f) => { try { await f(); return null; } catch (e) { return e.code || e.message; } };\n"
            "const LOCAL = { 'abhify.study.v1': '{\"fake\":1}', abhify_theme: 'dark', abhify_token: 'FAKE-PAIR-TOKEN', abhify_api: 'http://10.0.0.9:8000' };\n"
            "const IDB = { messages: [{ id: 1, content: 'fake tide pool chat' }], memories: [{ id: 'm1', text: 'fake memory starfish' }] };\n"
            "const build = (o = {}) => rk.buildKit({ local: LOCAL, idb: IDB, kind: 'recovery-key', secret: KEY.display, appVersion: '10.4.0-dev.3', ...o });\n")
    out = subprocess.run([node, "--input-type=module", "-e", head + script], capture_output=True, text=True,
                         encoding="utf-8", timeout=300)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_kit_has_four_files_a_clean_manifest_and_a_guide_without_secrets():
    r = _node("""
const k = await build();
console.log(JSON.stringify({ folder: k.folder, names: Object.keys(k.files), manifest: k.manifest, guide: k.files[rk.GUIDE],
  report: k.files[rk.REPORT], all: Object.values(k.files).join('\\n') }));""")
    assert r["folder"].startswith("AbhifyAI_Personal_Recovery_web_")
    assert sorted(r["names"]) == sorted(CASES["file_names"].values())
    m = r["manifest"]
    for f in CASES["manifest_required_fields"]:
        assert f in m, f
    for f in CASES["manifest_forbidden_fields"]:
        assert f not in m, f
    assert m["platform"] == "web" and m["key_id"] == KEY["key_id"] and m["kdf_rounds"] == 600000
    low = r["guide"].lower()
    for s in CASES["guide_must_contain"]:
        if s.lower() == "pair your phone again":
            continue                                     # a Web kit holds no pairing; it says so in its own words
        assert s.lower() in low, s
    plain_files = r["guide"] + json.dumps(m) + r["report"]
    for personal in ("tide pool", "starfish", "abhify.study"):
        assert personal not in plain_files and personal not in r["all"]   # the .abk is encrypted, the rest is plain
    for form in (KEY["canonical"], KEY["display"], KEY["canonical"].lower(), "FAKE-PAIR-TOKEN"):
        assert form not in r["all"]
    assert "matches the copy sealed inside the backup: yes" in r["report"]


def test_key_id_vectors_match_python_and_kotlin():
    r = _node("const out = []; for (const k of [KEY, OTHER]) out.push(await rk.keyId(k.canonical)); console.log(JSON.stringify(out));")
    assert r == [KEY["key_id"], OTHER["key_id"]]


def test_req1_req2_new_key_uses_the_browser_secure_source_and_has_160_bits():
    src = (ROOT / "frontend" / "recovery-kit.js").read_text(encoding="utf-8")
    body = src.split("export async function newKey()")[1].split("\n}\n")[0]
    assert "newRecoveryKey()" in body                                  # the default source, never a test one
    assert "export function randomBytes(n)" in (ROOT / "frontend" / "vault.js").read_text(encoding="utf-8")
    assert "crypto.getRandomValues" in (ROOT / "frontend" / "vault.js").read_text(encoding="utf-8").split("export function randomBytes")[1][:200]
    r = _node("const s = new Set(); for (let i = 0; i < 100; i++) s.add((await rk.newKey()).key); console.log(JSON.stringify({ n: s.size, k: [...s][0] }));")
    assert r["n"] == 100 and re.fullmatch(r"([0-9A-Z]{4}-){8}[0-9A-Z]{4}", r["k"])


def test_req3_typo_check_and_typed_forms():
    r = _node("""
const forms = []; for (const t of KEY.typed_forms) forms.push((await rk.secretFrom('recovery-key', t)).kdf);
const bad = KEY.canonical.slice(0, 9) + (KEY.canonical[9] === '1' ? '2' : '1') + KEY.canonical.slice(10);
console.log(JSON.stringify({ forms, typo: await err(() => rk.secretFrom('recovery-key', bad)), short: await err(() => rk.secretFrom('passphrase', 'elevenchars')) }));""")
    assert set(r["forms"]) == {KEY["canonical"]} and r["typo"] == "key-typo" and r["short"] == "key-short"


def test_wrong_other_and_typo_keys_are_refused():
    r = _node("""
const k = await build();
const out = {};
out.other = await err(() => rk.openKit(k.files, OTHER.display));
out.typo = await err(() => rk.openKit(k.files, KEY.canonical.slice(0, 35) + 'Z'));
out.empty = await err(() => rk.openKit(k.files, ''));
const noManifest = { ...k.files }; delete noManifest[rk.MANIFEST];
out.wrongNoManifest = await err(() => rk.openKit(noManifest, OTHER.display));
const ok = await rk.openKit(k.files, KEY.display.toLowerCase());
out.ok = ok.backup.idb.messages.length; out.match = ok.manifestMatch;
console.log(JSON.stringify(out));""")
    assert r == {"other": "key-other", "typo": "key-typo", "empty": "key-typo", "wrongNoManifest": "key-wrong", "ok": 1, "match": True}


def test_passphrase_kit_has_no_key_id():
    r = _node("""
const k = await build({ kind: 'passphrase', secret: 'fake test passphrase 2026' });
const o = await rk.openKit(k.files, 'fake test passphrase 2026');
console.log(JSON.stringify({ m: k.manifest, n: o.backup.idb.memories.length }));""")
    assert r["m"]["secret"] == "passphrase" and "key_id" not in r["m"] and r["n"] == 1


@pytest.mark.parametrize("rehash", [False, True])
def test_req5_a_changed_backup_is_detected(rehash):
    r = _node(f"""
const k = await build();
const env = JSON.parse(k.files[rk.ABK]);
const d = env.data; env.data = d.slice(0, 40) + (d[40] === 'A' ? 'B' : 'A') + d.slice(41);
const files = {{ ...k.files, [rk.ABK]: JSON.stringify(env) }};
if ({str(rehash).lower()}) {{ const m = JSON.parse(files[rk.MANIFEST]); m.files[0] = {{ name: rk.ABK, bytes: rk.utf8Len(files[rk.ABK]), sha256: await rk.sha256Hex(files[rk.ABK]) }}; files[rk.MANIFEST] = JSON.stringify(m); }}
const cut = {{ ...k.files, [rk.ABK]: k.files[rk.ABK].slice(0, -30) }};
console.log(JSON.stringify({{ flipped: await err(() => rk.openKit(files, KEY.display)), cut: await err(() => rk.openKit(cut, KEY.display)) }}));""")
    assert r["flipped"] in ("changed", "key-wrong") and r["cut"] == "changed"


def test_req5_an_edited_manifest_is_detected():
    r = _node("""
const k = await build();
const out = {};
for (const [f, v] of [['categories_included', ['x']], ['app_version', '99'], ['created', 'x'], ['backup_id', 'rk-0'], ['kdf_rounds', 100000], ['categories_excluded', []]]) {
  const m = JSON.parse(k.files[rk.MANIFEST]); m[f] = v;
  out[f] = await err(() => rk.openKit({ ...k.files, [rk.MANIFEST]: JSON.stringify(m) }, KEY.display));
}
const m = JSON.parse(k.files[rk.MANIFEST]);
out.platform = await err(() => rk.openKit({ ...k.files, [rk.MANIFEST]: JSON.stringify({ ...m, platform: 'windows' }) }, KEY.display));
out.newer = await err(() => rk.openKit({ ...k.files, [rk.MANIFEST]: JSON.stringify({ ...m, kit_version: 2 }) }, KEY.display));
out.guide = await err(() => rk.openKit({ ...k.files, [rk.GUIDE]: k.files[rk.GUIDE] + 'x' }, KEY.display));
out.missing = await err(() => rk.openKit({ [rk.MANIFEST]: k.files[rk.MANIFEST] }, KEY.display));
const only = await rk.openKit({ [rk.ABK]: k.files[rk.ABK] }, KEY.display);
out.onlyNotes = only.notes.length;
console.log(JSON.stringify(out));""")
    for f in ("categories_included", "app_version", "created", "backup_id", "kdf_rounds", "categories_excluded"):
        assert r[f] == "changed", f
    assert r["platform"] == "platform" and r["newer"] == "newer" and r["guide"] == "changed" and r["missing"] == "missing"
    assert r["onlyNotes"] == 2


def test_d8_restore_plan_keeps_this_browsers_version_by_default():
    r = _node("""
const b = wb.collect({ 'abhify.a': '1', 'abhify.b': 'kit', 'abhify.c': 'same', abhify_token: 'x' },
  { messages: [{ id: 1, t: 'same' }, { id: 2, t: 'kit' }, { id: 3, t: 'new' }], memories: [{ id: 'm', t: 'kit' }] }, 1);
const cur = { local: { 'abhify.b': 'browser', 'abhify.c': 'same' }, idb: { messages: [{ id: 1, t: 'same' }, { id: 2, t: 'browser' }], memories: [{ id: 'm', t: 'browser' }] } };
const p = wb.plan(b, cur);
const keep = wb.choose(b, p);
const use = wb.choose(b, p, { settings: true, memories: true });
console.log(JSON.stringify({ p: { s: [p.settings.add, p.settings.same, p.settings.differ], m: [p.messages.add.length, p.messages.same, p.messages.differ.length] },
  keep: [Object.keys(keep.local), keep.rows.messages.map((x) => x.id), keep.rows.memories.length, keep.kept, keep.same],
  use: [use.local, use.rows.messages.map((x) => x.id), use.rows.memories.map((x) => x.t)] }));""")
    assert r["p"]["s"] == [["abhify.a"], 1, ["abhify.b"]] and r["p"]["m"] == [1, 1, 1]
    assert r["keep"][0] == ["abhify.a"] and r["keep"][1] == [3] and r["keep"][2] == 0
    assert r["keep"][3] == {"settings": 1, "messages": 1, "memories": 1} and r["keep"][4]["messages"] == 1
    assert r["use"][0] == {"abhify.a": "1", "abhify.b": "kit"} and r["use"][1] == [3] and r["use"][2] == ["kit"]


def test_req8_saved_items_are_put_back_when_one_fails():
    r = _node("""
const data = { 'abhify.x': 'old' }; let n = 0;
const storage = { getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { if (++n === 3) throw new Error('QuotaExceeded'); data[k] = v; }, removeItem: (k) => { delete data[k]; } };
const e = await err(async () => wb.applySettings({ 'abhify.x': 'new', 'abhify.y': 'new', 'abhify.z': 'new' }, storage));
console.log(JSON.stringify({ e, data }));""")
    assert "nothing was changed" in r["e"] and r["data"] == {"abhify.x": "old"}


def test_req8_restore_order_safety_backup_then_one_transaction_then_settings():
    src = (ROOT / "frontend" / "web-backup.js").read_text(encoding="utf-8")
    imp = src.split("export async function importBackup")[1].split("\n}\n")[0]
    assert imp.index("plan(") < imp.index("await exportBackup(") < imp.index("await writeIdbAtomic(") < imp.index("applySettings(")
    atomic = src.split("async function writeIdbAtomic")[1].split("\n}\n")[0]
    assert "d.transaction(present, 'readwrite')" in atomic and atomic.count("d.transaction(") == 1
    assert "t.onerror = () => reject(" in atomic and "t.onabort = () => reject(" in atomic
    assert "async function writeIdb(" not in src                       # the old per-store writer is gone
    kit = (ROOT / "frontend" / "recovery-kit.js").read_text(encoding="utf-8")
    assert "pass: opened.kdf" in kit.split("export async function restoreKit")[1]   # the safety backup uses the same key


def test_new_backups_need_10_characters_and_older_ones_still_open():
    r = _node("""
const obj = wb.collect({ 'abhify.a': '1' }, {}, 1);
const short = await err(() => wb.encrypt(obj, 'ninechars'));
const old = await wb.encrypt(obj, 'ninechars', { min: 1 });              // as a file made before 10.4 with 9 characters
const back = await wb.decrypt(old, 'ninechars');
console.log(JSON.stringify({ min: wb.MIN_PASS, short, opens: back.local['abhify.a'] }));""")
    assert r["min"] == 10 and "at least 10" in r["short"] and r["opens"] == "1"


def test_req6_the_kit_code_makes_no_network_request_and_never_logs():
    for name in ("recovery-kit.js", "web-backup.js"):
        src = (ROOT / "frontend" / name).read_text(encoding="utf-8")
        for bad in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "console.log", "console.info", "console.warn"):
            assert bad not in src, (name, bad)


def test_chosen_files_are_copied_before_the_file_input_is_cleared():
    # Clearing the input empties its live FileList in Chrome: the kit's files must be copied first.
    src = (ROOT / "frontend" / "recovery-kit-ui.js").read_text(encoding="utf-8")
    line = next(l for l in src.splitlines() if "e.target.id === 'rkFiles'" in l)
    assert line.index("[...(e.target.files") < line.index("e.target.value = ''")


def test_the_kits_key_id_is_remembered_after_its_own_restore():
    # Found by the Sandbox kit run: the kit's saved data predates its Key ID, so the restore remembers it (sealed manifest).
    body = (ROOT / "frontend" / "recovery-kit.js").read_text(encoding="utf-8").split("export async function restoreKit")[1].split("\n}\n")[0]
    assert "opened.inner?.key_id" in body and "remember({ ...remembered(), keyId" in body
    assert body.index("await wb.importBackup") < body.index("remember(")
