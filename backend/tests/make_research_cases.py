"""Builds tests/data/research_cases.json: inputs with HAND-CHECKED facts (asserted here first), then the Python reference
output (research_core) recorded so the Web (research-core.js) and Android (ResearchCore.kt) ports must match it exactly.
Run: backend\\.venv\\Scripts\\python backend\\tests\\make_research_cases.py"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import research_core as rc  # noqa: E402

T = 20789                                   # 2026-12-02

FRESH = [(None, "date unknown"), (T, "today"), (T + 3, "today"), (T - 1, "yesterday"), (T - 13, "13 days ago"), (T - 14, "2 weeks ago"),
         (T - 59, "8 weeks ago"), (T - 60, "2 months ago"), (T - 364, "12 months ago"), (T - 365, "over a year ago")]
for d, want in FRESH:
    assert rc.freshness(d, T) == want, (d, rc.freshness(d, T))

CHECKS = [
    {"name": "all cited", "text": "Python 3.13 removed the GIL option for builds [S1]. Teams adopted it slowly [S2].", "n": 2},
    {"name": "uncited claim and invalid source", "text": "The project shipped in May [S1]. It was late because of testing delays.\nBudget grew by ten percent [S4].", "n": 2},
    {"name": "multi citation and short lines", "text": "Summary:\nBoth sources agree on the deadline [S1, S2]. Yes.", "n": 3},
    {"name": "empty", "text": "", "n": 2},
    {"name": "lower-case s is not a citation", "text": "The meeting moved to Friday afternoon [s1].", "n": 1},
    {"name": "question marks split", "text": "Is the data current? The newest note is from March [S1]!", "n": 1},
]
h = {c["name"]: rc.check(c["text"], c["n"]) for c in CHECKS}
assert h["all cited"] == {"cited": [1, 2], "invalid": [], "uncited": [], "claims": 2, "coverage": 100, "unused": [], "ok": True}
assert h["uncited claim and invalid source"]["uncited"] == [1, 2] and h["uncited claim and invalid source"]["invalid"] == [4]
assert h["uncited claim and invalid source"]["coverage"] == 33 and h["uncited claim and invalid source"]["unused"] == [2]
assert h["multi citation and short lines"]["cited"] == [1, 2] and h["multi citation and short lines"]["claims"] == 1 and h["multi citation and short lines"]["ok"]
assert h["empty"]["ok"] is False and h["empty"]["coverage"] == 100
assert h["lower-case s is not a citation"]["uncited"] == [0]
assert h["question marks split"]["uncited"] == [0] and h["question marks split"]["cited"] == [1]

PIN = {"kind": "document", "ref": "report.pdf#3", "title": "  Q3   report ", "excerpt": "  Revenue grew.  ", "day": 20700}
PINS = [
    {"name": "trimmed", "pin": PIN},
    {"name": "default title", "pin": {"kind": "story", "ref": "s-1"}},
    {"name": "bad kind", "pin": {"kind": "website", "ref": "x"}},
    {"name": "no ref", "pin": {"kind": "memory", "ref": "  "}},
    {"name": "long excerpt", "pin": {"kind": "note", "ref": "n1", "excerpt": "x" * 1300, "day": True}},
]


def _pin(p):
    try:
        return rc.validate_pin(p)
    except ValueError:
        return "error"


assert _pin(PIN) == {"kind": "document", "ref": "report.pdf#3", "title": "Q3 report", "excerpt": "Revenue grew.", "day": 20700}
assert _pin(PINS[1]["pin"])["title"] == "STAR story" and _pin(PINS[2]["pin"]) == "error" and _pin(PINS[3]["pin"]) == "error"
assert len(_pin(PINS[4]["pin"])["excerpt"]) == 1200 and _pin(PINS[4]["pin"])["day"] is None

added = rc.add_pin([], PIN)
again = rc.add_pin(added["pins"], {**PIN, "title": "other"})
assert added["added"] and not again["added"] and len(again["pins"]) == 1

P = [rc.validate_pin(PIN), rc.validate_pin({"kind": "memory", "ref": "m-7", "title": "Goal", "excerpt": "Ship 7.7\nby Friday"})]
pr = rc.prompt("  What  changed? ", P, "check numbers")
assert "Question: What changed?" in pr and "[S1] (document) Q3 report: Revenue grew." in pr and "[S2] (memory) Goal: Ship 7.7 by Friday" in pr
assert pr.endswith("My notes (not a source, don't cite):\ncheck numbers") and "My notes" not in rc.prompt("q", P, "  ")

out = {
    "today": T,
    "freshness": [{"day": d, "expect": rc.freshness(d, T)} for d, _ in FRESH],
    "check": [{**c, "expect": rc.check(c["text"], c["n"])} for c in CHECKS],
    "pins": [{**c, "expect": _pin(c["pin"])} for c in PINS],
    "add_pin": {"pin": PIN, "expect_first": added, "expect_again": again},
    "prompt": [{"question": "  What  changed? ", "pins": P, "notes": "check numbers", "expect": pr},
               {"question": "q", "pins": P, "notes": "  ", "expect": rc.prompt("q", P, "  ")}],
    "sentences": [{"text": t, "expect": rc.sentences(t)} for t in ["One. Two!  Three?\n\nFour", "No end", "Dr. Who [S1]."]],
}
(HERE / "data" / "research_cases.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
print("ok", len(out["check"]), len(out["pins"]))
