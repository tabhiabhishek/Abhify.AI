"""9.8 Learning & Career: shared rules (the reference). Ported to frontend/learning-core.js and Android learn/LearningCore.kt;
backend/tests/data/learning_cases.json (from tests/make_learning_cases.py) pins all three. Pure functions, no I/O.

- Review (D2): one four-button scheduler (Again / Hard / Good / Easy), SM-2-like, with the same steps as Android's Srs
  (ease 1.3-3.0, at most 180 days) but in whole days, as Study cards are. Existing cards keep their due day; on their
  next review they start from the interval of their old step (migration, no data loss). Again brings a card back the
  same day. One "Due today" queue with a daily cap (D4), a 30-day forecast, a capped review log and statistics.
- Job gaps (D6): each skill a job asks for is linked to the course module that teaches it best.
- Dashboard (D7): day and week series, a 12-week activity calendar and a score trend, from the user's own records.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

GRADES = ("again", "hard", "good", "easy")
LEGACY_STEPS = [1, 3, 7, 14, 30]          # the 7.2 ladder (study_core.REVIEW_STEPS)
EASE_START, EASE_MIN, EASE_MAX = 2.5, 1.3, 3.0
MAX_DAYS = 180.0
DAILY_CAP = 50
LOG_MAX = 5000
MATURE_DAYS = 21.0


def _day(s: str) -> date:
    return date.fromisoformat(s)


def _plus(today: str, days: int) -> str:
    return (_day(today) + timedelta(days=days)).isoformat()


def _round_days(x: float) -> int:
    """Half up, the same in every language (Python's round() would round half to even)."""
    return int(x + 0.5)


# ---------------------------------------------------------------- review
def srs_state(card: dict[str, Any]) -> dict[str, Any]:
    """The scheduler state of a card or missed question. A card from before 9.8 (no ease) starts from its old step."""
    if card.get("ease") is not None:
        return {"interval": float(card.get("interval") or 0.0), "ease": float(card["ease"]), "lapses": int(card.get("lapses") or 0),
                "reviews": int(card.get("reviews") or 0)}
    t = int(card.get("times_right") or 0)
    if card.get("done") or t >= len(LEGACY_STEPS):
        interval = float(LEGACY_STEPS[-1])
    elif t > 0:
        interval = float(LEGACY_STEPS[t])
    else:
        interval = 0.0
    lapses = int(card.get("lapses") or 0)
    return {"interval": interval, "ease": EASE_START, "lapses": lapses, "reviews": t + lapses}


def srs_next(state: dict[str, Any], grade: str, today: str) -> dict[str, Any]:
    """The state after one answer, with the next due day. Unknown grades are refused."""
    if grade not in GRADES:
        raise ValueError("grade must be again, hard, good or easy")
    i, e = float(state["interval"]), float(state["ease"])
    lapses = int(state["lapses"])
    if grade == "again":
        i, e, lapses = 0.0, max(EASE_MIN, e - 0.20), lapses + 1
    elif grade == "hard":
        i, e = max(1.0, i * 1.2), max(EASE_MIN, e - 0.15)
    elif grade == "good":
        i = 1.0 if i < 1.0 else 3.0 if i < 3.0 else i * e
    else:
        i, e = (3.0 if i < 1.0 else i * e * 1.3), min(EASE_MAX, e + 0.15)
    i = min(i, MAX_DAYS)
    due = today if grade == "again" else _plus(today, max(1, _round_days(i)))
    return {"interval": i, "ease": e, "lapses": lapses, "reviews": int(state["reviews"]) + 1, "due": due}


def review_fields(card: dict[str, Any], grade: str, today: str, quiz: bool = False) -> dict[str, Any]:
    """The fields saved on a card or missed question after one answer: srs_next, plus times_right and done kept for
    older readers (times_right counts right answers in a row; nothing is retired any more). A quiz question missed for
    the first time comes back tomorrow, as before 9.8; a repeated miss comes back the same day."""
    n = srs_next(srs_state(card), grade, today)
    if quiz and grade == "again" and int(card.get("lapses") or 0) == 0:
        n["due"] = _plus(today, 1)
    return {**n, "times_right": 0 if grade == "again" else int(card.get("times_right") or 0) + 1, "done": False}


def legacy_grade(correct: bool) -> str:
    """The two-button answer (and a quiz answer): "I remembered" / right = Good, "Not yet" / wrong = Again."""
    return "good" if correct else "again"


def mature(interval: float) -> bool:
    return float(interval) >= MATURE_DAYS


def due_queue(items: list[dict[str, Any]], today: str, cap: int = DAILY_CAP) -> dict[str, Any]:
    """Today's reviews, oldest first (a missing due day counts as due), at most [cap]; the rest wait for the next days."""
    due = sorted((it for it in items if not it.get("retired") and (it.get("due") is None or it["due"] <= today)),
                 key=lambda it: (it.get("due") or "", str(it["id"])))
    return {"today": [str(it["id"]) for it in due[:cap]], "waiting": max(0, len(due) - cap)}


def forecast(items: list[dict[str, Any]], today: str, days: int = 30) -> list[int]:
    """Reviews due on each of the next [days] days; index 0 also counts everything overdue."""
    out = [0] * days
    t = _day(today)
    for it in items:
        if it.get("retired"):
            continue
        d = it.get("due")
        k = 0 if d is None else (_day(d) - t).days
        if k < days:
            out[max(0, k)] += 1
    return out


def log_append(log: list[dict[str, Any]], entry: dict[str, Any], cap: int = LOG_MAX) -> list[dict[str, Any]]:
    return (list(log) + [entry])[-cap:]


def review_stats(log: list[dict[str, Any]], today: str) -> dict[str, Any]:
    """Reviews today / last 7 / last 30 days, how many were remembered in the last 30 days (anything but Again), and
    the streak of days with at least one review (ending today, or yesterday when nothing was reviewed yet today)."""
    t = _day(today)
    age = [(t - _day(e["day"])).days for e in log]
    last30 = [e for e, a in zip(log, age) if 0 <= a < 30]
    days = {e["day"] for e in log}
    streak, d = 0, t if today in days else t - timedelta(days=1)
    while d.isoformat() in days:
        streak, d = streak + 1, d - timedelta(days=1)
    kept = sum(1 for e in last30 if e["grade"] != "again")
    return {"today": sum(1 for a in age if a == 0), "last_7": sum(1 for a in age if 0 <= a < 7), "last_30": len(last30),
            "retention_30": _round_days(100 * kept / len(last30)) if last30 else None, "streak": streak}   # half up, as JS and Kotlin


# ---------------------------------------------------------------- "what do I still need for this job?"
def module_for_skill(skill: str, tracks: list[dict[str, Any]], job_skills: list[str] = (), started: list[str] = ()) -> dict[str, Any] | None:
    """The module that teaches [skill] best: a course you've started first, then the course covering most of this job's
    skills, then a module whose title names the skill, then the more focused module (fewer skills), then catalogue order."""
    s = str(skill or "").strip().lower()
    if not s:
        return None
    job = {str(x).strip().lower() for x in job_skills}
    best, key = None, None
    for ti, tr in enumerate(tracks):
        if tr.get("hidden") and tr["id"] not in started:      # 10.1.0-dev.3: a retired bundle only for those who started it
            continue
        covers = {k.lower() for m in tr["modules"] for k in m.get("skills", [])}
        affinity = len(job & covers)
        for mi, m in enumerate(tr["modules"]):
            ms = [k.lower() for k in m.get("skills", [])]
            if s not in ms:
                continue
            k = (0 if tr["id"] in started else 1, -affinity, 0 if s in str(m.get("title", "")).lower() else 1, len(ms), ti, mi)
            if key is None or k < key:
                best, key = {"track": tr["id"], "module": m["id"], "track_title": tr.get("title", tr["id"]), "module_title": m.get("title", m["id"])}, k
    return best


# ---------------------------------------------------------------- course practice interview (dev.3)
def _round_robin(groups: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    out, k = [], 0
    while any(k < len(g) for g in groups):
        out += [g[k] for g in groups if k < len(g)]
        k += 1
    return out


def interview_questions(bank: dict[str, Any], track: str | None, modules: list[dict[str, Any]], module_id: str | None = None, count: int = 6,
                        asked: list[str] = (), competencies: list[dict[str, Any]] = (), session_no: int = 0) -> list[dict[str, Any]]:
    """The questions of a practice interview for a course (or one module of it), no model needed:
    - written questions from the bank for this course; a course without any gets one per lesson ("Explain <lesson>…");
    - questions not asked in earlier sessions first, spread across the modules in course order (round robin);
    - about one behavioural (STAR) question in four, after every third technical one, rotating through the competencies.
    count is clamped to 3-12."""
    count = max(3, min(12, int(count or 6)))
    mods = [m for m in modules if module_id is None or m["id"] == module_id]
    titles = {m["id"]: m.get("title", m["id"]) for m in modules}
    written = [q for q in (bank.get("courses") or {}).get(track or "", []) if q["module"] in titles]
    pool = [{"kind": "technical", "id": q["id"], "module": q["module"], "skill": titles[q["module"]], "question": q["q"], "outline": list(q.get("outline", []))}
            for q in written if module_id is None or q["module"] == module_id]
    if not pool:
        pool = [{"kind": "technical", "id": f"lesson:{l['id']}", "module": m["id"], "skill": titles[m["id"]],
                 "question": f"Explain {l['title']}, and give an example of where you would use it.", "outline": []}
                for m in mods for l in m.get("lessons", [])]
    seen = set(asked)
    order = [m["id"] for m in mods]
    groups = lambda qs: [[q for q in qs if q["module"] == mid] for mid in order]   # noqa: E731
    ranked = _round_robin(groups([q for q in pool if q["id"] not in seen])) + _round_robin(groups([q for q in pool if q["id"] in seen]))
    comps = list(competencies)
    n_beh = min(len(comps), max(1, count // 4)) if comps else 0
    tech = ranked[:count - n_beh]
    beh = [{"kind": "behavioural", "competency": comps[(session_no + k) % len(comps)]["id"], "question": comps[(session_no + k) % len(comps)]["question"]}
           for k in range(n_beh)] if comps else []
    out, b = [], 0
    for k, q in enumerate(tech):
        out.append(q)
        if (k + 1) % 3 == 0 and b < len(beh):
            out.append(beh[b]); b += 1
    return out + beh[b:]


def job_gaps(match: dict[str, Any], tracks: list[dict[str, Any]], courses: list[dict[str, Any]] = ()) -> list[dict[str, Any]]:
    """dev.4 "what do I still need for this job?": each skill the job asks for that you don't have yet (from a job match:
    required before nice-to-have, missing before weak, then the job's order), with the module that teaches it best
    (module_for_skill, preferring a course you've started) and your course for that track (course_id None: not started)."""
    job = [r["skill"] for r in (match.get("required") or []) + (match.get("preferred") or [])]
    started, by_track = [], {}
    for c in courses:
        t = c.get("track")
        if t and t not in by_track:
            by_track[t] = c["id"]
            started.append(t)
    rows, seen = [], set()
    for req, part in ((True, match.get("required") or []), (False, match.get("preferred") or [])):
        for r in part:
            if r.get("status") == "have" or r["skill"] in seen:
                continue
            seen.add(r["skill"])
            rows.append((req, r))
    rows.sort(key=lambda x: (not x[0], x[1].get("status") != "missing"))
    out = []
    for req, r in rows:
        link = module_for_skill(r["skill"], tracks, job, started)
        out.append({"skill": r["skill"], "status": r.get("status"), "score": r.get("score"), "required": req, "link": link,
                    "course_id": by_track.get(link["track"]) if link else None})
    return out


def gap_links(gaps: list[str], tracks: list[dict[str, Any]], job_skills: list[str] = (), started: list[str] = ()) -> list[dict[str, Any]]:
    return [{"skill": g, "link": module_for_skill(g, tracks, job_skills, started)} for g in gaps]


# ---------------------------------------------------------------- dashboard series
def day_series(events: list[dict[str, Any]], today: str, days: int) -> list[dict[str, Any]]:
    """[{day, n}] for the last [days] days, oldest first; events are {day, n} (several per day are added up)."""
    t = _day(today)
    counts: dict[str, int] = {}
    for e in events:
        counts[e["day"]] = counts.get(e["day"], 0) + int(e.get("n", 1))
    return [{"day": (t - timedelta(days=k)).isoformat(), "n": counts.get((t - timedelta(days=k)).isoformat(), 0)} for k in range(days - 1, -1, -1)]


def week_series(events: list[dict[str, Any]], today: str, weeks: int) -> list[dict[str, Any]]:
    """[{start, n}] for the last [weeks] 7-day blocks ending today, oldest first."""
    days = day_series(events, today, weeks * 7)
    return [{"start": days[w * 7]["day"], "n": sum(d["n"] for d in days[w * 7:(w + 1) * 7])} for w in range(weeks)]


def heat_level(n: int) -> int:
    return 0 if n <= 0 else 1 if n <= 2 else 2 if n <= 5 else 3 if n <= 9 else 4


def calendar(events: list[dict[str, Any]], today: str, weeks: int = 12) -> list[dict[str, Any]]:
    return [{**d, "level": heat_level(d["n"])} for d in day_series(events, today, weeks * 7)]


def bars_text(series: list[dict[str, Any]], what: str, key: str = "day") -> str:
    """A chart's text for screen readers: "Reviews per day, last 14 days: 23 in all, most on 2026-12-20 (7)."."""
    total = sum(x["n"] for x in series)
    if not total:
        return f"{what}: none yet."
    top = max(series, key=lambda x: x["n"])                      # the first of equal highs, the same in every language
    return f"{what}: {total} in all, most on {top[key]} ({top['n']})."


def dashboard(inp: dict[str, Any], today: str) -> dict[str, Any]:
    """dev.5 Learning progress: one view across courses from the user's own records (nothing estimated).
    inp: courses [{id, title, done, total}], review_items [{id, due, retired}], review_log [{day, grade}],
    lesson_days [day of each lesson finished], interviews [{course, title, day, percent}], active_days [day]."""
    log = inp.get("review_log") or []
    items = inp.get("review_items") or []
    reviews = [{"day": e["day"], "n": 1} for e in log]
    lessons = [{"day": d, "n": 1} for d in inp.get("lesson_days") or []]
    ivs = sorted((x for x in inp.get("interviews") or [] if x.get("percent") is not None), key=lambda x: x["day"])
    counts: dict[str, int] = {}
    for e in reviews + lessons + [{"day": x["day"], "n": 1} for x in ivs]:
        counts[e["day"]] = counts.get(e["day"], 0) + e["n"]
    for d in set(inp.get("active_days") or []):
        counts.setdefault(d, 1)
    cal = calendar([{"day": k, "n": v} for k, v in counts.items()], today)
    per_day = day_series(reviews, today, 14)
    per_week = week_series(lessons, today, 8)
    q = due_queue(items, today)
    groups: dict[str, dict[str, Any]] = {}
    for x in ivs:
        g = groups.setdefault(x["course"], {"course": x["course"], "title": x.get("title") or x["course"], "scores": []})
        g["scores"].append(int(x["percent"]))
    interviews = [{**g, "scores": g["scores"][-10:], "trend": trend([float(v) for v in g["scores"][-10:]], 5.0)} for g in groups.values()]
    courses = [{"id": c["id"], "title": c["title"], "done": int(c["done"]), "total": int(c["total"]),
                "percent": _round_days(100 * int(c["done"]) / int(c["total"])) if int(c["total"]) else 0} for c in inp.get("courses") or []]
    return {
        "courses": courses,
        "reviews": {"due": len(q["today"]), "waiting": q["waiting"], "stats": review_stats(log, today), "forecast": forecast(items, today, 30),
                    "per_day": per_day, "per_day_text": bars_text(per_day, "Reviews per day, last 14 days")},
        "lessons": {"per_week": per_week, "per_week_text": bars_text(per_week, "Lessons finished per week, last 8 weeks", "start"), "total": len(lessons)},
        "interviews": interviews,
        "calendar": cal, "active_days": sum(1 for d in cal if d["n"] > 0),
        "calendar_text": f"Active on {sum(1 for d in cal if d['n'] > 0)} of the last 84 days.",
    }


def trend(values: list[float], tolerance: float) -> str | None:
    """"up", "down" or "flat": the later half's average against the earlier half's; None with fewer than 2 values."""
    if len(values) < 2:
        return None
    h = len(values) // 2
    a = sum(values[:h]) / h
    b = sum(values[h:]) / (len(values) - h)
    return "up" if b - a > tolerance else "down" if a - b > tolerance else "flat"
