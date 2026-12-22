"""actions.py: 7.8 Personal AI Agents ("Abhi actions") on this computer.

Proposal -> preview -> confirm -> audit -> undo, for a short allowlist of reversible actions (actions_core.ACTIONS):
create a goal, add a habit, check off a habit for today, start a focus session, add a calendar event, save a memory
you dictate ("save memory: ..."). To-dos are Android only.
- Proposals come only from fixed phrase patterns on your own words (actions_core.parse). The AI model never proposes,
  chooses or runs an action.
- Nothing is proposed unless the Privacy Center permission actions.propose.local is granted AND that action type's own
  switch is on (all off by default, also after an upgrade). Both are checked again when you press "Do it".
- Each action runs through the feature's existing code (hub, productivity, memory_service), so the result is exactly
  what doing it by hand would create.
- Activity log: action name, status, time and the id of the item created. Never titles, text or parameters.
  "Undo" reverses a done action for 7 days.
Additive: one new JSON file (data/actions.json, in every backup), no database change, no network.

8.0 (extends, nothing above changes):
- Multi-step plans (os_core.plan): "plan my week", "prepare for interview as <role> on <date>", "plan study for <topic>
  by <date>". Each allowed step is registered as an ordinary proposal and is approved, logged and undone on its own.
- AI-suggested actions (os_core.from_model): only with the extra Privacy Center permission actions.suggest.local, only for
  messages that start like a request and match no fixed phrase. The LOCAL Ollama model (never an online provider) is asked
  for one action; its reply is validated strictly and becomes an ordinary proposal (preview, Do it, log, undo). The model
  never runs anything and never saves a memory.
"""
from __future__ import annotations

import threading
import uuid
from typing import Any

import actions_core as ac
import hub_core
import os_core
import productivity

_lock = threading.RLock()
PLATFORM = "windows"
CELL = "actions.propose.local"
SUGGEST_CELL = "actions.suggest.local"                # 8.0: the local AI model may suggest one action
SUGGEST_TOKENS = 160
PENDING_TTL_MS = 15 * 60_000
_PENDING: dict[str, dict[str, Any]] = {}           # proposal id -> proposal (memory only; lost on restart, by design)


def _data() -> dict[str, Any]:
    d = productivity._load("actions.json", {**ac.default_settings(), "log": []})
    d.setdefault("enabled", ac.default_settings()["enabled"])
    d.setdefault("log", [])
    return d


def permission() -> bool:
    import consent
    return consent.allows(CELL)


def suggest_permission() -> bool:
    import consent
    return consent.allows(SUGGEST_CELL)


def settings() -> dict[str, Any]:
    d = _data()
    return {"permission": permission(), "suggest": suggest_permission(), "enabled": {a: d["enabled"].get(a) is True for a, s in ac.ACTIONS.items() if PLATFORM in s["platforms"]},
            "actions": [{"id": a, "label": s["label"]} for a, s in ac.ACTIONS.items() if PLATFORM in s["platforms"]]}


def set_enabled(changes: dict[str, bool]) -> dict[str, Any]:
    with _lock:
        d = _data()
        for a, on in (changes or {}).items():
            if a not in ac.ACTIONS or PLATFORM not in ac.ACTIONS[a]["platforms"]:
                raise ValueError("Unknown action.")
            d["enabled"][a] = on is True
        productivity._save("actions.json", d)
    return settings()


def _enabled() -> list[str]:
    return ac.enabled_actions(_data(), PLATFORM, permission())


def _today(offset_min: int | None) -> int:
    import hub
    return hub_core.today(productivity._now(), hub.local_offset() if offset_min is None else offset_min)


def propose(text: str, offset_min: int | None = None) -> dict[str, Any] | None:
    """The proposal your words ask for (nothing is done yet), or None."""
    p = ac.parse(text, _today(offset_min), PLATFORM, _enabled())
    if not p:
        return None
    return _register(p, offset_min)


