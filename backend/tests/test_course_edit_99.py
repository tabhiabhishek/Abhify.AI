"""Study Custom tab and module tests (Windows / desktop): course_edit.py against the shared cases, the JS port in Node, and the
/learn routes (create your own course, edit a custom course keeping progress, ready-made courses refused, module test scores).
No AI and no network: everything here is typed or recorded by the user."""
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

HERE = Path(__file__).parent
BACKEND = HERE.parent
ROOT = BACKEND.parent
CASES = json.loads((HERE / "data" / "course_edit_cases.json").read_text(encoding="utf-8"))


def test_cases_file_is_current():
    import make_course_edit_cases
    assert make_course_edit_cases.build() == CASES, "run python backend/tests/make_course_edit_cases.py"


def test_course_edit_matches_the_shared_cases():
    import course_edit as ce
    import study
    tax = study.taxonomy()
    for c in CASES["clean"]:
        assert ce.clean_outline(c["title"], c["modules"], c["old"], tax) == c["expect"], c["name"]
    for c in CASES["test"]:
        assert ce.module_test(c["answers"]) == c["expect"]
    for c in CASES["record"]:
        assert ce.test_record(c["prev"], ce.module_test(c["answers"]), c["today"]) == c["expect"]
    assert len(CASES["clean"]) >= 15 and len(CASES["test"]) >= 8


def test_js_port_matches_the_python_reference():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    out = subprocess.run([node, str(HERE / "js" / "course_edit_harness.js"), str(HERE / "data" / "course_edit_cases.json"),
                          str(BACKEND / "skills_taxonomy.json"), str(ROOT / "frontend")], capture_output=True, text=True, encoding="utf-8", timeout=120)
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert not res["failed"], res["failed"]
    assert res["passed"] >= 27


