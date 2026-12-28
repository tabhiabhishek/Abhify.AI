"""course_edit.py: the shared rules for courses you write or edit yourself, and for module tests (Study "Custom" tab and
"MCQs"). Same rules in frontend/study-core.js (cleanOutline / moduleTest / testRecord) and Android learn/CourseEdit.kt;
tests/make_course_edit_cases.py writes tests/data/course_edit_cases.json from this file and all three must reproduce it.

* clean_outline(): checks a course outline typed by the user (new, or an edit of a custom course). Blank rows are skipped,
  titles are tidied and capped; an id is kept only when it belonged to this course before (so progress stays with its
  lesson), and a new id never reuses one that was removed (so old progress can't attach to a different lesson).
  It also reports which lessons were removed or renamed, so their progress / cached lesson text can be dropped.
* module_test() / test_record(): a module test is TEST_SIZE questions; PASS_PERCENT or more passes. The best score is kept.
Deterministic: no model, no I/O.
"""
from __future__ import annotations

import re
from typing import Any

import study_core as sc

MAX_MODULES = 30
MAX_LESSONS = 20
MAX_TITLE = 120
TEST_SIZE = 10
PASS_PERCENT = 70


def _tidy(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s if s is not None else "")).strip()[:MAX_TITLE].strip()


def _id(v: Any) -> str | None:
    return v if isinstance(v, str) and v else None


def _fail(msg: str) -> dict[str, Any]:
    return {"ok": False, "error": msg, "title": None, "modules": [], "removed_lessons": [], "renamed_lessons": [], "removed_modules": []}


def clean_outline(title: Any, modules: Any, old_modules: list[dict] | None = None, taxonomy: list[dict] = ()) -> dict[str, Any]:
    """{ok, error, title, modules, removed_lessons, renamed_lessons, removed_modules} for an outline typed by the user."""
    old_modules = old_modules or []
    name = _tidy(title)
    if len(name) < 2:
        return _fail("Give the course a name (at least 2 characters).")
    if not isinstance(modules, list):
        return _fail("Add at least one module with at least one lesson.")
    old_mod = {m["id"]: m for m in old_modules}
    old_les = {l["id"]: l for m in old_modules for l in m.get("lessons", [])}
    used_m: set[str] = set()
    used_l: set[str] = set()
    out = []
    for m in modules:
        if not isinstance(m, dict):
            continue
        mt = _tidy(m.get("title"))
        raw = m.get("lessons") if isinstance(m.get("lessons"), list) else []
        lessons = [(l.get("id") if isinstance(l, dict) else None, _tidy(l.get("title") if isinstance(l, dict) else l)) for l in raw]
        lessons = [(i, t) for i, t in lessons if t]
        if not mt and not lessons:
            continue                                                 # a blank row
        if not mt:
            return _fail("Every module needs a name.")
        if not lessons:
            return _fail(f'Module "{mt}" needs at least one lesson.')
        if len(lessons) > MAX_LESSONS:
            return _fail(f'Module "{mt}" has more than {MAX_LESSONS} lessons. Split it into two modules.')
        mid = _id(m.get("id"))
        if mid not in old_mod or mid in used_m:
            n = 1
            while f"m{n}" in old_mod or f"m{n}" in used_m:
                n += 1
            mid = f"m{n}"
        used_m.add(mid)
        ls = []
        for lid, lt in lessons:
            lid = _id(lid)
            if lid not in old_les or lid in used_l:
                k = 1
                while f"{mid}-{k}" in old_les or f"{mid}-{k}" in used_l:
                    k += 1
                lid = f"{mid}-{k}"
            used_l.add(lid)
            ls.append({"id": lid, "title": lt})
        prev = old_mod.get(mid)
        skills = list(prev.get("skills") or []) if prev and prev.get("title") == mt else sc.find_skills(f"{name} {mt}", list(taxonomy))[:4]
        out.append({"id": mid, "title": mt, "skills": skills, "lessons": ls})
    if not out:
        return _fail("Add at least one module with at least one lesson.")
    if len(out) > MAX_MODULES:
        return _fail(f"A course can have up to {MAX_MODULES} modules.")
    new_les = {l["id"]: l["title"] for m in out for l in m["lessons"]}
    return {"ok": True, "error": None, "title": name, "modules": out,
            "removed_lessons": [i for i in old_les if i not in new_les],
            "renamed_lessons": [i for i in old_les if i in new_les and new_les[i] != old_les[i].get("title")],
            "removed_modules": [i for i in old_mod if i not in used_m]}


def module_test(answers: list[bool]) -> dict[str, Any]:
    """The result of one module test from its answers (True = right)."""
    total = len(answers)
    correct = sum(1 for a in answers if a is True)
    pct = round(100 * correct / total) if total else None
    return {"total": total, "correct": correct, "percent": pct, "passed": pct is not None and pct >= PASS_PERCENT}


def test_record(prev: dict | None, result: dict, today: str) -> dict[str, Any]:
    """The saved record for a module after a test: last and best score, how many times taken, passed once best >= 70%."""
    prev = prev or {}
    last = result.get("percent")
    best = max(x for x in (prev.get("best"), last) if x is not None) if (prev.get("best") is not None or last is not None) else None
    return {"last": last, "best": best, "taken": int(prev.get("taken") or 0) + 1, "passed": best is not None and best >= PASS_PERCENT, "at": today}
