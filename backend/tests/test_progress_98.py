"""9.8 dev.5 Windows: the Learning progress page from this computer's own records (courses, reviews, practice interviews,
skills, the 12-week calendar), read-only, and fast. Temp data folder only."""
import time
from datetime import date

from fastapi.testclient import TestClient


def test_progress_from_real_records(data_root):
    import study
    import study_plus
    cid = study.create_course(track="genai")["id"]
    lid = study.course_outline(study.load()["courses"][cid])["modules"][0]["lessons"][0]["id"]
    d = study.load()
    d["courses"][cid]["done"] = [lid]
    d["courses"][cid].setdefault("history", []).append({"at": int(time.time() * 1000), "kind": "done", "detail": "x"})
    d["cards"]["f-1"] = {"front": "F", "back": "B", "course": cid, "lesson": f"{cid}/{lid}", "due": "2000-01-01", "times_right": 0, "done": False}
    study.save(d)
    study.grade_card("f-1", grade="good")
    s = study_plus.course_mock_start(cid, None, 3)
    dd = study.load()
    dd["mocks"][-1]["summary"] = {"answered": 1, "percent": 60, "means": {}, "weakest": None}
    study.save(dd)
    before = study.load()
    p = study.learning_progress()
    today = date.today().isoformat()
    c = p["courses"][0]
    assert c["id"] == cid and c["done"] == 1 and c["total"] >= 50 and c["percent"] == int(100 / c["total"] + 0.5)
    assert p["reviews"]["per_day"][-1] == {"day": today, "n": 1} and p["reviews"]["stats"]["today"] == 1
    assert p["lessons"]["total"] == 1 and p["lessons"]["per_week"][-1]["n"] == 1
    assert p["interviews"] == [{"course": cid, "title": s["course"], "scores": [60], "trend": None}]
    assert p["calendar"][-1]["day"] == today and p["calendar"][-1]["n"] >= 3 and p["active_days"] >= 1
    assert "skills" in p
    assert study.load() == before                                                    # read-only


def test_api_and_speed(data_root):
    import main
    import study
    d = study.load()
    for i in range(5000):                                                            # the review log at its cap
        d.setdefault("review_log", []).append({"day": "2026-12-%02d" % (1 + i % 28), "grade": "good", "interval": 3.0, "kind": "card"})
    study.save(d)
    with TestClient(main.app) as c:
        t0 = time.perf_counter()
        r = c.get("/learn/progress")
        assert r.status_code == 200 and len(r.json()["calendar"]) == 84
        assert time.perf_counter() - t0 < 2.0                                       # generous for a test machine; the page target is 300 ms
