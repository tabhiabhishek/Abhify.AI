"""9.8 dev.3 Windows: practice interviews on a course or one module, with written questions and answer outlines (no model
needed to start), history per course, and the older mock interview unchanged. Temp data folder only."""
from fastapi.testclient import TestClient


def _course(track="genai"):
    import study
    return study.create_course(track=track)["id"]


def test_course_and_module_interviews(data_root):
    import study_plus
    cid = _course()
    s = study_plus.course_mock_start(cid, None, 6)
    assert s["source"] == "course" and s["course_id"] == cid and s["module_id"] is None and s["course"]
    kinds = [q["kind"] for q in s["questions"]]
    assert kinds == ["technical"] * 3 + ["behavioural"] + ["technical"] * 2
    tech = [q for q in s["questions"] if q["kind"] == "technical"]
    assert all(q["outline"] and q["qid"].startswith("g-") for q in tech)
    assert len({q["module"] for q in tech}) == 5                                   # spread across modules
    m = study_plus.course_mock_start(cid, "genai-rag", 4)
    assert m["module"] == "RAG pipelines" and {q["module"] for q in m["questions"] if q["kind"] == "technical"} == {"genai-rag"}
    again = study_plus.course_mock_start(cid, "genai-rag", 4)
    first = {q["qid"] for q in m["questions"] if q.get("qid")}
    assert not first & {q["qid"] for q in again["questions"] if q.get("qid")}       # not asked before first
    try:
        study_plus.course_mock_start(cid, "aiml-math", 4)
        raise AssertionError("a module of another course must be refused")
    except study_plus.StudyError:
        pass


def test_a_course_without_written_questions_uses_its_lessons(data_root):
    import study_plus
    s = study_plus.course_mock_start(_course("cloud"), None, 5)
    t = [q for q in s["questions"] if q["kind"] == "technical"]
    assert t and all(q["qid"].startswith("lesson:") and q["question"].startswith("Explain ") and q["outline"] == [] for q in t)


def test_history_per_course_and_the_cap(data_root):
    import study
    import study_plus
    a, b = _course(), _course("cloud")
    for _ in range(22):
        study_plus.course_mock_start(a, None, 3)
    study_plus.course_mock_start(b, None, 3)
    assert len(study_plus.mock_list(a)) == 20 and len(study_plus.mock_list(b)) == 1     # 20 kept per course
    assert {x["course_id"] for x in study_plus.mock_list()} == {a, b}
    assert len(study.load()["mocks"]) == 21


def test_api_answer_shows_the_outline(data_root, monkeypatch):
    import main
    import study
    import study_plus

    async def fake_json(prompt, model):
        return {"scores": {"relevance": 4, "depth": 3, "structure": 4}, "evidence": ["retrieve passages"], "tips": ["Mention evaluation."]}
    monkeypatch.setattr(study, "_json", fake_json)

    async def model(name):
        return "qwen2.5:latest"
    monkeypatch.setattr(main, "_study_model", model)
    cid = _course()
    with TestClient(main.app) as c:
        s = c.post("/learn/mock", json={"course_id": cid, "module_id": "genai-rag", "count": 3}).json()
        assert s["course_id"] == cid and len(s["questions"]) == 3
        r = c.post(f"/learn/mock/{s['id']}/answer", json={"i": 0, "answer": "We retrieve passages and ground the answer in them.", "seconds": 40}).json()
        assert r["feedback"]["total"] == 11 and r["outline"] == s["questions"][0]["outline"] and len(r["outline"]) >= 3
        assert c.post("/learn/mock", json={"course_id": "nope"}).status_code == 400
        assert c.post("/learn/mock", json={"course_id": cid, "module_id": "aiml-math"}).status_code == 400
        hist = c.get("/learn/mock", params={"course_id": cid}).json()["sessions"]
        assert len(hist) == 1 and hist[0]["module"] == "RAG pipelines"
    assert study_plus.mock_get(s["id"])["questions"][0]["answer"].startswith("We retrieve")
