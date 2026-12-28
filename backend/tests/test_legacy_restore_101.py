"""10.1 (F2, owner): backups made by earlier releases still restore. The fixtures in tests/data/legacy_backups were made by
RUNNING the 9.8.0 (a99304f) and 9.9.0 (34e6691) backend code with fake data (tests/make_legacy_backups.py)."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

DATA = Path(__file__).parent / "data" / "legacy_backups"
PASS = "legacy fixture passphrase"
VERSIONS = ["9.8.0", "9.9.0"]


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


@pytest.mark.parametrize("v", VERSIONS)
def test_full_zip_from_an_earlier_release_previews_restores_and_applies(client, v):
    import local_file_service as lfs
    import database as db
    import memory_service as mem
    data = (DATA / f"windows-{v}.zip").read_bytes()
    p = client.post("/backup/restore/preview", files={"file": (f"windows-{v}.zip", data, "application/zip")})
    assert p.status_code == 200, p.text
    info = p.json()
    assert info["app_version"] == v and info["encrypted"] is False
    assert info["conversations"] == 1 and info["messages"] == 2 and info["memories"] == 1
    assert client.post("/backup/restore", json={"token": info["token"], "confirm": True}).status_code == 200
    applied = lfs.apply_pending_restore()                     # what the next start does
    assert applied and Path(applied["previous_data"]).exists()   # the data before the restore is kept
    db.migrate()                                              # an older backup's database is brought up to date
    convs = mem.list_conversations()
    assert [c["title"] for c in convs] == ["Fixture chat about Rust lifetimes"]
    msgs = mem.recent_messages(convs[0]["id"], limit=5)
    assert [m["role"] for m in msgs] == ["user", "assistant"] and "borrowing" in msgs[0]["content"].lower()
    assert any("Rust" in m["content"] for m in mem.list_memories())


@pytest.mark.parametrize("v", VERSIONS)
def test_encrypted_abx_from_an_earlier_release_restores(client, v):
    import datasync_service as ds
    import memory_service as mem
    data = (DATA / f"windows-{v}.abx").read_bytes()
    with pytest.raises(Exception):
        ds.preview_restore(data, "the wrong passphrase")
    prev = ds.preview_restore(data, PASS)
    r = ds.apply_restore(prev["token"], list(prev.get("kinds") or ["conversation", "message", "memory", "pref"]))
    assert r
    assert any(c["title"] == "Fixture chat about Rust lifetimes" for c in mem.list_conversations())
    assert any("Rust" in m["content"] for m in mem.list_memories())
