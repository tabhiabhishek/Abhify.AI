"""7.5 Personal Intelligence Hub (Windows): shared hub cases (goals, habits, agenda, briefing sections), goal and habit store,
check-in window, Home summary, briefing extension (existing sections kept), memories permission, read-only building,
API, backups, corrupt files. No network, no database change."""
import json
from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"
HUB = json.loads((DATA / "hub_cases.json").read_text(encoding="utf-8"))
T = 20789                                                   # 2026-12-02 (the cases' today)


# --------------------------------------------------------------------------- shared cases (Python reference)
@pytest.mark.parametrize("case", HUB["habits"], ids=lambda c: c["name"])
def test_habit_cases(case):
    import hub_core
    assert hub_core.habit_stats(case["habit"], T) == case["expect"]


@pytest.mark.parametrize("case", HUB["toggle"], ids=lambda c: c["name"])
def test_toggle_cases(case):
    import hub_core
    if case["expect"] == "error":
        with pytest.raises(ValueError):
            hub_core.toggle(case["checkins"], case["day"], T)
    else:
        assert hub_core.toggle(case["checkins"], case["day"], T) == case["expect"]


@pytest.mark.parametrize("case", HUB["goals"], ids=lambda c: c["name"])
def test_goal_cases(case):
    import hub_core
    assert hub_core.goal_progress(case["goal"]) == case["expect"]


def test_agenda_case():
    import hub_core
    a = HUB["agenda"]
    assert hub_core.agenda(a["events"], a["now"], a["offset_min"]) == a["expect"]


@pytest.mark.parametrize("case", HUB["sections"], ids=lambda c: c["name"])
def test_section_cases(case):
    import hub_core
    assert hub_core.sections(case["input"]) == case["expect"]


def test_validation():
    import hub_core
    for bad in ({"title": " "}, {"title": "x", "target_date": "2026-02-30"}, {"title": "x", "status": "maybe"}):
        with pytest.raises(ValueError):
            hub_core.validate_goal(bad)
    for bad in ({"title": ""}, {"title": "x", "schedule": {"type": "weekdays", "days": []}}, {"title": "x", "schedule": {"type": "weekly", "times": 8}},
                {"title": "x", "schedule": {"type": "hourly"}}):
        with pytest.raises(ValueError):
            hub_core.validate_habit(bad)
    assert hub_core.validate_habit({"title": " Gym ", "schedule": {"type": "weekdays", "days": [4, 0, 4]}})["schedule"] == {"type": "weekdays", "days": [0, 4]}


# --------------------------------------------------------------------------- store
def test_goals_store_milestones_links_and_delete(migrated):
    import hub
    g = hub.save_goal({"title": "  Learn Spanish  ", "target_date": "2027-03-01",
                       "milestones": [{"title": "A1", "done": True}, {"title": "A2"}, {"title": "  "}],
                       "links": [{"kind": "study_course", "ref": "c-1", "label": "Spanish"}]})
    assert g["title"] == "Learn Spanish" and len(g["milestones"]) == 2 and g["progress_pct"] == 50
    g2 = hub.save_goal({"milestones": [{**m, "done": True} for m in g["milestones"]]}, g["id"])
    assert g2["progress_pct"] == 100 and g2["created_at"] == g["created_at"] and g2["target_date"] == "2027-03-01"
    assert hub.save_goal({"target_date": ""}, g["id"])["target_date"] is None
    with pytest.raises(ValueError):
        hub.save_goal({"links": [{"kind": "website", "ref": "x"}]}, g["id"])
    with pytest.raises(KeyError):
        hub.save_goal({"title": "x"}, "g-missing")
    assert [x["id"] for x in hub.goals()] == [g["id"]]
    assert hub.delete_goal(g["id"]) and not hub.delete_goal(g["id"]) and hub.goals() == []


def test_habit_check_in_window(migrated, monkeypatch):
    import hub
    import productivity
    monkeypatch.setattr(productivity, "_now", lambda: 1796191200000)        # 2026-12-02 06:00 UTC
    h = hub.save_habit({"title": "Read", "schedule": {"type": "daily"}}, offset_min=330)
    assert h["created"] == "2026-12-02" and h["stats"]["due_today"]
    h = hub.check_habit(h["id"], offset_min=330)
    assert h["checkins"] == ["2026-12-02"] and h["stats"]["done_today"] and h["stats"]["current"] == 1
    h = hub.check_habit(h["id"], "2026-11-26", offset_min=330)              # within the last 7 days
    assert h["checkins"] == ["2026-11-26", "2026-12-02"]
    for day in ("2026-11-24", "2026-12-03"):
        with pytest.raises(ValueError):
            hub.check_habit(h["id"], day, offset_min=330)
    assert hub.check_habit(h["id"], offset_min=330)["checkins"] == ["2026-11-26"]     # unchecking today
    assert hub.save_habit({"archived": True}, h["id"], offset_min=330)["archived"] is True
    assert hub.delete_habit(h["id"]) and hub.habits() == []


def test_goal_from_memory_leaves_the_memory_unchanged(migrated):
    import hub
    import memory_service as mem
    m = mem.add_memory("Run a half marathon in 2027", category="goal")
    before = json.dumps(mem.list_memories(), sort_keys=True, default=str)
    g = hub.goal_from_memory(m["id"])
    assert g["title"] == "Run a half marathon in 2027" and g["links"][0]["ref"] == f"memory:{m['id']}"
    assert json.dumps(mem.list_memories(), sort_keys=True, default=str) == before
    with pytest.raises(KeyError):
        hub.goal_from_memory(999999)


