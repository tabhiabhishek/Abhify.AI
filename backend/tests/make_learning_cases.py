"""Generates backend/tests/data/learning_cases.json from learning_core (the reference); the JS and Kotlin ports must
reproduce it. Hand-checked expectations are asserted first. Run: python backend/tests/make_learning_cases.py"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import learning_core as lc  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = pathlib.Path(__file__).parent / "data" / "learning_cases.json"
TRACKS = json.loads((ROOT / "backend" / "study_tracks.json").read_text(encoding="utf-8"))["tracks"]
T = "2026-12-22"

# ---------------------------------------------------------------- review: migration from the 7.2 ladder
LEGACY = [{}, {"times_right": 0, "lapses": 2}, {"times_right": 1}, {"times_right": 3, "lapses": 1}, {"times_right": 5, "done": True},
          {"times_right": 9}, {"ease": 2.1, "interval": 12.5, "lapses": 1, "reviews": 7}, {"ease": 1.3, "interval": None}]
assert lc.srs_state({"times_right": 1}) == {"interval": 3.0, "ease": 2.5, "lapses": 0, "reviews": 1}       # step 1 was "3 days"
assert lc.srs_state({"times_right": 5, "done": True})["interval"] == 30.0
assert lc.srs_state({})["interval"] == 0.0

# ---------------------------------------------------------------- review: the four buttons
NEXT = []
for st in [{"interval": 0.0, "ease": 2.5, "lapses": 0, "reviews": 0}, {"interval": 1.0, "ease": 2.5, "lapses": 0, "reviews": 1},
           {"interval": 3.0, "ease": 2.5, "lapses": 0, "reviews": 2}, {"interval": 10.0, "ease": 1.35, "lapses": 2, "reviews": 9},
           {"interval": 150.0, "ease": 2.9, "lapses": 0, "reviews": 20}, {"interval": 0.4, "ease": 1.3, "lapses": 5, "reviews": 12}]:
    for g in lc.GRADES:
        NEXT.append((st, g))
n = lc.srs_next({"interval": 3.0, "ease": 2.5, "lapses": 0, "reviews": 2}, "good", T)
assert n["interval"] == 7.5 and n["due"] == "2026-12-30"                         # 3 x 2.5 = 7.5 -> 8 days (half up)
assert lc.srs_next({"interval": 10.0, "ease": 2.5, "lapses": 0, "reviews": 3}, "again", T) == {"interval": 0.0, "ease": 2.3, "lapses": 1, "reviews": 4, "due": T}
assert lc.srs_next({"interval": 150.0, "ease": 2.9, "lapses": 0, "reviews": 1}, "easy", T)["interval"] == 180.0
assert lc.srs_next({"interval": 0.0, "ease": 2.5, "lapses": 0, "reviews": 0}, "easy", T)["due"] == "2026-12-25"
assert lc.legacy_grade(True) == "good" and lc.legacy_grade(False) == "again"
FIELDS = [({}, "again", True), ({"lapses": 1, "times_right": 0, "due": T}, "again", True), ({}, "again", False),
          ({"times_right": 2, "due": T}, "good", False), ({"times_right": 5, "done": True}, "hard", False),
          ({"ease": 2.0, "interval": 4.0, "lapses": 1, "reviews": 3, "times_right": 1}, "easy", True)]
assert lc.review_fields({}, "again", T, quiz=True)["due"] == "2026-12-23"            # a first quiz miss: tomorrow, as before 9.8
assert lc.review_fields({"lapses": 1}, "again", T, quiz=True)["due"] == T            # missed again: the same day, as before
assert lc.review_fields({"times_right": 2}, "good", T) == {"interval": 17.5, "ease": 2.5, "lapses": 0, "reviews": 3, "due": "2027-01-09",
                                                           "times_right": 3, "done": False}   # step 2 (7 days) x 2.5
try:
    lc.srs_next(NEXT[0][0], "perfect", T)
    raise AssertionError("an unknown grade must be refused")
except ValueError:
    pass

# ---------------------------------------------------------------- the queue, the forecast, the log and statistics
ITEMS = [{"id": "c3", "due": "2026-12-20"}, {"id": "c1", "due": "2026-12-22"}, {"id": "c2", "due": None}, {"id": "c4", "due": "2026-12-23"},
         {"id": "c5", "due": "2027-01-30"}, {"id": "c6", "due": "2026-12-10", "retired": True}, {"id": "c0", "due": "2026-12-20"}]
QUEUES = [(ITEMS, 50), (ITEMS, 2), ([], 50)]
assert lc.due_queue(ITEMS, T) == {"today": ["c2", "c0", "c3", "c1"], "waiting": 0}
assert lc.due_queue(ITEMS, T, 2) == {"today": ["c2", "c0"], "waiting": 2}
assert lc.forecast(ITEMS, T, 3) == [4, 1, 0]
LOG = [{"day": "2026-12-19", "grade": "good"}, {"day": "2026-12-20", "grade": "again"}, {"day": "2026-12-21", "grade": "good"},
       {"day": "2026-12-21", "grade": "hard"}, {"day": "2026-11-01", "grade": "again"}, {"day": "2026-12-22", "grade": "easy"}]
HALF = [{"day": T, "grade": "again"}] + [{"day": T, "grade": "good"}] * 7            # 7 of 8 = 87.5 % -> 88 (half up everywhere)
STATS = [(LOG, T), (LOG, "2026-12-23"), (LOG[:4], T), ([], T), (HALF, T)]
assert lc.review_stats(HALF, T)["retention_30"] == 88
assert lc.review_stats(LOG, T) == {"today": 1, "last_7": 5, "last_30": 5, "retention_30": 80, "streak": 4}
assert lc.review_stats(LOG[:4], T)["streak"] == 3                                    # nothing yet today: counted to yesterday
assert lc.review_stats(LOG, "2026-12-24")["streak"] == 0
assert lc.log_append([{"day": "a"}, {"day": "b"}], {"day": "c"}, 2) == [{"day": "b"}, {"day": "c"}]

# ---------------------------------------------------------------- job gaps -> the module that teaches them
GENAI_JOB = ["rag", "large language models", "langchain", "prompt engineering", "python"]
CLOUD_JOB = ["docker", "kubernetes", "aws", "ci/cd", "terraform"]
LINKS = [("RAG", GENAI_JOB, []), ("RAG", [], []), ("RAG", GENAI_JOB, ["aiml"]), ("Docker", CLOUD_JOB, []), ("Docker", GENAI_JOB, []),
         ("Python", GENAI_JOB, []), ("Python", [], []), ("Quantum knitting", GENAI_JOB, []), ("", [], []), ("system design", [], [])]
r = lc.module_for_skill("RAG", TRACKS, GENAI_JOB)
assert r["track"] == "genai" and r["module"] == "genai-rag", r                      # GenAI skills go to the GenAI course
assert lc.module_for_skill("RAG", TRACKS, GENAI_JOB, ["aiml"])["track"] == "aiml"     # a course you've started comes first
assert lc.module_for_skill("Docker", TRACKS, CLOUD_JOB)["track"] == "cloud"
assert lc.module_for_skill("Quantum knitting", TRACKS, GENAI_JOB) is None

# ---------------------------------------------------------------- job check (dev.4)
def _row(s, st, sc=None):
    return {"skill": s, "status": st, "score": sc}
M1 = {"required": [_row("Python", "have", 80), _row("RAG", "weak", 55), _row("Docker", "missing"), _row("Large Language Models", "missing")],
      "preferred": [_row("Kubernetes", "missing"), _row("LangChain", "weak", 45), _row("RAG", "weak", 55), _row("Quantum knitting", "missing")]}
M2 = {"required": [_row("SQL", "have", 90)], "preferred": []}
GAPS = [(M1, []), (M1, [{"id": "c-1", "track": "genai"}, {"id": "c-2", "track": "cloud"}, {"id": "c-3", "track": "genai"}]),
        (M1, [{"id": "c-9", "track": None}]), (M2, []), ({}, [])]
g1 = lc.job_gaps(M1, TRACKS, [])
assert [g["skill"] for g in g1] == ["Docker", "Large Language Models", "RAG", "Kubernetes", "Quantum knitting", "LangChain"]   # required, missing first
assert next(g for g in g1 if g["skill"] == "RAG")["link"]["module"] == "genai-rag" and all(g["course_id"] is None for g in g1)
assert next(g for g in g1 if g["skill"] == "Quantum knitting")["link"] is None
g2 = lc.job_gaps(M1, TRACKS, GAPS[1][1])
assert next(g for g in g2 if g["skill"] == "RAG")["course_id"] == "c-1" and next(g for g in g2 if g["skill"] == "Docker")["course_id"] in ("c-1", "c-2")
assert lc.job_gaps(M2, TRACKS) == [] and lc.job_gaps({}, TRACKS) == []

# ---------------------------------------------------------------- course practice interview (dev.3)
BANK = json.loads((ROOT / "backend" / "interview_bank.json").read_text(encoding="utf-8"))
COMPS = json.loads((ROOT / "backend" / "study_tracks.json").read_text(encoding="utf-8"))["competencies"]
MODS = {t["id"]: t["modules"] for t in TRACKS}
INTERVIEWS = [("genai", None, 6, [], COMPS, 0), ("genai", "genai-rag", 4, ["g-rag-1", "g-rag-2"], COMPS, 1), ("genai", "genai-cloud", 8, [], COMPS, 2),
              ("aiml", None, 5, [], COMPS, 0), ("genai", None, 12, ["g-py-1", "g-llm-1"], COMPS, 3), ("genai", "genai-mcp", 3, [], [], 0),
              ("genai", "nope", 6, [], COMPS, 0)]
iv = lc.interview_questions(BANK, "genai", MODS["genai"], None, 6, [], COMPS, 0)
assert [q["kind"] for q in iv] == ["technical"] * 3 + ["behavioural"] + ["technical"] * 2               # 1 STAR in 4, after the 3rd
assert [q["id"] for q in iv if q["kind"] == "technical"] == ["g-py-1", "g-llm-1", "g-pr-1", "g-rag-1", "g-vec-1"]   # across modules
assert iv[0]["outline"] and iv[3]["competency"] == COMPS[0]["id"]
rag = lc.interview_questions(BANK, "genai", MODS["genai"], "genai-rag", 4, ["g-rag-1", "g-rag-2"], COMPS, 1)
assert [q.get("id") for q in rag] == ["g-rag-3", "g-rag-4", "g-rag-5", None] and rag[3]["competency"] == COMPS[1]["id"]   # not asked before first
assert len([q for q in lc.interview_questions(BANK, "genai", MODS["genai"], "genai-cloud", 8, [], COMPS, 2) if q["kind"] == "technical"]) == 3
ai = lc.interview_questions(BANK, "aiml", MODS["aiml"], None, 5, [], COMPS, 0)
assert ai[0]["id"].startswith("lesson:") and ai[0]["question"].startswith("Explain ") and ai[0]["outline"] == []   # no written set: lessons
assert lc.interview_questions(BANK, "genai", MODS["genai"], "nope", 6, [], COMPS, 0) == [{"kind": "behavioural", "competency": COMPS[0]["id"], "question": COMPS[0]["question"]}]   # unknown module: only the STAR question

# ---------------------------------------------------------------- dashboard series
EVENTS = [{"day": "2026-12-22", "n": 3}, {"day": "2026-12-22", "n": 2}, {"day": "2026-12-20", "n": 1}, {"day": "2026-12-08", "n": 12},
          {"day": "2026-09-01", "n": 4}, {"day": "2026-12-21"}]
assert lc.day_series(EVENTS, T, 3) == [{"day": "2026-12-20", "n": 1}, {"day": "2026-12-21", "n": 1}, {"day": "2026-12-22", "n": 5}]
assert lc.week_series(EVENTS, T, 3)[-1] == {"start": "2026-12-16", "n": 7} and lc.week_series(EVENTS, T, 3)[0]["n"] == 12
assert [lc.heat_level(x) for x in (0, 1, 2, 3, 5, 6, 9, 10, 99)] == [0, 1, 1, 2, 2, 3, 3, 4, 4]
assert len(lc.calendar(EVENTS, T)) == 84 and lc.calendar(EVENTS, T)[-1]["level"] == 2
TRENDS = [([3.0, 3.0, 4.0, 4.5], 0.25), ([4.0, 3.0], 0.25), ([3.0, 3.1, 3.0, 3.2], 0.25), ([3.0], 0.25), ([50, 60, 70], 5.0)]
assert [lc.trend(v, t) for v, t in TRENDS] == ["up", "down", "flat", None, "up"]

# ---------------------------------------------------------------- the Learning progress page (dev.5)
DASH = {"courses": [{"id": "c-1", "title": "GenAI", "done": 7, "total": 58}, {"id": "c-2", "title": "Cloud", "done": 0, "total": 0}],
        "review_items": ITEMS, "review_log": LOG + [{"day": "2026-12-20", "grade": "good"}],
        "lesson_days": ["2026-12-22", "2026-12-22", "2026-12-15", "2026-11-03"],
        "interviews": [{"course": "c-1", "title": "GenAI", "day": "2026-12-01", "percent": 40}, {"course": "c-1", "title": "GenAI", "day": "2026-12-20", "percent": 70},
                       {"course": "c-1", "title": "GenAI", "day": "2026-12-10", "percent": 55}, {"course": "c-2", "title": "Cloud", "day": "2026-12-21", "percent": None}],
        "active_days": ["2026-12-18", "2026-12-22", "2026-12-18"]}
DASHES = [(DASH, T), ({}, T)]
db = lc.dashboard(DASH, T)
assert db["courses"][0]["percent"] == 12 and db["courses"][1]["percent"] == 0                     # 7/58 = 12.07 %
assert db["reviews"]["due"] == 4 and db["reviews"]["per_day"][-1] == {"day": T, "n": 1}
assert db["reviews"]["per_day_text"] == "Reviews per day, last 14 days: 6 in all, most on 2026-12-20 (2)."
assert db["lessons"]["per_week"][-1]["n"] == 2 and db["lessons"]["total"] == 4                    # Dec 16-22 has 2, Dec 15 is the week before
assert db["interviews"] == [{"course": "c-1", "title": "GenAI", "scores": [40, 55, 70], "trend": "up"}]   # oldest first; unscored left out
assert db["calendar"][-1] == {"day": T, "n": 3, "level": 2} and next(d for d in db["calendar"] if d["day"] == "2026-12-18")["n"] == 1
assert db["active_days"] == 10 and db["calendar_text"] == "Active on 10 of the last 84 days."
assert lc.dashboard({}, T)["reviews"]["per_day_text"] == "Reviews per day, last 14 days: none yet."

cases = {
    "about": "9.8 Learning & Career rules. Generated by tests/make_learning_cases.py from learning_core.py; the JS and Kotlin ports must match.",
    "state": [{"card": c, "state": lc.srs_state(c)} for c in LEGACY],
    "next": [{"state": s, "grade": g, "today": T, "next": lc.srs_next(s, g, T)} for s, g in NEXT],
    "fields": [{"card": c, "grade": g, "today": T, "quiz": q, "fields": lc.review_fields(c, g, T, q)} for c, g, q in FIELDS],
    "queue": [{"items": it, "today": T, "cap": cap, "queue": lc.due_queue(it, T, cap)} for it, cap in QUEUES],
    "forecast": [{"items": ITEMS, "today": T, "days": d, "forecast": lc.forecast(ITEMS, T, d)} for d in (3, 30)],
    "stats": [{"log": lg, "today": d, "stats": lc.review_stats(lg, d)} for lg, d in STATS],
    "links": [{"skill": s, "job": j, "started": st, "link": lc.module_for_skill(s, TRACKS, j, st)} for s, j, st in LINKS],
    "dashboards": [{"input": i, "today": t, "dashboard": lc.dashboard(i, t)} for i, t in DASHES],
    "gaps": [{"match": m, "courses": c, "gaps": lc.job_gaps(m, TRACKS, c)} for m, c in GAPS],
    "interviews": [{"track": t, "module": m, "count": n, "asked": a, "competencies": c, "session_no": s,
                    "questions": lc.interview_questions(BANK, t, MODS.get(t, []), m, n, a, c, s)} for t, m, n, a, c, s in INTERVIEWS],
    "days": [{"events": EVENTS, "today": T, "days": d, "series": lc.day_series(EVENTS, T, d)} for d in (3, 14)],
    "weeks": [{"events": EVENTS, "today": T, "weeks": w, "series": lc.week_series(EVENTS, T, w)} for w in (3, 8)],
    "calendar": [{"events": EVENTS, "today": T, "calendar": lc.calendar(EVENTS, T)}],
    "trend": [{"values": v, "tolerance": t, "trend": lc.trend(v, t)} for v, t in TRENDS],
}
OUT.write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print(f"wrote {OUT} ({sum(len(v) for v in cases.values() if isinstance(v, list))} cases)")
