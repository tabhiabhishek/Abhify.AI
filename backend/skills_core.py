"""skills_core.py: 7.6 Learning & Career Intelligence rules (pure). Same rules as frontend/skills-core.js (Web) and Android
learn/SkillsCore.kt; shared cases in tests/data/skills_cases.json.

- My skills: one mastery score per skill from what is already recorded (Study MCQ answers, career MCQ answers, lessons done,
  flashcards learned, missed questions waiting for review). Nothing new is stored; scores are derived on demand.
  Weights: MCQ accuracy 60 (counted fully only after 10 answers, as Study readiness does), lessons 30, flashcards 10.
  A part with no evidence is left out and the others are re-weighted. Integers only (identical on every platform).
- Weekly learning report: this week (Monday to today) next to last week, from dated study events.
- Jobs (Windows and Web): saved job descriptions with an application stage and a skill-gap match that reuses
  study_core.extract_skills (the same taxonomy rules on all three platforms).
Days are epoch days (days since 1970-01-01), as in hub_core.
"""
from __future__ import annotations

from typing import Any

import hub_core as hc
import study_core as sc

W_MCQ, W_LESSONS, W_CARDS = 60, 30, 10
FULL_AFTER = 10                                             # MCQ answers before accuracy counts fully (as skill_score)
STAGES = ["saved", "applied", "interview", "offer", "rejected", "withdrawn"]
ACTIVE = ("saved", "applied", "interview")
MAX_JOB_TEXT = 20000
HAVE_AT, WEAK_AT = 70, 40


def level(score: int) -> str:
    return "Needs work" if score < WEAK_AT else "Developing" if score < HAVE_AT else "Strong"


def confidence(evidence: int) -> str:
    return "low" if evidence < 5 else "medium" if evidence < 20 else "high"


