"""9.7 dev.2 Agent Workspace on Windows: runs an agent's plan step by step (D1–D9 of the approved 9.7 plan).

- A request is matched to an agent (or you choose one); the local model writes a short plan, which must pass
  workflow_core.check_plan; otherwise the agent's own template is used. Nothing runs until you press Start.
- Every step goes through `_gate` (the AgentGate): its risk level from the read-only catalogue, consent for the data it
  reads, approval when the catalogue says so (online, saving, changing), the Privacy Firewall for online words, and
  "not available" for anything no agent may do (there is no such tool here at all).
- One step at a time, sharing the AI Task Runner's lock (one model call at a time on this computer). Progress is saved
  after every step (workflows.json); Pause stops after the current step; Resume, Retry and Cancel as in AI tasks.
  A workflow that was running when the app closed is "paused" on the next start and resumes from its last finished step.
- Time limits: 5 minutes per step, 30 minutes per workflow; a delegated agent (depth 1, at most 3) shares the budget,
  gets only the asking step's own text, and can't ask anyone else or wait for approval.
- The report is never called complete when a step failed (workflow_core.outcome).
No database change: a JSON file in the data folder (atomic writes; a damaged file is kept aside).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
import uuid
from typing import Any

import local_file_service as lfs
import task_runner
import workflow_core as wc

log = logging.getLogger("abhify.workflows")
PLATFORM = "windows"
MAX_WORKFLOWS = 200
INPUT_CHARS = 6000                 # earlier results given to one writing step (local models on this computer)
SOURCE_CHARS = 20_000              # pasted source kept with a workflow
_running: dict[str, asyncio.Task] = {}
_pause: set[str] = set()


class StepRefused(Exception):
    """The gate (or missing data) stopped a step: it is skipped with this reason, never silently."""


# --------------------------------------------------------------------------- storage (a JSON file, no database change)
def _file():
    return lfs.data_dir() / "workflows.json"


def _quarantine() -> None:
    try:
        _file().replace(_file().with_name(f"workflows.damaged-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.json"))
    except OSError:
        pass


def load_all() -> list[dict[str, Any]]:
    try:
        raw = _file().read_text(encoding="utf-8")
    except OSError:
        return []
    try:
        data = json.loads(raw)
        items = data.get("workflows") if isinstance(data, dict) and data.get("schema") == 1 else None
        if not isinstance(items, list) or not all(isinstance(w, dict) and "id" in w and isinstance(w.get("steps"), list) for w in items):
            raise ValueError("not a workflow file")
    except ValueError:
        _quarantine()
        return []
    for w in items:                         # running when the app stopped: paused, resumable from the last finished step
        if w.get("status") == "running" and w["id"] not in _running:
            w["status"] = "paused"
            w["note"] = "Paused: the app was closed while this ran. Resume continues from the last finished step."
            for s in w["steps"]:
                if s.get("status") == "running":
                    s["status"] = "pending"
    return items


def _save_all(items: list[dict[str, Any]]) -> None:
    _file().parent.mkdir(parents=True, exist_ok=True)
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps({"schema": 1, "workflows": items[-MAX_WORKFLOWS:]}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_file())


def get(wid: str) -> dict[str, Any] | None:
    return next((w for w in load_all() if w["id"] == wid), None)


def _put(wf: dict[str, Any]) -> dict[str, Any]:
    wf["updated_at"] = int(time.time() * 1000)
    _save_all([w for w in load_all() if w["id"] != wf["id"]] + [wf])
    return wf


def delete(wid: str) -> bool:
    if wid in _running:
        raise RuntimeError("Cancel the workflow before deleting it.")
    items = load_all()
    keep = [w for w in items if w["id"] != wid]
    _save_all(keep)
    return len(keep) != len(items)


def _audit(wf: dict[str, Any], event: str, step: str | None = None, detail: str = "") -> None:
    wf.setdefault("audit", []).append({"at": int(time.time() * 1000), "event": event, "step": step, "detail": detail[:300]})
    wf["audit"] = wf["audit"][-200:]


# --------------------------------------------------------------------------- agents
def params_from_name(name: str | None) -> float | None:
    """Billions of parameters from an Ollama model name ("llama3.2:3b", "qwen2.5:1.5b-instruct"); None when not shown."""
    m = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*b\b", str(name or "").lower())
    return float(m.group(1)) if m else None


def agents(model: str | None = None) -> dict[str, Any]:
    import system_service as system
    cat = wc.load_catalog()
    name = model or system.active_models()["llm"]
    size = params_from_name(name)
    out = []
    for a in cat["agents"]:
        if PLATFORM not in a["platforms"]:
            continue
        out.append({k: a[k] for k in ("id", "name", "glyph", "purpose", "does", "never_does", "online", "min_model_b")}
                   | {"steps": [{"type": t, "label": cat["step_types"][t]["label"], "risk": wc.risk(cat, t)} for t in a["steps"]],
                      "delegates": a["delegates"], "model_ok": wc.model_ok(cat, a["id"], size)})
    return {"agents": out, "model": name, "risks": cat["risks"], "never": cat["never"], "limits": cat["limits"]}


# --------------------------------------------------------------------------- model
async def _call(system_text: str, user_text: str, model: str | None) -> str:
    from langchain_core.messages import HumanMessage, SystemMessage
    import agent
    import system_service as system
    await system.note_chat_model(model or system.active_models()["llm"])
    llm = agent.get_llm(model=model) if model else agent.get_llm()
    msg = await llm.ainvoke([SystemMessage(system_text), HumanMessage(user_text)])
    text = str(msg.content).strip()
    if not text:
        raise RuntimeError("The model returned an empty answer.")
    return text


# --------------------------------------------------------------------------- planning
def _query(step: dict[str, Any], request: str) -> str:
    return re.sub(r"\s+", " ", str((step.get("args") or {}).get("query") or request)).strip()[:200]


def _approval_text(cat: dict[str, Any], step: dict[str, Any], request: str) -> str | None:
    if not wc.needs_approval(cat, step["type"]):
        return None
    if step["type"] == "web_search":
        return f'Search the web for these words: "{_query(step, request)}". Only these words leave this computer.'
    if step["type"] == "save_report":
        return "Save the report to Knowledge on this computer (you can delete it there later)."
    return f"{cat['step_types'][step['type']]['label']} (asks you first)."


def _step_record(cat: dict[str, Any], s: dict[str, Any], request: str) -> dict[str, Any]:
    r = {**s, "status": "pending", "result": None, "error": None, "risk": wc.risk(cat, s["type"]),
         "approval": None, "approval_text": _approval_text(cat, s, request), "started_at": None, "finished_at": None,
         "items": None}
    if s["type"] == "web_search":
        r["query"] = _query(s, request)
    return r


async def create(request: str, agent_id: str | None = None, source_text: str = "", source_label: str = "",
                 model: str | None = None, use_ai_plan: bool = True) -> dict[str, Any]:
    cat = wc.load_catalog()
    request = re.sub(r"[ \t]+", " ", str(request or "")).strip()[:2000]
    if len(request) < 3:
        raise ValueError("Say what the agent should do.")
    aid = agent_id or wc.choose_agent(cat, request, PLATFORM)
    a = wc.agent(cat, aid) if aid else None
    if a is None:
        raise ValueError("No agent matches this request. Choose one from the list.")
    if PLATFORM not in a["platforms"]:
        raise ValueError(f"The {a['name']} agent isn't available on this computer.")
    raw, note = None, None
    if use_ai_plan:
        try:
            p = wc.plan_prompt(cat, aid, request, PLATFORM)
            async with task_runner._lock:                                   # one model call at a time on this computer
                raw = wc.parse_plan(await asyncio.wait_for(_call(p["system"], p["user"], model), cat["limits"]["step_timeout_s"]))
        except Exception as e:                                              # noqa: BLE001 - the template is used instead, and said so
            note = f"The AI couldn't plan this ({type(e).__name__}), so the {a['name']} agent's usual steps are used."
    plan = wc.plan_or_template(cat, aid, raw, PLATFORM)
    if plan["source"] == "template" and use_ai_plan and note is None:
        note = f"The AI's plan didn't pass the checks ({', '.join(plan['errors'][:3]) or 'no steps'}), so the {a['name']} agent's usual steps are used."
    now = int(time.time() * 1000)
    wf = {"id": uuid.uuid4().hex[:12], "agent": aid, "title": request[:80], "request": request, "platform": PLATFORM,
          "source": {"label": str(source_label or "")[:120], "text": str(source_text or "")[:SOURCE_CHARS]},
          "model": model, "status": "planned", "plan_source": plan["source"], "plan_errors": plan["errors"], "note": note,
          "steps": [_step_record(cat, s, request) for s in plan["steps"]],
          "created_at": now, "updated_at": now, "started_at": None, "finished_at": None,
          "chain": [aid], "delegations": 0, "seen": [], "steps_run": 0, "active_s": 0.0, "sent": [], "report": None, "outcome": None,
          "waiting_for": None, "audit": []}
    _audit(wf, "planned", detail=f"{plan['source']} plan, {len(wf['steps'])} steps")
    return _put(wf)


# --------------------------------------------------------------------------- the gate and the steps
def _inputs(wf: dict[str, Any], step: dict[str, Any]) -> list[list[str]]:
    done = {s["id"]: s for s in wf["steps"] if s["status"] == "done" and s.get("result")}
    ids = step.get("after") or [s["id"] for s in wf["steps"][: wf["steps"].index(step)]]
    return [[done[i]["title"], done[i]["result"]] for i in ids if i in done]


def _search(kinds: list[str], query: str) -> str:
    import semantic_search
    r = semantic_search.search(str(query or "")[:300], kinds=kinds, k=6)
    if not r.get("allowed", True):
        raise StepRefused(r.get("message") or "Reading this is turned off in the Privacy Center.")
    found = wc.found_text([{"title": x.get("title") or x.get("kind"), "text": x.get("preview") or ""} for x in r.get("results", [])[:6]])
    how = "(Found by meaning, on this computer.)" if r.get("method") == "semantic" else "(Found by matching words: the local embedding model isn't running.)"
    return f"{how}\n{found}"                                                 # 9.7 dev.5: says which way it was ranked


RECORDS_OFF = ('Reading your agenda, goals, study and skills is off. Turn on "Your projects and to-dos" in '
               "Settings → Privacy Center to let agents use them (they stay on this computer).")


def _records(t: str) -> str:
    """9.7 dev.4: today's agenda and focus, goals and habits, study progress or My skills, read only, behind the same
    permission chat's personal context uses (assistant.records.local)."""
    import consent
    if not consent.allows("assistant.records.local"):
        raise StepRefused(RECORDS_OFF)
    if t == "read_career":
        import career_intel
        return wc.career_text(career_intel.my_skills())
    import hub as hub_mod
    import hub_core
    return wc.records_text(hub_core.sections(hub_mod.inputs()), t)


