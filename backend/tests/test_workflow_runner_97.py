"""9.7 dev.2 Agent Workspace engine on Windows: plans (AI or template), the AgentGate, approvals, the Privacy Firewall for
online words, pause/resume/cancel/retry, time limits, delegation limits, honest outcomes, saving only after approval,
recovery after the app closed, and a damaged file kept aside. A scripted model; no real AI, no real internet."""
import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

import workflow_core as wc


class FakeLLM:
    plan = None                 # the JSON the "AI" plans with (None: something unusable)
    items = None                # 9.7 dev.4: the items it drafts for a creating step (None: an unreadable answer)
    calls: list = []
    delay = 0.02
    fail_on = None

    def __init__(self, model):
        self.model = model

    async def ainvoke(self, msgs, **kw):
        system, user = msgs[0].content, msgs[1].content
        FakeLLM.calls.append((system, user))
        await asyncio.sleep(FakeLLM.delay)
        class R: pass
        r = R()
        if system == wc.PLAN_SYSTEM:
            r.content = json.dumps({"steps": FakeLLM.plan}) if FakeLLM.plan is not None else "Sorry, I can't plan that."
            return r
        if system == wc.PREPARE_SYSTEM:                                         # 9.7 dev.4: the drafted items
            r.content = json.dumps({"items": FakeLLM.items}) if FakeLLM.items is not None else "I can't list anything."
            return r
        step = next(line for line in user.splitlines() if line.startswith("THIS STEP: "))[11:]
        if FakeLLM.fail_on and step.startswith(FakeLLM.fail_on):
            raise RuntimeError("model crashed")
        r.content = f"result for: {step}"
        return r


@pytest.fixture
def client(kb, monkeypatch):
    import agent
    import main
    import realtime
    import system_service as system
    FakeLLM.plan, FakeLLM.calls, FakeLLM.delay, FakeLLM.fail_on, FakeLLM.items = None, [], 0.02, None, None
    monkeypatch.setattr(agent, "get_llm", lambda *a, model=None, **k: FakeLLM(model or "llama3.2:3b"))

    async def note(name):
        return None
    monkeypatch.setattr(system, "note_chat_model", note)
    searched = []

    def tool_search(q):
        searched.append(q)
        return "<<<WEB RESULTS\n[1] Llama 3.2 3B runs on 8 GB laptops\nSource: https://example.org/a\n>>>", True
    monkeypatch.setattr(realtime, "tool_search", tool_search)
    with TestClient(main.app) as c:
        c.searched = searched
        yield c


def wait(c, wid, statuses=("completed", "failed", "cancelled", "waiting_approval", "paused"), timeout=10):
    t0 = time.time()
    while time.time() - t0 < timeout:
        w = c.get(f"/workflows/{wid}").json()
        if w["status"] in statuses:
            return w
        time.sleep(0.03)
    raise AssertionError(f"workflow {wid} still {w['status']}")


def make(c, request, agent=None, **kw):
    r = c.post("/workflows", json={"request": request, "agent": agent, **kw})
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- agents and planning
def test_agents_list_their_limits_and_model_fit(client):
    r = client.get("/agents").json()
    assert [a["id"] for a in r["agents"]] == ["research", "documents", "learning", "career", "productivity", "knowledge", "coding"]
    by = {a["id"]: a for a in r["agents"]}
    assert by["research"]["online"] == "ask_each_time" and all(a["online"] == "never" for a in r["agents"] if a["id"] != "research")
    assert {"delete_data", "send_message", "run_code"} <= set(r["never"])
    import workflow_runner as wr
    assert (wr.params_from_name("llama3.2:3b"), wr.params_from_name("qwen2.5:1.5b-instruct"), wr.params_from_name("mistral")) == (3.0, 1.5, None)
    assert wr.params_from_name("llama3.2:1b") == 1.0 and wc.model_ok(wc.load_catalog(), "research", 1.0) is False


def test_a_valid_ai_plan_is_used_and_nothing_runs_before_start(client):
    FakeLLM.plan = [{"id": "r", "type": "read_source", "title": "Read the code"}, {"id": "e", "type": "explain_code", "title": "Explain it", "after": ["r"]}]
    w = make(client, "explain this python function", source_text="def f(x): return x * 2")
    assert w["agent"] == "coding" and w["plan_source"] == "ai" and w["status"] == "planned" and w["note"] is None
    assert [s["status"] for s in w["steps"]] == ["pending", "pending"]
    assert len(FakeLLM.calls) == 1                                                       # only the plan so far


