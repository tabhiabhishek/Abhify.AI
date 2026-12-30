"""10.4.0-dev.2 (B1, B6): deleting a course also removes its missed questions from Due today and its practice interviews,
and items a course deleted by an older version left on disk are hidden. Career MCQs with an online model choice are
written by the model on this computer instead (they used to fail with "not installed"). Synthetic data in a temp folder."""
import asyncio
from datetime import date

import pytest


def _miss(study, cid, key):
    study.answer("SQL", {"key": key, "q": f"Synthetic question {key}?"}, False, today=date(2026, 12, 1), course_id=cid)


def test_deleting_a_course_removes_its_due_questions_and_interviews(data_root):
    import study
    keep = study.create_course(track="swe")["id"]
    gone = study.create_course(track="aiml")["id"]
    _miss(study, keep, "k1")
    _miss(study, gone, "g1")
    _miss(study, gone, "g2")
    d = study.load()
    d.setdefault("mocks", []).extend([{"id": "m1", "course_id": gone}, {"id": "m2", "course_id": keep}])
    study.save(d)
    today = date(2026, 12, 5)
    assert {r["key"] for r in study.due_reviews(today)} == {"k1", "g1", "g2"}

    assert study.delete_course(gone) is True
    d = study.load()
    assert set(d["reviews"]) == {"k1"}
    assert [m["id"] for m in d["mocks"]] == ["m2"]
    assert [r["key"] for r in study.due_reviews(today)] == ["k1"]
    rt = study.review_today(today)
    assert [q["key"] for q in rt["due"]] == ["k1"] and rt["count"] == 1


def test_items_left_by_a_course_deleted_in_an_older_version_are_hidden(data_root):
    import study
    keep = study.create_course(track="swe")["id"]
    _miss(study, keep, "k1")
    d = study.load()                                  # what an older version left: a review of a course that is gone
    d["reviews"]["old1"] = {**d["reviews"]["k1"], "course": "c-deleted-long-ago"}
    study.save(d)
    today = date(2026, 12, 5)
    assert [r["key"] for r in study.due_reviews(today)] == ["k1"]
    assert [q["key"] for q in study.review_today(today)["due"]] == ["k1"]
    assert "old1" in study.load()["reviews"]          # hidden, never deleted on its own (it goes with a backup restore)


def test_a_question_without_a_course_still_comes_back(data_root):
    import study
    study.answer("SQL", {"key": "free1", "q": "No course?"}, False, today=date(2026, 12, 1))
    assert [r["key"] for r in study.due_reviews(date(2026, 12, 5))] == ["free1"]


@pytest.mark.parametrize("choice", ["@groq:llama-3.3-70b-versatile", "gpt-oss:120b-cloud"])
def test_career_mcqs_with_an_online_model_choice_use_the_model_on_this_computer(data_root, monkeypatch, choice):
    import career_mcq
    import main
    import ollama_location
    monkeypatch.setattr(ollama_location, "endpoint_is_local", lambda: True)
    seen = {}

    async def fake_generate(mode, topic, document, level, difficulty, count, model, avoid):
        seen["model"] = model
        return {"questions": []}
    monkeypatch.setattr(career_mcq, "generate", fake_generate)
    asyncio.run(main.career_mcq_batch(main.CareerMcqIn(topic="SQL joins", model=choice)))
    assert seen["model"] is None                      # None = the default model on this computer; nothing goes online
