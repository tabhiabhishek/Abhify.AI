"""7.9 Multimodal + 8.0 Personal AI OS (Windows): the shared cases (Python reference); multi-step plans (each step an ordinary
proposal: approved, logged and undone on its own); AI-suggested actions (extra permission, local model only, strict
validation, never online, never a memory); habit reminder times (validated, once per day); the monthly review and Abhi
overview (read-only); the optional local image model (validation, never stored, local Ollama only)."""
import base64
import json
from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"
OC = json.loads((DATA / "os_cases.json").read_text(encoding="utf-8"))
ALL_W = ["goal.create", "habit.create", "habit.check", "focus.start", "calendar.add", "memory.save"]


# --------------------------------------------------------------------------- shared cases
def test_os_cases():
    import os_core as oc
    T = OC["today"]
    for c in OC["stop"]:
        assert oc.is_stop(c["text"]) is c["want"], c["text"]
    for c in OC["request"]:
        assert oc.looks_like_request(c["text"]) is c["want"], c["text"]
    for c in OC["prompt"]:
        assert oc.suggest_prompt(c["text"], T, c["allowed"]) == c["want"]
    for c in OC["model"]:
        assert oc.from_model(c["reply"], c["text"], T, c["platform"], c["enabled"]) == c["want"], c["name"]
    for c in OC["plans"]:
        assert oc.plan(c["text"], T, c["platform"], c["enabled"]) == c["want"], c["text"]
    for c in OC["monthly"]:
        assert oc.monthly(c["input"], T) == c["want"]
    for c in OC["remind_due"]:
        assert oc.due_reminders(c["habits"], T, c["now_min"], c["fired"]) == c["want"]


