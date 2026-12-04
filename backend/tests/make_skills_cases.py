"""Builds tests/data/skills_cases.json: inputs with HAND-CHECKED facts (asserted here first), then the Python reference output
(skills_core) recorded so the Web (skills-core.js) and Android (SkillsCore.kt) ports must match it exactly.
Run: backend\\.venv\\Scripts\\python backend\\tests\\make_skills_cases.py"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import hub_core as hc  # noqa: E402
import skills_core as kc  # noqa: E402
import study_core  # noqa: E402

TAX = json.loads((HERE.parent / "skills_taxonomy.json").read_text(encoding="utf-8"))["skills"]
TODAY = "2026-12-02"                       # Wednesday, epoch day 20789 (as hub_cases)
T = hc.day_of(TODAY)
assert T == 20789

# ---------------------------------------------------------------- score_of: hand-checked
SCORES = [
    {"name": "nothing", "args": [0, 0, 0, 0, 0, 0], "hand": 0},
    {"name": "10 answers 8 right only", "args": [10, 8, 0, 0, 0, 0], "hand": 80},
    {"name": "5 answers all right: half confidence", "args": [5, 5, 0, 0, 0, 0], "hand": 50},
    {"name": "lessons only 3 of 4", "args": [0, 0, 3, 4, 0, 0], "hand": 75},
    {"name": "cards only 1 of 3 (33.3)", "args": [0, 0, 0, 0, 3, 1], "hand": 33},
    {"name": "all parts", "args": [20, 15, 2, 4, 10, 5], "hand": 65},       # (60*750 + 30*500 + 10*500)/100 = 650/10 = 65
    {"name": "half rounds up", "args": [0, 0, 1, 8, 0, 0], "hand": 13},      # 125 permille -> 12.5 -> 13
    {"name": "done above total is capped", "args": [0, 0, 9, 4, 0, 0], "hand": 100},
]
for c in SCORES:
    assert kc.score_of(*c["args"]) == c["hand"], (c["name"], kc.score_of(*c["args"]))

# ---------------------------------------------------------------- skills
SKILLS = [
    {"name": "empty", "input": {}, "hand": {"skills": [], "overall": 0, "focus": []}},
    {"name": "study + career merged, course not started is hidden",
     "input": {"mcq": {"Python": {"answered": 6, "correct": 3}},
               "career": {"Python basics (Data course)": {"answered": 4, "correct": 4}, "Docker and Kubernetes": {"answered": 2, "correct": 1},
                          "  Negotiation   skills ": {"answered": 3, "correct": 3}},
               "lessons": {"Python": {"done": 2, "total": 8}, "SQL": {"done": 0, "total": 6}},
               "cards": {"Python": {"total": 4, "learned": 4}}, "reviews": {"Python": 2, "Go": 1}},
     # Python: 10 answers 7 right -> 700; lessons 250; cards 1000 -> (42000+7500+10000)/100 = 595 -> 60 (half up)
     "hand": {"python": 60, "listed": ["Docker", "Kubernetes", "Negotiation skills", "Python"], "hidden": ["SQL", "Go"]}},
    {"name": "focus prefers skills with enough evidence",
     "input": {"mcq": {"SQL": {"answered": 12, "correct": 3}, "Go": {"answered": 1, "correct": 0}, "Rust": {"answered": 30, "correct": 27}}},
     "hand": {"focus": ["SQL"], "strongest": ["Rust"]}},
    {"name": "correct above answered is capped", "input": {"mcq": {"Java": {"answered": 2, "correct": 9}}}, "hand": {"java": 20}},
]
for c in SKILLS:
    r = kc.skills(c["input"], TAX)
    h = c["hand"]
    if "skills" in h:
        assert r["skills"] == h["skills"] and r["overall"] == h["overall"] and r["focus"] == h["focus"]
    if "python" in h:
        rows = {x["skill"]: x for x in r["skills"]}
        assert rows["Python"]["score"] == h["python"] and rows["Python"]["answered"] == 10 and rows["Python"]["to_review"] == 2, rows["Python"]
        assert sorted(rows) == h["listed"] and not set(h["hidden"]) & set(rows), sorted(rows)
    if "focus" in h and "skills" not in h:
        assert r["focus"] == h["focus"] and r["strongest"] == h["strongest"], r
    if "java" in h:
        assert r["skills"][0]["score"] == h["java"] and r["skills"][0]["correct"] == 2

# ---------------------------------------------------------------- weekly report (Monday 2026-11-30 .. Wed 2026-12-02)
EVENTS = [
    {"day": T, "kind": "lesson", "n": 2}, {"day": T, "kind": "seconds", "n": 1500},
    {"day": T - 1, "kind": "answer", "n": 5, "ok": 4}, {"day": T - 2, "kind": "active", "n": 0},
    {"day": T - 3, "kind": "lesson", "n": 1}, {"day": T - 9, "kind": "answer", "n": 4, "ok": 1}, {"day": T - 9, "kind": "seconds", "n": 59},
    {"day": T - 10, "kind": "lesson", "n": 0}, {"day": T + 1, "kind": "lesson", "n": 5}, {"day": T - 30, "kind": "answer", "n": 9, "ok": 9},
]
WEEKLY = {"events": EVENTS, "today": T}
w = kc.weekly(EVENTS, T)
assert w["week_start"] == "2026-11-30" and w["this"] == {"active_days": 3, "lessons": 2, "minutes": 25, "answered": 5, "correct": 4, "accuracy": 80}
assert w["last"] == {"active_days": 2, "lessons": 1, "minutes": 0, "answered": 4, "correct": 1, "accuracy": 25}, w["last"]
assert kc.weekly([], T)["this"]["accuracy"] is None

# ---------------------------------------------------------------- jobs
JD = """Senior Data Engineer
Requirements:
- 5 years of Python and SQL
- Docker in production
Nice to have:
- Kubernetes
- Go
"""
ROWS = kc.skills({"mcq": {"Python": {"answered": 10, "correct": 9}, "Docker": {"answered": 10, "correct": 5}}}, TAX)["skills"]
MATCH = [{"name": "listed, strong, weak, missing", "text": JD, "rows": ROWS, "declared": ["sql "]},
         {"name": "no recognised skills", "text": "Friendly team, great coffee.", "rows": [], "declared": []}]
m = kc.job_match(JD, TAX, ROWS, ["sql "])
assert [(x["skill"], x["status"]) for x in m["required"]] == [("Python", "have"), ("SQL", "have"), ("Docker", "weak")], m
assert [(x["skill"], x["status"]) for x in m["preferred"]] == [("Kubernetes", "missing"), ("Go", "missing")]
assert m["match"] == 67 and m["study_next"] == ["Docker", "Kubernetes", "Go"]
assert kc.job_match("Friendly team", TAX, [], [])["match"] is None

JOBS = [{"id": "j1", "stage": "applied", "next_date": "2026-12-01"}, {"id": "j2", "stage": "interview", "next_date": "2026-12-05"},
        {"id": "j3", "stage": "saved", "next_date": "2026-12-03"}, {"id": "j4", "stage": "rejected", "next_date": "2026-11-01"},
        {"id": "j5", "stage": "offer"}, {"id": "j6", "stage": "saved", "next_date": "2026-12-20"}]
p = kc.pipeline(JOBS, T)
assert p["overdue"] == ["j1"] and p["upcoming"] == ["j3", "j2"] and p["active"] == 4 and p["counts"]["rejected"] == 1

VALID = [{"name": "trimmed", "job": {"title": "  Data   Engineer ", "company": " Acme ", "stage": "applied", "applied_on": "2026-11-20"}},
         {"name": "no title", "job": {"title": "  "}}, {"name": "bad stage", "job": {"title": "x", "stage": "hired"}},
         {"name": "bad date", "job": {"title": "x", "next_date": "2026-02-30"}}, {"name": "too long", "job": {"title": "x", "text": "a" * 20001}}]


def _valid(job):
    try:
        v = kc.validate_job(job)
        return {k: v[k] for k in ("title", "company", "stage", "applied_on", "next_date", "notes", "next_step")}
    except ValueError:
        return "error"


assert _valid(VALID[0]["job"])["title"] == "Data Engineer" and [_valid(c["job"]) for c in VALID[1:]] == ["error"] * 4

# ---------------------------------------------------------------- 8.4 learning path (hand-checked)
PROWS = [{"skill": "Python", "score": 85}, {"skill": "SQL", "score": 35}, {"skill": "Statistics", "score": 55}, {"skill": "Docker", "score": None},
         {"skill": "Excel", "score": 20}, {"skill": "Git", "score": 70}]
PMATCH = [{"required": [{"skill": "SQL", "status": "weak"}, {"skill": "Kubernetes", "status": "missing"}, {"skill": "Python", "status": "have"}],
           "preferred": [{"skill": "Statistics", "status": "weak"}]},
          {"required": [{"skill": "Kubernetes", "status": "missing"}], "preferred": [{"skill": "SQL", "status": "weak"}]}]
P1 = kc.learning_path(PROWS, PMATCH)
assert [x["skill"] for x in P1["steps"]] == ["Kubernetes", "SQL", "Statistics", "Excel"]      # jobs first (weight 4, 3, 1), then weak Excel
assert P1["steps"][0] == {"skill": "Kubernetes", "action": "learn", "score": None, "reason": "Asked for by 2 saved jobs · not practised yet"}
assert P1["steps"][1]["reason"] == "Asked for by 2 saved jobs · your score 35 (Needs work)" and P1["steps"][3]["reason"] == "Your score 20 (Needs work)"
P2 = kc.learning_path(PROWS, [])
assert [x["skill"] for x in P2["steps"]] == ["Excel", "SQL", "Statistics"] and P2["jobs_considered"] == 0      # Git 70 = Strong, Docker no score
PATH = [{"rows": PROWS, "matches": PMATCH}, {"rows": PROWS, "matches": []}, {"rows": [], "matches": []}]

out = {
    "today": TODAY,
    "scores": [{"name": c["name"], "args": c["args"], "expect": kc.score_of(*c["args"])} for c in SCORES],
    "skills": [{"name": c["name"], "input": c["input"], "expect": kc.skills(c["input"], TAX)} for c in SKILLS],
    "career_skills": [{"topic": t, "expect": kc.career_skills(t, TAX)} for t in ["Python basics (Data course)", "  Negotiation   skills ", "", "Docker and Kubernetes"]],
    "weekly": {**WEEKLY, "expect": w},
    "weekly_empty": {"today": T, "expect": kc.weekly([], T)},
    "match": [{**c, "expect": kc.job_match(c["text"], TAX, c["rows"], c["declared"])} for c in MATCH],
    "pipeline": {"jobs": JOBS, "today": T, "expect": p},
    "validate": [{**c, "expect": _valid(c["job"])} for c in VALID],
    "path": [{**c, "expect": kc.learning_path(c["rows"], c["matches"])} for c in PATH],
    "levels": [{"score": s, "expect": kc.level(s)} for s in (0, 39, 40, 69, 70, 100)],
}
assert study_core.MAX_GAPS == 12
(HERE / "data" / "skills_cases.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print("ok", len(out["scores"]), len(out["skills"]), len(out["match"]), len(out["validate"]))
