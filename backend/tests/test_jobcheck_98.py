"""9.8 dev.4 Windows: "what do I still need for this job?": have / weak / missing from My skills (and, for this check only,
a pasted résumé), each gap linked to the module that teaches it and to your course for that track. Temp data folder only."""
from fastapi.testclient import TestClient

JD = ("Senior GenAI Engineer. Required: Python, RAG, Large Language Models, Docker and prompt engineering. "
      "Nice to have: Kubernetes and LangChain. You will build retrieval pipelines for enterprise search.")


def test_check_links_each_gap_to_a_module(data_root):
    import career_intel
    import study
    r = career_intel.check(JD)
    assert r["required"] and all(g["status"] in ("weak", "missing") for g in r["gaps"])
    rag = next(g for g in r["gaps"] if g["skill"] == "RAG")
    assert rag["link"]["track"] == "genai" and rag["link"]["module"] == "genai-rag" and rag["course_id"] is None   # not started yet
    assert [g["required"] for g in r["gaps"]] == sorted((g["required"] for g in r["gaps"]), reverse=True)        # required first
    cid = study.create_course(track="genai")["id"]
    assert next(g for g in career_intel.check(JD)["gaps"] if g["skill"] == "RAG")["course_id"] == cid           # your course
    assert r["resume_skills"] == []


def test_resume_counts_for_this_check_only(data_root):
    import career_intel
    r = career_intel.check(JD, "Five years of Python and Docker in production.")
    assert {"Python", "Docker"} <= set(r["resume_skills"])
    assert not any(g["skill"] in ("Python", "Docker") for g in r["gaps"])
    assert any(g["skill"] == "Docker" for g in career_intel.check(JD)["gaps"])                                 # not stored
    for f in data_root.rglob("*"):                                                                           # never written anywhere
        assert not f.is_file() or b"Five years" not in f.read_bytes(), f


def test_api_check_and_saved_job_match(data_root):
    import main
    with TestClient(main.app) as c:
        r = c.post("/career/check", json={"text": JD}).json()
        assert r["match"] is not None and r["gaps"]
        assert c.post("/career/check", json={"text": "short"}).status_code == 400
        j = c.post("/career/jobs", json={"title": "GenAI Engineer", "text": JD}).json()
        m = c.get(f"/career/jobs/{j['id']}/match").json()
        assert m["gaps"] == r["gaps"] and m["required"] == r["required"]                                        # the same check
