"""
7.0: model commands typed in chat, handled by the app, never by the model.

Root cause this fixes: "switch the model to llama3.2" used to go to the current model, which answered
"Sure, I'll switch the model to Llama3.2" while nothing changed (the response's own `model` field still said
qwen2.5). A language model can't change which model the app calls, so these requests are now recognised
deterministically and carried out for real:

  "switch the model to llama3.2" / "change model to qwen" / "use the llama3.2 model" / "switch to llama3.2"
      -> this conversation's model (conversations.model), checked against Ollama's installed chat models
  "set the default model to qwen2.5" / "... for new chats"
      -> the global default (settings.json, same as Settings → Default chat model)
  "which model are you?" / "what model is answering?"
      -> the real model, read from the app's state

A switch that can't happen (not installed, ambiguous, Ollama down) says so with the real reason and keeps
the previous model. Loose phrasing without the word "model" ("switch to X") only counts when X really is an
installed model, so "switch to dark mode" is still an ordinary message.
"""
from __future__ import annotations

import re
from typing import Any

import memory_service as mem
import system_service as system

_NAME = r"(?P<m>[A-Za-z0-9][\w.:\-/ ]{0,48}?)"
_END = r"\s*(?:model|llm)?\s*(?:please)?\s*[.!?]*\s*$"
# with the word "model": always a model command
STRICT = [re.compile(r"^\s*(?:please\s+)?(?:can|could|would)?\s*(?:you\s+)?(?:please\s+)?(?:switch|change|swap|set|move)\s+(?:the\s+|your\s+|my\s+|this\s+|our\s+)?"
                     r"(?:chat\s+|ai\s+|default\s+)?(?:model|llm)(?:\s+(?:for\s+(?:new|all)\s+chats|globally))?\s*(?:to|=|:|into|with)?\s+" + _NAME + _END, re.I),
          re.compile(r"^\s*(?:please\s+)?(?:use|select|pick|choose)\s+(?:the\s+)?(?:model|llm)\s+" + _NAME + _END, re.I),
          re.compile(r"^\s*(?:please\s+)?(?:use|select|pick|choose|switch\s+to|change\s+to)\s+(?:the\s+)?" + _NAME + r"\s+(?:model|llm)\b.*$", re.I)]
# without it: only when the name is an installed model
LOOSE = [re.compile(r"^\s*(?:please\s+)?(?:switch|change|swap)\s+to\s+(?:the\s+)?" + _NAME + _END, re.I),
         re.compile(r"^\s*(?:please\s+)?use\s+" + _NAME + r"\s+(?:from now on|instead|for this chat)\s*[.!?]*\s*$", re.I)]
DEFAULT = re.compile(r"\b(?:default|new chats|all chats|globally|every chat)\b", re.I)
WHICH = re.compile(r"^\s*(?:which|what)\s+(?:ai\s+)?(?:model|llm)\s+(?:are\s+you|is\s+this|is\s+(?:answering|responding|running|being\s+used)|am\s+i\s+(?:using|talking\s+to)"
                   r"|are\s+you\s+using|do\s+you\s+use)\b.*$", re.I)
_DROP = {"the", "model", "llm", "please", "a", "an"}
# 8.1.1: "change the model" with no model named ("hai abhi can you change the model", "switch model", "use a different model"):
# the app lists the installed models and opens the model menu, instead of the model answering (small models refused or
# pretended to switch). Same rule as Android's ModelSwitchIntent.
_LEAD = (r"(?:(?:hi|hii|hai|hey|hello|ok|okay)[\s,!]+)?(?:[^\W\d_]{2,24}[\s,!]+)?"
         r"(?:(?:can|could|would|will)\s+you\s+|please\s+|pls\s+|i\s+(?:want|would\s+like|need)\s+to\s+|let\s+me\s+|let's\s+|how\s+(?:do|can)\s+i\s+)?")
PICK = [re.compile(r"^\W*" + _LEAD + r"(?:change|switch|swap|select|choose|pick|use)\s+(?:to\s+)?(?:the\s+|my\s+|your\s+|a\s+|another\s+|other\s+|different\s+)*"
                   r"(?:ai\s+|llm\s+|language\s+)?models?(?:\s+(?:please|pls|now))?\s*[?.!]*$", re.I),
        re.compile(r"^\W*" + _LEAD + r"(?:open|show)\s+(?:me\s+)?(?:the\s+)?(?:ai\s+)?model\s+(?:picker|list|choices|settings)\s*[?.!]*$", re.I)]


