"""7.6 Learning & Career, 7.7 Knowledge & Research, 7.8 Personal AI Agents (Windows): the shared cases (Python reference),
My skills derived from what Study/career practice record (read-only), the weekly report, saved jobs and the job match;
research notebooks (pins, citation check, local-model brief, nothing online); Abhi actions (off by default, permission +
per-type switch, preview, approval, activity log without content, undo). API, backups, corrupt files. No database change."""
import json
import zipfile
from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"
SK = json.loads((DATA / "skills_cases.json").read_text(encoding="utf-8"))
RC = json.loads((DATA / "research_cases.json").read_text(encoding="utf-8"))
AC = json.loads((DATA / "actions_cases.json").read_text(encoding="utf-8"))


def _tax():
    return json.loads((Path(__file__).parent.parent / "skills_taxonomy.json").read_text(encoding="utf-8"))["skills"]


# --------------------------------------------------------------------------- shared cases
def test_skills_cases():
    import skills_core as kc
    tax = _tax()
    for c in SK["scores"]:
        assert kc.score_of(*c["args"]) == c["expect"], c["name"]
    for c in SK["skills"]:
        assert kc.skills(c["input"], tax) == c["expect"], c["name"]
    for c in SK["career_skills"]:
        assert kc.career_skills(c["topic"], tax) == c["expect"]
    assert kc.weekly(SK["weekly"]["events"], SK["weekly"]["today"]) == SK["weekly"]["expect"]
    for c in SK["path"]:                                                         # 8.4 learning path
        assert kc.learning_path(c["rows"], c["matches"]) == c["expect"]
    for c in SK["match"]:
        assert kc.job_match(c["text"], tax, c["rows"], c["declared"]) == c["expect"], c["name"]
    assert kc.pipeline(SK["pipeline"]["jobs"], SK["pipeline"]["today"]) == SK["pipeline"]["expect"]


def test_research_cases():
    import research_core as rc
    for c in RC["freshness"]:
        assert rc.freshness(c["day"], RC["today"]) == c["expect"]
    for c in RC["check"]:
        assert rc.check(c["text"], c["n"]) == c["expect"], c["name"]
    for c in RC["prompt"]:
        assert rc.prompt(c["question"], c["pins"], c["notes"]) == c["expect"]


def test_actions_cases():
    import actions_core as ac
    for c in AC["parse"]:
        assert ac.parse(c["text"], AC["today"], c["platform"]) == c["expect"], c["text"]
    for c in AC["ics"]:
        assert ac.ics_of(c["params"], c["uid"]) == c["expect"]
    for c in AC["enabled"]:
        assert ac.enabled_actions(c["settings"], c["platform"], c["permission"]) == c["expect"]


def test_case_files_are_current():
    """The case files are exactly what the generators (with their hand-checked asserts) produce today."""
    import subprocess
    import sys
    for name in ("skills", "research", "actions"):
        before = (DATA / f"{name}_cases.json").read_bytes()
        subprocess.run([sys.executable, str(Path(__file__).parent / f"make_{name}_cases.py")], check=True, capture_output=True)
        assert (DATA / f"{name}_cases.json").read_bytes() == before, name


# --------------------------------------------------------------------------- 7.6 My skills (derived), weekly report, jobs
def test_my_skills_are_derived_and_read_only(migrated):
    import career_intel
    import career_mcq
    import local_file_service as lfs
    import study
    study.answer("Python", {"q": "What is a list?"}, True)
    study.answer("Python", {"q": "What is a dict?"}, False)
    career_mcq.record_answer("k1", "Docker and Kubernetes", "medium", "topic:docker", True)
    before = {p.name: p.read_bytes() for p in lfs.data_dir().iterdir() if p.is_file()}
    s = career_intel.my_skills()
    rows = {r["skill"]: r for r in s["skills"]}
    assert rows["Python"]["answered"] == 2 and rows["Python"]["correct"] == 1 and rows["Python"]["to_review"] == 1
    assert rows["Docker"]["answered"] == 1 and rows["Kubernetes"]["answered"] == 1
    w = career_intel.weekly(330)
    assert w["this"]["answered"] == 1 and w["this"]["active_days"] >= 1 and w["focus"] == s["focus"]
    after = {p.name: p.read_bytes() for p in lfs.data_dir().iterdir() if p.is_file()}
    assert after == before                                                         # nothing written to build them