def test_today_summary_and_read_only_building(migrated, monkeypatch):
    import hub
    import local_file_service as lfs
    import productivity
    lfs.data_dir().mkdir(parents=True, exist_ok=True)
    before = sorted(p.name for p in lfs.data_dir().iterdir())
    s = hub.today_summary(330)
    assert s["agenda"] == [] and s["goals"] == [] and s["habits"] == [] and s["focus"]["week_minutes"] == 0
    hub.extend_briefing({"sections": [], "empty": True}, 330)
    assert sorted(p.name for p in lfs.data_dir().iterdir()) == before          # building writes nothing
    monkeypatch.setattr(productivity, "_now", lambda: 1796191200000)
    text = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:a\r\nSUMMARY:Standup\r\nDTSTART:20261202T040000Z\r\nDTEND:20261202T041500Z\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    productivity.import_events(text, [productivity.preview(text)["events"][0]["key"]], "t.ics")
    for i in range(4):
        hub.save_goal({"title": f"Goal {i}", "target_date": f"2027-01-0{i + 1}"})
    hub.save_habit({"title": "Walk"}, offset_min=330)
    s = hub.today_summary(330)
    assert s["today"] == "2026-12-02" and s["agenda"][0]["start"] == "09:30" and s["agenda"][0]["title"] == "Standup"
    assert [g["title"] for g in s["goals"]] == ["Goal 0", "Goal 1", "Goal 2"] and s["goals_active"] == 4
    assert s["habits"][0]["title"] == "Walk" and s["habits"][0]["stats"]["due_today"]


def test_briefing_keeps_existing_sections_and_appends(migrated, monkeypatch):
    import hub
    import productivity
    monkeypatch.setattr(productivity, "_now", lambda: 1796191200000)
    old = {"kind": "now", "sections": [{"title": "Open issues", "items": [{"text": "x", "source": "project status"}]}], "empty": False, "built_at": 1}
    assert hub.extend_briefing(old, 330) == old                               # nothing recorded: unchanged
    hub.save_goal({"title": "Ship 7.5", "progress": 40})
    out = hub.extend_briefing(old, 330)
    assert out["sections"][0] == old["sections"][0] and out["kind"] == "now" and out["built_at"] == 1
    assert out["sections"][1] == {"id": "goals", "title": "Goals", "items": [{"text": "Ship 7.5 — 40%", "source": "your goals"}]}
    e = hub.extend_briefing({"sections": [], "empty": True}, 330)
    assert e["empty"] is False


def test_goal_memories_need_the_memories_permission(migrated):
    import consent
    import hub
    import memory_service as mem
    consent.ensure_initialized()
    mem.add_memory("Become a staff engineer", category="goal")
    mem.add_memory("Prefers tea", category="preference")
    consent.set_grant("assistant.memories.local", False)
    assert hub.inputs(0)["memories"] is None
    assert "memories" not in [s.get("id") for s in hub.extend_briefing({"sections": []}, 0)["sections"]]
    consent.set_grant("assistant.memories.local", True)
    assert hub.inputs(0)["memories"] == [{"text": "Become a staff engineer"}]
    secs = hub.extend_briefing({"sections": []}, 0)["sections"]
    assert {"id": "memories", "title": "From your memories", "items": [{"text": "Become a staff engineer", "source": "saved memory (goal)"}]} in secs


def test_api_backup_and_corrupt_files(migrated):
    import zipfile
    from fastapi.testclient import TestClient
    import database as db
    import local_file_service as lfs
    import main
    c = TestClient(main.app)
    assert c.post("/goals", json={"title": " "}).status_code == 422
    assert c.post("/goals", json={"title": "x", "target_date": "2026-13-01"}).status_code == 422
    g = c.post("/goals", json={"title": "Read 12 books", "progress": 25}).json()
    assert c.patch(f"/goals/{g['id']}", json={"progress": 50}).json()["progress_pct"] == 50
    assert c.patch("/goals/g-nope", json={"progress": 50}).status_code == 404
    assert c.get("/goals").json()["goals"][0]["title"] == "Read 12 books"
    h = c.post("/habits", params={"offset": 330}, json={"title": "Gym", "schedule": {"type": "weekdays", "days": [0, 2, 4]}}).json()
    assert h["schedule"] == {"type": "weekdays", "days": [0, 2, 4]}
    assert c.post("/habits", json={"title": "x", "schedule": {"type": "weekly", "times": 9}}).status_code == 422
    assert c.post(f"/habits/{h['id']}/check", params={"offset": 330}, json={}).json()["checkins"]
    assert c.post(f"/habits/{h['id']}/check", json={"day": "2020-01-01"}).status_code == 422
    assert c.post("/habits/h-nope/check", json={}).status_code == 404
    assert c.get("/hub/today", params={"offset": 330}).json()["goals"][0]["progress_pct"] == 50
    assert "links" in c.get("/hub/links").json()
    b = c.get("/briefing", params={"kind": "morning", "offset": 330}).json()
    assert b["kind"] == "morning" and any(s.get("id") == "goals" for s in b["sections"])
    assert c.get("/briefing").json()["sections"]                              # default kind still works
    z = zipfile.ZipFile(lfs.create_backup("t", schema_version=db.SCHEMA_VERSION))
    assert "data/goals.json" in z.namelist() and "data/habits.json" in z.namelist()
    assert db.SCHEMA_VERSION == 7                                               # no database change
    assert c.delete(f"/goals/{g['id']}").json() == {"deleted": g["id"]} and c.delete(f"/goals/{g['id']}").status_code == 404
    assert c.delete(f"/habits/{h['id']}").json() == {"deleted": h["id"]}
    (lfs.data_dir() / "habits.json").write_text("{bad", encoding="utf-8")
    assert c.get("/habits").json() == {"habits": []}
    assert any(p.name.startswith("habits.corrupt-") for p in lfs.data_dir().iterdir())
