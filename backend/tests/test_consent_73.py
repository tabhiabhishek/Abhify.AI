"""7.3 M1 unified consent (Windows): shared consent cases, first-start migration, enforcement in the Assistant, Study and
Tasks (prompt captures with planted markers), revoke without restart, unreadable consent, API and backup."""
import asyncio
import json
from pathlib import Path

import pytest

CASES = json.loads((Path(__file__).parent / "data" / "consent_cases.json").read_text(encoding="utf-8"))


def run(c):
    return asyncio.run(c)


# --------------------------------------------------------------------------- shared cases (same file as Web and Android)
def test_cell_table_matches_the_shared_cases():
    import consent
    assert {k: list(v) for k, v in consent.CELLS.items()} == CASES["cells"]
    assert set(consent.LABELS) == set(consent.offered("windows"))


@pytest.mark.parametrize("case", CASES["migrate"], ids=lambda c: c["name"])
def test_migrate_cases(case):
    import consent
    assert consent.migrate(case["platform"], case["existing"], case["legacy"]) == case["grants"]


@pytest.mark.parametrize("case", CASES["allows"], ids=lambda c: c["name"])
def test_allows_cases(case):
    import consent
    assert consent.allows_in(case["grants"], case["cell"], case["memory_on"], case["platform"]) is case["expect"]


@pytest.mark.parametrize("case", CASES["set"], ids=lambda c: c["name"])
def test_set_cases(case):
    import consent
    if case.get("expect_error"):
        with pytest.raises(ValueError):
            consent.set_in(case["grants"], case["cell"], case["value"], case["now"], case["platform"])
        return
    grants, event = consent.set_in(case["grants"], case["cell"], case["value"], case["now"], case["platform"])
    assert grants == case["expect_grants"] and event == case["expect_event"]


@pytest.mark.parametrize("case", CASES["parse"], ids=lambda c: c["name"])
def test_parse_cases(case):
    import consent
    assert consent.parse(case["text"]) == case["expect_grants"]


# --------------------------------------------------------------------------- first start (BR-013)
def _fresh(data_root):
    import local_file_service as lfs
    (lfs.config_dir() / "consent.json").unlink()


def test_first_start_of_an_upgraded_install_keeps_7_2_1_behaviour(migrated):
    import consent
    import local_file_service as lfs
    import memory_service as mem
    _fresh(migrated)
    mem.add_memory("I prefer short answers", category="preference")
    assert consent.ensure_initialized() == "created"
    assert consent.allows("assistant.memories.local") and consent.view()["undecided"] == ["search.semantic.local", "actions.propose.local", "actions.suggest.local", "media.ocr.local", "media.transcripts.local", "search.transcripts.local", "search.image_text.local", "search.video_scenes.local"]   # 7.3.4: only the new opt-in search cell; 7.8: actions
    assert consent.ensure_initialized() == "kept"                                   # decided once
    assert any(e["action"] == "migrate" and e["cell"] == "existing" for e in consent.audit_log())
    assert "content" not in (lfs.config_dir() / "consent_audit.jsonl").read_text(encoding="utf-8")


def test_new_install_is_asked_about_memories(migrated):
    import consent
    import memory_service as mem
    _fresh(migrated)
    assert consent.ensure_initialized() == "created"
    assert consent.view()["undecided"] == ["assistant.memories.local", "providers.access.online", "search.semantic.local", "actions.propose.local", "actions.suggest.local", "media.ocr.local", "media.transcripts.local", "search.transcripts.local", "search.image_text.local", "search.video_scenes.local"]   # 7.3.2: online AI is asked too; 7.3.4: semantic search opt-in
    mem.add_memory("Fresh install memory", category="fact")
    assert consent.allows("assistant.memories.local") is False                     # undecided = denied
    assert consent.allows("assistant.documents.local") is True
    consent.set_grant("assistant.memories.local", True)
    assert consent.allows("assistant.memories.local") and consent.view()["undecided"] == ["providers.access.online", "search.semantic.local", "actions.propose.local", "actions.suggest.local", "media.ocr.local", "media.transcripts.local", "search.transcripts.local", "search.image_text.local", "search.video_scenes.local"]


def test_setup_completed_counts_as_an_existing_install(migrated):
    import consent
    import local_file_service as lfs
    _fresh(migrated)
    lfs.update_settings(setup_completed=True)
    consent.ensure_initialized()
    assert consent.allows("assistant.memories.local")


