"""10.4.0-dev.3: the Personal Recovery Kit on Windows (docs/ABHIFY_PERSONAL_RECOVERY_KIT_DESIGN.md).

Synthetic data only, in each test's own temporary data root and temporary "USB drive" folder. TEST-ONLY keys come from
fixed bytes (tests/data/recovery_kit_cases.json) or from new_key() inside the test; no real key is generated for or
shown to anyone. One named test per owner security requirement (§13): test_req1_... to test_req8_...."""
import inspect
import json
import logging
import os
import shutil
import sqlite3
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backup_crypto as bc
import local_file_service as lfs
import recovery_kit as rk
import vault_crypto

CASES = json.loads((Path(__file__).parent / "data" / "recovery_kit_cases.json").read_text(encoding="utf-8"))
KEY = CASES["keys"][0]                       # test-only, from fixed bytes
OTHER = CASES["keys"][1]
PASSPHRASE = "fake test passphrase 2026"     # 25 characters


def _forms(k: dict) -> list[str]:
    c = k["canonical"]
    return [c, k["display"], c.lower(), k["display"].lower(), " ".join(k["display"].split("-"))]


def _seed():
    import memory_service as mem
    cid = mem.ensure_conversation(None, "Fake chat about tide pools")
    mem.add_message(cid, "user", "Fake question about starfish")
    mem.add_message(cid, "assistant", "Fake answer about starfish")
    mem.add_memory("Fake memory: likes tide pools")
    (lfs.data_dir() / "documents").mkdir(parents=True, exist_ok=True)
    (lfs.data_dir() / "documents" / "fake-notes.txt").write_text("fake document text", encoding="utf-8")
    (lfs.data_dir() / "chroma").mkdir(parents=True, exist_ok=True)
    (lfs.data_dir() / "chroma" / "fake-index.bin").write_bytes(b"fake vectors")
    return cid


def _counts() -> dict:
    con = sqlite3.connect(lfs.db_path())
    try:
        return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("conversations", "messages", "memories")}
    finally:
        con.close()


@pytest.fixture
def usb(tmp_path):
    d = tmp_path / "usb-drive"
    d.mkdir()
    return d


def _kit(usb, kind="recovery-key", secret=None, **kw) -> Path:
    import database as db
    r = rk.create(str(usb), kind, secret if secret is not None else KEY["display"], db.SCHEMA_VERSION, **kw)
    return Path(r["folder"])


def _decrypted_zip(kit: Path, secret: str, tmp_path: Path) -> zipfile.ZipFile:
    out = tmp_path / "check.zip"
    with open(kit / rk.ABK, "rb") as s, open(out, "wb") as d:
        bc.decrypt_stream(s, secret, d)
    return zipfile.ZipFile(out)


# --------------------------------------------------------------------------- creation
def test_kit_has_exactly_four_files_and_the_manifest_matches_them(migrated, usb):
    _seed()
    kit = _kit(usb)
    assert kit.name.startswith("AbhifyAI_Personal_Recovery_windows_")
    assert sorted(p.name for p in kit.iterdir()) == sorted([rk.ABK, rk.MANIFEST, rk.GUIDE, rk.REPORT])
    assert not list(usb.glob("*.part"))
    m = json.loads((kit / rk.MANIFEST).read_text(encoding="utf-8"))
    for f in CASES["manifest_required_fields"]:
        assert f in m, f
    for f in CASES["manifest_forbidden_fields"]:
        assert f not in m, f
    assert m["platform"] == "windows" and m["key_id"] == KEY["key_id"] and m["secret"] == "recovery-key"
    assert m["kdf"] == "PBKDF2-HMAC-SHA256" and m["kdf_rounds"] == 600_000 and m["cipher"] == "AES-256-GCM"
    for f in m["files"]:
        assert (kit / f["name"]).stat().st_size == f["bytes"] and rk._sha256(kit / f["name"]) == f["sha256"]
    assert bc.read_header(kit / rk.ABK)["rounds"] == m["kdf_rounds"]
    report = (kit / rk.REPORT).read_text(encoding="utf-8")
    assert "Database integrity check after decryption: ok" in report and "matches the copy sealed" in report