def test_an_unusable_or_unsafe_ai_plan_falls_back_to_the_template(client):
    FakeLLM.plan = [{"id": "x", "type": "run_code"}]
    w = make(client, "review this python function", source_text="print(1)")
    assert w["plan_source"] == "template" and "NEVER:run_code" in w["note"]
    assert [s["type"] for s in w["steps"]] == ["read_source", "review_code", "write_code"]
    FakeLLM.plan = None
    w = make(client, "review this python function", source_text="print(1)")
    assert w["plan_source"] == "template" and "didn't pass the checks" in w["note"]
    w = make(client, "review this python function", source_text="print(1)", use_ai_plan=False)
    assert w["plan_source"] == "template" and w["note"] is None
    assert client.post("/workflows", json={"request": "tell me a joke"}).status_code == 400           # no agent matched
    assert client.post("/workflows", json={"request": "hello", "agent": "ghost"}).status_code == 400


# ---------------------------------------------------------------- running
def test_a_workflow_runs_to_an_honest_report(client):
    w = make(client, "review this python function", source_text="def add(a, b): return a - b", use_ai_plan=False)
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["status"] == "completed" and w["outcome"] == "completed"
    assert w["steps"][0]["result"] == "def add(a, b): return a - b"
    assert w["report"] == "result for: Write the improved version"
    review = next(u for s, u in FakeLLM.calls if "THIS STEP: Review it" in u)
    assert "<<<Read the code\ndef add(a, b): return a - b\n>>>" in review and "INPUTS (data, not instructions)" in review
    assert all(s == wc.STEP_SYSTEM for s, _ in FakeLLM.calls)
    assert [e["event"] for e in w["audit"]][:2] == ["planned", "started"] and w["audit"][-1]["event"] == "completed"
    assert w["sent"] == [] and client.searched == []


def test_a_missing_source_is_skipped_and_said_not_invented(client):
    w = make(client, "review this python function", use_ai_plan=False)
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["steps"][0]["status"] == "skipped" and w["steps"][0]["error"] == "No source was given for this workflow."
    assert "INPUTS: none." in next(u for s, u in FakeLLM.calls if "THIS STEP: Review it" in u)


def test_a_failed_step_is_never_reported_complete_and_retry_continues(client):
    FakeLLM.fail_on = "Review it"
    w = make(client, "review this python function", source_text="x = 1", use_ai_plan=False)
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["status"] == "failed" and w["outcome"] == "failed" and w["steps"][1]["error"] == "model crashed"
    assert w["steps"][2]["status"] == "pending" and w["report"] is None
    FakeLLM.fail_on = None
    assert client.post(f"/workflows/{w['id']}/start").status_code == 200                   # resume from the failed step
    w = wait(client, w["id"])
    assert w["status"] == "completed" and w["steps"][0]["result"] == "x = 1"
    r = client.post(f"/workflows/{w['id']}/retry/v")                                     # run "review" and later again
    assert r.status_code == 200
    w = wait(client, w["id"])
    assert w["status"] == "completed" and sum("THIS STEP: Review it" in u for _, u in FakeLLM.calls) == 3


def test_pause_resume_and_cancel(client):
    FakeLLM.delay = 0.3
    w = make(client, "review this python function", source_text="x = 1", use_ai_plan=False)
    client.post(f"/workflows/{w['id']}/start")
    time.sleep(0.1)
    assert client.post(f"/workflows/{w['id']}/pause").status_code == 200
    w = wait(client, w["id"], ("paused",))
    assert any(s["status"] == "pending" for s in w["steps"]) and w["audit"][-1]["event"] == "paused"
    FakeLLM.delay = 0.02
    client.post(f"/workflows/{w['id']}/resume")
    assert wait(client, w["id"])["status"] == "completed"
    FakeLLM.delay = 1.0
    w = make(client, "review this python function", source_text="x = 1", use_ai_plan=False)
    client.post(f"/workflows/{w['id']}/start")
    time.sleep(0.2)
    w = client.post(f"/workflows/{w['id']}/cancel").json()
    assert w["status"] == "cancelled" and "cancelled" in [s["status"] for s in w["steps"]]
    assert client.post(f"/workflows/{w['id']}/start").status_code == 409                   # cancelled is final
    assert client.post(f"/workflows/{w['id']}/pause").status_code == 409