def test_jobs_store_match_and_api(migrated):
    from fastapi.testclient import TestClient
    import database as db
    import local_file_service as lfs
    import main
    import study
    for _ in range(10):
        study.answer("Python", {"q": "x"}, True)
    c = TestClient(main.app)
    assert c.post("/career/jobs", json={"title": " "}).status_code == 422
    assert c.post("/career/jobs", json={"title": "x", "stage": "hired"}).status_code == 422
    assert c.post("/career/jobs", json={"title": "x", "next_date": "2026-02-30"}).status_code == 422
    j = c.post("/career/jobs", json={"title": " Data  Engineer ", "company": "Acme", "text": "Requirements:\n- Python and SQL\nNice to have:\n- Go"}).json()
    assert j["title"] == "Data Engineer" and j["stage"] == "saved"
    assert c.put("/career/declared", json={"skills": ["sql", " SQL ", "Go"]}).json() == {"declared": ["sql", "Go"]}
    m = c.get(f"/career/jobs/{j['id']}/match").json()
    # Python: 10 of 10 answers right but no Study lessons done -> 67 (lessons count 30%, as in Study readiness): still developing
    assert [(r["skill"], r["status"], r["score"]) for r in m["required"]] == [("Python", "weak", 67), ("SQL", "have", None)] and m["match"] == 50
    assert m["study_next"] == ["Python"]
    assert c.patch(f"/career/jobs/{j['id']}", json={"stage": "applied", "applied_on": "2026-11-20"}).json()["stage"] == "applied"
    assert c.patch("/career/jobs/j-nope", json={"stage": "applied"}).status_code == 404
    assert c.get("/career/jobs/j-nope/match").status_code == 404
    r = c.get("/career/jobs", params={"offset": 330}).json()
    assert r["pipeline"]["counts"]["applied"] == 1 and r["stages"][0] == "saved"
    assert c.get("/career/skills").json()["skills"][0] == {**c.get("/career/skills").json()["skills"][0], "skill": "Python", "score": 67, "level": "Developing"}
    assert c.get("/career/weekly", params={"offset": 330}).json()["week_start"]
    z = zipfile.ZipFile(lfs.create_backup("t", schema_version=db.SCHEMA_VERSION))
    assert "data/jobs.json" in z.namelist()
    assert db.SCHEMA_VERSION == 7
    assert c.delete(f"/career/jobs/{j['id']}").json() == {"deleted": j["id"]} and c.delete(f"/career/jobs/{j['id']}").status_code == 404
    (lfs.data_dir() / "jobs.json").write_text("{bad", encoding="utf-8")
    assert c.get("/career/jobs").json()["jobs"] == []
    assert any(p.name.startswith("jobs.corrupt-") for p in lfs.data_dir().iterdir())