def test_guide_has_every_section_and_no_secret_or_personal_content(migrated, usb):
    _seed()
    kit = _kit(usb)
    guide = (kit / rk.GUIDE).read_text(encoding="utf-8")
    low = guide.lower()
    for s in CASES["guide_must_contain"]:
        assert s.lower() in low, s
    assert KEY["key_id"] in guide
    for form in _forms(KEY):
        assert form not in guide
    for personal in ("tide pools", "starfish", "fake-notes"):
        assert personal not in low


def test_two_kits_in_the_same_minute_never_overwrite_and_differ(migrated, usb):
    _seed()
    a, b = _kit(usb), _kit(usb)
    assert a != b and a.exists() and b.exists()
    assert rk._sha256(a / rk.ABK) != rk._sha256(b / rk.ABK)           # a new salt and nonce every time
    ma, mb = (json.loads((k / rk.MANIFEST).read_text(encoding="utf-8")) for k in (a, b))
    assert ma["backup_id"] != mb["backup_id"]


def test_search_index_pairings_and_provider_keys_are_not_in_the_kit(migrated, usb, tmp_path):
    _seed()
    lfs.update_settings(companion={"enabled": True, "token_sha256": "a" * 64, "lan_access": True})
    with sqlite3.connect(lfs.db_path()) as con:
        con.execute("INSERT INTO members (name, role, token_sha256, origin) VALUES ('Fake phone', 'member', ?, 'invitation')",
                    ("b" * 64,))
    secrets_dir = lfs.root() / "secrets"
    secrets_dir.mkdir(exist_ok=True)
    (secrets_dir / "provider_keys.json").write_text('{"fake": "sk-FAKE-PROVIDER-KEY"}', encoding="utf-8")
    kit = _kit(usb)
    z = _decrypted_zip(kit, KEY["canonical"], tmp_path)
    names = z.namelist()
    assert not [n for n in names if n.startswith("data/chroma")]
    assert not [n for n in names if "secrets" in n]
    s = json.loads(z.read("config/settings.json"))
    assert s["companion"]["token_sha256"] is None and s["companion"]["enabled"] is False
    raw_db = z.read("data/abhify.db")
    assert b"a" * 64 not in raw_db and b"b" * 64 not in raw_db and b"sk-FAKE" not in raw_db
    assert "data/documents/fake-notes.txt" in names
    assert json.loads(z.read("backup-manifest.json"))["recovery_kit"]["backup_id"].startswith("rk-")
    # the live data was not touched
    assert lfs.load_settings()["companion"]["token_sha256"] == "a" * 64
    with sqlite3.connect(lfs.db_path()) as con:
        assert con.execute("SELECT token_sha256 FROM members").fetchone()[0] == "b" * 64


def test_ordinary_backups_are_unchanged(migrated, tmp_path):
    _seed()
    plain = lfs.create_backup("manual", dest_dir=tmp_path / "b", schema_version=1)
    with zipfile.ZipFile(plain) as z:
        assert any(n.startswith("data/chroma/") for n in z.namelist())
        assert "recovery_kit" not in json.loads(z.read("backup-manifest.json"))
    assert bc.MIN_PASSPHRASE == 10


@pytest.mark.parametrize("bad", ["", "relative\\folder", "Z:\\does-not-exist-abhify"])
def test_destination_must_be_an_existing_absolute_folder(migrated, bad):
    with pytest.raises(rk.KitError) as e:
        rk.check_destination(bad)
    assert e.value.code == "destination"


def test_destination_cannot_be_the_apps_data_or_windows(migrated):
    for p in (lfs.root(), lfs.data_dir(), Path(os.environ.get("SystemRoot", "C:\\Windows"))):
        if p.exists():
            with pytest.raises(rk.KitError):
                rk.check_destination(str(p))


