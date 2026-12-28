"""9.6 dev.4 Windows reliability: the last model that answered (D4), a model that failed to load is remembered and the chat
offers the one that worked last time (nothing switches by itself), and the read-only start-up integrity check."""
import json
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent.parent


# ---------------------------------------------------------------- model health
def test_only_load_failures_of_the_model_count(migrated):
    import model_health as mh
    assert mh.is_load_failure(RuntimeError("llama runner process has terminated: exit status 2"))
    assert mh.is_load_failure("model requires more system memory (9.1 GiB) than is available (6.2 GiB)")
    assert not mh.is_load_failure(ConnectionError("All connection attempts failed"))     # Ollama not running: not the model's fault
    assert not mh.is_load_failure(ValueError("That project doesn't exist any more."))
    assert mh.record_failure("big:70b", ConnectionError("All connection attempts failed")) is False
    assert mh.state()["failed"] == {}


def test_last_good_is_offered_after_a_failure_and_cloud_is_never_recorded(migrated):
    import model_health as mh
    assert mh.offer("big:70b") is None                                          # nothing worked yet: no offer
    mh.record_ok("qwen2.5:7b")
    mh.record_ok("@openai/gpt")                                                 # cloud: never recorded here
    assert mh.state()["last_good"]["model"] == "qwen2.5:7b"
    assert mh.record_failure("big:70b", "llama runner process has terminated")
    assert mh.state()["failed"]["big:70b"]["count"] == 1
    assert mh.offer("big:70b") == "qwen2.5:7b" and mh.offer("qwen2.5:7b") is None
    assert mh.offer("big:70b", installed=["llama3.2:3b"]) is None              # not installed any more: not offered
    assert "qwen2.5:7b worked last time" in mh.offer_text("big:70b")
    mh.record_ok("big:70b")                                                      # it works again: no longer listed as failing
    assert "big:70b" not in mh.state()["failed"]
    raw = (Path(mh._path())).read_text(encoding="utf-8")
    assert set(json.loads(raw)) <= {"last_good", "failed"}                       # names and times only


def test_chat_error_carries_the_offer(migrated):
    import main
    import model_health as mh
    mh.record_ok("qwen2.5:7b")
    f = main._model_failure("big:70b", RuntimeError("llama runner process has terminated"))
    assert f["use_model"] == "qwen2.5:7b" and "worked last time" in f["message"]
    assert "use_model" not in main._model_failure("big:70b", ConnectionError("All connection attempts failed"))


def test_answers_record_the_model_and_the_page_offers_one_tap():
    agent = (ROOT / "backend" / "agent.py").read_text(encoding="utf-8")
    assert 'model_health.record_ok(served_by or model or active_models()["llm"])' in agent
    main = (ROOT / "backend" / "main.py").read_text(encoding="utf-8")
    assert 'f = _model_failure(model, e)' in main and 'yield _json.dumps({"type": "error", **f})' in main   # 10.0 dev.5: via the fallback chain
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "useModel: ev.use_model" in app and "data-use-model" in app and "pickChatModel(b.dataset.useModel)" in app


# ---------------------------------------------------------------- integrity (read-only)
def test_integrity_passes_on_a_healthy_install(migrated):
    import integrity
    r = integrity.check()
    assert r["ok"], r
    assert any(i["name"] == "Database" and i["ok"] for i in r["items"])


def test_integrity_reports_problems_and_changes_nothing(migrated):
    import integrity
    import local_file_service as lfs
    bad = lfs.config_dir() / "model_health.json"
    bad.write_text("{not json", encoding="utf-8")
    db_file = Path(lfs.db_path())
    before = db_file.read_bytes()
    r = integrity.check()
    assert not r["ok"] and r["problems"] == 1
    assert [i["name"] for i in r["items"] if not i["ok"]] == ["Model health"]
    assert bad.read_text(encoding="utf-8") == "{not json"                       # never repaired or deleted
    assert db_file.read_bytes() == before


def test_integrity_reports_a_damaged_database_without_touching_it(tmp_path):
    import integrity
    p = tmp_path / "damaged.db"
    p.write_bytes(b"SQLite format 3\x00" + b"\x00" * 200 + b"garbage" * 100)
    before = p.read_bytes()
    items = integrity._database(p, 7)
    assert not items[0]["ok"]
    assert p.read_bytes() == before


def test_integrity_route_and_system_page(migrated):
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    assert c.get("/system/integrity?refresh=true").json()["ok"] is True
    assert "last_good" in c.get("/models/health").json()
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "api('/system/integrity')" in app and "stat('Integrity'" in app
    src = (ROOT / "backend" / "integrity.py").read_text(encoding="utf-8")
    for banned in ("unlink(", "rmtree", ".write_", "DELETE ", "VACUUM", "REINDEX"):
        assert banned not in src, banned