async def _prepare(wf: dict[str, Any], step: dict[str, Any], cat: dict[str, Any]) -> str | None:
    """Drafts the items of a creating step (one model call, counted as running time). None: the exact list is ready to
    approve; "skipped" / "failed": the step was closed (the reason is on the step)."""
    sid = step["id"]
    if not wc.create_available(step["type"], PLATFORM):
        step["status"], step["error"] = "skipped", f"\"{cat['step_types'][step['type']]['label']}\" isn't available on this computer (it is in the phone app)."
        _audit(wf, "skipped", sid, "not on this platform")
        return "skipped"
    step["status"], step["started_at"], step["error"] = "running", int(time.time() * 1000), None
    wf["steps_run"] += 1
    _put(wf)
    try:
        p = wc.prepare_prompt(cat, wf["request"], step, _inputs(wf, step), INPUT_CHARS, time.strftime("%Y-%m-%d"))
        r = wc.parse_items(step["type"], await asyncio.wait_for(_call(p["system"], p["user"], wf.get("model")), cat["limits"]["step_timeout_s"]),
                           time.strftime("%Y-%m-%d"))
    except asyncio.TimeoutError:
        step["status"], step["error"] = "failed", f"This step took longer than {cat['limits']['step_timeout_s'] // 60} minutes."
        return "failed"
    except asyncio.CancelledError:
        raise
    except Exception as e:                                                   # noqa: BLE001 - shown, never hidden
        step["status"], step["error"] = "failed", (str(e)[:400] or type(e).__name__)
        return "failed"
    finally:
        step["finished_at"] = int(time.time() * 1000)
        wf["active_s"] = wf.get("active_s", 0.0) + (step["finished_at"] - step["started_at"]) / 1000
    if not r["items"]:
        step["status"] = "skipped"
        step["error"] = ("The agent's answer couldn't be read as a list, so nothing was created." if r["unreadable"]
                         else "The agent found nothing it could create from this" + (f" ({r['dropped']} unusable items left out)." if r["dropped"] else "."))
        _audit(wf, "skipped", sid, "nothing to create")
        return "skipped"
    step["items"], step["status"] = r["items"], "pending"
    step["approval_text"] = wc.items_text(step["type"], r["items"]) + (f"\n({r['dropped']} unusable items were left out.)" if r["dropped"] else "")
    _audit(wf, "prepared", sid, f"{len(r['items'])} items")
    return None