# --------------------------------------------------------------------------- 8.11 switching between providers by text or voice
# "switch to Groq", "use Gemini for this question: …", "back to my local model", "use the fastest model", "use OpenRouter for this
# conversation". Only providers the owner connected and allowed; a paid model only if allowed; online needs the Privacy Center
# switch. The result names the model the app will really use (the runtime decides; nothing is claimed that didn't happen).
_TARGETS = {
    "groq": ("provider", "groq"), "gemini": ("provider", "gemini"), "google gemini": ("provider", "gemini"), "openrouter": ("provider", "openrouter"),
    "open router": ("provider", "openrouter"), "custom": ("provider", "custom"), "my server": ("provider", "custom"), "custom endpoint": ("provider", "custom"),
    "claude": ("family", "claude"), "anthropic": ("family", "claude"), "openai": ("family", "gpt"), "open ai": ("family", "gpt"), "chatgpt": ("family", "gpt"),
    "chat gpt": ("family", "gpt"), "gpt": ("family", "gpt"),
    "local": ("local", ""), "local model": ("local", ""), "my local model": ("local", ""), "my local": ("local", ""), "offline": ("local", ""),
    "this computer": ("local", ""), "ollama": ("local", ""), "default": ("local", ""), "default model": ("local", ""), "my default model": ("local", ""),
    "fastest": ("fastest", ""), "fastest model": ("fastest", ""), "fastest available model": ("fastest", ""), "my fastest model": ("fastest", ""),
    "fastest local model": ("fastest", ""), "best": ("best", ""), "best model": ("best", ""), "most capable model": ("best", ""),
    "the best model": ("best", ""), "most capable": ("best", ""), "best model on this device": ("best", ""),
}
_ONCE = r"(?:for\s+(?:this|the\s+next|one)\s+(?:question|answer|message|reply|one|time)|only\s+for\s+this\s+(?:question|answer|message|reply)|just\s+(?:for\s+)?this\s+(?:once|question|answer)|once)"
_CONV = r"(?:for\s+(?:this|the)\s+(?:conversation|chat)|for\s+the\s+rest\s+of\s+(?:this|the)\s+(?:conversation|chat))"
_TGT = r"(?P<t>[a-z][a-z .]{1,40}?)"
PROVIDER_RX = [
    re.compile(r"^\W*" + _LEAD + r"(?:switch|change|swap|go|move)\s+(?:back\s+)?to\s+(?:the\s+|my\s+)?" + _TGT
               + r"(?:\s+(?P<scope>" + _ONCE + "|" + _CONV + r"))?(?:\s*(?:and|then|,|:|-)\s*(?P<rest>.+))?\s*[.!?]*$", re.I | re.S),
    re.compile(r"^\W*" + _LEAD + r"(?:use|ask|try)\s+(?:the\s+|my\s+)?" + _TGT + r"(?:\s+(?P<scope>" + _ONCE + "|" + _CONV
               + r"))?(?:\s*(?:to\s+answer|and\s+answer|and|then|,|:|-)\s*(?P<rest>.+))?\s*[.!?]*$", re.I | re.S),
    re.compile(r"^\W*" + _LEAD + r"(?:go\s+)?back\s+to\s+(?:the\s+|my\s+)?" + _TGT + r"(?P<scope>)(?:\s*(?:and|then|,|:|-)\s*(?P<rest>.+))?\s*[.!?]*$", re.I | re.S),
]


def parse_provider(text: str) -> dict[str, Any] | None:
    """{"kind": "route", "target": provider|family|local|fastest|best, "value", "scope": "conversation"|"once", "rest"} or None.
    Only names in _TARGETS count, so "switch to dark mode" or "use the fastest route" stay ordinary messages. Pure."""
    t = (text or "").strip()
    if not t or len(t) > 600:
        return None
    for rx in PROVIDER_RX:
        m = rx.match(t)
        if not m:
            continue
        name = " ".join(w for w in m.group("t").lower().replace(".", " ").split() if w not in ("the", "please", "now", "model's"))
        name = re.sub(r"\s+(?:instead|please|now|again)$", "", name).strip()
        if name not in _TARGETS:
            continue
        kind, value = _TARGETS[name]
        scope = "once" if m.group("scope") and re.match(_ONCE, m.group("scope"), re.I) else "conversation"
        rest = (m.group("rest") or "").strip()
        if scope == "once" and not rest:
            scope = "next"                                           # "use Groq for the next question": applies to the next message
        return {"kind": "route", "target": kind, "value": value, "scope": scope, "rest": rest}
    return None


