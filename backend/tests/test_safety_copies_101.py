"""10.1 (owner decision 2026-12-28): the copies the Windows app makes on its own are encrypted with a key protected by
the Windows account (DPAPI), with no passphrase and never a plain fallback. They are restorable here (rollback of an
update, a database upgrade or a restore). Real DPAPI is used (the tests run on Windows); a failure is simulated by
replacing safety_copy._protect / _unprotect. Fake data only; every test has its own temporary data folder."""
import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backup_crypto as bc

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="safety copies use Windows DPAPI")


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


def _seed(text="fake chat about safety copies"):
    import memory_service as mem
    cid = mem.ensure_conversation(None, text)
    mem.add_message(cid, "user", f"{text} (fake)")
    mem.add_memory(f"memory: {text}")
    return cid


def _titles():
    import memory_service as mem
    return sorted(c["title"] for c in mem.page_conversations(200, 0, "")[0])


def _no_plain_copies(folder: Path):
    return [p.name for p in folder.glob("abhify-*") if not p.name.endswith((".abz", ".abx"))]


def _broken(*_a, **_k):
    import safety_copy
    raise safety_copy.SafetyCopyError("simulated: Windows couldn't protect the key")


def _launcher():
    spec = importlib.util.spec_from_file_location("launcher_t", Path(__file__).resolve().parents[2] / "desktop" / "launcher.pyw")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- the copy itself
def test_full_safety_copy_is_encrypted_for_this_account_and_verified(migrated):
    import local_file_service as lfs
    import safety_copy
    _seed("lifetimes")
    out = safety_copy.create_full("pre-upgrade")
    raw = out.read_bytes()
    assert out.suffix == ".abz" and raw.startswith(bc.MAGIC)
    assert b"lifetimes" not in raw and b"SQLite format" not in raw               # nothing readable inside
    h = bc.read_header(out)
    assert h["kdf"] == bc.KDF_WINDOWS and "rounds" not in h and "salt" not in h and len(h["key_id"]) == 16
    assert (safety_copy.key_dir() / f"{h['key_id']}.key").exists()
    assert safety_copy.key_for(h["key_id"]) != (safety_copy.key_dir() / f"{h['key_id']}.key").read_bytes()  # stored protected
    assert _no_plain_copies(lfs.backups_dir()) == [] and not list(lfs.backups_dir().glob("*.part"))
    row = next(b for b in lfs.list_backups() if b["name"] == out.name)
    assert row["kind"] == "safety copy" and row["encrypted"] is True


def test_the_key_is_never_in_a_backup(migrated):
    import safety_copy
    _seed()
    safety_copy.create_full("pre-upgrade")
    out = safety_copy.create_full("pre-upgrade")
    tmp = out.with_suffix(".check.zip")
    safety_copy.open_to_zip(out, tmp)
    try:
        assert not [n for n in zipfile.ZipFile(tmp).namelist() if n.startswith("secrets") or n.endswith(".key")]
    finally:
        tmp.unlink()


def test_no_plain_fallback_when_windows_cannot_protect_the_key(migrated, monkeypatch):
    import local_file_service as lfs
    import safety_copy
    _seed()
    monkeypatch.setattr(safety_copy, "_protect", _broken)
    with pytest.raises(safety_copy.SafetyCopyError):
        safety_copy.create_full("pre-upgrade")
    assert list(lfs.backups_dir().glob("abhify-*")) == []                         # nothing at all, certainly no .zip


def test_a_changed_safety_copy_is_refused(migrated):
    import safety_copy
    _seed()
    out = safety_copy.create_full("pre-upgrade")
    b = bytearray(out.read_bytes())
    b[-40] ^= 0x01
    out.write_bytes(bytes(b))
    with pytest.raises(bc.BackupError) as e:
        safety_copy.open_to_zip(out, out.with_suffix(".zip"))
    assert e.value.code == "damaged" and not out.with_suffix(".zip").exists()


def test_another_windows_account_cannot_open_it(migrated, monkeypatch):
    import safety_copy
    _seed()
    out = safety_copy.create_full("pre-upgrade")
    monkeypatch.setattr(safety_copy, "_unprotect", lambda b: (_ for _ in ()).throw(safety_copy.SafetyCopyError("other account")))
    with pytest.raises(bc.BackupError) as e:
        safety_copy.open_to_zip(out, out.with_suffix(".zip"))
    assert e.value.code == "account"


def test_key_files_are_never_overwritten_and_old_copies_still_open(migrated):
    import safety_copy
    _seed()
    first = safety_copy.create_full("pre-upgrade")
    kid1 = bc.read_header(first)["key_id"]
    safety_copy._pointer().unlink()                                              # e.g. the pointer was lost
    second = safety_copy.create_full("pre-upgrade")
    kid2 = bc.read_header(second)["key_id"]
    assert kid1 != kid2 and (safety_copy.key_dir() / f"{kid1}.key").exists()
    for f in (first, second):
        tmp = f.with_suffix(".check.zip")
        safety_copy.open_to_zip(f, tmp)
        assert zipfile.ZipFile(tmp).testzip() is None
        tmp.unlink()