def test_web_local_routes_match_the_desktop_behaviour():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    out = subprocess.run([node, str(HERE / "js" / "course_edit_local_harness.js"), str(ROOT / "frontend")],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert not res["failed"], res["failed"]
    assert res["passed"] >= 18


@pytest.fixture
def app(data_root):
    import main
    with TestClient(main.app) as c:
        yield c


OUTLINE = {"title": "Kafka for beginners", "modules": [
    {"title": "Basics", "lessons": [{"title": "What is Kafka"}, {"title": "Topics and partitions"}, {"title": "Producers"}]},
    {"title": "Production", "lessons": ["Replication", "Monitoring"]}]}


def test_own_course_needs_no_ai_and_is_checked(app):
    c = app.post("/learn/courses/own", json=OUTLINE).json()
    assert c["track"] is None and c["title"] == "Kafka for beginners"
    assert [m["id"] for m in c["modules"]] == ["m1", "m2"] and [l["id"] for l in c["modules"][0]["lessons"]] == ["m1-1", "m1-2", "m1-3"]
    assert "Kafka" in c["modules"][0]["skills"]
    st = app.get("/learn/state").json()
    assert any(x["id"] == c["id"] for x in st["courses"])
    r = app.post("/learn/courses/own", json={"title": "Kafka", "modules": [{"title": "Basics", "lessons": []}]})
    assert r.status_code == 400 and r.json()["detail"] == 'Module "Basics" needs at least one lesson.'
    assert app.post("/learn/courses/own", json={"title": "x", "modules": OUTLINE["modules"]}).status_code == 400


def test_edit_keeps_progress_for_kept_lessons_and_drops_the_rest(app):
    import study
    cid = app.post("/learn/courses/own", json=OUTLINE).json()["id"]
    for lid in ("m1-1", "m1-2", "m2-1"):
        assert app.post("/learn/lesson/done", json={"course_id": cid, "lesson_id": lid, "done": True}).status_code == 200
    d = study.load()                                                  # saved lesson texts and a flashcard, as opening them would
    for lid in ("m1-1", "m1-2", "m1-3"):
        d["lessons"][f"{cid}/{lid}"] = {"markdown": "x", "title": lid}
    d["cards"]["f-1"] = {"front": "q", "back": "a", "course": cid, "lesson": f"{cid}/m1-2", "module": "m1"}
    d["cards"]["f-2"] = {"front": "q", "back": "a", "course": cid, "lesson": f"{cid}/m1-1", "module": "m1"}
    d["courses"][cid]["scores"] = {"m1": {"answered": 3, "correct": 2}, "m2": {"answered": 2, "correct": 2}}
    study.save(d)
    assert app.post(f"/learn/courses/{cid}/test", json={"module_id": "m2", "answers": [True] * 8 + [False] * 2}).status_code == 200

    full = app.get(f"/learn/courses/{cid}").json()
    edited = {"title": "Kafka from zero", "modules": [
        {"id": "m1", "title": "Basics", "lessons": [{"id": "m1-1", "title": "What is Kafka"}, {"id": "m1-3", "title": "Producers in Python"},
                                                    {"title": "Consumers"}]},
        {"title": "Streams", "lessons": ["KStreams"]}]}                          # m1-2 and the whole Production module removed
    assert [m["id"] for m in full["modules"]] == ["m1", "m2"]
    c = app.put(f"/learn/courses/{cid}/outline", json=edited).json()
    assert c["title"] == "Kafka from zero"
    assert [l["id"] for l in c["modules"][0]["lessons"]] == ["m1-1", "m1-3", "m1-4"] and c["modules"][1]["id"] == "m3"   # ids never reused
    assert c["done"] == ["m1-1"]                                             # kept lesson keeps its tick; removed ones go
    assert set(c["scores"]) == {"m1"} and c.get("tests", {}) == {}           # the removed module's scores and test go
    d = study.load()
    assert set(d["lessons"]) == {f"{cid}/m1-1"}                              # renamed m1-3 is written again; removed m1-2 gone
    assert set(d["cards"]) == {"f-2"}
    assert d["courses"][cid]["history"][-1]["kind"] == "edit"
    bad = app.put(f"/learn/courses/{cid}/outline", json={"title": "Kafka", "modules": []})
    assert bad.status_code == 400 and study.load()["courses"][cid]["title"] == "Kafka from zero"   # a refused edit changes nothing


def test_ready_made_courses_cannot_be_edited(app):
    cid = app.post("/learn/courses", json={"track": "agents"}).json()["id"]
    r = app.put(f"/learn/courses/{cid}/outline", json=OUTLINE)
    assert r.status_code == 400 and "Ready-made courses can't be edited" in r.json()["detail"]
    assert app.put("/learn/courses/c-nope/outline", json=OUTLINE).status_code == 400
    dash = app.get(f"/learn/courses/{cid}/dashboard").json()
    assert dash["editable"] is False and len(dash["mastery"]) == 13


def test_module_test_keeps_the_best_score(app):
    cid = app.post("/learn/courses", json={"track": "agents"}).json()["id"]
    r = app.post(f"/learn/courses/{cid}/test", json={"module_id": "agt-mcp", "answers": [True] * 6 + [False] * 4}).json()
    assert r["percent"] == 60 and r["passed"] is False and r["record"]["taken"] == 1
    r = app.post(f"/learn/courses/{cid}/test", json={"module_id": "agt-mcp", "answers": [True] * 9 + [False]}).json()
    assert r["passed"] is True and r["record"]["best"] == 90
    r = app.post(f"/learn/courses/{cid}/test", json={"module_id": "agt-mcp", "answers": [False] * 10}).json()
    assert r["percent"] == 0 and r["record"] == {"last": 0, "best": 90, "taken": 3, "passed": True, "at": date.today().isoformat()}
    row = next(m for m in app.get(f"/learn/courses/{cid}/dashboard").json()["mastery"] if m["module"] == "agt-mcp")
    assert row["test"]["best"] == 90 and row["test"]["passed"] is True
    assert app.post(f"/learn/courses/{cid}/test", json={"module_id": "nope", "answers": [True]}).status_code == 400
    assert app.post(f"/learn/courses/{cid}/test", json={"module_id": "agt-mcp", "answers": []}).status_code == 422
    assert app.post("/learn/courses/c-nope/test", json={"module_id": "agt-mcp", "answers": [True]}).status_code == 400