def _create(wf: dict[str, Any], step: dict[str, Any]) -> str:
    """Creates exactly the approved items: goals and events through Abhi actions (activity list, Undo), notes in Knowledge."""
    import actions
    k, items = wc.create_kind(step["type"]), step.get("items") or []
    if not items:
        raise StepRefused("There was no approved list to create.")
    done, failed = [], []
    for n, it in enumerate(items, 1):
        try:
            if k == "goal":
                actions.run_for_agent("goal.create", {"title": it["title"], "target_date": it.get("target_date")})
            elif k == "event":
                hh, mm = (int(x) for x in it["start"].split(":")) if it.get("start") else (None, None)
                actions.run_for_agent("calendar.add", {"title": it["title"], "date": it["date"],
                                                       "start_min": None if hh is None else hh * 60 + mm, "minutes": it.get("minutes") or 0})
            elif k == "note":
                import knowledge
                knowledge.add_upload(f"# {it['title']}\n\n{it['text']}\n\n---\n_Saved by an Abhify.AI agent after you approved it._\n".encode("utf-8"),
                                     f"agent-note-{wf['id']}-{n}.md")
            else:
                raise ValueError("Not available on this computer.")
            done.append(wc.item_line(k, it))
        except Exception as e:                                               # noqa: BLE001 - each item says what happened
            failed.append(f"{wc.item_line(k, it)}: {str(e)[:120] or type(e).__name__}")
    if not done:
        raise RuntimeError("Nothing was created: " + "; ".join(failed))
    where = "saved in Knowledge" if k == "note" else "in Abhi actions → What Abhi did, each with Undo"
    return (f"Done ({where}):\n" + "\n".join("- " + d for d in done)
            + ("\nNot created:\n" + "\n".join("- " + f for f in failed) if failed else ""))


