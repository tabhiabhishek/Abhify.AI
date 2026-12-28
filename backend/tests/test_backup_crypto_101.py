"""10.1 (owner-approved): Windows backups are encrypted by default (.abz), verified before success, never overwrite a file,
never fall back to plain text, and restore only after a preview. Plain .zip backups of earlier versions still restore.
Fake data only; every test uses its own temporary data folder."""
import io
import json
import struct
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backup_crypto as bc

PASS = "correct horse battery"


@pytest.fixture
def client(migrated, monkeypatch):
    import main
    import system_service as system

    async def no_ollama():
        return {"reachable": False, "url": "x", "version": None, "models": []}
    monkeypatch.setattr(system, "ollama_status", no_ollama)
    monkeypatch.setattr(system, "internet_available", lambda: False)
    monkeypatch.setattr(bc, "ROUNDS", bc.MIN_ROUNDS)            # the bounds' lowest value keeps the tests quick
    with TestClient(main.app) as c:
        yield c


def _seed():
    import memory_service as mem
    cid = mem.ensure_conversation(None, "Fake chat about Rust lifetimes")
    mem.add_message(cid, "user", "Explain borrowing (fake test text)")
    mem.add_message(cid, "assistant", "A fake answer.")
    mem.add_memory("I am learning Rust (fake test memory)") if hasattr(mem, "add_memory") else None
    return cid


# --------------------------------------------------------------------------- the format
def test_round_trip_and_header_has_no_content(tmp_path):
    plain = tmp_path / "p.bin"
    plain.write_bytes(b"secret-fake-content " * 300_000)            # about 6 MB: more than one chunk
    enc = tmp_path / "x.abz"
    with open(plain, "rb") as s, open(enc, "wb") as d:
        sha = bc.encrypt_stream(s, d, PASS, {"app_version": "t", "created": "now"}, rounds=bc.MIN_ROUNDS)
    raw = enc.read_bytes()
    assert b"secret-fake-content" not in raw and raw.startswith(bc.MAGIC)
    h = bc.read_header(enc)
    assert h["format"] == bc.FORMAT and h["rounds"] == bc.MIN_ROUNDS and "secret" not in json.dumps(h)
    out = io.BytesIO()
    with open(enc, "rb") as f:
        _h, sha2 = bc.decrypt_stream(f, PASS, out)
    assert sha2 == sha and out.getvalue() == plain.read_bytes()