def test_case_file_is_current():
    import subprocess
    import sys
    before = (DATA / "os_cases.json").read_bytes()
    r = subprocess.run([sys.executable, str(Path(__file__).parent / "make_os_cases.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (DATA / "os_cases.json").read_bytes() == before


def _client(grant_suggest=False, enable=ALL_W):
    from fastapi.testclient import TestClient
    import consent
    import main
    consent.ensure_initialized()
    consent.set_grant("actions.propose.local", True)
    if grant_suggest:
        consent.set_grant("actions.suggest.local", True)
    c = TestClient(main.app)
    c.put("/actions/settings", json={"enabled": {a: True for a in enable}})
    return c


# --------------------------------------------------------------------------- plans
def test_plans_are_ordinary_proposals_each_approved_and_undone(migrated):
    c = _client(enable=["goal.create", "calendar.add"])                         # habit.create stays off
    pl = c.post("/actions/plan", json={"text": "plan study for SQL by 2099-01-10"}).json()["plan"]
    assert pl["kind"] == "study" and pl["steps"][0]["action"] == "goal.create" and pl["steps"][0]["id"]
    off = [s for s in pl["steps"] if not s["allowed"]]
    assert [s["action"] for s in off] == ["habit.create"] and off[0]["id"] is None    # shown, can't be done
    assert c.get("/goals").json()["goals"] == []                                   # nothing done yet
    done = []
    for s in pl["steps"]:
        if s["id"]:
            r = c.post(f"/actions/{s['id']}/apply", json={"approved": True})
            assert r.status_code == 200, r.text
            done.append(r.json()["entry"]["id"])
    assert c.get("/goals").json()["goals"][0]["title"] == "Learn SQL"
    assert sum(1 for e in c.get("/calendar/events").json()["events"] if e["title"] == "Study: SQL") == 6
    log = c.get("/actions/log").json()["log"]
    assert len(log) == 7 and all(e["can_undo"] for e in log)
    c.post(f"/actions/log/{done[1]}/undo")                                          # undo one step only
    assert sum(1 for e in c.get("/calendar/events").json()["events"] if e["title"] == "Study: SQL") == 5
    assert c.post("/actions/plan", json={"text": "plan my holiday"}).json() == {"plan": None}


def test_plans_need_the_permission(migrated):
    import consent
    c = _client()
    consent.set_grant("actions.propose.local", False)
    assert c.post("/actions/plan", json={"text": "plan my week"}).json() == {"plan": None}


# --------------------------------------------------------------------------- AI suggestions
def test_suggestions_need_the_extra_permission_and_use_the_local_model(migrated, monkeypatch):
    import actions
    calls = []

    async def fake(prompt):
        calls.append(prompt)
        return '{"action":"calendar.add","title":"Dentist","date":"2099-01-02","time":"09:30","minutes":30}'
    monkeypatch.setattr(actions, "_local_model", fake)
    c = _client()
    text = "remind me about the dentist on 2099-01-02 at half past nine"
    assert c.post("/actions/suggest", json={"text": text}).json() == {"proposal": None} and calls == []   # permission off: model never asked
    c = _client(grant_suggest=True)
    p = c.post("/actions/suggest", json={"text": text}).json()["proposal"]
    assert p["source"] == "ai" and p["preview"] == 'Add the event "Dentist" on 2099-01-02 at 09:30 for 30 min' and len(calls) == 1
    assert "memory.save" not in calls[0] and "Request: remind me about the dentist" in calls[0]
    assert c.get("/calendar/events").json()["events"] == []                                               # nothing done yet
    assert c.post(f"/actions/{p['id']}/apply", json={"approved": True}).status_code == 200
    assert c.get("/calendar/events").json()["events"][0]["title"] == "Dentist"
    # questions, chit-chat and fixed phrases never reach the model
    for t in ("what is on my calendar tomorrow?", "tell me a joke", "add goal Ship 8.0", "plan my week"):
        c.post("/actions/suggest", json={"text": t})
    assert len(calls) == 1


def test_suggestions_reject_bad_model_replies_and_never_save_memories(migrated, monkeypatch):
    import actions
    replies = iter(['{"action":"memory.save","text":"pin 1234"}', '{"action":"calendar.add","title":"Board meeting","date":"2099-01-02"}',
                    "not json at all", '{"action":"goal.create","title":"Dentist","date":"1999-01-01"}'])

    async def fake(prompt):
        return next(replies)
    monkeypatch.setattr(actions, "_local_model", fake)
    c = _client(grant_suggest=True)
    for _ in range(4):
        assert c.post("/actions/suggest", json={"text": "remind me about the dentist on friday"}).json() == {"proposal": None}


def test_suggestions_never_use_an_online_default_model(migrated, monkeypatch):
    import asyncio
    import actions
    import system_service as system
    monkeypatch.setattr(system, "active_models", lambda: {"llm": "@groq:llama-3.3-70b", "embed": "nomic-embed-text"})
    with pytest.raises(RuntimeError):
        asyncio.run(actions._local_model("x"))
    c = _client(grant_suggest=True)
    assert c.post("/actions/suggest", json={"text": "remind me about the dentist on friday"}).json() == {"proposal": None}


# --------------------------------------------------------------------------- habit reminders, monthly review, overview
def test_habit_reminder_times_and_once_a_day(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    import productivity
    c = TestClient(main.app)
    assert c.post("/habits?offset=0", json={"title": "Walk", "remind": "8am"}).status_code == 422
    h = c.post("/habits?offset=0", json={"title": "Walk", "remind": "8:05"}).json()
    assert h["remind"] == "08:05"
    other = c.post("/habits?offset=0", json={"title": "Read"}).json()
    assert "remind" not in other                                                          # unchanged for habits without one
    day = 20789 * 86_400_000
    monkeypatch.setattr(productivity, "_now", lambda: day + 8 * 3_600_000)               # 08:00: not yet
    assert c.post("/os/reminders/check?offset=0").json() == {"due": []}
    monkeypatch.setattr(productivity, "_now", lambda: day + 9 * 3_600_000)               # 09:00: due once
    due = c.post("/os/reminders/check?offset=0").json()["due"]
    assert [d["title"] for d in due] == ["Walk"]
    assert c.post("/os/reminders/check?offset=0").json() == {"due": []}                   # shown once per day
    assert c.patch(f"/habits/{h['id']}?offset=0", json={"remind": None}).json().get("remind") is None
    assert c.patch(f"/habits/{h['id']}?offset=0", json={"title": "Walk more"}).json().get("remind") is None


def test_monthly_review_and_overview_are_read_only(migrated):
    from fastapi.testclient import TestClient
    import local_file_service as lfs
    import main
    c = TestClient(main.app)
    c.post("/goals", json={"title": "Ship 8.0"})
    before = sorted(p.name for p in lfs.data_dir().glob("*.json"))
    m = c.get("/os/monthly?offset=0").json()
    assert m["goals"]["active"] == 1 and m["highlights"]
    o = c.get("/os/overview?offset=0").json()
    assert set(o) == {"today", "monthly", "skills", "research", "actions"}
    assert o["actions"] == {"permission": False, "suggest": False, "enabled": 0}
    assert sorted(p.name for p in lfs.data_dir().glob("*.json")) == before                 # nothing new written


# --------------------------------------------------------------------------- 7.9 vision
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 32).decode()


def test_vision_validates_images_and_uses_only_local_ollama(migrated, monkeypatch):
    import httpx
    from fastapi.testclient import TestClient
    import main
    import system_service as system
    import vision
    c = TestClient(main.app)

    async def status_none():
        return {"reachable": True, "models": [{"name": "qwen2.5:latest"}]}
    monkeypatch.setattr(system, "ollama_status", status_none)
    st = c.get("/vision/status").json()
    assert st["installed"] == [] and st["local_only"] and [m["name"] for m in st["models"]] == vision.NAMES
    assert c.post("/vision/ask", json={"image": PNG, "question": "What is this?"}).status_code == 409   # nothing installed
    assert c.post("/vision/ask", json={"image": base64.b64encode(b"GIF89a....").decode()}).status_code == 422
    assert c.post("/vision/ask", json={"image": "!!!not base64"}).status_code == 422

    async def status_one():
        return {"reachable": True, "models": [{"name": "moondream:1.8b"}]}
    monkeypatch.setattr(system, "ollama_status", status_one)
    sent = {}

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json):
            sent["url"], sent["body"] = url, json
            return httpx.Response(200, json={"message": {"content": "A small test image."}})
    monkeypatch.setattr(vision.httpx, "AsyncClient", FakeClient)
    r = c.post("/vision/ask", json={"image": "data:image/png;base64," + PNG, "question": "What is this?"}).json()
    assert r == {"answer": "A small test image.", "model": "moondream:1.8b", "stored": False}
    assert sent["url"].startswith(("http://localhost:11434", "http://127.0.0.1:11434")) and sent["body"]["messages"][0]["images"] == [PNG]


# --------------------------------------------------------------------------- 8.0 reliability: honest answers
def test_honest_answer_cases_and_agent_finish(migrated):
    import os_core as oc
    from langchain_core.messages import AIMessage
    import agent
    for c in OC["claims"]:
        assert oc.claims_action(c["text"]) is c["want"], c["text"]
    for c in OC["honest"]:
        assert list(oc.honest_answer(c["answer"], c["tools"])) == c["want"]
    # the chat's final step: a claimed action with no tool run gets the note (this is what the model wrote on 2026-11-27)
    r = agent._finish("Create a task called buy milk", [AIMessage("Task created: **Buy Milk**\n* Status: Pending")], {"save_history": False},
                      "c1", [], None, None)
    assert r["answer"].endswith(oc.ACTION_CLAIM_NOTE) and r["tools_used"] == []
    r = agent._finish("what is 2+2", [AIMessage("2 + 2 = 4.")], {"save_history": False}, "c1", [], None, None)
    assert r["answer"] == "2 + 2 = 4."


# --------------------------------------------------------------------------- 8.0 Home: model recommendation (Part 9)
def _diag(vram=0.0, ram=16.0, free=100.0, installed=("qwen2.5:latest",), reachable=True):
    return {"ram": {"total_gb": ram}, "gpus": [{"vram_gb": vram, "driver": "x"}] if vram else [], "disk": {"models_free_gb": free},
            "ollama": {"reachable": reachable, "models": [{"name": n} for n in installed]}}


def test_model_recommendation_only_for_verified_comfortable_upgrades():
    import hardware_advisor as ha
    # a 24 GB GPU: the 14B model fits comfortably and is better than the installed 7B default -> recommended, with verified facts
    r = ha.recommendation(_diag(vram=24.0), default_model="qwen2.5")
    rec = r["recommendation"]
    assert rec and rec["name"] == "qwen2.5:14b" and rec["compatibility"] == "compatible" and rec["execution"].startswith("Local · GPU")
    cat = {m["name"]: m for m in ha.catalog()["models"]}
    assert rec["download_gb"] == round(cat["qwen2.5:14b"]["download_bytes"] / 1e9, 2) and rec["license"] == cat["qwen2.5:14b"]["license"]
    assert not any(e["name"] == "qwen2.5:14b" for e in r["excluded"])
    # library-only models are never recommended, whatever the hardware
    assert all(not cat[e["name"]].get("library_only") or e["reason"] == "offered in the Model Library only" or e["reason"] == "installed already" for e in r["excluded"])
    # the same machine with too little disk: nothing (the reason is recorded)
    r = ha.recommendation(_diag(vram=24.0, free=5.0), default_model="qwen2.5")
    assert r["recommendation"] is None and any("free disk" in e["reason"] for e in r["excluded"] if e["name"] == "qwen2.5:14b")
    # a 12 GB GPU (this PC): the 14B model would be tight -> nothing recommended
    assert ha.recommendation(_diag(vram=12.0), default_model="qwen2.5")["recommendation"] is None
    # the best model is installed already -> nothing; Ollama not running -> nothing; unknown current model -> nothing
    assert ha.recommendation(_diag(vram=24.0, installed=("qwen2.5:14b", "qwen2.5:latest")), default_model="qwen2.5:14b")["recommendation"] is None
    assert ha.recommendation(_diag(vram=24.0, reachable=False), default_model="qwen2.5")["recommendation"] is None
    assert ha.recommendation(_diag(vram=24.0), default_model="some-custom-model")["recommendation"] is None


def test_recommendation_route_is_local_only_and_read_only(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    import system_service as system

    async def diag():
        return _diag(vram=24.0)
    monkeypatch.setattr(system, "diagnostics", diag)
    c = TestClient(main.app)
    r = c.get("/setup/recommendation").json()
    assert r["recommendation"]["name"] == "qwen2.5:14b" and "Nothing is downloaded" in r["note"]
