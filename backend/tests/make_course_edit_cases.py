"""Generates backend/tests/data/course_edit_cases.json from course_edit.py (the reference); frontend/study-core.js and
Android learn/CourseEdit.kt must reproduce it. Hand-checked expectations are asserted first.
Run: python backend/tests/make_course_edit_cases.py"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import course_edit as ce  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = pathlib.Path(__file__).parent / "data" / "course_edit_cases.json"
TAX = json.loads((ROOT / "backend" / "skills_taxonomy.json").read_text(encoding="utf-8"))["skills"]

OLD = [{"id": "m1", "title": "Kafka basics", "skills": ["Kafka"], "lessons": [
           {"id": "m1-1", "title": "Topics and partitions"}, {"id": "m1-2", "title": "Producers"}, {"id": "m1-3", "title": "Consumers"}]},
       {"id": "m2", "title": "Kafka in production", "skills": ["Kafka", "DevOps"], "lessons": [
           {"id": "m2-1", "title": "Replication"}, {"id": "m2-2", "title": "Monitoring"}]}]

EDIT = [  # (name, title, modules, old)
    ("new course", "  Kafka   for beginners ", [
        {"title": "Basics", "lessons": [{"title": "What is Kafka"}, {"title": " "}, "Topics and partitions"]},
        {"title": "", "lessons": []},
        {"title": "Python clients", "lessons": ["Producing with Python", "Consuming with Python"]}], None),
    ("ids sent for a new course are not trusted", "Rust", [{"id": "m9", "title": "Ownership", "lessons": [{"id": "x-1", "title": "Moves"}]}], None),
    ("rename, reorder, remove, add", "Kafka", [
        {"id": "m2", "title": "Kafka in production", "lessons": [{"id": "m2-2", "title": "Monitoring"}, {"id": "m2-1", "title": "Replication and ISR"}]},
        {"id": "m1", "title": "Kafka basics", "lessons": [{"id": "m1-1", "title": "Topics and partitions"}, {"id": "m1-3", "title": "Consumers"},
                                                          {"title": "Consumer groups"}]},
        {"title": "Kafka Streams", "lessons": ["KStreams and KTables"]}], OLD),
    ("a removed module's id is not reused", "Kafka", [{"id": "m2", "title": "Kafka ops", "lessons": [{"id": "m2-1", "title": "Replication"}]},
                                                     {"title": "New module", "lessons": ["One"]}], OLD),
    ("a lesson moved to another module keeps its id", "Kafka", [
        {"id": "m1", "title": "Kafka basics", "lessons": [{"id": "m1-1", "title": "Topics and partitions"}, {"id": "m2-1", "title": "Replication"}]}], OLD),
    ("the same id twice gets a new one", "Kafka", [
        {"id": "m1", "title": "A", "lessons": [{"id": "m1-1", "title": "One"}, {"id": "m1-1", "title": "Two"}]},
        {"id": "m1", "title": "B", "lessons": [{"id": "m1-2", "title": "Three"}]}], OLD),
    ("long titles are cut", "K" * 200, [{"title": "M" * 130, "lessons": ["L" * 125]}], None),
    ("short name", " a ", [{"title": "Basics", "lessons": ["One"]}], None),
    ("no modules", "Kafka", [], None),
    ("only blank rows", "Kafka", [{"title": " ", "lessons": [" ", ""]}], None),
    ("module without lessons", "Kafka", [{"title": "Basics", "lessons": []}], None),
    ("lessons without a module name", "Kafka", [{"title": "", "lessons": ["One"]}], None),
    ("too many lessons", "Kafka", [{"title": "Big", "lessons": [f"L{i}" for i in range(21)]}], None),
    ("too many modules", "Kafka", [{"title": f"M{i}", "lessons": ["L"]} for i in range(31)], None),
    ("not a list", "Kafka", "nope", None),
]
TESTS = [[], [True] * 10, [True] * 7 + [False] * 3, [True] * 6 + [False] * 4, [True, False] * 5, [True, True, False],
         [True] * 2 + [False], [True, False, False, False, False, False, False, False]]   # 66.67 -> 67, 2/3, 12.5 -> 12 (half to even)
RECORDS = [(None, [True] * 6 + [False] * 4), ({"last": 60, "best": 60, "taken": 1, "passed": False, "at": "2026-12-01"}, [True] * 9 + [False]),
           ({"last": 90, "best": 90, "taken": 2, "passed": True, "at": "2026-12-02"}, [True] * 3 + [False] * 7), (None, [])]

# hand-checked
r = ce.clean_outline(*EDIT[2][1:3], OLD, TAX)
assert r["ok"] and [m["id"] for m in r["modules"]] == ["m2", "m1", "m3"]
assert [l["id"] for l in r["modules"][1]["lessons"]] == ["m1-1", "m1-3", "m1-4"]          # m1-2 was removed: never reused
assert r["removed_lessons"] == ["m1-2"] and r["renamed_lessons"] == ["m2-1"] and r["removed_modules"] == []
assert r["modules"][0]["skills"] == ["Kafka", "DevOps"]                                     # unchanged module title keeps its skills
assert [m["id"] for m in ce.clean_outline(*EDIT[3][1:3], OLD, TAX)["modules"]] == ["m2", "m3"]
assert ce.clean_outline("Kafka", [], None, TAX)["error"] == "Add at least one module with at least one lesson."
assert ce.module_test([True] * 7 + [False] * 3) == {"total": 10, "correct": 7, "percent": 70, "passed": True}
assert ce.module_test([True] * 6 + [False] * 4)["passed"] is False
assert ce.test_record({"best": 90, "taken": 2}, ce.module_test([True] * 3 + [False] * 7), "2026-12-03") == \
    {"last": 30, "best": 90, "taken": 3, "passed": True, "at": "2026-12-03"}


def build() -> dict:
    return {
        "limits": {"max_modules": ce.MAX_MODULES, "max_lessons": ce.MAX_LESSONS, "max_title": ce.MAX_TITLE,
                   "test_size": ce.TEST_SIZE, "pass_percent": ce.PASS_PERCENT},
        "clean": [{"name": n, "title": t, "modules": m, "old": o, "expect": ce.clean_outline(t, m, o, TAX)} for n, t, m, o in EDIT],
        "test": [{"answers": a, "expect": ce.module_test(a)} for a in TESTS],
        "record": [{"prev": p, "answers": a, "today": "2026-12-05", "expect": ce.test_record(p, ce.module_test(a), "2026-12-05")} for p, a in RECORDS],
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote", OUT)
