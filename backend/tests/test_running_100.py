"""10.0 dev.2: Running now (roadmap 7.7: agents inspectable and cancellable). Everything working in the background is
listed with a cancel route that exists, and nothing finished is listed."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app)


def test_every_kind_of_background_work_is_listed_with_its_cancel(migrated, monkeypatch):
    import knowledge
    import main
    import running
    import setup_manager
    import system_service as system
    import task_runner
    import updates
    import workflow_runner
    monkeypatch.setitem(task_runner._running, "t1", object())                            # really running in this app
    task_runner._put({"id": "t1", "title": "Summarise the week", "status": "running", "progress": 40, "steps": []})
    task_runner._put({"id": "t2", "title": "Done already", "status": "completed", "progress": 100, "steps": []})
    workflow_runner._put({"id": "w1", "title": "Research RAG", "status": "waiting_approval", "steps": [{"status": "done"}, {"status": "pending"}]})
    workflow_runner._put({"id": "w2", "title": "Old", "status": "completed", "steps": []})
    monkeypatch.setitem(knowledge.UPLOAD_JOBS, "j1", {"id": "j1", "filename": "big.pdf", "state": "indexing", "done": 5, "total": 20, "finished": None})
    monkeypatch.setitem(system.PULLS, "llama3.2", {"model": "llama3.2", "status": "downloading", "completed": 1, "total": 4})
    monkeypatch.setitem(setup_manager.JOB, "status", "idle")
    monkeypatch.setitem(updates.STATE, "download", {"done": 10, "total": 40})
    got = {(i["kind"], i["id"]): i for i in running.items()}
    assert set(got) == {("task", "t1"), ("workflow", "w1"), ("indexing", "j1"), ("download", "llama3.2"), ("update", "update")}
    assert got[("workflow", "w1")]["progress"] == 50 and got[("indexing", "j1")]["progress"] == 25 and got[("update", "update")]["progress"] == 25
    assert got[("indexing", "j1")]["cancel"] is None                                    # indexing finishes by itself
    paths = {getattr(r, "path", "") for r in main.app.routes}
    for i in got.values():                                                              # every cancel route exists
        if i["cancel"]:
            p = i["cancel"]["path"].replace("t1", "{task_id}").replace("w1", "{wid}")
            assert p in paths, p
        assert i["open"] in {d["id"] for d in json.loads((ROOT / "backend/destinations.json").read_text(encoding="utf-8"))["destinations"]}
    r = _client().get("/running").json()
    assert r["count"] == 5 and len(r["items"]) == 5


def test_the_page_orders_waiting_work_first():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    mod = json.dumps((ROOT / "frontend" / "running-ui.js").resolve().as_uri())
    script = f"""globalThis.PLATFORM = 'desktop'; globalThis.esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c]);
const m = await import({mod});
const items = [{{ kind: 'download', id: 'a', title: 'B download', status: 'downloading', progress: 25, cancel: {{}}, open: 'models' }},
  {{ kind: 'workflow', id: 'w', title: 'Z research', status: 'waiting_approval', progress: 50, cancel: {{}}, open: 'agents' }},
  {{ kind: 'indexing', id: 'j', title: 'A <doc>', status: 'indexing', progress: null, cancel: null, open: 'knowledge' }}];
console.log(JSON.stringify({{ order: m.order(items).map((i) => i.id), row: m.rowHtml(items[2]), row2: m.rowHtml(items[1]) }}));"""
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["order"] == ["w", "a", "j"]
    assert "A &lt;doc&gt;" in r["row"] and "finishes by itself" in r["row"] and "data-run=\"cancel\"" not in r["row"]
    assert "waiting for your answer" in r["row2"] and 'aria-valuenow="50"' in r["row2"]