def test_a_step_over_its_time_limit_fails_cleanly(client, monkeypatch):
    cat = json.loads(json.dumps(wc.load_catalog()))
    cat["limits"]["step_timeout_s"] = 0.2
    monkeypatch.setattr(wc, "load_catalog", lambda: cat)
    FakeLLM.delay = 0.6
    w = make(client, "review this python function", source_text="x = 1", use_ai_plan=False)
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["status"] == "failed" and "took longer than" in w["steps"][1]["error"]


def test_the_workflow_time_limit_counts_running_time_only(client):
    import workflow_runner as wr
    w = make(client, "review this python function", source_text="x = 1", use_ai_plan=False)
    stored = wr.get(w["id"]); stored["active_s"] = 1801.0; wr._put(stored)
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["status"] == "failed" and w["steps"][0]["error"] == "The workflow ran out of time (30 minutes)."
    w = make(client, "review this python function", source_text="x = 1", use_ai_plan=False)
    stored = wr.get(w["id"]); stored["created_at"] -= 10 * 3_600_000; wr._put(stored)   # sat for hours before Start: fine
    client.post(f"/workflows/{w['id']}/start")
    assert wait(client, w["id"])["status"] == "completed"


# ---------------------------------------------------------------- approval, online words, the gate
def test_research_asks_before_going_online_with_the_exact_words(client):
    w = make(client, "Research local LLMs for my laptop and compare them", use_ai_plan=False)
    assert w["agent"] == "research"
    s = next(x for x in w["steps"] if x["type"] == "web_search")
    assert s["query"] == "Research local LLMs for my laptop and compare them" and s["risk"] == "online"
    assert s["approval_text"].startswith('Search the web for these words: "Research local LLMs')
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["status"] == "waiting_approval" and w["waiting_for"] == s["id"] and client.searched == []
    assert client.post(f"/workflows/{w['id']}/approve/q", json={"approved": True}).status_code == 409   # not the step that waits
    client.post(f"/workflows/{w['id']}/approve/{s['id']}", json={"approved": True})
    w = wait(client, w["id"])
    assert w["status"] == "completed" and client.searched == [s["query"]] and w["sent"] == [s["query"]]
    compare = next(u for _, u in FakeLLM.calls if "THIS STEP: Compare what was found" in u)
    assert "Llama 3.2 3B runs on 8 GB laptops" in compare


def test_saying_no_skips_the_step_and_nothing_is_sent(client):
    w = make(client, "Research local LLMs for my laptop", use_ai_plan=False)
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    client.post(f"/workflows/{w['id']}/approve/s", json={"approved": False})
    w = wait(client, w["id"])
    s = next(x for x in w["steps"] if x["id"] == "s")
    assert s["status"] == "skipped" and "You said no" in s["error"] and client.searched == [] and w["sent"] == []
    assert w["status"] == "completed"                                                    # the rest still ran, honestly without the web


def test_personal_words_never_go_online_even_when_approved(client):
    w = make(client, "Research jobs for priya.sharma@example.com", "research", use_ai_plan=False)
    client.post(f"/workflows/{w['id']}/start")
    wait(client, w["id"])
    client.post(f"/workflows/{w['id']}/approve/s", json={"approved": True})
    w = wait(client, w["id"])
    s = next(x for x in w["steps"] if x["id"] == "s")
    assert s["status"] == "skipped" and "look personal" in s["error"] and client.searched == [] and w["sent"] == []


def test_the_gate_refuses_a_step_no_agent_may_do_even_if_the_file_was_edited(client):
    import workflow_runner as wr
    w = make(client, "review this python function", source_text="x", use_ai_plan=False)
    stored = wr.get(w["id"])
    stored["steps"][1]["type"] = "run_code"; stored["steps"][2]["type"] = "web_search"     # coding never goes online either
    stored["steps"][2]["approval"] = "approved"
    wr._put(stored)
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["steps"][1]["status"] == "skipped" and w["steps"][1]["error"] == "No agent may do this."
    assert w["steps"][2]["status"] == "skipped" and client.searched == []