def test_passphrase_backups_are_unchanged(migrated):
    """The owner's passphrase backups keep their PBKDF2 header; only safety copies use the Windows key."""
    import io
    src, dst = io.BytesIO(b"x" * 1000), io.BytesIO()
    bc.encrypt_stream(src, dst, "correct horse battery", {"app_version": "t", "scope": "database"}, rounds=bc.MIN_ROUNDS)
    dst.seek(0)
    h, _ = bc._header(dst)
    assert h["kdf"] == "PBKDF2-HMAC-SHA256" and h["rounds"] == bc.MIN_ROUNDS and "scope" not in h and "key_id" not in h


# --------------------------------------------------------------------------- before an update (the installer's copy)
def test_installer_backup_is_encrypted_and_rolls_the_update_back(client):
    import local_file_service as lfs
    _seed("before the update")
    assert _launcher().cmd_backup("pre-upgrade") == 0
    copy = next(lfs.backups_dir().glob("abhify-backup-pre-upgrade-*"))
    assert copy.suffix == ".abz" and _no_plain_copies(lfs.backups_dir()) == []
    _seed("made after the update")
    assert "made after the update" in _titles()
    # roll back: the safety copy is listed, checked without a passphrase, restored on the next start
    row = next(b for b in client.get("/backup").json()["backups"] if b["name"] == copy.name)
    assert row["kind"] == "safety copy" and row["encrypted"] is True
    p = client.post("/backup/restore/preview-local", json={"name": copy.name})
    assert p.status_code == 200, p.text
    info = p.json()
    assert info["protection"] == "windows" and info["scope"] == "full" and info["conversations"] == 1
    assert client.post("/backup/restore", json={"token": info["token"], "confirm": True}).status_code == 200
    applied = lfs.apply_pending_restore()
    assert applied["applied"] is True and _titles() == ["before the update"]
    # the data replaced by the rollback is itself kept, encrypted
    kept = Path(applied["previous_data"])
    assert kept.suffix == ".abz" and "pre-restore" in kept.name and bc.read_header(kept)["kdf"] == bc.KDF_WINDOWS
    assert _no_plain_copies(lfs.backups_dir()) == [] and not list(lfs.backups_dir().glob("pre-restore-*"))


def test_installer_backup_fails_closed(migrated, monkeypatch, capsys):
    import local_file_service as lfs
    import safety_copy
    _seed()
    monkeypatch.setattr(safety_copy, "_protect", _broken)
    assert _launcher().cmd_backup("pre-upgrade") == 1
    assert "NOT written" in capsys.readouterr().out and list(lfs.backups_dir().glob("abhify-*")) == []


def test_installer_reports_a_failed_copy():
    nsi = (Path(__file__).resolve().parents[2] / "packaging" / "windows" / "installer.nsi").read_text(encoding="utf-8")
    assert "--backup pre-upgrade" in nsi and "the safety copy before upgrading could not be made" in nsi


# --------------------------------------------------------------------------- before a database upgrade
def test_database_upgrade_copy_is_encrypted_and_restores_the_database_only(data_root, monkeypatch):
    import database as db
    import local_file_service as lfs
    import memory_service as mem
    full = list(db.MIGRATIONS)
    monkeypatch.setattr(db, "MIGRATIONS", full[:6]); monkeypatch.setattr(db, "SCHEMA_VERSION", 6)
    db.migrate()
    _seed("on v6")
    doc = lfs.root() / "data" / "documents" / "note.txt"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text("a document added later", encoding="utf-8")
    monkeypatch.setattr(db, "MIGRATIONS", full); monkeypatch.setattr(db, "SCHEMA_VERSION", len(full))
    r = db.migrate()
    copy = Path(r["backup"])
    assert "pre-schema-v7" in copy.name and copy.suffix == ".abz" and _no_plain_copies(lfs.backups_dir()) == []
    h = bc.read_header(copy)
    assert h["kdf"] == bc.KDF_WINDOWS and h["scope"] == "database" and h["schema_version"] == 6
    mem.ensure_conversation(None, "after the upgrade")
    # roll back to the copy: only the database goes back to v6; the document stays
    info = bc.preview(copy, "", db.SCHEMA_VERSION)
    assert info["scope"] == "database" and info["protection"] == "windows" and info["conversations"] == 1
    lfs.stage_restore(Path(bc.take_preview(info["token"])["zip"]), db.SCHEMA_VERSION)
    applied = lfs.apply_pending_restore()
    assert applied["applied"] is True and applied["scope"] == "database"
    con = __import__("sqlite3").connect(lfs.db_path())
    try:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 6
    finally:
        con.close()
    assert doc.read_text(encoding="utf-8") == "a document added later"
    assert db.migrate()["to"] == len(full) and _titles() == ["on v6"]          # and it upgrades again cleanly