# --------------------------------------------------------------------------- Assistant enforcement (BR-011, BR-012, BR-015)
def _plant():
    import database as db
    import memory_service as mem
    import projects
    db.set_prefs(user_name="Markername Qx")
    mem.add_memory("My secret note is MEMORY-SECRET-5521", category="fact")
    p = projects.create("Zephyr Ledger", "Internal codename ZEPHYR-INSTR-4410")
    projects.update(p["id"], status={"objective": "Ship the ledger (ZEPHYR-STATUS-7731)", "current": "Building the API",
                                     "next": ["Write tests TASK-SECRET-9902"], "milestones": [], "issues": [], "decisions": [], "stack": ""})
    return p


def _system(question, project_id=None):
    import agent
    prefs, cid, inputs, agent_, doc_sources, project = run(agent._prepare(question, None, None, project_id))
    return inputs["messages"][0].content, prefs["_ctx"]


def test_revoking_memories_applies_to_the_next_answer_without_restart(migrated):
    import consent
    _plant()
    sys1, ctx1 = _system("What do you remember about me?")
    assert "MEMORY-SECRET-5521" in sys1 and any(u.startswith("Memory: My secret note") for u in ctx1["used"])
    consent.set_grant("assistant.memories.local", False)
    sys2, ctx2 = _system("What do you remember about me?")
    assert "MEMORY-SECRET-5521" not in sys2 and not any(u.startswith("Memory:") for u in ctx2["used"])
    consent.set_grant("assistant.memories.local", True)
    assert "MEMORY-SECRET-5521" in _system("What do you remember about me?")[0]


def test_memory_tool_respects_consent(migrated):
    import agent
    import consent
    _plant()
    assert "MEMORY-SECRET-5521" in agent.search_memory.invoke({"query": "secret note"})
    consent.set_grant("assistant.memories.local", False)
    out = agent.search_memory.invoke({"query": "secret note"})
    assert "MEMORY-SECRET-5521" not in out and "Privacy Center" in out


def test_user_name_needs_the_preferences_grant(migrated):
    import consent
    _plant()
    assert "Markername Qx" in _system("Hello")[0]
    consent.set_grant("assistant.preferences.local", False)
    assert "Markername Qx" not in _system("Hello")[0]


def test_project_and_task_records_need_the_records_grant(migrated):
    import consent
    _plant()
    sys1, ctx1 = _system("What's the status of my projects and my next tasks?")
    assert "ZEPHYR-STATUS-7731" in sys1 or "TASK-SECRET-9902" in sys1
    assert any("Project" in u or "next actions" in u for u in ctx1["used"])
    consent.set_grant("assistant.records.local", False)
    sys2, _ = _system("What's the status of my projects and my next tasks?")
    assert "ZEPHYR-STATUS-7731" not in sys2 and "TASK-SECRET-9902" not in sys2


def test_documents_need_the_documents_grant(kb):
    import agent
    import consent
    import knowledge
    knowledge.add_upload(b"The launch code word is DOC-SECRET-3307.", "plans.txt")
    text, sources = agent.document_context("what is in my notes about the launch code word?")
    assert "DOC-SECRET-3307" in text and sources
    assert "DOC-SECRET-3307" in agent.knowledge_base_search.invoke({"query": "launch code word"})
    consent.set_grant("assistant.documents.local", False)
    assert agent.document_context("what is in my notes about the launch code word?") == ("", [])
    assert agent.forced_document_context("launch code word") == ("", [])
    assert "DOC-SECRET-3307" not in agent.knowledge_base_search.invoke({"query": "launch code word"})


def test_unreadable_consent_denies_everything_but_chat_still_works(migrated):
    """BR-016: a corrupt file -> no personal context, a status the app shows, and the turn is still prepared."""
    import consent
    import local_file_service as lfs
    _plant()
    (lfs.config_dir() / "consent.json").write_text("{corrupt", encoding="utf-8")
    sys_, ctx = _system("What do you remember about me? What's the status of my projects?")
    for marker in ("MEMORY-SECRET-5521", "Markername Qx", "ZEPHYR-STATUS-7731"):
        assert marker not in sys_
    assert ctx["consent"] == "unavailable" and ctx["used"] == []
    with pytest.raises(ValueError):
        consent.set_grant("assistant.memories.local", True)
    v = consent.reset()                                          # safe defaults, like a new install
    assert v["status"] == "ok" and v["undecided"] == ["assistant.memories.local", "providers.access.online", "search.semantic.local", "actions.propose.local", "actions.suggest.local", "media.ocr.local", "media.transcripts.local", "search.transcripts.local", "search.image_text.local", "search.video_scenes.local"]