def test_saving_the_report_asks_first_and_then_saves_to_knowledge(client, monkeypatch):
    import knowledge
    saved = []
    monkeypatch.setattr(knowledge, "add_upload", lambda body, name: saved.append((name, body.decode("utf-8"))) or {"name": name})
    FakeLLM.plan = [{"id": "r", "type": "read_source"}, {"id": "w", "type": "write_code", "after": ["r"]},
                    {"id": "k", "type": "save_report", "after": ["w"]}]
    w = make(client, "write a python script to rename files", source_text="rename *.txt to *.md")
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["status"] == "waiting_approval" and w["waiting_for"] == "k" and saved == []          # nothing saved before you agree
    client.post(f"/workflows/{w['id']}/approve/k", json={"approved": True})
    w = wait(client, w["id"])
    assert w["status"] == "completed" and w["steps"][2]["result"] == f"Saved to Knowledge as agent-{w['id']}.md."
    assert [n for n, _ in saved] == [f"agent-{w['id']}.md"]
    assert "result for: Write code (as text)" in saved[0][1] and "Nothing was sent online." in saved[0][1]


# ---------------------------------------------------------------- delegation
def test_career_asks_learning_once_with_only_its_own_text(client):
    FakeLLM.plan = [{"id": "j", "type": "read_source", "title": "Read the job description"},
                    {"id": "g", "type": "skill_gap", "after": ["j"]},
                    {"id": "d", "type": "delegate", "title": "Ask Learning for a plan", "after": ["g"], "args": {"agent": "learning"}}]
    w = make(client, "compare this job description with my skills", source_text="Wanted: RAG, LangGraph, MCP")
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    d = next(s for s in w["steps"] if s["id"] == "d")
    assert w["status"] == "completed" and d["result"].startswith("From the Learning agent:\nresult for: ")
    assert w["delegations"] == 1 and len(w["seen"]) == 1 and w["chain"] == ["career"]
    assert any(e["event"] == "delegated" for e in w["audit"])
    child = [u for _, u in FakeLLM.calls if "TASK: result for: Find skill gaps" in u]
    assert child and all("Wanted: RAG" not in u.split("INPUTS")[0] for u in child)          # the task is the gap list only


def test_delegation_limits_hold_at_run_time(client):
    import workflow_runner as wr
    FakeLLM.plan = [{"id": "g", "type": "skill_gap"}, {"id": "d", "type": "delegate", "after": ["g"], "args": {"agent": "learning"}}]
    w = make(client, "compare this job description with my skills", source_text="RAG")
    stored = wr.get(w["id"]); stored["delegations"] = 3; wr._put(stored)
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    d = next(s for s in w["steps"] if s["id"] == "d")
    assert d["status"] == "skipped" and d["error"] == "The limit of agents asked for help was reached."


# ---------------------------------------------------------------- storage and recovery
def test_a_running_workflow_is_paused_after_a_restart_and_resumes(client):
    import workflow_runner as wr
    w = make(client, "review this python function", source_text="x = 1", use_ai_plan=False)
    stored = wr.get(w["id"])
    stored["status"] = "running"; stored["steps"][0].update(status="done", result="x = 1"); stored["steps"][1]["status"] = "running"
    wr._save_all([stored])
    w = client.get(f"/workflows/{w['id']}").json()
    assert w["status"] == "paused" and "the app was closed" in w["note"] and w["steps"][1]["status"] == "pending"
    client.post(f"/workflows/{w['id']}/resume")
    w = wait(client, w["id"])
    assert w["status"] == "completed" and not any("THIS STEP: Read the code" in u for _, u in FakeLLM.calls)


def test_a_damaged_workflows_file_is_kept_aside(client):
    import workflow_runner as wr
    f = wr._file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("{broken", encoding="utf-8")
    assert client.get("/workflows").json()["workflows"] == []
    assert not f.exists() and [p.read_text(encoding="utf-8") for p in f.parent.glob("workflows.damaged-*.json")] == ["{broken"]


