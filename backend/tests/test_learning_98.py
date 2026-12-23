"""9.8 Learning & Career: the shared rules (learning_core.py) against learning_cases.json, and the JS port in Node.
The Kotlin port runs the same cases in Android's LearningCore98Test."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import learning_core as lc

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CASES = json.loads((HERE / "data" / "learning_cases.json").read_text(encoding="utf-8"))
TRACKS = json.loads((ROOT / "backend" / "study_tracks.json").read_text(encoding="utf-8"))["tracks"]
BANK = json.loads((ROOT / "backend" / "interview_bank.json").read_text(encoding="utf-8"))
MODS = {t["id"]: t["modules"] for t in TRACKS}


def test_the_cases_file_is_up_to_date():
    out = subprocess.run([shutil.which("python") or "python", str(HERE / "make_learning_cases.py")], capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    assert json.loads((HERE / "data" / "learning_cases.json").read_text(encoding="utf-8")) == CASES


def test_python_reproduces_every_case():
    for c in CASES["state"]:
        assert lc.srs_state(c["card"]) == c["state"]
    for c in CASES["next"]:
        assert lc.srs_next(c["state"], c["grade"], c["today"]) == c["next"]
    for c in CASES["fields"]:
        assert lc.review_fields(c["card"], c["grade"], c["today"], c["quiz"]) == c["fields"]
    for c in CASES["queue"]:
        assert lc.due_queue(c["items"], c["today"], c["cap"]) == c["queue"]
    for c in CASES["forecast"]:
        assert lc.forecast(c["items"], c["today"], c["days"]) == c["forecast"]
    for c in CASES["stats"]:
        assert lc.review_stats(c["log"], c["today"]) == c["stats"]
    for c in CASES["links"]:
        assert lc.module_for_skill(c["skill"], TRACKS, c["job"], c["started"]) == c["link"]
    for c in CASES["dashboards"]:
        assert lc.dashboard(c["input"], c["today"]) == c["dashboard"]
    for c in CASES["gaps"]:
        assert lc.job_gaps(c["match"], TRACKS, c["courses"]) == c["gaps"]
    for c in CASES["interviews"]:
        assert lc.interview_questions(BANK, c["track"], MODS.get(c["track"], []), c["module"], c["count"], c["asked"], c["competencies"], c["session_no"]) == c["questions"]
    for c in CASES["days"]:
        assert lc.day_series(c["events"], c["today"], c["days"]) == c["series"]
    for c in CASES["weeks"]:
        assert lc.week_series(c["events"], c["today"], c["weeks"]) == c["series"]
    for c in CASES["calendar"]:
        assert lc.calendar(c["events"], c["today"]) == c["calendar"]
    for c in CASES["trend"]:
        assert lc.trend(c["values"], c["tolerance"]) == c["trend"]


def test_the_three_track_copies_are_identical():
    ref = (ROOT / "backend" / "study_tracks.json").read_bytes()
    assert (ROOT / "frontend" / "study-tracks.json").read_bytes() == ref
    assert (ROOT / "android" / "app" / "src" / "main" / "assets" / "study_tracks.json").read_bytes() == ref
    bank = (ROOT / "backend" / "interview_bank.json").read_bytes()                          # dev.3: the written interview questions
    assert (ROOT / "frontend" / "interview-bank.json").read_bytes() == bank
    assert (ROOT / "android" / "app" / "src" / "main" / "assets" / "interview_bank.json").read_bytes() == bank


def test_the_genai_question_set():
    """About 60 written questions covering every module of the GenAI course, each with a 3-4 point answer outline."""
    qs = BANK["courses"]["genai"]
    mods = {m["id"] for m in MODS["genai"]}
    assert 55 <= len(qs) <= 70 and len({q["id"] for q in qs}) == len(qs)
    assert {q["module"] for q in qs} == mods                                                 # every module, nothing else
    assert all(3 <= len(q["outline"]) <= 4 and q["q"].endswith(("?", ".")) for q in qs)
    assert all(q["kind"] in ("concept", "practical", "design") for q in qs)
    assert sum(q["kind"] == "design" for q in qs) >= 10                                      # system design and architecture
    assert "http" not in json.dumps(BANK)


def test_js_reproduces_every_case():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    script = """
const m = await import(MOD);
const fs = require('fs');
const C = JSON.parse(fs.readFileSync(CASES, 'utf8'));
const T = JSON.parse(fs.readFileSync(TRACKS, 'utf8')).tracks;
const B = JSON.parse(fs.readFileSync(BANKF, 'utf8')); const TM = Object.fromEntries(T.map((t) => [t.id, t.modules]));
const failed = []; let passed = 0;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const ok = (c, w) => { if (c) passed++; else failed.push(w); };
for (const c of C.state) ok(same(m.srsState(c.card), c.state), ['state', c.card, m.srsState(c.card)]);
for (const c of C.next) ok(same(m.srsNext(c.state, c.grade, c.today), c.next), ['next', c.state, c.grade, m.srsNext(c.state, c.grade, c.today)]);
for (const c of C.fields) ok(same(m.reviewFields(c.card, c.grade, c.today, c.quiz), c.fields), ['fields', c.card, m.reviewFields(c.card, c.grade, c.today, c.quiz)]);
for (const c of C.queue) ok(same(m.dueQueue(c.items, c.today, c.cap), c.queue), ['queue', c.cap]);
for (const c of C.forecast) ok(same(m.forecast(c.items, c.today, c.days), c.forecast), ['forecast', c.days]);
for (const c of C.stats) ok(same(m.reviewStats(c.log, c.today), c.stats), ['stats', c.today, m.reviewStats(c.log, c.today)]);
for (const c of C.links) ok(same(m.moduleForSkill(c.skill, T, c.job, c.started), c.link), ['link', c.skill]);
for (const c of C.dashboards) ok(same(m.dashboard(c.input, c.today), c.dashboard), ['dashboard', m.dashboard(c.input, c.today)]);
for (const c of C.gaps) ok(same(m.jobGaps(c.match, T, c.courses), c.gaps), ['gaps', m.jobGaps(c.match, T, c.courses)]);
for (const c of C.interviews) ok(same(m.interviewQuestions(B, c.track, TM[c.track] || [], c.module, c.count, c.asked, c.competencies, c.session_no), c.questions), ['interview', c.track, c.module]);
for (const c of C.days) ok(same(m.daySeries(c.events, c.today, c.days), c.series), ['days', c.days]);
for (const c of C.weeks) ok(same(m.weekSeries(c.events, c.today, c.weeks), c.series), ['weeks', c.weeks]);
for (const c of C.calendar) ok(same(m.calendar(c.events, c.today), c.calendar), ['calendar']);
for (const c of C.trend) ok(m.trend(c.values, c.tolerance) === c.trend, ['trend', c.values]);
let refused = false; try { m.srsNext(C.next[0].state, 'perfect', '2026-12-22'); } catch { refused = true; } ok(refused, 'unknown grade');
console.log(JSON.stringify({ passed, failed }));
"""
    script = (script.replace("MOD", json.dumps((ROOT / "frontend" / "learning-core.js").resolve().as_uri()))
              .replace("CASES", json.dumps(str(HERE / "data" / "learning_cases.json")))
              .replace("TRACKS", json.dumps(str(ROOT / "frontend" / "study-tracks.json")))
              .replace("BANKF", json.dumps(str(ROOT / "frontend" / "interview-bank.json"))))
    out = subprocess.run([node, "--input-type=commonjs", "-e", f"(async () => {{ {script} }})().catch((e) => {{ console.error(e); process.exit(1); }})"],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.stdout.strip(), out.stderr
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["failed"] == [], r["failed"][:5]
    assert r["passed"] == sum(len(v) for v in CASES.values() if isinstance(v, list)) + 1