def parse(text: str) -> dict[str, Any] | None:
    """{"kind": "switch", "name", "strict", "default"} | {"kind": "which"} | None. Pure and offline."""
    t = (text or "").strip()
    if not t or len(t) > 160 or "\n" in t:
        return None
    if WHICH.match(t):
        return {"kind": "which"}
    if 6 <= len(t) <= 120 and any(rx.match(t) for rx in PICK):
        return {"kind": "pick"}
    for strict, rxs in ((True, STRICT), (False, LOOSE)):
        for rx in rxs:
            m = rx.match(t)
            if m:
                name = " ".join(w for w in m.group("m").split() if w.lower() not in _DROP).strip(" .")
                if name:
                    return {"kind": "switch", "name": name, "strict": strict, "default": bool(DEFAULT.search(t))}
    return None


def _norm(s: str) -> str:
    return re.sub(r"[\s_\-]+", "", s.lower())


def match(name: str, installed: list[str]) -> list[str]:
    """Installed models that [name] means: exact tag, the tag without ":latest", spaces/case ignored ("Llama 3.2" ->
    llama3.2:latest), then a unique prefix ("qwen" -> qwen2.5:latest). Several hits = ambiguous."""
    n = _norm(name)
    exact = [m for m in installed if _norm(m) == n or _norm(m.split(":")[0]) == n or _norm(m) == n + ":latest"]
    if exact:
        return exact[:1] if len(exact) == 1 or len({_norm(m.split(":")[0]) for m in exact}) == 1 else exact
    return [m for m in installed if _norm(m).startswith(n) or _norm(m.split(":")[0]).startswith(n)]


def _result(answer: str, cid: str | None, model: str | None, switch: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"answer": answer, "conversation_id": cid, "tools_used": [], "sources": [], "model": model, "served_by": None,
            "stats": None, "project_id": None, "focus": None, "context": {}, "live": {"needed": [], "state": "none", "sources": [], "notes": []},
            "model_command": switch}


async def resolve_target(cmd: dict[str, Any]) -> tuple[str | None, str]:
    """(model id, '') when the target is really usable now, else (None, the reason in one sentence). Checks the runtime:
    installed Ollama models, connected and allowed providers, the Privacy Center switch for online AI."""
    import consent
    import providers
    kind, value = cmd["target"], cmd["value"]
    if kind in ("provider", "family"):
        if not consent.allows("providers.access.online"):
            return None, "online AI providers are off in Settings → Privacy Center (\"Use online AI providers\")"
        models = providers.cloud_models()
        if kind == "provider":
            hit = next((m for m in models if m["provider"] == value), None)
            if hit:
                return hit["id"], ""
            st = providers.status_of(value) if value in (*providers.PROVIDERS, providers.CUSTOM) else None
            why = (providers.problem(value) if st and st["state"] != "not_configured" else None) or (
                f"{st['title'] if st else value} isn't set up in AI providers")
            return None, why
        hit = next((m for m in models if value in m["model"].lower()), None)
        if hit:
            return hit["id"], ""
        label = {"claude": "Claude", "gpt": "OpenAI / GPT"}[value]
        have = ", ".join(f"{m['provider_title']} ({m['model']})" for m in models) or "none connected"
        return None, (f"{label} isn't set up: none of your connected providers offers it (Abhify connects Gemini, Groq, OpenRouter and your own "
                      f"server; your online models: {have})")
    info = await system.chat_models()
    if not info.get("ollama"):
        return None, info.get("error") or "Ollama is not reachable"
    names = [m["name"] for m in info.get("models", [])]
    if not names:
        return None, "no chat model is installed in Ollama"
    default = info.get("default") or system.active_models()["llm"]
    if kind == "local":
        tagged = default if ":" in default else f"{default}:latest"         # "qwen2.5" is installed as "qwen2.5:latest"
        return next((n for n in names if n in (default, tagged)), names[0]), ""
    import adaptive_core as ac
    import adaptive_service
    if kind == "fastest":
        sp = adaptive_service.speeds()
        measured = [n for n in names if (sp.get(n) or {}).get("answers", 0) >= ac.MIN_SAMPLES]
        if not measured:
            return None, "no speeds are measured yet on this computer (each local answer adds one; see Performance)"
        return max(measured, key=lambda n: (sp[n].get("tps") or 0, n)), ""
    sizes = {m["name"]: ac.params_b(m.get("parameter_size")) or 0 for m in info.get("models", [])}
    return max(names, key=lambda n: (sizes.get(n, 0), n)), ""        # "best": the largest installed model


def _label(model: str) -> str:
    import providers
    return providers.label(model) if providers.is_cloud(model) else f"{model} (on this computer)"


