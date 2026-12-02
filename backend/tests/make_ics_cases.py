"""Builds tests/data/ics_cases.json: inputs with HAND-CHECKED facts (asserted here first), then the Python reference output
(ics_core) recorded so the Web (ics-core.js) and Android (IcsCore.kt) ports must match it exactly.
Run: backend\\.venv\\Scripts\\python backend\\tests\\make_ics_cases.py"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import ics_core  # noqa: E402

LONDON = """BEGIN:VTIMEZONE
TZID:Europe/London
BEGIN:DAYLIGHT
TZOFFSETFROM:+0000
TZOFFSETTO:+0100
DTSTART:19810329T010000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU
END:DAYLIGHT
BEGIN:STANDARD
TZOFFSETFROM:+0100
TZOFFSETTO:+0000
DTSTART:19961027T020000
RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU
END:STANDARD
END:VTIMEZONE"""
KOLKATA = """BEGIN:VTIMEZONE
TZID:Asia/Kolkata
BEGIN:STANDARD
TZOFFSETFROM:+0530
TZOFFSETTO:+0530
DTSTART:19700101T000000
END:STANDARD
END:VTIMEZONE"""


def cal(*events, extra=""):
    return "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Test//EN\r\nX-WR-CALNAME:Work\r\n" + extra + "\r\n".join(events) + "\r\nEND:VCALENDAR\r\n"


CASES = [
    ("utc and escaped text and folding", cal("BEGIN:VEVENT\r\nUID:a1@x\r\nSUMMARY:Team sync\\, weekly\r\nDESCRIPTION:Line one\\nLine two with a ve\r\n ry long fold\r\n"
                                              "LOCATION:Room 4\\; floor 2\r\nDTSTART:20261201T093000Z\r\nDTEND:20261201T100000Z\r\nEND:VEVENT"),
     lambda r: r["name"] == "Work" and r["events"][0]["title"] == "Team sync, weekly" and r["events"][0]["description"] == "Line one\nLine two with a very long fold"
     and r["events"][0]["location"] == "Room 4; floor 2" and r["events"][0]["start_utc"] == 1796117400000 and r["events"][0]["key"] == "uid:a1@x"),
    ("kolkata via vtimezone (+05:30)", cal("BEGIN:VEVENT\r\nUID:k1\r\nSUMMARY:Standup\r\nDTSTART;TZID=Asia/Kolkata:20261201T093000\r\nDTEND;TZID=Asia/Kolkata:20261201T100000\r\nEND:VEVENT", extra=KOLKATA + "\r\n"),
     lambda r: r["events"][0]["offset"] == 330 and r["events"][0]["start_utc"] == 1796097600000 and r["events"][0]["start"] == "2026-12-01T09:30:00"),
    ("london winter (GMT) and summer (BST)", cal("BEGIN:VEVENT\r\nUID:l1\r\nSUMMARY:Winter\r\nDTSTART;TZID=Europe/London:20261201T090000\r\nDURATION:PT1H\r\nEND:VEVENT",
                                                 "BEGIN:VEVENT\r\nUID:l2\r\nSUMMARY:Summer\r\nDTSTART;TZID=Europe/London:20260701T090000\r\nDURATION:PT1H30M\r\nEND:VEVENT", extra=LONDON + "\r\n"),
     lambda r: r["events"][0]["offset"] == 0 and r["events"][1]["offset"] == 60 and r["events"][1]["start_utc"] == 1782892800000
     and r["events"][1]["end"] == "2026-07-01T10:30:00"),
    ("all-day, floating, unresolved tz", cal("BEGIN:VEVENT\r\nUID:d1\r\nSUMMARY:Holiday\r\nDTSTART;VALUE=DATE:20261225\r\nEND:VEVENT",
                                             "BEGIN:VEVENT\r\nUID:f1\r\nSUMMARY:Gym\r\nDTSTART:20261202T070000\r\nDTEND:20261202T080000\r\nEND:VEVENT",
                                             "BEGIN:VEVENT\r\nUID:u1\r\nSUMMARY:Call\r\nDTSTART;TZID=America/New_York:20261203T100000\r\nEND:VEVENT"),
     lambda r: r["events"][0]["all_day"] and r["events"][0]["end"] == "2026-12-26" and r["events"][1]["start_utc"] is None
     and not r["events"][1]["tz_unresolved"] and r["events"][2]["tz_unresolved"] and r["events"][2]["start_utc"] is None),
    ("problems are reported per event", cal("BEGIN:VEVENT\r\nUID:p1\r\nSUMMARY:No start\r\nEND:VEVENT",
                                            "BEGIN:VEVENT\r\nUID:p2\r\nSUMMARY:Backwards\r\nDTSTART:20261201T100000Z\r\nDTEND:20261201T090000Z\r\nEND:VEVENT",
                                            "BEGIN:VEVENT\r\nUID:p3\r\nRECURRENCE-ID:20261201T100000Z\r\nDTSTART:20261201T110000Z\r\nEND:VEVENT",
                                            "BEGIN:VEVENT\r\nSUMMARY:Fine without uid\r\nDTSTART:20261205T100000Z\r\nEND:VEVENT"),
     lambda r: len(r["events"]) == 1 and len(r["errors"]) == 3 and r["events"][0]["key"].startswith("h:")),
    ("not a calendar", "hello world", lambda r: r["events"] == [] and r["errors"][0]["message"].startswith("This file isn't")),
]
EXPAND = [
    ("weekly by day with count", {"start": "2026-12-01T09:00:00", "all_day": False, "rrule": "FREQ=WEEKLY;BYDAY=TU,TH;COUNT=4"},
     ["2026-12-01T09:00:00", "2026-12-03T09:00:00", "2026-12-08T09:00:00", "2026-12-10T09:00:00"]),
    ("daily interval until", {"start": "2026-12-01", "all_day": True, "rrule": "FREQ=DAILY;INTERVAL=2;UNTIL=20261207"},
     ["2026-12-01", "2026-12-03", "2026-12-05", "2026-12-07"]),
    ("monthly skips the 31st in short months", {"start": "2027-01-31T08:00:00", "all_day": False, "rrule": "FREQ=MONTHLY;COUNT=3"},
     ["2027-01-31T08:00:00", "2027-03-31T08:00:00", "2027-05-31T08:00:00"]),
    ("yearly", {"start": "2026-12-25", "all_day": True, "rrule": "FREQ=YEARLY;COUNT=2"}, ["2026-12-25", "2027-12-25"]),
    ("not repeating", {"start": "2026-12-01T09:00:00", "all_day": False, "rrule": None}, ["2026-12-01T09:00:00"]),
]

out = {"spec": "docs/ABHIFY_AI_7_3_ARCHITECTURE.md §5.1 (7.4 calendar). Generated by make_ics_cases.py from hand-checked facts.", "parse": [], "expand": []}
for name, text, facts in CASES:
    r = ics_core.parse(text)
    assert facts(r), (name, json.dumps(r, indent=1)[:1500])
    out["parse"].append({"name": name, "text": text, "expect": r})
for name, ev, want in EXPAND:
    got = ics_core.expand(ev, limit=10)
    assert got == want, (name, got)
    out["expand"].append({"name": name, "event": ev, "expect": want})
(HERE / "data" / "ics_cases.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print("ok", len(out["parse"]), "parse cases,", len(out["expand"]), "expand cases")