def test_browse_lists_folders_only(migrated, usb):
    (usb / "Folder A").mkdir()
    (usb / "file.txt").write_text("x", encoding="utf-8")
    r = rk.browse(str(usb))
    assert r["folders"] == ["Folder A"] and r["allowed"] is True


def test_drives_are_listed_with_their_type():
    for d in rk.list_drives():
        assert d["type"] in ("removable", "fixed", "network", "ram") and d["path"].endswith(":\\")


# --------------------------------------------------------------------------- keys
def test_req1_recovery_key_comes_from_the_os_secure_random_source(monkeypatch):
    assert inspect.signature(vault_crypto.new_recovery_key).parameters["rnd"].default is os.urandom
    calls = []
    real = vault_crypto.new_recovery_key
    monkeypatch.setattr(vault_crypto, "new_recovery_key", lambda *a, **k: calls.append((a, k)) or real())
    r = rk.new_key()
    assert calls == [((), {})]                                       # the kit never passes its own random source
    assert len(r["key"]) == 44 and r["key_id"] == rk.key_id(vault_crypto.normalize_recovery_key(r["key"]))


def test_req2_key_has_160_random_bits():
    keys = {vault_crypto.new_recovery_key() for _ in range(200)}
    assert len(keys) == 200
    for k in list(keys)[:20]:
        assert len(k) == 36 and len(vault_crypto._b32c_decode(k[:32], 20)) == 20     # 32 x 5 bits = 160 bits


def test_req3_typo_check_only_catches_typos_and_is_derived_from_the_key():
    c = KEY["canonical"]
    for typed in KEY["typed_forms"]:
        assert rk.secret_from("recovery-key", typed) == (c, KEY["key_id"])
    bad = c[:9] + ("1" if c[9] != "1" else "2") + c[10:]
    with pytest.raises(rk.KitError) as e:
        rk.secret_from("recovery-key", bad)
    assert e.value.code == "key-typo"
    with pytest.raises(rk.KitError):
        rk.secret_from("recovery-key", c[:35])
    import hashlib
    raw = vault_crypto._b32c_decode(c[:32], 20)
    assert vault_crypto.b32c(hashlib.sha256(raw).digest()[:3], 4) == c[32:]   # computed from the key: no new information


def test_key_id_vectors_and_no_key_id_for_a_passphrase():
    for k in CASES["keys"]:
        assert rk.key_id(k["canonical"]) == k["key_id"]
    assert rk.secret_from("passphrase", PASSPHRASE) == (PASSPHRASE, None)


def test_passphrase_kit_needs_12_characters_and_stores_no_key_id(migrated, usb):
    with pytest.raises(rk.KitError) as e:
        _kit(usb, "passphrase", "elevenchars")
    assert e.value.code == "key-short" and not list(usb.iterdir())
    kit = _kit(usb, "passphrase", PASSPHRASE)
    m = json.loads((kit / rk.MANIFEST).read_text(encoding="utf-8"))
    assert m["secret"] == "passphrase" and "key_id" not in m
    assert "Key ID of the Recovery Key" not in (kit / rk.GUIDE).read_text(encoding="utf-8")
    assert "key_id" not in rk.remembered()


def test_a_different_key_never_silently_replaces_the_remembered_one(migrated, usb):
    _kit(usb)
    assert rk.remembered()["key_id"] == KEY["key_id"]
    with pytest.raises(rk.KitError) as e:
        _kit(usb, secret=OTHER["display"])
    assert e.value.code == "key-change" and rk.remembered()["key_id"] == KEY["key_id"]
    _kit(usb, secret=OTHER["display"], replace_key=True)
    assert rk.remembered()["key_id"] == OTHER["key_id"]
    stored = json.dumps(rk.remembered())
    assert set(rk.remembered()) == {"key_id", "last"}
    for form in _forms(KEY) + _forms(OTHER):
        assert form not in stored


