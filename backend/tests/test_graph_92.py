"""9.2 Phase 3 (Personal Knowledge Graph), Windows side: the shared rules (os_core.graph = os-core.js graph = Android
OsCore.graph), recorded links from facts the app stores, goals as a source, your corrections (kept in their own local file,
cleaned when an item is deleted, never in backups), the Privacy Center switches, and no network use."""
import json
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

import os_core as oc

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
CASES = json.loads((HERE / "data" / "graph_cases.json").read_text(encoding="utf-8"))


def test_python_reference_matches_the_shared_cases():
    for c in CASES["graph"]:
        got = oc.graph(c["items"], c.get("corrections"), c.get("q", ""), c.get("kinds"), c.get("since"), c.get("until"), c.get("focus"),
                       c.get("limit", oc.GRAPH_MAX))
        assert json.loads(json.dumps(got)) == c["want"], c["name"]
    for c in CASES["pair_key"]:
        assert oc.pair_key(c["a"], c["b"]) == c["want"]


def test_web_rules_match_the_shared_cases():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    out = subprocess.run([node, str(HERE / "js" / "graph_harness.js"), str(HERE / "data"), str(ROOT / "frontend")],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [] and r["passed"] == len(CASES["graph"]) + len(CASES["pair_key"])


def test_suggestions_are_never_shown_as_facts():
    items = [{"id": "a", "kind": "note", "title": "A", "text": "orchard mulberry saplings"},
             {"id": "b", "kind": "note", "title": "B", "text": "orchard mulberry pruning"},
             {"id": "c", "kind": "note", "title": "C", "text": "unrelated words entirely"},
             {"id": "d", "kind": "note", "title": "D", "text": "something else here"}]
    r = oc.graph(items)
    assert [l["kind"] for l in r["links"]] == ["suggested"] and r["links"][0]["reason"].startswith("Both mention ")


def _setup():
    import hub
    import memory_service as mem
    import projects
    cid = mem.ensure_conversation(None, "kubernetes autoscaling")
    mem.add_message(cid, "user", "How do I tune the horizontal autoscaler for kubernetes pods?")
    other = mem.ensure_conversation(None, "gardening")
    mem.add_message(other, "user", "When should I plant tomatoes and basil?")
    p = projects.create("Cluster", "Kubernetes autoscaling with the horizontal pod autoscaler")
    projects.add_conversation(p["id"], other)                                  # recorded: this chat is in the project (no shared words)
    g = hub.save_goal({"title": "Run the cluster pilot", "links": [{"kind": "project_next", "ref": p["id"], "label": "pilot"}]})
    return cid, other, p, g


def test_recorded_links_goals_and_suggestions_on_windows(migrated):
    from fastapi.testclient import TestClient
    import main
    cid, other, p, g = _setup()
    c = TestClient(main.app)
    r = c.get("/graph").json()
    by = {frozenset((l["a"], l["b"])): l for l in r["links"]}
    rec = by[frozenset((f"conversation:{other}", f"project:{p['id']}"))]
    assert rec["kind"] == "recorded" and rec["rel"] == "in_project" and rec["reason"] == "gardening is part of Project: Cluster"
    goal = by[frozenset((f"goal:{g['id']}", f"project:{p['id']}"))]
    assert goal["kind"] == "recorded" and goal["reason"] == "Goal: Run the cluster pilot is a goal for Project: Cluster"
    assert by[frozenset((f"conversation:{cid}", f"project:{p['id']}"))]["kind"] == "suggested"
    assert r["sources"]["goal"] == 1 and r["items"][f"project:{p['id']}"]["ref"] == p["id"] and r["items"][f"project:{p['id']}"]["at"] > 0
    # filters
    assert {l["kind"] for l in c.get("/graph?kinds=goal").json()["links"]} == {"recorded"}
    assert all(f"project:{p['id']}" in (l["a"], l["b"]) for l in c.get(f"/graph?focus=project:{p['id']}").json()["links"])
    assert c.get("/graph?q=tomatoes").json()["links"] == []                     # titles and reasons only, never chat text
    assert c.get("/graph?since=4102444800000").json()["links"] == []            # nothing dated after 2100
    assert c.get("/graph/connections").status_code == 200                       # 8.5 view unchanged


def test_corrections_add_confirm_hide_and_are_cleaned_when_an_item_is_deleted(migrated):
    from fastapi.testclient import TestClient
    import graph_service
    import local_file_service as lfs
    import main
    import memory_service as mem
    cid, other, p, g = _setup()
    c = TestClient(main.app)
    P, C, O, G = f"project:{p['id']}", f"conversation:{cid}", f"conversation:{other}", f"goal:{g['id']}"
    assert c.post("/graph/corrections", json={"op": "add", "a": O, "b": G, "note": "same weekend"}).status_code == 200
    assert c.post("/graph/corrections", json={"op": "add", "a": O, "b": "conversation:nope"}).status_code == 400
    assert c.post("/graph/corrections", json={"op": "explode", "a": O, "b": G}).status_code == 400
    c.post("/graph/corrections", json={"op": "confirm", "a": P, "b": C})
    c.post("/graph/corrections", json={"op": "hide", "a": G, "b": P})            # even a recorded link can be hidden
    r = c.get("/graph").json()
    kinds = {frozenset((l["a"], l["b"])): l["kind"] for l in r["links"]}
    assert kinds[frozenset((O, G))] == "yours" and kinds[frozenset((P, C))] == "confirmed" and frozenset((G, P)) not in kinds
    assert next(l for l in r["links"] if l["kind"] == "yours")["reason"] == "Linked by you: same weekend"
    c.post("/graph/corrections", json={"op": "unhide", "a": P, "b": G})
    assert frozenset((G, P)) in {frozenset((l["a"], l["b"])) for l in c.get("/graph").json()["links"]}
    # deleting a chat removes every correction that pointed at it, the next time the graph is built
    mem.delete_conversation(other)
    r = c.get("/graph").json()
    assert r["pruned"] == 1 and r["corrections"]["added"] == []
    assert graph_service.load_corrections()["added"] == []
    # stored only as ids and your note, in its own file that backups don't include
    f = lfs.data_dir() / "graph_corrections.json"
    assert set(json.loads(f.read_text(encoding="utf-8"))) == {"added", "confirmed", "hidden"}
    assert "data/graph_corrections.json" not in lfs.BACKUP_INCLUDE
    # the links hidden in 8.9 (browser storage, either order) move in once
    c.post("/graph/corrections", json={"op": "import_hidden", "keys": [f"{C}|{P}"]})
    assert graph_service.load_corrections()["hidden"] == [oc.pair_key(C, P)]


def test_privacy_switches_and_no_network(migrated, monkeypatch):
    import consent
    import graph_service
    _setup()
    real_connect = socket.socket.connect

    def local_only(self, addr, *a, **k):
        host = addr[0] if isinstance(addr, tuple) else str(addr)
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"network used: {addr}")
        return real_connect(self, addr, *a, **k)
    monkeypatch.setattr(socket.socket, "connect", local_only)
    assert graph_service.graph()["sources"]["goal"] == 1
    real = consent.allows
    monkeypatch.setattr(consent, "allows", lambda key, *a, **k: False if key == "assistant.records.local" else real(key, *a, **k))
    s = graph_service.graph()["sources"]
    assert "goal" not in s and "project" not in s                               # records switch off: no projects or goals
