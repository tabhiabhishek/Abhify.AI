"""career_intel.py: 7.6 Learning & Career Intelligence on this computer: My skills, the weekly learning report and saved jobs.

Additive:
- My skills and the weekly report are DERIVED from what Study (data/study.json) and career practice (data/career_mcq.json)
  already record. Nothing is written for them and nothing in Study changes.
- Saved jobs live in one new JSON file (data/jobs.json, in every backup), next to the other feature files. No database
  change, no account, no network. The job match reuses the Study skill rules (study_core.extract_skills).
Rules live in skills_core.py (shared with Web and Android).
"""
from __future__ import annotations

import threading
import uuid
from typing import Any

import career_mcq
import hub_core
import learning_core
import productivity
import skills_core
import study
import study_core

_lock = threading.RLock()
JOBS_EMPTY = {"schema": 1, "jobs": [], "declared": []}
MAX_JOBS, MAX_DECLARED = 300, 100


def _today(offset_min: int | None) -> int:
    import hub
    return hub_core.today(productivity._now(), hub.local_offset() if offset_min is None else offset_min)


# --------------------------------------------------------------------------- My skills (derived, read-only)
def inputs() -> dict[str, Any]:
    d = study.load()
    cards: dict[str, dict[str, int]] = {}
    for v in d["cards"].values():
        c = d["courses"].get(v.get("course") or "")
        if not c:
            continue
        m = next((m for m in study.course_outline(c)["modules"] if m["id"] == v.get("module")), None)
        skill = ((m or {}).get("skills") or [c["title"]])[0]           # the skill course MCQs count for (study.course_mcq)
        r = cards.setdefault(skill, {"total": 0, "learned": 0})
        r["total"] += 1
        r["learned"] += bool(v.get("done") or int(v.get("times_right", 0)) >= 2)
    reviews: dict[str, int] = {}
    for r in d["reviews"].values():
        if not r.get("done") and r.get("skill"):
            reviews[r["skill"]] = reviews.get(r["skill"], 0) + 1
    career: dict[str, dict[str, int]] = {}
    for a in career_mcq.load()["attempts"]:
        t = career.setdefault(a.get("topic") or "", {"answered": 0, "correct": 0})
        t["answered"] += 1
        t["correct"] += bool(a.get("correct"))
    career.pop("", None)
    return {"mcq": d["mcq"], "career": career, "lessons": study._lesson_progress(d), "cards": cards, "reviews": reviews}


def my_skills() -> dict[str, Any]:
    return skills_core.skills(inputs(), study.taxonomy())


def events(offset_min: int | None = None) -> list[dict[str, Any]]:
    """Dated study events already on record: lessons marked done (course history), study time per day, active days, and
    career MCQ answers. (Study MCQ answers are counted per skill without a date; they show up as active days.)"""
    import hub
    off = hub.local_offset() if offset_min is None else offset_min
    d = study.load()
    out: list[dict[str, Any]] = []
    for c in d["courses"].values():
        for h in c.get("history", []):
            if h.get("kind") == "done" and h.get("at"):
                out.append({"day": hub_core.today(int(h["at"]), off), "kind": "lesson", "n": 1})
        for iso, secs in (c.get("days") or {}).items():
            out.append({"day": hub_core.day_of(iso), "kind": "seconds", "n": int(secs or 0)})
    for iso in d.get("activity", []):
        out.append({"day": hub_core.day_of(iso), "kind": "active", "n": 0})
    for a in career_mcq.load()["attempts"]:
        if a.get("at"):
            out.append({"day": hub_core.today(int(a["at"]), off), "kind": "answer", "n": 1, "ok": int(bool(a.get("correct")))})
    return out


def weekly(offset_min: int | None = None) -> dict[str, Any]:
    r = skills_core.weekly(events(offset_min), _today(offset_min))
    s = my_skills()
    return {**r, "focus": s["focus"], "strongest": s["strongest"], "overall": s["overall"], "skills": len(s["skills"])}