def test_wrong_other_typo_and_empty_keys_are_refused(migrated, usb):
    import database as db
    _seed()
    kit = _kit(usb)
    cases = [(OTHER["display"], "key-other"), (KEY["canonical"][:-1] + "Z", "key-typo"), ("", "key-typo")]
    for secret, code in cases:
        with pytest.raises(rk.KitError) as e:
            rk.preview(str(kit), None, secret, db.SCHEMA_VERSION)
        assert e.value.code == code, secret
    # a correct-looking key whose Key ID is unknown (no manifest): the encryption itself refuses it
    (kit / rk.MANIFEST).unlink()
    with pytest.raises(rk.KitError) as e:
        rk.preview(str(kit), None, OTHER["display"], db.SCHEMA_VERSION)
    assert e.value.code == "key-wrong"
    assert not list(lfs.cache_dir().glob(f"{bc.PREVIEW_PREFIX}*"))


# --------------------------------------------------------------------------- tampering (§13 #5)
def _flip(p: Path, at: int):
    b = bytearray(p.read_bytes())
    b[at] ^= 0x01
    p.write_bytes(bytes(b))


def _refresh_hash(kit: Path):
    """An attacker who also rewrites the manifest's hash: the encryption and the sealed manifest must still catch it."""
    m = json.loads((kit / rk.MANIFEST).read_text(encoding="utf-8"))
    for f in m["files"]:
        f.update(rk._file_entry(kit / f["name"]))
    (kit / rk.MANIFEST).write_text(json.dumps(m), encoding="utf-8")