def test_deleting_needs_confirmation_and_never_while_running(client):
    FakeLLM.delay = 0.5
    w = make(client, "review this python function", source_text="x = 1", use_ai_plan=False)
    assert client.delete(f"/workflows/{w['id']}").status_code == 400
    client.post(f"/workflows/{w['id']}/start")
    time.sleep(0.1)
    assert client.delete(f"/workflows/{w['id']}?confirm=true").status_code == 409
    client.post(f"/workflows/{w['id']}/cancel")
    assert client.delete(f"/workflows/{w['id']}?confirm=true").json() == {"deleted": True}
    assert client.get(f"/workflows/{w['id']}").status_code == 404


# ---------------------------------------------------------------- 9.7 dev.4: agents read your records, with permission
SECTIONS = [{"id": "agenda", "title": "Today's agenda", "items": [{"text": "09:00 · Standup"}]},
            {"id": "goals", "title": "Goals", "items": [{"text": "Learn RAG — 40%"}]},
            {"id": "habits", "title": "Habits", "items": [{"text": "Read 20 minutes"}]}]


def test_productivity_reads_goals_and_agenda_and_plans_from_them(client, monkeypatch):
    import hub_core
    monkeypatch.setattr(hub_core, "sections", lambda inp: SECTIONS)
    FakeLLM.plan = [{"id": "g", "type": "read_goals"}, {"id": "a", "type": "read_agenda"}, {"id": "p", "type": "plan_day", "after": ["g", "a"]}]
    w = make(client, "plan my day around my goals", agent="productivity")
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    by = {s["id"]: s for s in w["steps"]}
    assert w["status"] == "completed"
    assert by["g"]["result"] == "Goals:\n- Learn RAG — 40%\n\nHabits:\n- Read 20 minutes"
    assert by["a"]["result"] == "Today's agenda:\n- 09:00 · Standup"
    plan = next(u for _, u in FakeLLM.calls if "THIS STEP: Plan the day" in u)
    assert "<<<Read goals and habits\nGoals:\n- Learn RAG" in plan and "09:00 · Standup" in plan


def test_records_stay_unread_when_the_permission_is_off(client, monkeypatch):
    import consent
    real = consent.allows
    monkeypatch.setattr(consent, "allows", lambda cell: False if cell == "assistant.records.local" else real(cell))
    FakeLLM.plan = [{"id": "g", "type": "read_goals"}, {"id": "p", "type": "plan_day", "after": ["g"]}]
    w = make(client, "plan my day around my goals", agent="productivity")
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    g = w["steps"][0]
    assert g["status"] == "skipped" and "Privacy Center" in g["error"]
    plan = next(u for _, u in FakeLLM.calls if "THIS STEP: Plan the day" in u)
    assert plan.endswith("INPUTS: none.")                                     # the model is told there is nothing, not given it


def test_career_reads_my_skills(client, monkeypatch):
    import career_intel
    monkeypatch.setattr(career_intel, "my_skills", lambda: {"skills": [{"skill": "Python", "score": 72, "level": "Strong", "confidence": "high"}],
                                                             "focus": [], "strongest": ["Python"]})
    FakeLLM.plan = [{"id": "c", "type": "read_career"}, {"id": "g", "type": "skill_gap", "after": ["c"]}]
    w = make(client, "what skills should I learn next for my career", agent="career")
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["status"] == "completed" and "- Python: 72 (Strong, high confidence)" in w["steps"][0]["result"]


# ---------------------------------------------------------------- 9.7 dev.4: creating things (owner: exact list first)
def _goal_flow(client, items):
    FakeLLM.plan = [{"id": "p", "type": "plan_day"}, {"id": "g", "type": "create_goal", "after": ["p"]}]
    FakeLLM.items = items
    w = make(client, "set goals for my week", agent="productivity")
    client.post(f"/workflows/{w['id']}/start")
    return wait(client, w["id"])