def test_database_upgrade_stops_if_the_copy_cannot_be_encrypted(data_root, monkeypatch):
    import database as db
    import local_file_service as lfs
    import safety_copy
    full = list(db.MIGRATIONS)
    monkeypatch.setattr(db, "MIGRATIONS", full[:6]); monkeypatch.setattr(db, "SCHEMA_VERSION", 6)
    db.migrate()
    _seed()
    monkeypatch.setattr(db, "MIGRATIONS", full); monkeypatch.setattr(db, "SCHEMA_VERSION", len(full))
    monkeypatch.setattr(safety_copy, "_protect", _broken)
    with pytest.raises(RuntimeError, match="not upgraded"):
        db.migrate()
    con = __import__("sqlite3").connect(lfs.db_path())
    try:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 6              # nothing changed
    finally:
        con.close()
    assert list(lfs.backups_dir().glob("abhify-*")) == []


# --------------------------------------------------------------------------- before a restore
def test_restore_is_cancelled_when_the_copy_of_the_current_data_fails(client, monkeypatch):
    import local_file_service as lfs
    import safety_copy
    _seed("the backup")
    zp = lfs.create_backup("manual")
    _seed("current data")
    lfs.stage_restore(zp, 99)
    zp.unlink()
    monkeypatch.setattr(safety_copy, "_protect", _broken)
    r = lfs.apply_pending_restore()
    assert r["applied"] is False and "nothing was changed" in r["error"]
    assert _titles() == ["current data", "the backup"]                           # unchanged
    assert not (lfs.cache_dir() / "restore-pending.json").exists() and not (lfs.cache_dir() / "restore-staging").exists()
    assert _no_plain_copies(lfs.backups_dir()) == [] and lfs.apply_pending_restore() is None


def test_startup_reports_a_cancelled_restore(client, monkeypatch):
    import main
    monkeypatch.setitem(main.STARTUP, "restore", {"applied": False, "error": "x"})
    assert client.get("/backup").json()["last_restore"] == {"applied": False, "error": "x"}


def test_category_restore_copy_is_encrypted_and_fails_closed(migrated, monkeypatch):
    import datasync_service as ds
    import local_file_service as lfs
    import safety_copy
    _seed()
    p = ds._safety_copy()
    assert p.suffix == ".abz" and "pre-restore" in p.name and bc.read_header(p)["scope"] == "database"
    monkeypatch.setattr(safety_copy, "_protect", _broken)
    monkeypatch.setattr(safety_copy, "_pointer", lambda: lfs.root() / "nowhere" / "current.txt")   # force a new key
    with pytest.raises(ds.DataSyncError) as e:
        ds._safety_copy()
    assert e.value.code == "safety" and _no_plain_copies(lfs.backups_dir()) == []


def test_local_preview_accepts_only_listed_backups(client):
    for name in ("../secrets/safety-copies/current.txt", "..\\x.abz", "abhify-nothing.abz", "x.db"):
        r = client.post("/backup/restore/preview-local", json={"name": name})
        assert r.status_code == 400


def test_older_plain_safety_copies_are_labelled_and_left_alone(client):
    import local_file_service as lfs
    old = lfs.create_backup("pre-upgrade")                       # what 10.0.0's installer step makes
    before = old.read_bytes()
    row = next(b for b in client.get("/backup").json()["backups"] if b["name"] == old.name)
    assert row["kind"] == "safety copy" and row["encrypted"] is False
    assert old.read_bytes() == before


def test_page_labels_and_restores_safety_copies():
    app = (Path(__file__).resolve().parents[2] / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "encrypted for this Windows account" in app and "not encrypted (made by an earlier version)" in app
    assert "/backup/restore/preview-local" in app and "first saved as an encrypted safety copy" in app
    assert 'moved to a "pre-restore" folder' not in app


def test_moving_the_data_folder_keeps_safety_copies_readable(monkeypatch, tmp_path):
    """Everything in tmp_path (LOCALAPPDATA redirected, as test_local_files does): the real data folder is never used."""
    import database as db
    import local_file_service as lfs
    import safety_copy
    monkeypatch.delenv("ABHIFY_DATA_DIR", raising=False)
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.setattr(lfs.platform, "system", lambda: "Windows")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    lfs.reset_cache(); lfs.ensure_layout(); db.migrate()
    assert str(lfs.root()).startswith(str(tmp_path))
    _seed()
    copy = safety_copy.create_full("pre-upgrade")
    old_root = lfs.root()
    kid = bc.read_header(copy)["key_id"]
    target = tmp_path / "E_drive" / "AbhifyData"
    lfs.relocate_data_dir(target)
    lfs.reset_cache()                                                           # = app restart
    assert lfs.root() == target.resolve()
    assert (target / "secrets" / "safety-copies" / f"{kid}.key").read_bytes() == (old_root / "secrets" / "safety-copies" / f"{kid}.key").read_bytes()
    out = tmp_path / "opened.zip"
    safety_copy.open_to_zip(copy, out)                                          # the copy left in the old folder still opens
    assert zipfile.ZipFile(out).testzip() is None
    lfs.reset_cache()
