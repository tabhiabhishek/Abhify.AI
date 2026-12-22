"""9.6 dev.5 Windows Storage page: sizes per category, the only two cleanups (previewed, confirmed, never the privacy log, a
pending restore, recent chat files or anything in use), and backups deleted one at a time by exact name."""
import os
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent.parent


def _old(p: Path, age_s: float = 3 * 24 * 3600) -> Path:
    t = time.time() - age_s
    os.utime(p, (t, t))
    return p


def _write(p: Path, n: int = 100, age_s: float = 3 * 24 * 3600) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * n)
    return _old(p, age_s)


def test_usage_lists_every_category_and_backups(migrated):
    import local_file_service as lfs
    import storage_service as ss
    _write(lfs.backups_dir() / "abhify-backup-20261201.zip", 5000)
    u = ss.usage()
    ids = [c["id"] for c in u["categories"]]
    assert ids == ["database", "documents", "index", "memory", "backups", "settings", "logs", "privacy_log", "temp", "other"]
    assert next(c for c in u["categories"] if c["id"] == "database")["bytes"] > 0
    assert [b["name"] for b in u["backups"]] == ["abhify-backup-20261201.zip"]
    assert sum(c["bytes"] for c in u["categories"]) == u["total"]                    # every byte in exactly one line
    assert {p["kind"] for p in u["cleanups"]} == {"logs", "temp"}


def test_log_cleanup_never_touches_the_current_or_privacy_log(migrated):
    import local_file_service as lfs
    import storage_service as ss
    logs = lfs.logs_dir()
    cur = _write(logs / "abhify.log", 10)
    priv = _write(logs / "privacy_activity.jsonl", 10)
    r1 = _write(logs / "abhify.log.1", 300)
    r2 = _write(logs / "abhify.log.2", 300)
    fresh = _write(logs / "abhify.log.3", 300, age_s=5)                                # just rotated: may be in use
    p = ss.preview("logs")
    assert p["files"] == 2 and p["bytes"] == 600
    with pytest.raises(ValueError):
        ss.clean("logs", confirm=False)
    assert r1.exists()
    assert ss.clean("logs", confirm=True)["deleted"] == 2
    assert not r1.exists() and not r2.exists()
    assert cur.exists() and priv.exists() and fresh.exists()


def test_temp_cleanup_keeps_a_pending_restore_and_recent_chat_files(migrated):
    import local_file_service as lfs
    import storage_service as ss
    cache = lfs.cache_dir()
    staged = _write(cache / "restore-staging" / "abhify.db", 500)
    recent_chat = _write(cache / "chat_files" / "a.pdf", 50, age_s=3600)
    old_chat = _write(cache / "chat_files" / "b.pdf", 50)
    leftover = _write(cache / "tmpabc.zip", 70)
    in_use = _write(cache / "tmpnow.zip", 70, age_s=5)
    assert ss.preview("temp")["files"] == 2
    ss.clean("temp", confirm=True)
    assert not old_chat.exists() and not leftover.exists()
    assert staged.exists() and recent_chat.exists() and in_use.exists()


def test_backups_are_deleted_one_at_a_time_by_exact_name(migrated):
    import local_file_service as lfs
    import storage_service as ss
    a = _write(lfs.backups_dir() / "abhify-backup-1.zip", 10)
    b = _write(lfs.backups_dir() / "abhify-backup-2.zip", 10)
    outside = _write(lfs.data_dir() / "abhify-backup-3.zip", 10)
    for bad in ("../abhify-backup-3.zip", "abhify-*", "abhify-backup-1.zip/..", "..\\abhify.db", "abhify.db", "abhify-missing.zip"):
        with pytest.raises(ValueError):
            ss.delete_backup(bad, confirm=True)
    with pytest.raises(ValueError):
        ss.delete_backup("abhify-backup-1.zip", confirm=False)
    assert ss.delete_backup("abhify-backup-1.zip", confirm=True)["bytes"] == 10
    assert not a.exists() and b.exists() and outside.exists() and Path(lfs.db_path()).exists()


def test_routes_and_page(migrated):
    from fastapi.testclient import TestClient
    import local_file_service as lfs
    import main
    c = TestClient(main.app)
    assert c.get("/storage").status_code == 200
    assert c.post("/storage/clean/everything", json={"confirm": True}).status_code == 404
    assert c.post("/storage/clean/logs", json={}).status_code == 400                 # preview first, then confirm
    _write(lfs.backups_dir() / "abhify-backup-9.zip", 10)
    assert c.delete("/backup/abhify-backup-9.zip").status_code == 400                # no confirm: nothing deleted
    assert (lfs.backups_dir() / "abhify-backup-9.zip").exists()
    assert c.delete("/backup/abhify-backup-9.zip?confirm=true").json()["deleted"] == "abhify-backup-9.zip"
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "async function loadStorage()" in app and "data-backup-delete" in app and "confirm(`Delete the backup" in app
    assert 'id="storageInfo"' in (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
