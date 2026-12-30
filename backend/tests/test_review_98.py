"""9.8 dev.2 Windows: the four-button review, one Due today queue with the daily cap, statistics and the review reminder
(off by default). Tests use the temp data folder only."""
from datetime import date, timedelta

from fastapi.testclient import TestClient

T = date(2026, 12, 22)


def _seed(n_cards=0, n_questions=0, due=T, extra=None):
    import study
    d = study.load()
    d["courses"].setdefault("c1", {"id": "c1", "track": None, "title": "Synthetic", "created": 0, "done": []})   # 10.4.0-dev.2: reviews of a deleted course are hidden
    for i in range(n_cards):
        d["cards"][f"f-{i:03d}"] = {"front": f"Q{i}", "back": "A", "course": "c1", "lesson": "c1/l1", "module": "m1", "title": "L",
                                    "due": due.isoformat(), "times_right": 0, "done": False}
    for i in range(n_questions):
        d["reviews"][f"q{i:03d}"] = {"question": {"q": f"Missed {i}?"}, "skill": "SQL", "course": "c1", "due": due.isoformat(),
                                     "times_right": 0, "done": False, "lapses": 1}
    d["cards"].update(extra or {})
    study.save(d)


def test_four_buttons_schedule_and_log(data_root):
    import study
    _seed(1, extra={"old": {"front": "Old card", "back": "A", "course": "c1", "lesson": "c1/l1", "due": "2026-12-22", "times_right": 2,
                            "done": False}})
    g = study.grade_card("old", grade="good", today=T)
    assert g["interval"] == 17.5 and g["due"] == "2027-01-09" and g["ease"] == 2.5 and g["times_right"] == 3   # step 2 (7 days) x 2.5
    a = study.grade_card("f-000", grade="again", today=T)
    assert a["due"] == T.isoformat() and a["lapses"] == 1 and a["times_right"] == 0                         # Again: back today
    assert study.grade_card("f-000", remembered=True, today=T)["due"] == "2026-12-23"                       # two buttons still work
    log = study.load()["review_log"]
    assert [e["grade"] for e in log] == ["good", "again", "good"] and all(e["kind"] == "card" and e["day"] == T.isoformat() for e in log)
    try:
        study.grade_card("f-000", grade="perfect", today=T)
        raise AssertionError("an unknown grade must be refused")
    except study.StudyError:
        pass


def test_missed_questions_keep_their_old_timing(data_root):
    import study
    q = {"key": "rep9", "q": "Which?"}
    study.answer("SQL", q, False, today=T)
    assert study.load()["reviews"]["rep9"]["due"] == "2026-12-23"            # first miss: tomorrow, as before 9.8
    study.answer("SQL", q, False, today=T + timedelta(days=1))
    assert study.load()["reviews"]["rep9"]["due"] == "2026-12-23"            # missed again: the same day
    study.answer("SQL", q, True, today=T + timedelta(days=1))
    r = study.load()["reviews"]["rep9"]
    assert r["due"] == "2026-12-24" and r["times_right"] == 1
    assert [e["kind"] for e in study.load()["review_log"]] == ["question"] * 3


def test_due_today_queue_is_capped_and_oldest_first(data_root):
    import study
    _seed(40, 20, due=T - timedelta(days=3))
    _seed(0, extra={"future": {"front": "F", "back": "B", "course": "c1", "lesson": "c1/l1", "due": "2026-12-30", "times_right": 1, "done": False},
                    "retired": {"front": "R", "back": "B", "course": "c1", "lesson": "c1/l1", "due": "2026-12-01", "times_right": 5, "done": True}})
    r = study.review_today(T)
    assert r["count"] == 50 and r["waiting"] == 10 and r["cap"] == 50
    assert len(r["cards"]) + len(r["due"]) == 50
    assert r["forecast"][0] == 60 and r["forecast"][8] == 1 and len(r["forecast"]) == 30   # retired cards never come back
    assert r["stats"] == {"today": 0, "last_7": 0, "last_30": 0, "retention_30": None, "streak": 0}
    assert r["reminder"] is False                                                         # off by default (D9)


def test_api_grade_today_and_reminder(data_root):
    import main
    import os_service
    _seed(2)
    # 10.2: the page sends this PC's own offset (as os-ui.js does); offset 0 meant "UTC", which between midnight and
    # 05:30 India time is still yesterday, while grading correctly uses the local date
    from datetime import datetime
    off = round(datetime.now().astimezone().utcoffset().total_seconds() / 60)
    with TestClient(main.app) as c:
        today = c.get("/learn/review/today").json()
        assert today["count"] == 2 and today["reminder"] is False
        assert c.post("/learn/cards/f-000", json={"grade": "easy"}).json()["ease"] == 2.65
        assert c.post("/learn/cards/f-001", json={"grade": "perfect"}).status_code == 422
        assert c.post("/learn/cards/f-001", json={}).status_code == 422
        assert c.post("/learn/cards/f-001", json={"remembered": False}).json()["lapses"] == 1
        assert c.get("/learn/review/today").json()["stats"]["today"] == 2
        assert not [x for x in os_service.check_reminders(off)["due"] if x.get("kind") == "review"]   # off: no notice
        assert c.put("/learn/review/reminder", json={"on": True}).json() == {"reminder": True}
        first = [x for x in os_service.check_reminders(off)["due"] if x.get("kind") == "review"]
        assert len(first) == 1 and first[0]["count"] == 1 and first[0]["title"] == "1 review due"
        assert not [x for x in os_service.check_reminders(off)["due"] if x.get("kind") == "review"]   # once a day


def test_review_reminder_import_guard():
    """A Study problem never breaks the habit reminders."""
    import os_service
    assert os_service._review_reminder("2026-12-22", ["review|2026-12-22"]) == []