async def _gate(wf: dict[str, Any], step: dict[str, Any], cat: dict[str, Any]) -> str:
    """AgentGate: the only way a step runs. Returns the step's text result or raises StepRefused."""
    t = step["type"]
    a = wc.agent(cat, wf["chain"][-1])
    r = wc.risk(cat, t)
    if r == "not_available" or a is None or t not in a["steps"]:
        raise StepRefused("No agent may do this.")
    if wc.needs_approval(cat, t) and step.get("approval") != "approved":
        raise StepRefused("This step needs your approval, and it wasn't given.")
    if t == "read_source":
        text = (wf.get("source") or {}).get("text", "")
        if not text.strip():
            raise StepRefused("No source was given for this workflow.")
        return text
    if t == "find_docs":
        return await asyncio.to_thread(_search, ["document"], (step.get("args") or {}).get("query") or wf["request"])
    if t == "search_memory":
        return await asyncio.to_thread(_search, ["memory"], (step.get("args") or {}).get("query") or wf["request"])
    if t == "search_notes":
        import semantic_search
        kinds = [k for k in semantic_search.KINDS if k not in ("memory", "document")]
        return await asyncio.to_thread(_search, kinds, (step.get("args") or {}).get("query") or wf["request"])
    if t in wc.READ_SECTIONS or t == "read_career":
        return await asyncio.to_thread(_records, t)
    if wc.create_kind(t):
        return await asyncio.to_thread(_create, wf, step)
    if r == "online":
        return await _web(wf, step, a)
    if t == "delegate":
        return await _delegate(wf, step, cat)
    if t == "save_report":
        return await asyncio.to_thread(_save_report, wf)
    if r == "draft":
        p = wc.step_prompt(cat, wf["request"], step, _inputs(wf, step), INPUT_CHARS)
        return await _call(p["system"], p["user"], wf.get("model"))
    raise StepRefused(f"\"{cat['step_types'][t]['label']}\" isn't available on this computer yet.")


