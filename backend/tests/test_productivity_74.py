"""7.4 calendar (.ics import) and Focus Mode (Windows): shared ICS and focus cases, preview/selective import/duplicates,
edit/delete, restart recovery of a focus session, statistics, linkable tasks (read-only), API, backups. No network, no
database change."""
import json
from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"
ICS = json.loads((DATA / "ics_cases.json").read_text(encoding="utf-8"))
FOCUS = json.loads((DATA / "focus_cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", ICS["parse"], ids=lambda c: c["name"])
def test_ics_parse_cases(case):
    import ics_core
    assert ics_core.parse(case["text"]) == case["expect"]


@pytest.mark.parametrize("case", ICS["expand"], ids=lambda c: c["name"])
def test_ics_expand_cases(case):
    import ics_core
    assert ics_core.expand(case["event"], limit=10) == case["expect"]


def _run(steps):
    import focus_core
    s = None
    for st in steps:
        if st[0] == "start":
            s = focus_core.start(st[1], st[2], st[3], "f-1")
        elif st[0] == "settle":
            s = focus_core.settle(s, st[1])
        else:
            s = getattr(focus_core, st[0])(s, st[1])
    return s, steps[-1][-1]


@pytest.mark.parametrize("case", FOCUS["flows"], ids=lambda c: c["name"])
def test_focus_flow_cases(case):
    import focus_core
    s, at = _run(case["steps"])
    e = case["expect"]
    assert (s["state"], s["ended_at"], focus_core.elapsed(s, at), focus_core.remaining(s, at)) == (e["state"], e["ended_at"], e["elapsed"], e["remaining"])


@pytest.mark.parametrize("case", FOCUS["next"], ids=lambda c: c["name"])
def test_focus_next_cases(case):
    import focus_core
    assert focus_core.next_kind([{"kind": k, "state": s} for k, s in case["history"]]) == case["expect"]


def test_focus_stats_case():
    import focus_core
    c = FOCUS["stats"]
    assert focus_core.stats(c["history"], c["now"], c["offset_min"]) == c["expect"]


def test_focus_rejects_bad_input():
    import focus_core
    with pytest.raises(ValueError):
        focus_core.start("nap", 25, 0, "x")
    with pytest.raises(ValueError):
        focus_core.start("focus", 0, 0, "x")


# --------------------------------------------------------------------------- store
def test_preview_selective_import_duplicates_edit_delete(migrated):
    import productivity
    text = next(c for c in ICS["parse"] if c["name"].startswith("london"))["text"]
    p = productivity.preview(text)
    assert [e["title"] for e in p["events"]] == ["Winter", "Summer"] and not any(e["duplicate"] for e in p["events"])
    assert productivity.events() == []                                         # preview saves nothing
    keys = [p["events"][1]["key"]]
    assert productivity.import_events(text, keys, "work.ics")["added"] == 1    # only the chosen one
    again = productivity.preview(text)
    assert [e["duplicate"] for e in again["events"]] == [False, True]
    assert productivity.import_events(text, [e["key"] for e in again["events"]])["skipped_duplicates"] == 1
    evs = productivity.events()
    assert len(evs) == 2 and all(e["source"] for e in evs)
    summer = next(e for e in evs if e["title"] == "Summer")
    out = productivity.edit_event(summer["id"], {"title": "Summer review", "start": "2026-07-01T10:00:00", "end": "2026-07-01T11:00:00"})
    assert out["title"] == "Summer review" and out["start_utc"] == summer["start_utc"] + 3600000    # still in its own zone (BST)
    with pytest.raises(ValueError):
        productivity.edit_event(summer["id"], {"start": "not a date"})
    assert productivity.delete_event(summer["id"]) and len(productivity.events()) == 1


def test_focus_session_survives_a_restart(migrated, monkeypatch):
    import productivity
    t = {"now": 1_000_000}
    monkeypatch.setattr(productivity, "_now", lambda: t["now"])
    s = productivity.focus_start("focus", 25, "Write report", {"type": "free_text", "ref": None, "title": "Report"})
    assert s["current"]["state"] == "running" and s["current"]["remaining_ms"] == 25 * 60_000
    t["now"] += 10 * 60_000
    assert productivity.focus_action("pause")["current"]["state"] == "paused"
    t["now"] += 60 * 60_000                                                    # app closed for an hour while paused
    assert productivity.focus_state()["current"]["elapsed_ms"] == 10 * 60_000
    productivity.focus_action("resume")
    t["now"] += 20 * 60_000                                                    # closed again; the time ran out meanwhile
    st = productivity.focus_state()
    assert st["current"] is None and st["history"][0]["state"] == "completed" and st["next_kind"] == "short_break"
    with pytest.raises(ValueError):
        productivity.focus_action("pause")                                     # nothing running


def test_one_session_at_a_time_and_settings(migrated):
    import productivity
    productivity.focus_start("focus", None)
    with pytest.raises(ValueError):
        productivity.focus_start("focus", 10)
    productivity.focus_action("cancel")
    assert productivity.focus_settings({"focus": 50, "long_every": 3})["settings"]["focus"] == 50
    with pytest.raises(ValueError):
        productivity.focus_settings({"short_break": 0})


def test_linkable_tasks_are_read_only(migrated):
    import productivity
    import projects
    p = projects.create("Thesis", "")
    projects.update(p["id"], status={"objective": "", "current": "", "next": ["Write chapter 2"], "milestones": [], "issues": [], "decisions": [], "stack": ""})
    before = json.dumps(projects.get(p["id"]), sort_keys=True)
    links = productivity.linkable_tasks()
    assert {"type": "project_next", "ref": p["id"], "title": "Thesis: Write chapter 2"} in links
    assert json.dumps(projects.get(p["id"]), sort_keys=True) == before


def test_api_and_backup(migrated):
    import zipfile
    from fastapi.testclient import TestClient
    import database as db
    import local_file_service as lfs
    import main
    c = TestClient(main.app)
    text = next(x for x in ICS["parse"] if x["name"].startswith("kolkata"))["text"]
    pv = c.post("/calendar/preview", json={"text": text}).json()
    assert pv["events"][0]["offset"] == 330
    assert c.post("/calendar/import", json={"text": text, "keys": []}).status_code == 400
    assert c.post("/calendar/import", json={"text": text, "keys": [pv["events"][0]["key"]], "filename": "team.ics"}).json()["added"] == 1
    eid = c.get("/calendar/events").json()["events"][0]["id"]
    assert c.patch(f"/calendar/events/{eid}", json={"location": "Room 2"}).json()["location"] == "Room 2"
    assert c.patch(f"/calendar/events/{eid}", json={"start": "nope"}).status_code == 422
    assert c.post("/focus/start", json={"kind": "focus", "minutes": 15}).json()["current"]["planned_ms"] == 15 * 60_000
    assert c.post("/focus/start", json={"kind": "focus"}).status_code == 409
    assert c.post("/focus/pause").json()["current"]["state"] == "paused"
    assert c.post("/focus/cancel").json()["current"] is None
    assert c.get("/focus", params={"offset": 330}).json()["history"][0]["state"] == "cancelled"
    assert c.delete(f"/calendar/events/{eid}").json() == {"deleted": eid}
    c.post("/calendar/import", json={"text": text, "keys": [pv["events"][0]["key"]]})
    z = zipfile.ZipFile(lfs.create_backup("t", schema_version=db.SCHEMA_VERSION))
    assert "data/calendar.json" in z.namelist() and "data/focus.json" in z.namelist()
    assert db.SCHEMA_VERSION == 7


def test_corrupt_files_are_kept_aside_not_overwritten(migrated):
    import local_file_service as lfs
    import productivity
    lfs.data_dir().mkdir(parents=True, exist_ok=True)
    (lfs.data_dir() / "calendar.json").write_text("{bad", encoding="utf-8")
    assert productivity.events() == []
    assert any(p.name.startswith("calendar.corrupt-") for p in lfs.data_dir().iterdir())


def test_all_day_events_sort_by_their_date(migrated):
    import productivity
    text = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:d@x\r\nSUMMARY:Dentist\r\nDTSTART;VALUE=DATE:20261205\r\nEND:VEVENT\r\n"
            "BEGIN:VEVENT\r\nUID:s@x\r\nSUMMARY:Standup\r\nDTSTART:20261201T090000Z\r\nEND:VEVENT\r\n"
            "BEGIN:VEVENT\r\nUID:l@x\r\nSUMMARY:Later\r\nDTSTART:20261209T090000Z\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    productivity.import_events(text, ["uid:d@x", "uid:s@x", "uid:l@x"])
    assert [e["title"] for e in productivity.events()] == ["Standup", "Dentist", "Later"]
