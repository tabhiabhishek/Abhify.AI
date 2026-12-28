"""10.1.0-dev.3 (owner): the 13 "AI Agents in Practice" modules are 13 separate courses with the catalogue titles exactly as
shown in the supplied screenshots (cut-off titles are not completed) and a mark that the outline was written by Abhify AI;
the old bundle stays for anyone who added it and its progress carries over once into a new course made from one of its
modules. Windows here; the Web runs the same scenarios (js/study_courses_dev3_harness.js); Android in StudyCoursesDev3Test.
Temp data root only (conftest data_root)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
NOTE = "Outline written by Abhify AI \u2014 not the original course's material."
SHOWN = {  # exactly as in the screenshots (2026-12-28), lessons listed
    "agt-prompt": ("Prompt Engineering 101", 10), "agt-pydata": ("Python, Pandas, ML & GenAI fo\u2026", 8),
    "agt-backend": ("AI for Backend Developers", 6), "agt-pdf": ("OpenDataLoader PDF", 5),
    "agt-rag": ("RAG Agents for E-commerce", 10), "agt-mcp": ("MCP & Tool Use for E-commerce", 10),
    "agt-langgraph": ("LangGraph for E-commerce", 10), "agt-crewai": ("CrewAI: E-commerce Agent Te\u2026", 10),
    "agt-harness": ("Agent Harnesses for Developers", 10), "agt-prod": ("Production AI Agents", 10),
    "agt-coach": ("Build an AI Interview Coach wit\u2026", 8), "agt-springai": ("Spring AI for E-Commerce", 8),
    "agt-fullstack": ("Full-Stack AI Agents: Java, Spr\u2026", 8),
}


def test_catalogue_titles_are_exactly_as_shown_and_the_outline_is_marked():
    t = {x["id"]: x for x in json.loads((ROOT / "backend" / "study_tracks.json").read_text(encoding="utf-8"))["tracks"]}
    for tid, (title, n) in SHOWN.items():
        tr = t[tid]
        assert tr["title"] == tr["catalogue"]["title"] == title, tid
        assert tr["catalogue"]["cut_off"] == title.endswith("\u2026"), tid                 # never completed by us
        assert tr["catalogue"]["lessons"] == n == len(tr["modules"][0]["lessons"]), tid
        assert tr["outline_by"] == "abhify" and "screenshot" in tr["catalogue"]["source"]
    assert t["agents"]["outline_by"] == "abhify" and t["agents"]["hidden"] is True
    assert all("catalogue" not in x and "outline_by" not in x for k, x in t.items() if not k.startswith("agt-") and k != "agents")


def test_the_note_is_shown_wherever_the_course_appears():
    web = (ROOT / "frontend" / "study-ui.js").read_text(encoding="utf-8")
    assert NOTE.replace("\u2014", "\\u2014") in web or NOTE in web
    assert web.count("sourceHtml(") >= 3                                       # Add list, My courses, course page
    kt = (ROOT / "android/app/src/main/java/ai/abhify/android/ui/StudyScreens.kt").read_text(encoding="utf-8")
    assert NOTE.replace("\u2014", "\\u2014") in kt or NOTE in kt
    assert kt.count("CourseSource(") >= 4                                      # Add list, My courses, course page (+ definition)
    svc = (ROOT / "android/app/src/main/java/ai/abhify/android/learn/StudyService.kt").read_text(encoding="utf-8")
    assert 't.optString("outline_by") == "abhify"' in svc and 't.optJSONObject("catalogue")' in svc


def test_web_runs_the_same_scenarios():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    out = subprocess.run([node, str(HERE / "js" / "study_courses_dev3_harness.js"), str(ROOT / "frontend")],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    res = json.loads(out.stdout.strip().splitlines()[-1])
    assert not res["failed"], res["failed"]
    assert res["passed"] >= 16


def test_three_copies_of_the_course_file_are_identical():
    b = (ROOT / "backend" / "study_tracks.json").read_bytes()
    assert (ROOT / "frontend" / "study-tracks.json").read_bytes() == b
    assert (ROOT / "android" / "app" / "src" / "main" / "assets" / "study_tracks.json").read_bytes() == b


def test_hidden_bundle_is_not_offered_and_groups_are_listed():
    web = (ROOT / "frontend" / "study-ui.js").read_text(encoding="utf-8")
    assert "!x.hidden && !mine.has(x.id)" in web and "if (tr.hidden) continue;" in web and "s-group" in web
    kt = (ROOT / "android/app/src/main/java/ai/abhify/android/ui/StudyScreens.kt").read_text(encoding="utf-8")
    assert "!it.hidden && it.id !in mine" in kt and "SectionTitle(g)" in kt
    st = (ROOT / "android/app/src/main/java/ai/abhify/android/ui/StudyState.kt").read_text(encoding="utf-8")
    assert "if (tr.hidden) continue" in st


def test_skill_never_points_at_the_hidden_bundle():
    import learning_core as lc
    tracks = json.loads((ROOT / "backend" / "study_tracks.json").read_text(encoding="utf-8"))["tracks"]
    for skill in ("RAG", "LangChain", "Spring Boot", "Prompt Engineering", "Large Language Models"):
        hit = lc.module_for_skill(skill, tracks)
        assert not hit or hit["track"] != "agents", skill
    # someone already studying the bundle still gets pointed into it
    hit = lc.module_for_skill("LangChain", tracks, started=["agents"])
    assert hit and hit["track"] == "agents"


def test_progress_carries_over_from_the_bundle(data_root):
    import study
    study.create_course(track="agents")
    rag = next(t for t in study.tracks()["tracks"] if t["id"] == "agt-rag")["modules"][0]
    pdf = next(t for t in study.tracks()["tracks"] if t["id"] == "agt-pdf")["modules"][0]
    l1, l2, other = rag["lessons"][0]["id"], rag["lessons"][1]["id"], pdf["lessons"][0]["id"]
    for lid in (l1, l2, other):
        study.set_done("c-agents", lid, True)
    d = study.load()
    d["lessons"][f"c-agents/{l1}"] = {"course": "c-agents", "lesson": l1, "title": "t", "markdown": "# saved", "at": 1, "model": "m", "prefs": ""}
    d["courses"]["c-agents"]["tests"] = {rag["id"]: {"last": 80, "best": 90, "taken": 2, "passed": True, "at": "2026-12-01"}}
    d["courses"]["c-agents"]["scores"] = {rag["id"]: {"answered": 4, "correct": 3}, pdf["id"]: {"answered": 1, "correct": 1}}
    study.save(d)
    before = json.dumps(study.load()["courses"]["c-agents"], sort_keys=True)

    c = study.create_course(track="agt-rag")
    assert c["id"] == "c-agt-rag" and sorted(c["done"]) == sorted([l1, l2])         # only this module's lessons
    assert c["tests"] == {rag["id"]: {"last": 80, "best": 90, "taken": 2, "passed": True, "at": "2026-12-01"}}
    assert c["scores"] == {rag["id"]: {"answered": 4, "correct": 3}}
    les = study.load()["lessons"][f"c-agt-rag/{l1}"]
    assert les["markdown"] == "# saved" and les["course"] == "c-agt-rag"
    assert c["history"][0]["kind"] == "carried"
    after = study.load()
    assert json.dumps(after["courses"]["c-agents"], sort_keys=True) == before               # the bundle course is untouched
    assert f"c-agents/{l1}" in after["lessons"]
    # adding it again returns the same course, nothing copied twice
    assert study.create_course(track="agt-rag")["done"] == c["done"]
    assert list(study.load()["courses"]).count("c-agt-rag") == 1
    assert sum(1 for v in study.load()["cards"].values() if v.get("lesson", "").endswith("/" + l1)) == 0   # no cards were invented
    # retrieved and listed (the Study page's list) with the catalogue title
    row = next(x for x in study.overview()["courses"] if x["id"] == "c-agt-rag")
    assert row["title"] == "RAG Agents for E-commerce" and row["done"] == 2 and row["total"] == len(rag["lessons"])
    assert any(x["id"] == "c-agents" for x in study.overview()["courses"])         # the bundle stays for its user


def test_no_bundle_means_a_fresh_course(data_root):
    import study
    c = study.create_course(track="agt-mcp")
    assert c["done"] == [] and "tests" not in c and "history" not in c
    assert study.create_course(track="swe")["done"] == []


def test_web_and_android_carry_over_the_same_parts():
    js = (ROOT / "frontend" / "study-local.js").read_text(encoding="utf-8")
    kt = (ROOT / "android/app/src/main/java/ai/abhify/android/learn/StudyService.kt").read_text(encoding="utf-8")
    assert "await carryOver(d, c);" in js and "for (const key of ['tests', 'scores'])" in js
    assert "carryOver(d, it); d.courses[it.id] = it" in kt
    for part in ("c.done = ", "c.exercises = ", "c.tests[k] = v", "c.scores[k] = v", "\"carried\""):
        assert part in kt, part