def score_of(answered: int, correct: int, lessons_done: int, lessons_total: int, cards: int, learned: int) -> int:
    parts = []
    if answered > 0:
        parts.append((W_MCQ, (correct * min(answered, FULL_AFTER) * 1000) // (answered * FULL_AFTER)))
    if lessons_total > 0:
        parts.append((W_LESSONS, (min(lessons_done, lessons_total) * 1000) // lessons_total))
    if cards > 0:
        parts.append((W_CARDS, (min(learned, cards) * 1000) // cards))
    if not parts:
        return 0
    w = sum(p[0] for p in parts)
    total = sum(p[0] * p[1] for p in parts)
    return (total * 200 + w * 1000) // (2 * w * 1000)


def _add(acc: dict, skill: str, key: str, n: int) -> None:
    acc.setdefault(skill, {"answered": 0, "correct": 0, "lessons_done": 0, "lessons_total": 0, "cards": 0, "cards_learned": 0,
                           "to_review": 0})[key] += max(0, int(n))


def career_skills(topic: str, taxonomy: list[dict]) -> list[str]:
    """A career MCQ topic counts for every taxonomy skill it names; a topic naming none counts as itself."""
    found = sc.find_skills(topic or "", taxonomy)
    t = " ".join(str(topic or "").split())[:80]
    return found or ([t] if t else [])


def skills(inputs: dict[str, Any], taxonomy: list[dict]) -> dict[str, Any]:
    """inputs: mcq {skill: {answered, correct}} (Study), career {topic: {answered, correct}}, lessons {skill: {done, total}},
    cards {skill: {total, learned}}, reviews {skill: count}. A skill is listed once it has any evidence of practice
    (answers, lessons done or cards); lesson totals alone (a course not started) don't list it."""
    acc: dict[str, dict] = {}
    for s, m in (inputs.get("mcq") or {}).items():
        _add(acc, s, "answered", m.get("answered", 0))
        _add(acc, s, "correct", m.get("correct", 0))
    for topic, m in (inputs.get("career") or {}).items():
        for s in career_skills(topic, taxonomy):
            _add(acc, s, "answered", m.get("answered", 0))
            _add(acc, s, "correct", m.get("correct", 0))
    for s, l in (inputs.get("lessons") or {}).items():
        _add(acc, s, "lessons_done", l.get("done", 0))
        _add(acc, s, "lessons_total", l.get("total", 0))
    for s, c in (inputs.get("cards") or {}).items():
        _add(acc, s, "cards", c.get("total", 0))
        _add(acc, s, "cards_learned", c.get("learned", 0))
    for s, n in (inputs.get("reviews") or {}).items():
        _add(acc, s, "to_review", n)
    rows = []
    for s, a in acc.items():
        a["correct"] = min(a["correct"], a["answered"])
        evidence = a["answered"] + a["lessons_done"] + a["cards"]
        if evidence == 0:
            continue
        sc_ = score_of(a["answered"], a["correct"], a["lessons_done"], a["lessons_total"], a["cards"], a["cards_learned"])
        rows.append({"skill": s, "score": sc_, "level": level(sc_), "confidence": confidence(evidence), **a})
    rows.sort(key=lambda r: (-r["score"], r["skill"]))
    sure = [r for r in rows if r["confidence"] != "low"] or rows
    focus = [r["skill"] for r in sorted(sure, key=lambda r: (r["score"], r["skill"])) if r["score"] < HAVE_AT][:3]
    strongest = [r["skill"] for r in rows if r["score"] >= HAVE_AT][:3]
    overall = (sum(r["score"] for r in rows) * 2 + len(rows)) // (2 * len(rows)) if rows else 0
    return {"skills": rows, "overall": overall, "focus": focus, "strongest": strongest,
            "counts": {"strong": sum(r["level"] == "Strong" for r in rows), "developing": sum(r["level"] == "Developing" for r in rows),
                       "needs_work": sum(r["level"] == "Needs work" for r in rows)}}


# --------------------------------------------------------------------------- weekly learning report
def _period(events: list[dict], first: int, last: int) -> dict[str, Any]:
    days, lessons, seconds, answered, correct = set(), 0, 0, 0, 0
    for e in events:
        d = int(e["day"])
        if not first <= d <= last:
            continue
        n = max(0, int(e.get("n", 0)))
        if e["kind"] == "active" or n > 0:
            days.add(d)
        if e["kind"] == "lesson":
            lessons += n
        elif e["kind"] == "seconds":
            seconds += n
        elif e["kind"] == "answer":
            answered += n
            correct += min(n, max(0, int(e.get("ok", 0))))
    return {"active_days": len(days), "lessons": lessons, "minutes": seconds // 60, "answered": answered, "correct": correct,
            "accuracy": hc.pct(correct, answered) if answered else None}


def weekly(events: list[dict], today: int) -> dict[str, Any]:
    """events: [{day, kind: active | lesson | seconds | answer, n, ok}]. This week = Monday..today; last week = the 7 days before."""
    monday = today - hc.weekday(today)
    this, last = _period(events, monday, today), _period(events, monday - 7, monday - 1)
    return {"week_start": hc.iso_of(monday), "today": hc.iso_of(today), "this": this, "last": last,
            "change": {k: this[k] - last[k] for k in ("active_days", "lessons", "minutes", "answered")}}


# --------------------------------------------------------------------------- jobs (Windows and Web)
def validate_job(job: dict[str, Any]) -> dict[str, Any]:
    title = " ".join(str(job.get("title") or "").split())
    if not title:
        raise ValueError("Give the job a title.")
    stage = job.get("stage") or "saved"
    if stage not in STAGES:
        raise ValueError("Unknown application stage.")
    for k in ("applied_on", "next_date"):
        if job.get(k):
            hc.day_of(str(job[k]))
    text = str(job.get("text") or "")
    if len(text) > MAX_JOB_TEXT:
        raise ValueError("The job description is too long (20,000 characters at most).")
    return {**job, "title": title[:120], "company": " ".join(str(job.get("company") or "").split())[:120], "stage": stage,
            "text": text.strip(), "notes": str(job.get("notes") or "").strip()[:2000],
            "next_step": " ".join(str(job.get("next_step") or "").split())[:200],
            "applied_on": job.get("applied_on") or None, "next_date": job.get("next_date") or None}


def job_match(text: str, taxonomy: list[dict], mastery_rows: list[dict], declared: list[str]) -> dict[str, Any]:
    """Each skill the job asks for is 'have' (you listed it, or My skills shows it Strong), 'weak' (My skills shows it
    Developing or Needs work) or 'missing' (no evidence). match = required skills you have, as a percentage."""
    ex = sc.extract_skills(text or "", taxonomy)
    mine = {r["skill"]: r["score"] for r in mastery_rows}
    dec = {str(s).strip().lower() for s in declared if str(s).strip()}

    def row(s: str) -> dict[str, Any]:
        score = mine.get(s)
        status = "have" if s.lower() in dec or (score is not None and score >= HAVE_AT) else "weak" if score is not None else "missing"
        return {"skill": s, "status": status, "score": score}
    req, pref = [row(s) for s in ex["required"]], [row(s) for s in ex["preferred"]]
    have = sum(r["status"] == "have" for r in req)
    study = [r["skill"] for r in req if r["status"] != "have"] + [r["skill"] for r in pref if r["status"] != "have"]
    return {"required": req, "preferred": pref, "match": hc.pct(have, len(req)) if req else None, "study_next": study[:sc.MAX_GAPS]}


def pipeline(jobs: list[dict], today: int) -> dict[str, Any]:
    counts = {s: 0 for s in STAGES}
    overdue, upcoming = [], []
    for j in jobs:
        counts[j.get("stage") or "saved"] = counts.get(j.get("stage") or "saved", 0) + 1
        if (j.get("stage") or "saved") in ACTIVE and j.get("next_date"):
            d = hc.day_of(j["next_date"])
            if d < today:
                overdue.append(j["id"])
            elif d <= today + 7:
                upcoming.append((d, j["id"]))
    return {"counts": counts, "active": sum(counts[s] for s in ACTIVE), "overdue": overdue,
            "upcoming": [i for _, i in sorted(upcoming)]}


# --------------------------------------------------------------------------- 8.4 learning path
MAX_PATH = 6


def learning_path(rows: list[dict], matches: list[dict], limit: int = MAX_PATH) -> dict[str, Any]:
    """What to learn next, in order, each step with its reason. First the skills your saved jobs ask for and you don't
    have yet (required counts double, never-practised before weak, then the lower score), then your weakest practised
    skills (My skills below Strong). action: "learn" (no practice yet) or "practise" (a score exists). Read-only; same
    rule and cases as skills-core.js learningPath and Android SkillsCore.learningPath (skills_cases.json "path")."""
    score = {r["skill"]: r.get("score") for r in rows}
    need: dict[str, dict[str, Any]] = {}
    for m in matches or []:
        seen: set[str] = set()
        for weight, part in ((2, m.get("required") or []), (1, m.get("preferred") or [])):
            for r in part:
                s = r.get("skill")
                if not s or r.get("status") == "have" or s in seen:
                    continue
                seen.add(s)
                n = need.setdefault(s, {"weight": 0, "jobs": 0, "missing": False})
                n["weight"] += weight
                n["jobs"] += 1
                n["missing"] = n["missing"] or r.get("status") == "missing" or score.get(s) is None
    steps: list[dict[str, Any]] = []
    for s, n in sorted(need.items(), key=lambda kv: (-kv[1]["weight"], not kv[1]["missing"], score.get(kv[0]) or 0, kv[0].lower())):
        sc_ = None if n["missing"] else score.get(s)
        jobs_txt = f"Asked for by {n['jobs']} saved job" + ("" if n["jobs"] == 1 else "s")
        steps.append({"skill": s, "action": "learn" if sc_ is None else "practise", "score": sc_,
                      "reason": jobs_txt + (" · not practised yet" if sc_ is None else f" · your score {sc_} ({level(sc_)})")})
    for r in sorted(rows, key=lambda r: (r.get("score") if r.get("score") is not None else 999, str(r["skill"]).lower())):
        s, v = r["skill"], r.get("score")
        if v is None or v >= HAVE_AT or s in need:
            continue
        steps.append({"skill": s, "action": "practise", "score": v, "reason": f"Your score {v} ({level(v)})"})
    return {"steps": steps[:limit], "jobs_considered": len(matches or [])}