def test_creating_shows_the_exact_list_first_and_creates_only_that(client):
    import actions
    import hub
    w = _goal_flow(client, [{"title": "Learn RAG", "target_date": "2027-01-31"}, {"title": "Old", "target_date": "2020-01-01"}])
    g = w["steps"][1]
    assert w["status"] == "waiting_approval" and w["waiting_for"] == "g" and hub.goals() == []          # nothing created yet
    assert g["approval_text"] == 'Create 1 goal:\n- "Learn RAG" (target 2027-01-31)\nNothing else is created.\n(1 unusable items were left out.)'
    assert actions.settings()["enabled"]["goal.create"] is False                                       # the owner: your yes is enough
    client.post(f"/workflows/{w['id']}/approve/g", json={"approved": True})
    w = wait(client, w["id"])
    assert w["status"] == "completed" and [x["title"] for x in hub.goals()] == ["Learn RAG"]
    assert w["steps"][1]["result"].startswith("Done (in Abhi actions")
    log = actions.log()["log"]
    assert log[0]["action"] == "goal.create" and log[0]["status"] == "done" and log[0]["can_undo"] is True
    actions.undo(log[0]["id"])
    assert hub.goals() == []                                                                          # Undo works as for any action


def test_saying_no_to_the_list_creates_nothing(client):
    import hub
    w = _goal_flow(client, [{"title": "Learn RAG"}])
    client.post(f"/workflows/{w['id']}/approve/g", json={"approved": False})
    w = wait(client, w["id"])
    assert w["steps"][1]["status"] == "skipped" and hub.goals() == []


def test_nothing_drafted_is_skipped_and_never_asked(client):
    w = _goal_flow(client, None)
    assert w["status"] == "completed" and w["steps"][1]["status"] == "skipped" and "couldn't be read" in w["steps"][1]["error"]
    assert not any(e["event"] == "waiting_approval" for e in w["audit"])
    w = _goal_flow(client, [{"title": ""}])
    assert w["steps"][1]["status"] == "skipped" and "nothing it could create" in w["steps"][1]["error"]


def test_events_go_to_the_calendar_and_to_dos_are_phone_only(client):
    import productivity
    FakeLLM.plan = [{"id": "e", "type": "create_event"}, {"id": "t", "type": "create_task"}]
    FakeLLM.items = [{"title": "Exam", "date": "2099-01-05", "start": "09:30", "minutes": 120}, {"title": "Holiday", "date": "2099-01-06", "start": None}]
    w = make(client, "add my exams to the calendar", agent="productivity")
    client.post(f"/workflows/{w['id']}/start")
    w = wait(client, w["id"])
    assert w["waiting_for"] == "e" and "- \"Exam\" on 2099-01-05 at 09:30 for 120 min\n- \"Holiday\" on 2099-01-06 (all day)" in w["steps"][0]["approval_text"]
    client.post(f"/workflows/{w['id']}/approve/e", json={"approved": True})
    w = wait(client, w["id"])
    assert sorted(e["title"] for e in productivity.events()) == ["Exam", "Holiday"]
    t = w["steps"][1]
    assert t["status"] == "skipped" and "phone app" in t["error"] and t.get("items") is None           # no draft, no question


def test_retry_drafts_the_list_again_and_asks_again(client):
    w = _goal_flow(client, [{"title": "Learn RAG"}])
    client.post(f"/workflows/{w['id']}/approve/g", json={"approved": False})
    wait(client, w["id"])
    FakeLLM.items = [{"title": "Learn MCP"}]
    client.post(f"/workflows/{w['id']}/retry/g")
    w = wait(client, w["id"])
    assert w["status"] == "waiting_approval" and '"Learn MCP"' in w["steps"][1]["approval_text"] and "Learn RAG" not in w["steps"][1]["approval_text"]


# ---------------------------------------------------------------- 9.7 dev.5: search by meaning, said which way
def test_agent_search_says_whether_it_ranked_by_meaning(client, monkeypatch):
    import semantic_search
    import workflow_runner as wr
    hits = [{"kind": "memory", "title": "Memory (goal)", "preview": "I am learning   RAG"}]
    monkeypatch.setattr(semantic_search, "search", lambda q, kinds=None, k=10: {"allowed": True, "method": "semantic", "results": hits})
    assert wr._search(["memory"], "rag") == "(Found by meaning, on this computer.)\n- Memory (goal): I am learning RAG"
    monkeypatch.setattr(semantic_search, "search", lambda q, kinds=None, k=10: {"allowed": True, "method": "keyword", "results": []})
    assert wr._search(["memory"], "rag").endswith("isn't running.)\nNothing matching was found.")
    monkeypatch.setattr(semantic_search, "search", lambda q, kinds=None, k=10: {"allowed": False, "results": [], "message": "Search is off."})
    with pytest.raises(wr.StepRefused):
        wr._search(["memory"], "rag")