# --------------------------------------------------------------------------- 7.7 research notebooks
def test_notebooks_pins_and_brief_use_the_local_model_only(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import database as db
    import local_file_service as lfs
    import main
    import study
    seen = {}

    async def fake_text(prompt, model):
        seen["prompt"], seen["model"] = prompt, model
        return "The Q3 report says revenue grew [S1]. The budget was cut by half."
    monkeypatch.setattr(study, "_text", fake_text)
    c = TestClient(main.app)
    assert c.post("/research/notebooks", json={"title": "  "}).status_code == 422
    nb = c.post("/research/notebooks", json={"title": "Q3", "question": "What changed?"}).json()
    assert c.post(f"/research/notebooks/{nb['id']}/draft").status_code == 422                       # no sources yet
    p = c.post(f"/research/notebooks/{nb['id']}/pins", json={"kind": "document", "ref": "q3.pdf#1", "title": "Q3 report", "excerpt": "Revenue grew 8%.", "day": 20700}).json()
    assert p["pins"][0]["n"] == 1 and p["pins"][0]["freshness"]
    assert c.post(f"/research/notebooks/{nb['id']}/pins", json={"kind": "website", "ref": "x"}).status_code == 422
    assert len(c.post(f"/research/notebooks/{nb['id']}/pins", json={"kind": "document", "ref": "q3.pdf#1"}).json()["pins"]) == 1
    b = c.post(f"/research/notebooks/{nb['id']}/draft", params={"model": "@gemini:gemini-2.5-flash"}).json()["brief"]
    assert seen["model"] is None                                                                       # a cloud model choice -> local default
    assert "[S1] (document) Q3 report: Revenue grew 8%." in seen["prompt"] and "Question: What changed?" in seen["prompt"]
    assert b["check"]["uncited"] == [1] and b["check"]["cited"] == [1] and not b["check"]["ok"]
    assert c.delete(f"/research/notebooks/{nb['id']}/pins/0").json()["brief"]["stale"] is True
    assert c.get("/research/notebooks").json()["notebooks"][0]["has_brief"] is True
    assert c.get("/research/search", params={"q": "revenue"}).json()["allowed"] is False                # search follows its own permission
    z = zipfile.ZipFile(lfs.create_backup("t", schema_version=db.SCHEMA_VERSION))
    assert "data/notebooks.json" in z.namelist()
    assert c.delete(f"/research/notebooks/{nb['id']}").json() == {"deleted": nb["id"]}
    assert c.get(f"/research/notebooks/{nb['id']}").status_code == 404


# --------------------------------------------------------------------------- 7.8 Abhi actions
def test_actions_are_off_by_default_and_need_permission_and_switch(migrated):
    from fastapi.testclient import TestClient
    import consent
    import main
    consent.ensure_initialized()
    c = TestClient(main.app)
    s = c.get("/actions/settings").json()
    assert s["permission"] is False and not any(s["enabled"].values()) and "task.create" not in s["enabled"]
    assert "actions.propose.local" in consent.view()["undecided"]                                     # asked, never assumed
    assert c.post("/actions/propose", json={"text": "add goal Ship 7.8"}).json() == {"proposal": None}
    consent.set_grant("actions.propose.local", True)
    assert c.post("/actions/propose", json={"text": "add goal Ship 7.8"}).json() == {"proposal": None}   # switch still off
    assert c.put("/actions/settings", json={"enabled": {"task.create": True}}).status_code == 422          # Android only
    c.put("/actions/settings", json={"enabled": {"goal.create": True}})
    p = c.post("/actions/propose", json={"text": "add goal Ship 7.8"}).json()["proposal"]
    assert p["preview"] == 'Create the goal "Ship 7.8"' and c.get("/goals").json()["goals"] == []        # nothing done yet
    assert c.post(f"/actions/{p['id']}/apply", json={}).status_code == 403                                 # needs approved=true
    consent.set_grant("actions.propose.local", False)
    assert c.post(f"/actions/{p['id']}/apply", json={"approved": True}).status_code == 403                 # revoked in between
    assert c.get("/goals").json()["goals"] == []
    consent.set_grant("actions.propose.local", True)
    assert c.post("/actions/propose", json={"text": "remember that I like tea"}).json() == {"proposal": None}


def test_actions_run_log_without_content_and_undo(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import consent
    import database as db
    import local_file_service as lfs
    import main
    import memory_service as mem
    consent.ensure_initialized()
    consent.set_grant("actions.propose.local", True)
    c = TestClient(main.app)
    c.put("/actions/settings", json={"enabled": {a: True for a in ("goal.create", "habit.create", "habit.check", "focus.start", "calendar.add", "memory.save")}})
    texts = ["add goal Secret goal", "add habit Secret habit", "check off habit secret habit", "start focus 25 min on secret work",
             "add event Secret dentist tomorrow at 9am", "save memory: secret locker code is 4711"]
    for t in texts:
        p = c.post("/actions/propose", json={"text": t}).json()["proposal"]
        r = c.post(f"/actions/{p['id']}/apply", json={"approved": True})
        assert r.status_code == 200 and r.json()["entry"]["status"] == "done", (t, r.text)
    assert c.post("/actions/propose", json={"text": "check off habit secret habit"}).json()["proposal"]["blocked"]
    raw = (lfs.data_dir() / "actions.json").read_text(encoding="utf-8")
    assert "ecret" not in raw and "4711" not in raw                                                         # no content in the log
    assert c.get("/goals").json()["goals"][0]["title"] == "Secret goal"
    assert any(e["title"] == "Secret dentist" for e in c.get("/calendar/events").json()["events"])
    assert any(m["content"] == "secret locker code is 4711" for m in mem.list_memories())
    log = c.get("/actions/log").json()["log"]
    assert len(log) == 6 and all(e["can_undo"] for e in log) and set(log[0]) == {"id", "action", "status", "at", "ref", "label", "can_undo"}
    for e in log:
        assert c.post(f"/actions/log/{e['id']}/undo").status_code == 200, e
    assert c.get("/goals").json()["goals"] == [] and c.get("/habits").json()["habits"] == []
    assert not any(e["title"] == "Secret dentist" for e in c.get("/calendar/events").json()["events"])
    assert not any(m["content"] == "secret locker code is 4711" for m in mem.list_memories())
    assert c.post(f"/actions/log/{log[0]['id']}/undo").status_code == 422                                    # only once
    p = c.post("/actions/propose", json={"text": "add goal x"}).json()["proposal"]
    assert c.post(f"/actions/{p['id']}/decline").json()["entry"]["status"] == "declined"
    assert c.post(f"/actions/{p['id']}/apply", json={"approved": True}).status_code == 404                  # a declined proposal is gone
    z = zipfile.ZipFile(lfs.create_backup("t", schema_version=db.SCHEMA_VERSION))
    assert "data/actions.json" in z.namelist()
    assert c.delete("/actions/log").json() == {"log": []}


def test_chat_and_agent_behaviour_unchanged_when_off():
    """The chat path only gains a hook that returns early when actions are off; the existing project agent is untouched."""
    root = Path(__file__).parent.parent.parent
    app = (root / "frontend" / "app.js").read_text(encoding="utf-8")
    hook = "  if (!reuse && !regenerate && !direct && await abhiAction(text)) return;"   # 10.3: skipped only when already routed
    i = app.index("async function sendChat(")
    assert app.index("  if (!reuse) addMsg('user', esc(text));", i) < app.index(hook, i) < app.index("  if (state.engine === 'device') return deviceChat(text, { speakAnswer });", i)
    ui = (root / "frontend" / "actions-ui.js").read_text(encoding="utf-8")
    assert "if (web() && !(await local.permission())) return false;" in ui and "catch { return false; }" in ui
    import insights
    assert {t for t in insights.TOOLS} >= {"project.read", "doc.link", "next.add"}                         # Agent 2.0 kept


def test_8_4_learning_path_route_reads_skills_and_saved_jobs(tmp_path, monkeypatch):
    import local_file_service as lfs
    monkeypatch.setenv("ABHIFY_DATA_DIR", str(tmp_path))
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    r = c.get("/career/path").json()
    assert set(r) == {"steps", "jobs_considered"} and r["jobs_considered"] == 0
    c.post("/career/jobs", json={"title": "Data engineer", "text": "Required: Python, SQL, Kubernetes. Nice to have: Docker."})
    r = c.get("/career/path").json()
    assert r["jobs_considered"] == 1 and r["steps"] and all(set(s) == {"skill", "action", "score", "reason"} for s in r["steps"])
    assert any("Asked for by 1 saved job" in s["reason"] for s in r["steps"])