async def _web(wf: dict[str, Any], step: dict[str, Any], a: dict[str, Any]) -> str:
    import privacy_firewall as pf
    import realtime
    if a["online"] != "ask_each_time":
        raise StepRefused("This agent never goes online.")
    q = step.get("query") or _query(step, wf["request"])
    if pf.classify_text(q, pf.private_terms()).classification == pf.PRIVATE:
        raise StepRefused("The search words look personal, so nothing was sent.")
    out, left = await asyncio.to_thread(realtime.tool_search, q)          # Live information settings, firewall, activity log
    if left:
        wf["sent"].append(q)
    if out.startswith("NOT SEARCHED") or out.startswith("Web search is unavailable"):
        raise StepRefused(out)
    return out


async def _delegate(wf: dict[str, Any], step: dict[str, Any], cat: dict[str, Any]) -> str:
    target = (step.get("args") or {}).get("agent", "")
    given = "\n\n".join(x for _, x in _inputs(wf, step)) or wf["request"]
    text = wc.narrow(cat, given)
    key = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    why = wc.delegate_check(cat, wf["chain"], target, key, wf["seen"], wf["delegations"])
    if why:
        raise StepRefused({"BUDGET": "The limit of agents asked for help was reached.", "DEPTH": "A helping agent can't ask another agent.",
                           "LOOP": "That would ask an agent already working on this.", "REPEAT": "That agent was already asked the same thing.",
                           "NOT_ALLOWED": "This agent may not ask that one."}.get(why, why))
    wf["delegations"] += 1
    wf["seen"].append(f"{target}|{key}")
    child = wc.agent(cat, target)
    _audit(wf, "delegated", step["id"], f"to {child['name']} with {len(text)} characters")
    sub = {**wf, "chain": wf["chain"] + [target], "request": text, "source": {"label": "", "text": text},
           "steps": [_step_record(cat, s, text) for s in wc.plan_or_template(cat, target, None, PLATFORM)["steps"]]}
    for s in sub["steps"]:
        if wc.budget_check(cat, 0, None, wf["steps_run"], _active(wf)):
            raise StepRefused("The time or step limit was reached while the other agent worked.")
        if wc.needs_approval(cat, s["type"]):                              # a helping agent can't ask you for approval
            s["status"], s["error"] = "skipped", "A helping agent can't ask for approval."
            continue
        wf["steps_run"] += 1
        try:
            s["result"] = await _gate(sub, s, cat)
            s["status"] = "done"
        except StepRefused as e:
            s["status"], s["error"] = "skipped", str(e)
        _audit(wf, f"delegate:{s['status']}", step["id"], f"{child['name']}: {s['title']}")
    last = next((s["result"] for s in reversed(sub["steps"]) if s["status"] == "done" and s.get("result")), None)
    if not last:
        raise StepRefused(f"The {child['name']} agent couldn't produce anything for this.")
    return f"From the {child['name']} agent:\n{last}"


def _active(wf: dict[str, Any]) -> float:
    """Seconds the workflow has actually spent running steps (waiting for you doesn't count against its 30 minutes)."""
    run = next((s for s in wf["steps"] if s["status"] == "running" and s.get("started_at")), None)
    return wf.get("active_s", 0.0) + ((time.time() * 1000 - run["started_at"]) / 1000 if run else 0.0)


def _report(wf: dict[str, Any], cat: dict[str, Any]) -> str | None:
    return next((s["result"] for s in reversed(wf["steps"]) if s["status"] == "done" and s.get("result")
                 and wc.risk(cat, s["type"]) in ("draft", "delegate")), None)


def _save_report(wf: dict[str, Any]) -> str:
    import knowledge
    cat = wc.load_catalog()
    rep = _report(wf, cat)
    if not rep:
        raise StepRefused("There is no finished report to save yet.")
    name = wc.agent(cat, wf["agent"])["name"]
    body = (f"# {wf['title']}\n\n{rep}\n\n---\n_Written by the {name} agent in Abhify.AI ({time.strftime('%Y-%m-%d')})."
            + (f" Searched online for: {'; '.join(wf['sent'])}." if wf.get("sent") else " Nothing was sent online.") + "_\n")
    knowledge.add_upload(body.encode("utf-8"), f"agent-{wf['id']}.md")
    return f"Saved to Knowledge as agent-{wf['id']}.md."