def _register(p: dict[str, Any], offset_min: int | None) -> dict[str, Any]:
    """Resolves a habit name (habit.check) and keeps the proposal pending for 15 minutes (shared by phrases, plans and AI
    suggestions)."""
    if p["action"] == "habit.check":
        import hub
        r = ac.resolve_habit(p["params"]["title"], hub.habits(offset_min))
        if not r["id"]:
            return {**p, "id": None, "blocked": "No single habit matches." + (f" Did you mean: {', '.join(r['candidates'])}?" if r["candidates"] else "")}
        h = next(h for h in hub.habits(offset_min) if h["id"] == r["id"])
        if p["params"]["day"] in (h.get("checkins") or []):
            return {**p, "id": None, "blocked": f'"{h["title"]}" is already checked off for today.'}
        p["params"] = {**p["params"], "habit_id": h["id"], "title": h["title"]}
        p["preview"] = ac.preview("habit.check", p["params"])
    now = productivity._now()
    with _lock:
        for k in [k for k, v in _PENDING.items() if now - v["at"] > PENDING_TTL_MS]:
            _PENDING.pop(k, None)
        pid = f"p-{uuid.uuid4().hex[:12]}"
        _PENDING[pid] = {**p, "at": now, "offset": offset_min}
        while len(_PENDING) > 50:
            _PENDING.pop(next(iter(_PENDING)))
    return {**p, "id": pid}


def plan(text: str, offset_min: int | None = None) -> dict[str, Any] | None:
    """8.0: the multi-step plan your words ask for, or None. Every allowed step is an ordinary pending proposal (its own
    id: approve, decline and undo each step on its own). Steps whose action type is switched off are shown without an id."""
    pl = os_core.plan(text, _today(offset_min), PLATFORM, _enabled())
    if not pl:
        return None
    steps = []
    for st in pl["steps"]:
        base = {k: st[k] for k in ("action", "params", "preview", "risk")}
        steps.append({**_register(base, offset_min), "allowed": True} if st["allowed"] else {**base, "id": None, "allowed": False})
    return {**pl, "steps": steps}


async def _local_model(prompt: str) -> str:
    """One short JSON answer from the local Ollama default model. Never an online provider."""
    from langchain_core.messages import HumanMessage, SystemMessage
    import agent
    import providers
    import system_service as system
    name = system.active_models()["llm"]
    if providers.is_cloud(name):
        raise RuntimeError("The default model is an online provider; suggestions use only a model on this computer.")
    llm = agent.get_llm(temperature=0, json_mode=True, num_predict=SUGGEST_TOKENS)
    msg = await llm.ainvoke([SystemMessage("You map one request to at most one app action. Reply with JSON only."), HumanMessage(prompt)])
    return str(msg.content or "")


async def suggest(text: str, offset_min: int | None = None) -> dict[str, Any] | None:
    """8.0: one action the local model suggests for your request (an ordinary pending proposal), or None. Needs both
    permissions and the action type's switch; fixed phrases and plans always win; the reply is validated strictly."""
    en = _enabled()
    if not en or not suggest_permission() or not os_core.looks_like_request(text):
        return None
    today = _today(offset_min)
    if ac.parse(text, today, PLATFORM, en) or os_core.plan(text, today, PLATFORM, en):
        return None
    allowed = [a for a in os_core.SUGGESTABLE if a in en]
    if not allowed:
        return None
    try:
        reply = await _local_model(os_core.suggest_prompt(text, today, allowed))
    except Exception:  # noqa: BLE001 - no model, Ollama down: no suggestion; the chat answers as usual
        return None
    p = os_core.from_model(reply, text, today, PLATFORM, en)
    return _register(p, offset_min) if p else None


def _log(action: str, status: str, ref: str | None = None) -> dict[str, Any]:
    with _lock:
        d = _data()
        e = ac.log_entry(f"a-{uuid.uuid4().hex[:10]}", action, status, productivity._now(), ref)
        d["log"] = ac.append(d["log"], e)
        productivity._save("actions.json", d)
        return e


def _run(p: dict[str, Any]) -> str:
    """Does the action through the feature's own code; returns the id of what it created (for Undo)."""
    q, off = p["params"], p.get("offset")
    a = p["action"]
    if a == "goal.create":
        import hub
        return hub.save_goal({"title": q["title"], "target_date": q.get("target_date")})["id"]
    if a == "habit.create":
        import hub
        return hub.save_habit({"title": q["title"], "schedule": q["schedule"]}, None, off)["id"]
    if a == "habit.check":
        import hub
        h = next((h for h in hub.habits(off) if h["id"] == q["habit_id"]), None)
        if not h:
            raise ValueError("That habit no longer exists.")
        if q["day"] in (h.get("checkins") or []):
            raise ValueError("Already checked off for today.")
        hub.check_habit(q["habit_id"], q["day"], off)
        return f'{q["habit_id"]}|{q["day"]}'
    if a == "focus.start":
        st = productivity.focus_start("focus", q["minutes"], q.get("label") or "")
        return st["current"]["id"]
    if a == "calendar.add":
        uid = f"abhi-action-{uuid.uuid4().hex[:12]}"
        r = productivity.import_events(ac.ics_of(q, uid), [f"uid:{uid}"], source="Abhi actions")
        ev = next((e for e in productivity._cal()["events"] if e.get("uid") == uid), None)
        if not r["added"] or not ev:
            raise ValueError("The event couldn't be added.")
        return ev["id"]
    if a == "memory.save":
        import database as db
        import memory_service as mem
        if not db.get_prefs().get("memory_enabled", True):
            raise ValueError("Long-term memory is turned off (Settings > Memory).")
        m = mem.add_memory(q["text"], category="general", source="user")
        mem.set_meta(m["id"], source_detail="saved by an Abhi action you confirmed")
        return str(m["id"])
    raise ValueError("Unknown action.")