async def handle(message: str, conversation_id: str | None, requested: str | None = None, save: bool = True) -> dict[str, Any] | None:
    """Carries out a model command, or returns None when [message] isn't one (then the normal chat runs).
    [requested]: the model the page sent with this message (the conversation's current choice).
    8.11: provider commands; a one-question switch returns {"once": model, "message": rest} for the chat to answer once."""
    pc = parse_provider(message)
    if pc:
        model, why = await resolve_target(pc)
        cid = mem.ensure_conversation(conversation_id, message)
        current = requested or mem.conversation_model(cid) or system.active_models()["llm"]
        if not model:
            return _result(f"I couldn't switch: {why}. Still using **{_label(current)}**.", cid, current,
                           {"kind": "switch", "ok": False, "error": "unavailable", "model": current})
        if pc["scope"] == "once":
            return {"once": model, "message": pc["rest"], "conversation_id": cid, "label": _label(model)}
        mem.set_conversation_model(cid, None if not requested and model == system.active_models()["llm"] else model)
        tail = " for your next question" if pc["scope"] == "next" else " for this conversation"
        online = " Online answers never include your memories or documents." if model.startswith("@") else ""
        out = _result(f"Switched to **{_label(model)}**{tail}.{online}", cid, model, {"kind": "switch", "ok": True, "model": model, "scope": pc["scope"]})
        if pc["rest"]:
            out["then"] = pc["rest"]                                 # "switch to Groq and explain X": the page sends X next
        return out
    cmd = parse(message)
    if not cmd:
        return None
    info = await system.chat_models()
    names = [m["name"] for m in info.get("models", [])]
    default = info.get("default") or system.active_models()["llm"]
    current = requested or mem.conversation_model(conversation_id) or default
    if cmd["kind"] == "which":
        cid = mem.ensure_conversation(conversation_id, message)
        scope = "chosen for this conversation" if (requested or mem.conversation_model(cid)) else "the default for new chats"
        answer = f"This conversation is using **{current}** ({scope}), running locally in Ollama. The default for new chats is **{default}**."
        out = _result(answer, cid, current, {"kind": "which", "ok": True, "model": current, "default": default})
    elif cmd["kind"] == "pick":
        cid = mem.ensure_conversation(conversation_id, message)
        listed = ", ".join(f"`{n}`" for n in names) if info.get("ollama") and names else "none found (is Ollama running?)"
        answer = (f"Right now **{current}** answers. Installed chat models: {listed}. Pick one in the model menu (opened for you), "
                  f"or say for example \"switch to {names[0] if names else 'llama3.2'}\".")
        out = _result(answer, cid, current, {"kind": "pick", "ok": True, "model": current, "default": default, "installed": names})
    else:
        hits = match(cmd["name"], names) if info.get("ollama") else []
        if not cmd["strict"] and len(hits) != 1:
            return None                                            # "switch to dark mode": not a model, an ordinary message
        cid = mem.ensure_conversation(conversation_id, message)
        if not info.get("ollama"):
            answer = f"I couldn't switch models: {info.get('error') or 'Ollama is not reachable.'} Still using **{current}**."
            out = _result(answer, cid, current, {"kind": "switch", "ok": False, "error": "ollama_unavailable", "model": current})
        elif len(hits) != 1:
            listed = ", ".join(f"`{n}`" for n in (hits or names)) or "none"
            why = (f"`{cmd['name']}` matches several installed models ({listed}); say which one." if hits else
                   f"`{cmd['name']}` isn't installed in Ollama. Installed chat models: {listed}. You can download others in Models.")
            answer = f"I couldn't switch models: {why} Still using **{current}**."
            out = _result(answer, cid, current, {"kind": "switch", "ok": False, "error": "ambiguous" if hits else "not_installed",
                                                 "model": current, "candidates": hits})
        elif cmd["default"]:
            try:
                await system.set_default_chat_model(hits[0])
            except (ValueError, PermissionError, ConnectionError) as e:
                out = _result(f"I couldn't change the default model: {e} Still using **{current}**.", cid, current,
                              {"kind": "default", "ok": False, "error": str(e), "model": current})
            else:
                mem.set_conversation_model(cid, hits[0])
                out = _result(f"Default model switched to **{hits[0]}**. New chats and this conversation now use it.", cid, hits[0],
                              {"kind": "default", "ok": True, "model": hits[0], "previous": current, "default": hits[0]})
        else:
            mem.set_conversation_model(cid, hits[0])
            note = "" if hits[0] == default else f" New chats still start with the default, **{default}**."
            out = _result(f"Model switched to **{hits[0]}** for this conversation. The next answer comes from {hits[0]}.{note}", cid, hits[0],
                          {"kind": "switch", "ok": True, "model": hits[0], "previous": current, "default": default})
    if save and out["conversation_id"]:
        mem.add_message(out["conversation_id"], "user", message)
        mem.add_message(out["conversation_id"], "assistant", out["answer"], model="abhify")   # written by the app, not a model
    return out