def test_finish_reports_used_labels_and_consent_status(migrated, monkeypatch):
    from langchain_core.messages import AIMessage
    import agent
    _plant()
    monkeypatch.setattr(agent, "record_inference", lambda *a, **k: None)
    prefs, cid, inputs, agent_, doc_sources, project = run(agent._prepare("What do you remember about me?", None, None, None))
    out = agent._finish("What do you remember about me?", [AIMessage("Here you go")], prefs, cid, doc_sources, None, project)
    assert out["context"]["consent"] == "ok" and any(u.startswith("Memory:") for u in out["context"]["used"])


# --------------------------------------------------------------------------- Study (BR-017) and Tasks (BR-018)
def test_study_context_needs_study_grants(migrated):
    import consent
    import memory_service as mem
    import projects
    import study
    import study_plus
    g = mem.add_memory("Become an LLM engineer", category="goal")
    p = projects.create("Thesis", "Write about RAG STUDY-PROJ-1180")
    study.create_course(track="aiml")
    study_plus.set_brain("c-aiml", True, [g["id"]], [p["id"]])
    c = study.load()["courses"]["c-aiml"]
    ctx, used = study_plus.brain_context(c)
    assert "LLM engineer" in ctx and "STUDY-PROJ-1180" in ctx
    consent.set_grant("study.memories.local", False)
    ctx, used = study_plus.brain_context(c)
    assert "LLM engineer" not in ctx and "STUDY-PROJ-1180" in ctx
    consent.set_grant("study.projects.local", False)
    assert study_plus.brain_context(c) == ("", [])
    assert study.load()["courses"]["c-aiml"]["brain"]["memories"] == [g["id"]]          # ticks kept


def test_study_progress_never_reaches_the_assistant(migrated):
    """BR-017: weak topics live in Study's own store; nothing in an Assistant prompt comes from it."""
    import study
    study.create_course(track="aiml")
    d = study.load()
    d["courses"]["c-aiml"].setdefault("weak", ["WEAKTOPIC-7781"])
    study.save(d)
    assert "WEAKTOPIC-7781" not in _system("What should I study next?")[0]
    assert "assistant.study_progress.local" not in __import__("consent").CELLS


def test_tasks_read_only_picked_documents_and_need_the_grant(kb):
    import consent
    import knowledge
    import task_runner
    knowledge.add_upload(b"Picked document PICKED-4410.", "picked.txt")
    knowledge.add_upload(b"Other document OTHER-9921.", "other.txt")
    text, refs = run(task_runner.load_source({"type": "document", "name": "picked.txt"}))
    assert "PICKED-4410" in text and "OTHER-9921" not in text and refs == [{"type": "document", "label": "picked.txt"}]
    consent.set_grant("tasks.documents.local", False)
    with pytest.raises(ValueError, match="Privacy Center"):
        run(task_runner.load_source({"type": "document", "name": "picked.txt"}))
    text, _ = run(task_runner.load_source({"type": "text", "text": "pasted"}))       # pasted text still works
    assert text == "pasted"


# --------------------------------------------------------------------------- API, backup (BR-010, BR-014, BR-019)
def test_privacy_center_api(migrated):
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app)
    v = c.get("/privacy/consent").json()
    assert v["platform"] == "windows" and v["status"] == "ok"
    ids = [x["id"] for x in v["cells"]]
    assert "assistant.memories.local" in ids and [i for i in ids if i.endswith(".online")] == ["providers.access.online"]   # 7.3.2
    assert all(x["title"] and x["detail"] for x in v["cells"]) and "Your memories" in v["never_online"]
    r = c.put("/privacy/consent", json={"cell": "assistant.records.local", "value": False})
    assert r.status_code == 200 and next(x for x in r.json()["cells"] if x["id"] == "assistant.records.local")["value"] is False
    assert c.put("/privacy/consent", json={"cell": "assistant.memories.online", "value": True}).status_code == 422
    assert c.post("/privacy/consent/reset").status_code == 400
    events = c.get("/privacy/consent/audit").json()["events"]
    assert events[-1] == {"t": events[-1]["t"], "action": "revoke", "cell": "assistant.records.local"}


def test_paired_devices_cannot_change_consent(migrated, monkeypatch):
    from fastapi.testclient import TestClient
    import companion
    import main
    monkeypatch.setattr(companion, "is_local_request", lambda request: False)
    c = TestClient(main.app)
    r = c.put("/privacy/consent", json={"cell": "assistant.records.local", "value": False})
    assert r.status_code in (401, 403)


def test_consent_is_in_backups(migrated):
    import zipfile
    import consent
    import database as db
    import local_file_service as lfs
    consent.set_grant("assistant.records.local", False)
    z = zipfile.ZipFile(lfs.create_backup("test", schema_version=db.SCHEMA_VERSION))
    saved = json.loads(z.read("config/consent.json"))
    assert saved["grants"]["assistant.records.local"] is False