@pytest.mark.parametrize("how", ["header", "first-chunk", "last-byte", "truncate", "append"])
@pytest.mark.parametrize("rehash", [False, True])
def test_req5_any_change_to_the_backup_is_detected_and_nothing_is_restored(migrated, usb, how, rehash):
    import database as db
    _seed()
    kit = _kit(usb)
    abk = kit / rk.ABK
    size = abk.stat().st_size
    if how == "header":
        _flip(abk, len(bc.MAGIC) + 20)
    elif how == "first-chunk":
        _flip(abk, size // 2)
    elif how == "last-byte":
        _flip(abk, size - 1)
    elif how == "truncate":
        abk.write_bytes(abk.read_bytes()[:-40])
    else:
        abk.write_bytes(abk.read_bytes() + b"extra")
    if rehash:
        _refresh_hash(kit)
    with pytest.raises(rk.KitError) as e:
        rk.preview(str(kit), None, KEY["display"], db.SCHEMA_VERSION)
    assert e.value.code in ("changed", "key-wrong")
    assert not (lfs.cache_dir() / "restore-pending.json").exists()
    assert not list(lfs.cache_dir().glob(f"{bc.PREVIEW_PREFIX}*"))
    v = rk.verify(str(kit)) if not rehash else None
    if v is not None:
        assert v["ok"] is False


@pytest.mark.parametrize("field,value", [("categories_included", ["Memories"]), ("app_version", "99.0.0"),
                                         ("created", "2020-01-01T00:00:00+00:00"), ("backup_id", "rk-0000000000000000"),
                                         ("kdf_rounds", 100000), ("secret", "passphrase"),
                                         ("categories_excluded", []), ("data_schema", 1)])
def test_req5_an_edited_manifest_is_detected(migrated, usb, field, value):
    import database as db
    _seed()
    kit = _kit(usb)
    m = json.loads((kit / rk.MANIFEST).read_text(encoding="utf-8"))
    m[field] = value
    (kit / rk.MANIFEST).write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(rk.KitError) as e:
        rk.preview(str(kit), "recovery-key", KEY["display"], db.SCHEMA_VERSION)
    assert e.value.code in ("changed", "key-wrong", "key-short")
    with pytest.raises(rk.KitError):
        rk.verify(str(kit), "recovery-key", KEY["display"], db.SCHEMA_VERSION)


def test_req5_a_changed_guide_is_reported(migrated, usb):
    import database as db
    kit = _kit(usb)
    with open(kit / rk.GUIDE, "a", encoding="utf-8") as f:
        f.write("changed")
    v = rk.verify(str(kit))
    assert v["ok"] is False and {"name": rk.GUIDE, "status": "changed"} in v["files"]
    with pytest.raises(rk.KitError) as e:
        rk.preview(str(kit), None, KEY["display"], db.SCHEMA_VERSION)
    assert e.value.code == "changed"


def test_a_backup_swapped_in_from_another_kit_is_detected(migrated, usb):
    import database as db
    _seed()
    a, b = _kit(usb), _kit(usb)
    shutil.copyfile(b / rk.ABK, a / rk.ABK)
    _refresh_hash(a)
    with pytest.raises(rk.KitError) as e:
        rk.preview(str(a), None, KEY["display"], db.SCHEMA_VERSION)
    assert e.value.code == "changed"


# --------------------------------------------------------------------------- missing files, compatibility
def test_missing_files(migrated, usb):
    import database as db
    _seed()
    kit = _kit(usb)
    for name in (rk.GUIDE, rk.REPORT):
        (kit / name).unlink()
    (kit / rk.MANIFEST).unlink()
    p = rk.preview(str(kit), None, KEY["display"], db.SCHEMA_VERSION)        # only the .abk: still restores, with notes
    assert p["notes"] and p["counts"]["conversations"] == 1
    rk.cancel(p["token"])
    other = _kit(usb)
    (other / rk.ABK).unlink()
    with pytest.raises(rk.KitError) as e:
        rk.preview(str(other), None, KEY["display"], db.SCHEMA_VERSION)
    assert e.value.code == "missing"


def test_a_kit_for_another_platform_or_newer_version_is_refused(migrated, usb):
    import database as db
    kit = _kit(usb)
    m = json.loads((kit / rk.MANIFEST).read_text(encoding="utf-8"))
    for field, value, code in (("platform", "android", "platform"), ("kit_version", 2, "newer"),
                               ("data_schema", db.SCHEMA_VERSION + 1, "newer")):
        (kit / rk.MANIFEST).write_text(json.dumps({**m, field: value}), encoding="utf-8")
        with pytest.raises(rk.KitError) as e:
            rk.preview(str(kit), None, KEY["display"], db.SCHEMA_VERSION)
        assert e.value.code == code


def test_an_unfinished_part_folder_is_never_offered_as_a_kit(migrated, usb):
    (usb / "AbhifyAI_Personal_Recovery_windows_2026-12-30_1200.part").mkdir()
    with pytest.raises(rk.KitError):
        rk.info(str(usb / "AbhifyAI_Personal_Recovery_windows_2026-12-30_1200.part"))


def test_an_ordinary_encrypted_backup_still_previews_through_the_kit_screen(migrated, tmp_path):
    import database as db
    _seed()
    r = bc.create("fake ordinary passphrase", "manual", db.SCHEMA_VERSION, dest_dir=tmp_path / "ord")
    p = rk.preview(str(tmp_path / "ord" / r["file"]), "passphrase", "fake ordinary passphrase", db.SCHEMA_VERSION)
    assert p["kit"] is False and p["counts"]["messages"] == 2
    rk.cancel(p["token"])


# --------------------------------------------------------------------------- interruptions (§13 #7)
@pytest.mark.parametrize("stage", ["backup", "seal", "verify", "report"])
def test_req7_nothing_is_reported_or_left_behind_unless_verified(migrated, usb, monkeypatch, stage):
    _seed()

    def boom(*a, **k):
        raise rk.KitError("simulated failure", "changed")
    target = {"backup": (lfs, "create_backup"), "seal": (bc, "seal"), "verify": (rk, "_open_and_compare"),
              "report": (rk, "report_text")}[stage]
    monkeypatch.setattr(*target, boom)
    with pytest.raises(rk.KitError):
        _kit(usb)
    assert list(usb.iterdir()) == []                                    # no kit, no .part, no plain zip
    assert "last" not in rk.remembered()
    assert not list(lfs.cache_dir().glob("recovery-kit-check-*"))


def test_req7_a_kit_damaged_on_the_way_to_the_drive_is_not_reported(migrated, usb, monkeypatch):
    _seed()
    real = bc.seal

    def seal_then_damage(plain, out, meta, passphrase="", windows_key=None):
        sha = real(plain, out, meta, passphrase=passphrase, windows_key=windows_key)
        _flip(out, out.stat().st_size // 2)                              # as a bad USB stick would
        return sha
    monkeypatch.setattr(bc, "seal", seal_then_damage)
    with pytest.raises(rk.KitError):
        _kit(usb)
    assert list(usb.iterdir()) == []


# --------------------------------------------------------------------------- restore
def _restore_into_fresh_root(kit: Path, tmp_path, monkeypatch, secret: str, name: str = "NewPC"):
    """As after a Windows reinstall: a brand-new data root, no secrets/ folder, no DPAPI keys from the old install."""
    import database as db
    new_root = tmp_path / name / "AbhifyAI"
    monkeypatch.setenv("ABHIFY_DATA_DIR", str(new_root))
    lfs.reset_cache()
    lfs.ensure_layout()
    db.migrate()
    assert not (new_root / "secrets").exists()
    p = rk.preview(str(kit), None, secret, db.SCHEMA_VERSION)
    r = rk.restore(p["token"], True, db.SCHEMA_VERSION)
    assert r["restart_required"]
    return p, lfs.apply_pending_restore()


def test_req4_restore_after_reinstall_without_windows_account_keys(migrated, usb, tmp_path, monkeypatch):
    _seed()
    before = _counts()
    kit = _kit(usb)
    kit_hash = {n.name: rk._sha256(n) for n in kit.iterdir()}
    import safety_copy

    def no_dpapi(*a, **k):                                               # B2: the new PC's account key isn't usable
        raise safety_copy.SafetyCopyError("no account key")
    monkeypatch.setattr(safety_copy, "create_full", no_dpapi)
    p, applied = _restore_into_fresh_root(kit, tmp_path, monkeypatch, KEY["display"])
    assert applied["applied"] is True and applied["safety_copy"] is None
    assert "no data yet" in applied["safety_copy_note"]
    assert _counts() == before == {k: p["counts"][k] for k in before}
    assert (lfs.data_dir() / "documents" / "fake-notes.txt").read_text(encoding="utf-8") == "fake document text"
    assert not (lfs.data_dir() / "chroma" / "fake-index.bin").exists()
    assert (lfs.cache_dir() / "recovery-kit-reindex.json").exists()
    assert lfs.load_settings()["companion"]["token_sha256"] is None
    assert rk.remembered()["key_id"] == KEY["key_id"]                     # the kit's Key ID survives its own restore
    assert {n.name: rk._sha256(n) for n in kit.iterdir()} == kit_hash        # the kit is never changed by a restore


def test_req4_restore_with_a_safety_copy_on_a_pc_that_has_data(migrated, usb, tmp_path, monkeypatch):
    import database as db
    _seed()
    kit = _kit(usb)
    import memory_service as mem
    mem.add_memory("Fake memory added after the kit")
    p = rk.preview(str(kit), None, KEY["display"], db.SCHEMA_VERSION)
    rk.restore(p["token"], True, db.SCHEMA_VERSION)
    applied = lfs.apply_pending_restore()
    assert applied["applied"] and applied["safety_copy"].endswith(".abz")
    assert _counts()["memories"] == 1


def test_req8_a_failed_safety_copy_on_a_pc_with_data_restores_nothing(migrated, usb, monkeypatch):
    import database as db
    import safety_copy
    _seed()
    kit = _kit(usb)
    import memory_service as mem
    mem.add_memory("Fake memory that must survive")
    before = _counts()
    monkeypatch.setattr(safety_copy, "create_full", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    p = rk.preview(str(kit), None, KEY["display"], db.SCHEMA_VERSION)
    rk.restore(p["token"], True, db.SCHEMA_VERSION)
    applied = lfs.apply_pending_restore()
    assert applied["applied"] is False and _counts() == before


def test_req8_a_failure_while_moving_puts_everything_back(migrated, usb, monkeypatch):
    import database as db
    _seed()
    kit = _kit(usb)
    import memory_service as mem
    mem.add_memory("Fake memory that must survive")
    before = _counts()
    p = rk.preview(str(kit), None, KEY["display"], db.SCHEMA_VERSION)
    rk.restore(p["token"], True, db.SCHEMA_VERSION)
    real_move, n = shutil.move, {"i": 0}

    def flaky(src, dst, *a, **k):
        n["i"] += 1
        if "restore-staging" in str(src) and n["i"] > 6:
            raise OSError("simulated failure mid-restore")
        return real_move(src, dst, *a, **k)
    monkeypatch.setattr(lfs.shutil, "move", flaky)
    with pytest.raises(OSError):
        lfs.apply_pending_restore()
    monkeypatch.setattr(lfs.shutil, "move", real_move)
    assert _counts() == before


def test_restore_needs_confirmation_and_a_live_token(migrated, usb):
    import database as db
    _seed()
    kit = _kit(usb)
    p = rk.preview(str(kit), None, KEY["display"], db.SCHEMA_VERSION)
    with pytest.raises(rk.KitError) as e:
        rk.restore(p["token"], False, db.SCHEMA_VERSION)
    assert e.value.code == "confirm" and not (lfs.cache_dir() / "restore-pending.json").exists()
    assert rk.cancel(p["token"]) is True
    assert not list(lfs.cache_dir().glob(f"{bc.PREVIEW_PREFIX}*"))         # R6: deleted at once on cancel
    with pytest.raises(rk.KitError) as e:
        rk.restore(p["token"], True, db.SCHEMA_VERSION)
    assert e.value.code == "expired"


def test_stale_previews_are_removed_at_start(migrated):
    stale = lfs.cache_dir() / f"{bc.PREVIEW_PREFIX}abc.zip"
    stale.write_bytes(b"plain")
    other = lfs.cache_dir() / "something-else.zip"
    other.write_bytes(b"x")
    assert bc.cleanup_stale_previews() == 1 and not stale.exists() and other.exists()


def test_first_start_state_is_checked_by_content(migrated):
    assert lfs.is_first_start_state() is True
    _seed()
    assert lfs.is_first_start_state() is False


def test_b2_never_skips_the_safety_copy_for_an_ordinary_backup(migrated, tmp_path, monkeypatch):
    import database as db
    import safety_copy
    r = bc.create("fake ordinary passphrase", "manual", db.SCHEMA_VERSION, dest_dir=tmp_path / "ord")
    p = bc.preview(tmp_path / "ord" / r["file"], "fake ordinary passphrase", db.SCHEMA_VERSION)
    lfs.stage_restore(Path(bc.take_preview(p["token"])["zip"]), db.SCHEMA_VERSION)
    monkeypatch.setattr(safety_copy, "create_full", lambda *a, **k: (_ for _ in ()).throw(OSError("no key")))
    assert lfs.apply_pending_restore()["applied"] is False


def test_reindex_after_a_kit_restore_runs_once(migrated):
    marker = lfs.cache_dir() / "recovery-kit-reindex.json"
    marker.write_text("{}", encoding="utf-8")
    calls = []
    assert rk.reindex_after_restore(lambda: calls.append(1))["status"] == "done" and calls == [1]
    assert not marker.exists()
    marker.write_text("{}", encoding="utf-8")
    assert rk.reindex_after_restore(lambda: (_ for _ in ()).throw(RuntimeError("no model")))["status"] == "later"
    assert not marker.exists()


# --------------------------------------------------------------------------- the API, and secrets (§13 #6)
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


def test_req6_the_key_never_appears_in_logs_files_responses_or_errors(client, usb, tmp_path, caplog, monkeypatch):
    import socket
    import urllib.request
    outbound = []
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: outbound.append(a) or (_ for _ in ()).throw(OSError("blocked")))
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: outbound.append(a) or (_ for _ in ()).throw(OSError("blocked")))
    caplog.set_level(logging.DEBUG)
    _seed()
    bodies = []

    def post(path, body):
        r = client.post(path, json=body)
        bodies.append(r.text)
        return r
    r = post("/recovery-kit/create", {"dest": str(usb), "kind": "recovery-key", "secret": KEY["display"]})
    assert r.status_code == 200, r.text
    kit = r.json()["folder"]
    assert r.headers["cache-control"] == "no-store"
    assert post("/recovery-kit/verify", {"path": kit, "secret": KEY["display"]}).json()["decrypted"] is True
    assert post("/recovery-kit/info", {"path": kit}).json()["key_id"] == KEY["key_id"]
    assert post("/recovery-kit/guide", {"path": kit}).status_code == 200
    bad = post("/recovery-kit/preview", {"path": kit, "secret": KEY["canonical"][:-1] + "Z"})
    assert bad.status_code == 400 and bad.json()["code"] == "key-typo"
    other = post("/recovery-kit/preview", {"path": kit, "secret": OTHER["display"]})
    assert other.json()["code"] == "key-other"
    pv = post("/recovery-kit/preview", {"path": kit, "secret": KEY["display"]})
    assert pv.status_code == 200 and pv.json()["counts"]["messages"] == 2
    assert post("/recovery-kit/cancel", {"token": pv.json()["token"]}).json()["cancelled"] is True
    passkit = post("/recovery-kit/create", {"dest": str(usb), "kind": "passphrase", "secret": PASSPHRASE}).json()["folder"]
    post("/recovery-kit/verify", {"path": passkit, "secret": "a wrong fake passphrase"})
    texts = list(bodies) + [rec.getMessage() for rec in caplog.records]
    for folder in (Path(kit), Path(passkit)):
        for f in folder.iterdir():
            texts.append(f.read_bytes().decode("latin-1"))
    for f in (lfs.root() / "logs").rglob("*") if (lfs.root() / "logs").exists() else []:
        if f.is_file():
            texts.append(f.read_bytes().decode("latin-1"))
    texts.append((lfs.config_dir() / "settings.json").read_text(encoding="utf-8"))
    blob = "\n".join(texts)
    for form in _forms(KEY) + [PASSPHRASE, "a wrong fake passphrase"]:
        assert form not in blob, form
    assert outbound == []


def test_new_key_route_gives_a_fresh_key_and_is_not_cached(client):
    a = client.post("/recovery-kit/new-key")
    b = client.post("/recovery-kit/new-key")
    assert a.headers["cache-control"] == "no-store"
    assert a.json()["key"] != b.json()["key"]
    vault_crypto.normalize_recovery_key(a.json()["key"])


def test_routes_are_local_only():
    import main
    paths = {r.path: r for r in main.app.routes if getattr(r, "path", "").startswith("/recovery-kit/")}
    assert {"/recovery-kit/create", "/recovery-kit/preview", "/recovery-kit/restore", "/recovery-kit/new-key",
            "/recovery-kit/verify", "/recovery-kit/info", "/recovery-kit/guide", "/recovery-kit/browse",
            "/recovery-kit/cancel", "/recovery-kit/status"} <= set(paths)
    for p, r in paths.items():
        assert any(getattr(d.call, "__name__", "") == "local_only" for d in r.dependant.dependencies), p


def test_full_restore_through_the_api(client, usb):
    _seed()
    kit = client.post("/recovery-kit/create",
                      json={"dest": str(usb), "kind": "recovery-key", "secret": KEY["display"]}).json()["folder"]
    pv = client.post("/recovery-kit/preview", json={"path": kit, "secret": KEY["display"]}).json()
    assert client.post("/recovery-kit/restore", json={"token": pv["token"]}).json()["code"] == "confirm"
    r = client.post("/recovery-kit/restore", json={"token": pv["token"], "confirm": True}).json()
    assert r["restart_required"] and (lfs.cache_dir() / "restore-pending.json").exists()
    st = client.get("/recovery-kit/status").json()
    assert st["key_id"] == KEY["key_id"] and st["last"]["folder"] == kit and st["min_passphrase"] == 12