# --------------------------------------------------------------------------- running
def _finish(wf: dict[str, Any], cat: dict[str, Any]) -> None:
    oc = wc.outcome(wf["steps"])
    wf["outcome"] = oc
    wf["status"] = {"completed": "completed", "cancelled": "cancelled"}.get(oc, "failed")
    wf["report"] = _report(wf, cat)
    wf["finished_at"] = int(time.time() * 1000)
    wf["waiting_for"] = None
    c = wc.counts(wf["steps"])
    _audit(wf, wf["status"], detail=f"{c['done']} done, {c['skipped']} skipped, {c['failed']} failed of {c['total']}")


async def _run(wid: str) -> None:
    cat = wc.load_catalog()
    lim = cat["limits"]
    async with task_runner._lock:
        wf = get(wid)
        if not wf:
            return
        wf["status"], wf["note"] = "running", None
        wf["started_at"] = wf.get("started_at") or int(time.time() * 1000)
        _put(wf)
        step = None
        try:
            while True:
                if wid in _pause:
                    _pause.discard(wid)
                    wf["status"] = "paused"
                    _audit(wf, "paused")
                    _put(wf)
                    return
                sid = wc.resume_point(wf["steps"])
                if sid is None:
                    break
                step = next(s for s in wf["steps"] if s["id"] == sid)
                why = wc.budget_check(cat, 0, None, wf["steps_run"], wf.get("active_s", 0.0))
                if why:
                    step["status"], step["error"] = "failed", {"WORKFLOW_TIME": "The workflow ran out of time (30 minutes).",
                                                                "STEPS": "Too many steps were run (including retries)."}.get(why, why)
                    break
                if step["status"] in ("failed", "cancelled"):
                    step["status"], step["error"] = "pending", None
                owner = wc.agent(cat, wf["chain"][-1])
                if wc.risk(cat, step["type"]) == "not_available" or owner is None or step["type"] not in owner["steps"]:
                    step["status"], step["error"] = "skipped", "No agent may do this."        # refused outright, never offered for approval
                    _audit(wf, "refused", sid, step["type"])
                    _put(wf)
                    continue
                if wc.needs_approval(cat, step["type"]) and step.get("approval") is None and wc.create_kind(step["type"]) and step.get("items") is None:
                    # 9.7 dev.4 (owner: exact list first): the agent drafts the items, then you approve that exact list
                    why = await _prepare(wf, step, cat)
                    if why is not None:
                        if why == "failed":
                            break
                        _put(wf)
                        continue
                if wc.needs_approval(cat, step["type"]) and step.get("approval") is None:
                    wf["status"], wf["waiting_for"] = "waiting_approval", sid
                    _audit(wf, "waiting_approval", sid, step.get("approval_text") or "")
                    _put(wf)
                    return
                if step.get("approval") == "declined":
                    step["status"], step["error"] = "skipped", "You said no, so this step was skipped."
                    _put(wf)
                    continue
                step["status"], step["started_at"], step["error"] = "running", int(time.time() * 1000), None
                wf["steps_run"] += 1
                _put(wf)
                try:
                    step["result"] = await asyncio.wait_for(_gate(wf, step, cat), lim["step_timeout_s"])
                    step["status"] = "done"
                    _audit(wf, "done", sid)
                except StepRefused as e:
                    step["status"], step["error"] = "skipped", str(e)[:400]
                    _audit(wf, "skipped", sid, str(e))
                except asyncio.TimeoutError:
                    step["status"], step["error"] = "failed", f"This step took longer than {lim['step_timeout_s'] // 60} minutes."
                    _audit(wf, "failed", sid, "time limit")
                    break
                except asyncio.CancelledError:
                    raise
                except Exception as e:                                              # noqa: BLE001 - shown, never hidden
                    step["status"], step["error"] = "failed", (str(e)[:400] or type(e).__name__)
                    _audit(wf, "failed", sid, type(e).__name__)
                    log.warning("workflow %s step %s failed: %s", wid, sid, type(e).__name__)
                    break
                finally:
                    step["finished_at"] = int(time.time() * 1000)
                    wf["active_s"] = wf.get("active_s", 0.0) + (step["finished_at"] - step["started_at"]) / 1000
                _put(wf)
            _finish(wf, cat)
            _put(wf)
        except asyncio.CancelledError:
            if step is not None and step["status"] == "running":
                step["status"], step["error"] = "cancelled", "Cancelled."
            _finish(wf, cat)
            wf["status"] = "cancelled"
            _put(wf)
            raise
        finally:
            _running.pop(wid, None)
            _pause.discard(wid)