def run_for_agent(action: str, params: dict[str, Any], offset_min: int | None = None) -> dict[str, Any]:
    """9.7: one item you approved, word for word, in an Agent workflow. Owner decision: your yes on the workflow step is
    the permission, so Abhi actions' own switches aren't checked; the item is done through the same code and logged
    in the activity list with Undo, like any action."""
    if action not in ac.ACTIONS or PLATFORM not in ac.ACTIONS[action]["platforms"]:
        raise ValueError("That isn't available on this computer.")
    try:
        ref = _run({"action": action, "params": params, "offset": offset_min})
    except (ValueError, KeyError) as e:
        _log(action, "failed")
        raise ValueError(str(e).strip("'") or "It couldn't be done.") from e
    return _log(action, "done", ref)


def apply(pid: str, approved: bool) -> dict[str, Any]:
    if not approved:
        raise PermissionError("Press Do it to confirm.")
    with _lock:
        p = _PENDING.pop(pid, None)
    if not p or productivity._now() - p["at"] > PENDING_TTL_MS:
        raise KeyError(pid)
    if p["action"] not in _enabled():                              # the permission or the switch changed since the proposal
        raise PermissionError("This action type isn't allowed any more (Privacy Center or Abhi actions settings).")
    try:
        ref = _run(p)
    except (ValueError, KeyError) as e:
        _log(p["action"], "failed")
        raise ValueError(str(e).strip("'") or "The action failed.") from e
    e = _log(p["action"], "done", ref)
    return {"done": True, "entry": e, "preview": p["preview"]}


def decline(pid: str) -> dict[str, Any]:
    with _lock:
        p = _PENDING.pop(pid, None)
    if not p:
        raise KeyError(pid)
    return {"entry": _log(p["action"], "declined")}


def _reverse(e: dict[str, Any]) -> None:
    a, ref = e["action"], e["ref"]
    if a == "goal.create":
        import hub
        if not hub.delete_goal(ref):
            raise ValueError("The goal was already deleted.")
    elif a == "habit.create":
        import hub
        if not hub.delete_habit(ref):
            raise ValueError("The habit was already deleted.")
    elif a == "habit.check":
        import hub
        hid, day = ref.split("|", 1)
        h = next((h for h in hub.habits() if h["id"] == hid), None)
        if not h or day not in (h.get("checkins") or []):
            raise ValueError("That check-in is already gone.")
        hub.check_habit(hid, day)                                  # toggles it off (only within the 7-day edit window)
    elif a == "focus.start":
        cur = productivity.focus_state()["current"]
        if not cur or cur.get("id") != ref:
            raise ValueError("That focus session has already ended; finished sessions stay in your history.")
        productivity.focus_action("cancel")
    elif a == "calendar.add":
        if not productivity.delete_event(ref):
            raise ValueError("The event was already deleted.")
    elif a == "memory.save":
        import memory_service as mem
        if not mem.delete_memory(int(ref)):
            raise ValueError("The memory was already deleted.")
    else:
        raise ValueError("Unknown action.")


def undo(entry_id: str) -> dict[str, Any]:
    with _lock:
        d = _data()
        e = next((x for x in d["log"] if x["id"] == entry_id), None)
        if not e:
            raise KeyError(entry_id)
        if not ac.can_undo(e, productivity._now()):
            raise ValueError("This can't be undone (only done actions from the last 7 days).")
        _reverse(e)
        d = _data()
        d["log"] = ac.mark(d["log"], entry_id, "undone")
        productivity._save("actions.json", d)
    return {"undone": entry_id}


def log() -> dict[str, Any]:
    now = productivity._now()
    rows = [{**e, "label": ac.ACTIONS[e["action"]]["label"], "can_undo": ac.can_undo(e, now)} for e in reversed(_data()["log"])]
    return {"log": rows}


def clear_log() -> dict[str, Any]:
    with _lock:
        d = _data()
        d["log"] = []
        productivity._save("actions.json", d)
    return {"log": []}

