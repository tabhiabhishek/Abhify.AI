"""10.4.0-dev.2 (H2, owner decision): where an Ollama model really runs, and the rule that follows.

An Ollama model is not "on this computer" just because the app talks to it through Ollama's API, or because the address
looks local. Two cases send what you type somewhere else:

* the Ollama address (``OLLAMA_BASE_URL``) is another computer: its host doesn't resolve only to this computer's loopback
  addresses (checked by resolving it, so "localhost" mapped elsewhere is caught too; an address that can't be resolved
  counts as remote: fail closed);
* an Ollama **cloud** model: Ollama forwards it to ollama.com. Ollama reports these in /api/tags (``remote_host`` /
  ``remote_model``), and their names end in ``-cloud`` (e.g. ``gpt-oss:120b-cloud``).

Such a model is an online provider. Chat with it goes through the AI Privacy Firewall like any online provider (only your
current message, the generic instructions and public live results; nothing personal; recorded in the privacy activity,
with the real destination). Every other use (lessons, career, summaries, agents, embeddings of your documents and
memories, image questions) is refused for it: those carry personal context and have no firewall path.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import socket
import threading
import time
from typing import Any, AsyncIterator, Iterable
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

THIS_PC, REMOTE, CLOUD = "this_pc", "remote", "cloud"
CLOUD_URL = "https://ollama.com/api/chat"          # where Ollama sends a cloud model's messages
_CACHE_S = 60.0

_lock = threading.Lock()
_endpoint: dict[str, tuple[bool, float]] = {}      # url -> (only loopback, checked at)
_reported_cloud: set[str] = set()                  # model names Ollama itself reported as remote/cloud


def _base(url: str | None = None) -> str:
    from config import get_settings
    return (url or get_settings().ollama_base_url).rstrip("/")


def _only_loopback(url: str) -> bool:
    try:
        host = (urlsplit(url).hostname or "").strip("[]")
        if not host:
            return False
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            pass
        addrs = {i[4][0] for i in socket.getaddrinfo(host, None)}
        return bool(addrs) and all(ipaddress.ip_address(a.split("%")[0]).is_loopback for a in addrs)
    except Exception:                                   # noqa: BLE001 - can't tell = not on this computer
        return False


def endpoint_is_local(url: str | None = None) -> bool:
    """True only when the Ollama address resolves to this computer alone."""
    url = _base(url)
    with _lock:
        hit = _endpoint.get(url)
        if hit and time.monotonic() - hit[1] < _CACHE_S:
            return hit[0]
    ok = _only_loopback(url)
    with _lock:
        _endpoint[url] = (ok, time.monotonic())
    return ok


def _cloud_name(name: str) -> bool:
    n = (name or "").strip().lower()
    base, _, tag = n.partition(":")
    return tag == "cloud" or tag.endswith("-cloud") or base.endswith("-cloud")


def note_tags(tags: Iterable[dict[str, Any]]) -> None:
    """Called with Ollama's /api/tags list: remembers the models Ollama itself marks as remote (cloud)."""
    found = {str(t.get("name") or t.get("model") or "") for t in tags if t.get("remote_host") or t.get("remote_model")}
    with _lock:
        _reported_cloud.update(n for n in found if n)


def is_reported_cloud(tag: dict[str, Any]) -> bool:
    return bool(tag.get("remote_host") or tag.get("remote_model")) or _cloud_name(str(tag.get("name") or ""))


def where(model: str | None) -> str:
    """this_pc, remote (the Ollama address is another computer) or cloud (an Ollama cloud model). None = the default model."""
    if not endpoint_is_local():
        return REMOTE
    if model is None:
        from system_service import active_models
        model = active_models()["llm"]
    with _lock:
        reported = model in _reported_cloud
    return CLOUD if reported or _cloud_name(model) else THIS_PC


def on_this_pc(model: str | None) -> bool:
    return where(model) == THIS_PC


def destination(model: str | None) -> str:
    """The real destination of a chat with [model], for the firewall's check and activity log."""
    return CLOUD_URL if where(model) == CLOUD else _base() + "/api/chat"


def ai_destinations() -> set[str]:
    """Hosts the firewall may accept for "ai" because of Ollama: ollama.com, and the Ollama address when it is another
    computer. A pass is still needed for every request (current message only)."""
    import privacy_firewall as pf
    out = {"ollama.com"}
    if not endpoint_is_local():
        out.add(pf._dest(_base() + "/api/chat"))
    return out


def label(model: str) -> str:
    w = where(model)
    if w == CLOUD:
        return f"{model} (Ollama cloud, ollama.com)"
    if w == REMOTE:
        return f"{model} (Ollama on {urlsplit(_base()).hostname or 'another computer'})"
    return f"{model} (on this computer)"


def refuse(model: str | None, what: str) -> None:
    """Raises PrivacyBlocked (recorded in the privacy activity, no content) when [model] is not on this computer."""
    w = where(model)
    if w == THIS_PC:
        return
    import privacy_firewall as pf
    dest = destination(model)
    d = pf.Decision(False, pf.UNCERTAIN, ["OLLAMA_NOT_ON_THIS_COMPUTER"])
    pf.record("ai", pf._dest(dest), d, False)
    where_txt = "Ollama's cloud (ollama.com)" if w == CLOUD else f"another computer ({urlsplit(_base()).hostname})"
    e = pf.PrivacyBlocked(d, "ai", pf._dest(dest))
    e.args = (f"{what} stays on this computer: {model or 'the default model'} runs on {where_txt}. "
              "Choose a model on this computer.",)
    raise e


async def stream_chat(model: str, messages: list[dict[str, str]], temperature: float, privacy_pass) -> AsyncIterator[str]:
    """Chat with a remote or cloud Ollama model. Refuses without the firewall's pass for exactly these messages and this
    destination (as providers.stream_chat does). Raises providers.ProviderError on failures."""
    import httpx
    import net_tls
    import privacy_firewall as pf
    import providers
    pf.verify(privacy_pass, "ai", destination(model), [m.get("content", "") for m in messages])   # raises PrivacyBlocked
    body = {"model": model, "stream": True, "options": {"temperature": temperature}, "messages": messages}
    try:
        async with httpx.AsyncClient(verify=net_tls.context(), timeout=httpx.Timeout(connect=10.0, read=300.0, write=60.0, pool=10.0)) as c:
            async with c.stream("POST", _base() + "/api/chat", json=body) as r:
                if r.status_code != 200:
                    raise providers.ProviderError(f"Ollama returned an error for {model} (HTTP {r.status_code}).")
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    if obj.get("error"):
                        raise providers.ProviderError(f"Ollama: {str(obj['error'])[:200]}")
                    tok = (obj.get("message") or {}).get("content") or ""
                    if tok:
                        yield tok
                    if obj.get("done"):
                        break
    except httpx.HTTPError as e:
        raise providers.ProviderError(f"{model} didn't answer ({type(e).__name__}).") from None


def reset() -> None:
    """Tests and a changed Ollama address."""
    with _lock:
        _endpoint.clear()
        _reported_cloud.clear()