def _make(tmp_path, size=5 * 1024 * 1024) -> Path:
    src = io.BytesIO(bytes(range(256)) * (size // 256))
    enc = tmp_path / "x.abz"
    with open(enc, "wb") as d:
        bc.encrypt_stream(src, d, PASS, {}, rounds=bc.MIN_ROUNDS)
    return enc


def _decrypt(p: Path, pw=PASS):
    with open(p, "rb") as f:
        return bc.decrypt_stream(f, pw)


def test_wrong_passphrase_and_every_kind_of_tampering_are_refused(tmp_path):
    enc = _make(tmp_path)
    with pytest.raises(bc.BackupError) as e:
        _decrypt(enc, "wrong passphrase!")
    assert e.value.code == "passphrase"
    raw = enc.read_bytes()
    hlen = raw.index(b"\n", len(bc.MAGIC)) + 1
    # a flipped byte in the ciphertext
    bad = bytearray(raw); bad[hlen + 100] ^= 1
    (tmp_path / "flip.abz").write_bytes(bad)
    with pytest.raises(bc.BackupError):
        _decrypt(tmp_path / "flip.abz")
    # cut off after the first chunk (the second, last chunk is missing)
    n1 = struct.unpack(">I", raw[hlen:hlen + 4])[0]
    (tmp_path / "cut.abz").write_bytes(raw[:hlen + 4 + n1])
    with pytest.raises(bc.BackupError) as e:
        _decrypt(tmp_path / "cut.abz")
    assert e.value.code == "damaged"
    # extra data after the end
    (tmp_path / "extra.abz").write_bytes(raw + b"\x00\x00\x00\x10" + b"x" * 16)
    with pytest.raises(bc.BackupError):
        _decrypt(tmp_path / "extra.abz")
    # a changed header (rounds) can't be used with the same chunks
    h2 = raw[:hlen].replace(b'"label"', b'"labex"') if b'"label"' in raw[:hlen] else raw[:hlen].replace(b'"cipher"', b'"ciphex"')
    (tmp_path / "hdr.abz").write_bytes(h2 + raw[hlen:])
    with pytest.raises(bc.BackupError):
        _decrypt(tmp_path / "hdr.abz")
    # two chunks swapped
    c0 = raw[hlen:hlen + 4 + n1]
    rest = raw[hlen + 4 + n1:]
    (tmp_path / "swap.abz").write_bytes(raw[:hlen] + rest + c0)
    with pytest.raises(bc.BackupError):
        _decrypt(tmp_path / "swap.abz")


@pytest.mark.parametrize("rounds", [1000, 99_999, 5_000_001])
def test_round_count_outside_the_safe_range_is_refused_before_any_work(tmp_path, rounds):
    enc = _make(tmp_path, 1024)
    raw = enc.read_bytes()
    hlen = raw.index(b"\n", len(bc.MAGIC)) + 1
    h = json.loads(raw[len(bc.MAGIC):hlen]); h["rounds"] = rounds
    (tmp_path / "r.abz").write_bytes(bc.MAGIC + json.dumps(h).encode() + b"\n" + raw[hlen:])
    with pytest.raises(bc.BackupError) as e:
        bc.read_header(tmp_path / "r.abz")
    assert e.value.code == "damaged"


def test_newer_format_is_refused(tmp_path):
    p = tmp_path / "n.abz"
    p.write_bytes(bc.MAGIC + json.dumps({"format": bc.FORMAT, "v": 99, "rounds": bc.ROUNDS, "chunk": bc.CHUNK}).encode() + b"\n")
    with pytest.raises(bc.BackupError) as e:
        bc.read_header(p)
    assert e.value.code == "newer"


# --------------------------------------------------------------------------- the API
def test_backup_needs_a_passphrase_and_never_falls_back_to_plain_text(client):
    import local_file_service as lfs
    for body in (None, {}, {"passphrase": ""}, {"passphrase": "short"}, {"plaintext": True}):
        r = client.post("/backup", json=body) if body is not None else client.post("/backup")
        assert r.status_code == 400 and r.json()["code"] in ("passphrase", "plaintext")
    assert list(lfs.backups_dir().glob("abhify-backup-*")) == []                 # nothing was written


def test_encrypted_backup_is_verified_listed_and_never_overwrites(client):
    import local_file_service as lfs
    _seed()
    a = client.post("/backup", json={"passphrase": PASS}).json()
    b = client.post("/backup", json={"passphrase": PASS}).json()             # same second: a new name, not an overwrite
    assert a["encrypted"] and a["verified"] and a["file"].endswith(".abz") and a["file"] != b["file"]
    assert "sha256_plain" not in a and PASS not in json.dumps(a)
    raw = (lfs.backups_dir() / a["file"]).read_bytes()
    assert b"Rust" not in raw and b"borrowing" not in raw
    listed = {x["name"]: x for x in client.get("/backup").json()["backups"]}
    assert listed[a["file"]]["encrypted"] is True and listed[a["file"]]["kind"] == "backup"
    assert not list(lfs.backups_dir().glob("*.part"))


def test_plain_text_backup_only_with_both_flags(client):
    _seed()
    r = client.post("/backup", json={"plaintext": True, "confirm_plaintext": True})
    assert r.status_code == 200 and r.json()["encrypted"] is False and r.json()["file"].endswith(".zip")


def test_failed_verification_leaves_no_backup(client, monkeypatch):
    import local_file_service as lfs
    monkeypatch.setattr(bc, "verify", lambda *a, **k: (_ for _ in ()).throw(bc.BackupError("mismatch", "verify")))
    r = client.post("/backup", json={"passphrase": PASS})
    assert r.status_code == 400 and r.json()["code"] == "verify"
    assert [p.name for p in lfs.backups_dir().glob("abhify-backup-*")] == []


def test_export_is_encrypted_and_old_get_export_no_longer_makes_a_plain_zip(client):
    _seed()
    assert client.get("/backup/export").status_code == 410
    r = client.post("/backup/export", json={"passphrase": PASS})
    assert r.status_code == 200 and r.content.startswith(bc.MAGIC)


def test_restore_preview_changes_nothing_then_restore_with_token(client):
    import local_file_service as lfs
    import memory_service as mem
    cid = _seed()
    name = client.post("/backup", json={"passphrase": PASS}).json()["file"]
    data = (lfs.backups_dir() / name).read_bytes()
    wrong = client.post("/backup/restore/preview", files={"file": ("b.abz", data)}, data={"passphrase": "not the passphrase"})
    assert wrong.status_code == 400 and wrong.json()["code"] == "passphrase"
    p = client.post("/backup/restore/preview", files={"file": ("b.abz", data)}, data={"passphrase": PASS})
    assert p.status_code == 200, p.text
    info = p.json()
    assert info["encrypted"] and info["conversations"] >= 1 and info["messages"] >= 2
    assert not (lfs.cache_dir() / "restore-pending.json").exists()                # preview staged nothing
    assert client.post("/backup/restore", json={"token": info["token"]}).status_code == 400   # confirm needed
    r = client.post("/backup/restore", json={"token": info["token"], "confirm": True})
    assert r.status_code == 200 and r.json()["restart_required"]
    assert (lfs.cache_dir() / "restore-pending.json").exists()
    assert client.post("/backup/restore", json={"token": info["token"], "confirm": True}).status_code == 400   # one use
    assert mem.recent_messages(cid, limit=5)                                       # live data untouched until restart


def test_legacy_plain_zip_still_previews_and_restores(client):
    import local_file_service as lfs
    import database as db
    _seed()
    z = lfs.create_backup("legacy", schema_version=db.SCHEMA_VERSION)
    p = client.post("/backup/restore/preview", files={"file": (z.name, z.read_bytes(), "application/zip")})
    assert p.status_code == 200 and p.json()["encrypted"] is False
    assert client.post("/backup/restore", json={"token": p.json()["token"], "confirm": True}).status_code == 200


def test_not_a_backup_is_refused(client):
    junk = io.BytesIO()
    with zipfile.ZipFile(junk, "w") as z:
        z.writestr("hello.txt", "not a backup")
    assert client.post("/backup/restore/preview", files={"file": ("x.zip", junk.getvalue())}).status_code == 400
    assert client.post("/backup/restore/preview", files={"file": ("x.abz", b"random bytes")}).status_code == 400


def test_safety_copies_are_labelled_and_stay_as_they_were(client):
    import local_file_service as lfs
    z = lfs.create_backup("pre-upgrade")                       # a plain copy made by an earlier version's installer step
    assert z.suffix == ".zip" and zipfile.is_zipfile(z)
    row = next(x for x in client.get("/backup").json()["backups"] if x["name"] == z.name)
    assert row["kind"] == "safety copy" and row["encrypted"] is False


def test_passphrase_never_reaches_the_log(client, caplog):
    import logging
    _seed()
    with caplog.at_level(logging.DEBUG):
        client.post("/backup", json={"passphrase": PASS})
    assert PASS not in caplog.text