# --------------------------------------------------------------------------- saved jobs
def _jobs() -> dict[str, Any]:
    d = productivity._load("jobs.json", JOBS_EMPTY)
    d.setdefault("jobs", [])
    d.setdefault("declared", [])
    return d


def jobs(offset_min: int | None = None) -> dict[str, Any]:
    d = _jobs()
    return {"jobs": d["jobs"], "declared": d["declared"], "pipeline": skills_core.pipeline(d["jobs"], _today(offset_min)),
            "stages": skills_core.STAGES}


def save_job(body: dict[str, Any], job_id: str | None = None) -> dict[str, Any]:
    with _lock:
        d = _jobs()
        now = productivity._now()
        if job_id:
            old = next((j for j in d["jobs"] if j["id"] == job_id), None)
            if not old:
                raise KeyError(job_id)
            j = skills_core.validate_job({**old, **{k: v for k, v in body.items() if k not in ("id", "created_at")}, "updated_at": now})
            d["jobs"] = [j if x["id"] == job_id else x for x in d["jobs"]]
        else:
            if len(d["jobs"]) >= MAX_JOBS:
                raise ValueError(f"You can save up to {MAX_JOBS} jobs.")
            j = skills_core.validate_job({**body, "id": f"j-{uuid.uuid4().hex[:10]}", "created_at": now, "updated_at": now})
            d["jobs"].append(j)
        productivity._save("jobs.json", d)
        return j


def delete_job(job_id: str) -> bool:
    with _lock:
        d = _jobs()
        n = len(d["jobs"])
        d["jobs"] = [j for j in d["jobs"] if j["id"] != job_id]
        if len(d["jobs"]) == n:
            return False
        productivity._save("jobs.json", d)
        return True


def set_declared(skills: list[str]) -> list[str]:
    """Skills you say you have (shown as 'have' in every job match). Free text, trimmed, no duplicates."""
    out: list[str] = []
    for s in skills or []:
        t = " ".join(str(s).split())[:80]
        if t and t.lower() not in {x.lower() for x in out}:
            out.append(t)
    with _lock:
        d = _jobs()
        d["declared"] = out[:MAX_DECLARED]
        productivity._save("jobs.json", d)
        return d["declared"]


def path() -> dict[str, Any]:
    """8.4 learning path: what to learn next, from My skills and every saved job with a description (read-only)."""
    d = _jobs()
    rows = my_skills()["skills"]
    tax = study.taxonomy()
    matches = [skills_core.job_match(j.get("text") or "", tax, rows, d["declared"]) for j in d["jobs"] if (j.get("text") or "").strip()]
    return skills_core.learning_path(rows, matches)


def check(text: str, resume_text: str = "") -> dict[str, Any]:
    """9.8 "what do I still need for this job?": the job match (My skills and the skills you listed; skills found in
    [resume_text] also count as yours for this check only, the résumé is not stored) plus each gap linked to the course
    module that teaches it (learning_core.job_gaps)."""
    if len((text or "").strip()) < 30:
        raise ValueError("Paste the job description (at least a few lines).")
    d = _jobs()
    tax = study.taxonomy()
    from_resume = study_core.find_skills(resume_text or "", tax) if (resume_text or "").strip() else []
    m = skills_core.job_match(text, tax, my_skills()["skills"], d["declared"] + from_resume)
    courses = [{"id": k, "track": c.get("track")} for k, c in study.load()["courses"].items()]
    return {**m, "gaps": learning_core.job_gaps(m, study.tracks()["tracks"], courses), "resume_skills": from_resume}


def match(job_id: str) -> dict[str, Any]:
    d = _jobs()
    j = next((x for x in d["jobs"] if x["id"] == job_id), None)
    if not j:
        raise KeyError(job_id)
    m = skills_core.job_match(j.get("text") or "", study.taxonomy(), my_skills()["skills"], d["declared"])
    courses = [{"id": k, "track": c.get("track")} for k, c in study.load()["courses"].items()]
    return {**m, "gaps": learning_core.job_gaps(m, study.tracks()["tracks"], courses)}     # 9.8: each gap linked to a module