def _launch(wid: str) -> dict[str, Any]:
    if wid in _running:
        raise RuntimeError("This workflow is already running.")
    _running[wid] = asyncio.get_running_loop().create_task(_run(wid))
    return get(wid)


def start(wid: str) -> dict[str, Any]:
    """Start (planned), resume (paused) or retry (failed) from the last finished step."""
    wf = get(wid)
    if not wf:
        raise KeyError(wid)
    if not wc.can_move(wf["status"], "running"):
        raise RuntimeError(f"A {wf['status'].replace('_', ' ')} workflow can't be started.")
    if wf["status"] == "waiting_approval":
        raise RuntimeError("Answer the approval question first.")
    _audit(wf, {"planned": "started", "paused": "resumed", "failed": "retried"}.get(wf["status"], "started"))
    _put(wf)
    return _launch(wid)


def approve(wid: str, step_id: str, approved: bool) -> dict[str, Any]:
    wf = get(wid)
    if not wf:
        raise KeyError(wid)
    if wf["status"] != "waiting_approval" or wf.get("waiting_for") != step_id:
        raise RuntimeError("Nothing is waiting for your approval here.")
    step = next(s for s in wf["steps"] if s["id"] == step_id)
    step["approval"] = "approved" if approved else "declined"
    wf["waiting_for"] = None
    _audit(wf, "approved" if approved else "declined", step_id, step.get("approval_text") or "")
    _put(wf)
    return _launch(wid)


def pause(wid: str) -> dict[str, Any]:
    wf = get(wid)
    if not wf:
        raise KeyError(wid)
    if wid not in _running:
        raise RuntimeError("Only a running workflow can be paused.")
    _pause.add(wid)
    return wf


async def cancel(wid: str) -> dict[str, Any]:
    job = _running.get(wid)
    if job:
        job.cancel()
        try:
            await job
        except (asyncio.CancelledError, Exception):                          # noqa: BLE001
            pass
    wf = get(wid)
    if not wf:
        raise KeyError(wid)
    if wf["status"] not in ("cancelled", "completed"):
        if not wc.can_move(wf["status"], "cancelled"):
            raise RuntimeError(f"A {wf['status']} workflow can't be cancelled.")
        for s in wf["steps"]:
            if s["status"] == "running":
                s["status"], s["error"] = "cancelled", "Cancelled."
        wf["status"], wf["waiting_for"], wf["finished_at"] = "cancelled", None, int(time.time() * 1000)
        wf["outcome"] = "cancelled"
        _audit(wf, "cancelled")
        _put(wf)
    return wf


def retry(wid: str, step_id: str) -> dict[str, Any]:
    """Runs [step_id] and every later step again; earlier results are kept."""
    wf = get(wid)
    if not wf:
        raise KeyError(wid)
    if wf["status"] not in ("failed", "completed", "paused"):
        raise RuntimeError("Only a finished, failed or paused workflow can be retried.")
    ids = [s["id"] for s in wf["steps"]]
    if step_id not in ids:
        raise ValueError("No such step.")
    for s in wf["steps"][ids.index(step_id):]:
        s.update(status="pending", result=None, error=None, started_at=None, finished_at=None)
        s["approval"] = None                                                  # asked again (D6: online steps ask every time)
        if wc.create_kind(s["type"]):                                         # drafted again, and the new list asked again
            s["items"], s["approval_text"] = None, _approval_text(wc.load_catalog(), s, wf["request"])
    wf.update(status="failed" if wf["status"] == "completed" else wf["status"], report=None, outcome=None, finished_at=None)
    wf["steps_run"], wf["active_s"], wf["started_at"] = 0, 0.0, None
    _audit(wf, "retry", step_id)
    _put(wf)
    return start(wid)
