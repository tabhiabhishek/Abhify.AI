"""
privacy_firewall.py: the mandatory AI Privacy Firewall for the Windows / desktop app (9.0, owner brief "Cross-Platform Privacy
Firewall"). Personal data must never reach an online AI provider or an online search service through Abhify.AI.

This module is also the REFERENCE for the shared rule: tests/make_firewall_cases.py writes tests/data/firewall_cases.json from
it, and the Web (frontend/privacy-core.js) and Android (privacy/PrivacyFirewall.kt) implementations must give the same
verdicts on those cases. Deterministic: no model, no network, no randomness.

Pipeline (every outbound AI / search request):
    context items (each with provenance) -> classify -> decide -> gateway (destination allowlist + pass for the exact text)
Rules:
  * Every context item carries provenance: source type, id, classification, personal flag, explicitly approved flag.
  * Only these source types can ever leave the device: the current user message, Abhi's fixed generic instructions
    (system_generic), public live results fetched from the web (public_live), and a setting the user explicitly configured
    for that purpose (e.g. the weather place, approved_setting). Everything else (history, memories, documents, attachments,
    knowledge, projects, profile, personal system context, tool arguments) blocks the whole request.
  * PUBLIC may go online after the user's consent; UNCERTAIN and PRIVATE stay local. Mixed content blocks the whole payload;
    nothing is stripped or rewritten automatically.
  * Any error while inspecting = blocked (fail closed).
Activity log: local only (data/logs/privacy_activity.jsonl), never prompt text, keys or identifiers.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Iterable
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

PUBLIC, UNCERTAIN, PRIVATE = "PUBLIC", "UNCERTAIN", "PRIVATE"
_RANK = {PUBLIC: 0, UNCERTAIN: 1, PRIVATE: 2}

# --------------------------------------------------------------------------- classification (the shared rule)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
SECRET = re.compile(
    r"(?:\bsk-[A-Za-z0-9_\-]{8,}|\bsk-or-[A-Za-z0-9_\-]{8,}|\bgsk_[A-Za-z0-9]{8,}|\bAIza[0-9A-Za-z_\-]{10,}|\bghp_[A-Za-z0-9]{10,}"
    r"|\bxox[abpr]-[A-Za-z0-9-]{8,}|\bAKIA[0-9A-Z]{16}\b|\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}|\bBearer\s+[A-Za-z0-9._\-]{8,})")
SECRET_FIELD = re.compile(r"\b(?:password|passwd|passcode|pwd|pin|otp|secret|api[\s_-]?key|access[\s_-]?token|token)\s*(?:is|=|:)\s*\S+", re.I)
PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
ACCOUNT = re.compile(r"\b(?:account|a/c|acct|iban|ifsc|upi)\s*(?:no\.?|number|id)?\s*[:#]?\s*[A-Z0-9@.\-]{6,}", re.I)
ADDRESS = re.compile(
    r"(?:\b(?:flat|house|plot|apartment|apt|h\.?\s?no|room|building|bldg)\s*(?:no\.?|number|#)?\s*[A-Za-z]?-?\d+"
    r"|\b\d{1,5}[A-Za-z]?,?\s+(?:[A-Za-z]+\s+){0,3}(?:street|st\.|road|rd\.?|lane|ln\.|nagar|colony|sector|avenue|ave\.|marg|layout|society|chowk|cross)\b"
    r"|\b(?:pin\s*code|pincode|zip\s*code|postal\s*code)\s*[:#]?\s*\d{5,6}\b)", re.I)
PATH = re.compile(r"(?:\b[A-Za-z]:\\(?:Users|Documents and Settings)\\|/home/[A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_.-]+)")
SENSITIVE = re.compile(
    r"\b(?:diagnos\w*|disease|illness|medicin\w*|medication|prescription|symptoms?|pregnan\w*|therapy|therapist|depress\w*|anxiety|hiv|cancer"
    r"|diabet\w*|blood\s+pressure|surgery|salary|bank|loan|debt|credit\s+score|income|tax\s+return|investments?|insurance|lawsuit|divorce)\b", re.I)
FIRST_PERSON = re.compile(r"\b(?:i|i'm|i am|i've|my|me|mine|we|our)\b", re.I)
PERSONAL_REF = re.compile(
    r"\b(?:my|our)\s+(?:wife|husband|son|daughter|kids?|children|mother|father|mom|mum|dad|parents?|brother|sister|friend|boss|manager|family"
    r"|home|house|flat|office|address|name|account|project|document|file|notes?|tasks?|meeting|plan|schedule|order|results?|marks|job|company"
    r"|team|client|customer|email|number|phone|health|doctor|bill)\b", re.I)
PRIOR_CONTEXT = re.compile(
    r"\b(?:what i told you|i told you|did i (?:tell|say|mention|share)|as i (?:said|told you|mentioned)|remember (?:when|that|what)"
    r"|you (?:remember|know) (?:my|me|what)"
    r"|that file|the (?:document|file|pdf|notes?) i|from my (?:notes|documents?|files?|memories|knowledge)|in my (?:notes|documents?|knowledge)"
    r"|my previous|earlier (?:chat|conversation)|remind me)\b", re.I)


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def _luhn(num: str) -> bool:
    total, alt = 0, False
    for ch in reversed(num):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


PHONE_CAND = re.compile(r"(?<![\w.])\+?\d[\d\s().-]{8,18}\d(?![\w.])")
CARD_CAND = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def _phone_or_id(text: str) -> list[str]:
    reasons = []
    for m in PHONE_CAND.finditer(text):
        raw = m.group(0)
        d = _digits(raw)
        if len(d) == 12 and re.fullmatch(r"\d{4}\s?\d{4}\s?\d{4}", raw.strip()):
            reasons.append("ID_NUMBER")                                    # 12-digit national-id shape (e.g. Aadhaar)
        elif 10 <= len(d) <= 15 and (raw.strip().startswith("+") or re.search(r"[\s().-]", raw) or (len(d) == 10 and d[0] in "6789")):
            reasons.append("PHONE")
    for m in CARD_CAND.finditer(text):
        d = _digits(m.group(0))
        if 13 <= len(d) <= 19 and _luhn(d):
            reasons.append("CARD_NUMBER")
    return reasons


@dataclass
class Verdict:
    classification: str
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"classification": self.classification, "reasons": self.reasons}


def classify_text(text: str, private_terms: Iterable[str] = ()) -> Verdict:
    """PUBLIC / UNCERTAIN / PRIVATE for one piece of text, with reason codes. [private_terms]: words that identify the user on
    this installation (their name, contacts, projects, Windows user and computer name). Deterministic; pure."""
    t = str(text or "")
    priv: list[str] = []
    unc: list[str] = []
    if EMAIL.search(t):
        priv.append("EMAIL")
    if SECRET.search(t) or SECRET_FIELD.search(t):
        priv.append("SECRET")
    priv += _phone_or_id(t)
    if PAN.search(t):
        priv.append("ID_NUMBER")
    if ACCOUNT.search(t):
        priv.append("ACCOUNT_NUMBER")
    if ADDRESS.search(t):
        priv.append("ADDRESS")
    if PATH.search(t):
        priv.append("LOCAL_PATH")
    low = t.lower()
    for term in private_terms:
        term = str(term or "").strip()
        if len(term) >= 3 and re.search(r"(?<![\w])" + re.escape(term.lower()) + r"(?![\w])", low):
            priv.append("PERSONAL_IDENTIFIER")
            break
    if SENSITIVE.search(t) and FIRST_PERSON.search(t):
        priv.append("SENSITIVE_PERSONAL")
    if PERSONAL_REF.search(t):
        unc.append("PERSONAL_REFERENCE")
    if PRIOR_CONTEXT.search(t):
        unc.append("PRIVATE_CONTEXT_REFERENCE")
    if priv:
        return Verdict(PRIVATE, sorted(set(priv)))
    if unc:
        return Verdict(UNCERTAIN, sorted(set(unc)))
    return Verdict(PUBLIC, [])


# --------------------------------------------------------------------------- provenance + decision
OUTBOUND_SOURCES = {"user_message", "system_generic", "public_live", "approved_setting"}
# 10.0 (9.9 plan section 7): text from your transcripts, images (OCR, image answers) and audio is private, named explicitly
PRIVATE_SOURCES = {"history", "memory", "document", "attachment", "knowledge", "project", "profile", "system_personal", "tool", "note", "task",
                   "transcript", "image", "audio"}


@dataclass
class ContextItem:
    source_type: str
    text: str
    source_id: str = ""
    approved_external: bool = False
    classification: str | None = None
    personal: bool | None = None


@dataclass
class Decision:
    allowed: bool
    classification: str
    reasons: list[str]
    digest: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"allowed": self.allowed, "classification": self.classification, "reasons": self.reasons}


def payload_digest(texts: Iterable[str]) -> str:
    h = hashlib.sha256()
    for t in texts:
        h.update(str(t).encode("utf-8")); h.update(b"\x00")
    return h.hexdigest()


def decide(items: list[ContextItem], private_terms: Iterable[str] = ()) -> Decision:
    """The decision for a whole payload (pure, tested). Blocks when any item is from a private source, is not public, or is
    unknown. Public live results are checked for secrets and the user's identifiers only (web pages may contain public
    contact details); everything else is fully classified."""
    try:
        terms = list(private_terms)
        worst, reasons = PUBLIC, []
        if not items:
            return Decision(False, UNCERTAIN, ["EMPTY_PAYLOAD"])
        for it in items:
            st = it.source_type
            if st in PRIVATE_SOURCES:
                it.classification, it.personal = PRIVATE, True
                worst = PRIVATE; reasons.append(f"PRIVATE_SOURCE:{st}")
                continue
            if st not in OUTBOUND_SOURCES:
                it.classification = UNCERTAIN
                worst = max(worst, UNCERTAIN, key=_RANK.get); reasons.append(f"UNKNOWN_SOURCE:{st}")
                continue
            if st == "approved_setting" and not it.approved_external:
                it.classification = UNCERTAIN
                worst = max(worst, UNCERTAIN, key=_RANK.get); reasons.append("SETTING_NOT_APPROVED")
                continue
            if st == "public_live":
                v = classify_text(it.text, terms)
                keep = [r for r in v.reasons if r in ("SECRET", "PERSONAL_IDENTIFIER", "LOCAL_PATH")]
                v = Verdict(PRIVATE if keep else PUBLIC, keep)
            elif st == "approved_setting":
                v = Verdict(PUBLIC, [])                                   # the user configured it for exactly this use
            else:
                v = classify_text(it.text, terms)
            it.classification, it.personal = v.classification, v.classification != PUBLIC
            worst = max(worst, v.classification, key=_RANK.get)
            reasons += [f"{r}@{st}" for r in v.reasons]
        allowed = worst == PUBLIC
        return Decision(allowed, worst, sorted(set(reasons)) or (["PUBLIC"] if allowed else []),
                        payload_digest([it.text for it in items]) if allowed else "")
    except Exception as e:  # noqa: BLE001 - fail closed
        log.warning("firewall inspection failed (%s): blocked", type(e).__name__)
        return Decision(False, UNCERTAIN, ["INSPECTION_FAILED"])


def private_terms() -> list[str]:
    """Words that identify the user on this computer: their name (Settings), the Windows user and computer name, and saved
    project names. Read locally, never sent anywhere."""
    out: list[str] = []
    try:
        out.append(os.environ.get("USERNAME", "")); out.append(socket.gethostname())
    except Exception:  # noqa: BLE001
        pass
    try:
        import database as db
        p = db.get_prefs()
        for k in ("user_name", "name", "display_name"):
            if p.get(k):
                out.append(str(p[k]))
    except Exception:  # noqa: BLE001
        pass
    try:
        import local_file_service as lfs
        s = lfs.load_settings()
        for k in ("user_name", "name"):
            if s.get(k):
                out.append(str(s[k]))
    except Exception:  # noqa: BLE001
        pass
    try:
        import projects
        for pr in projects.list_projects():
            if pr.get("name"):
                out.append(str(pr["name"]))
    except Exception:  # noqa: BLE001
        pass
    generic = {"user", "admin", "administrator", "default", "abhify", "abhi", "localhost", "desktop", "laptop", "pc", "owner"}
    return [t for t in dict.fromkeys(x.strip() for x in out if x) if len(t) >= 3 and t.lower() not in generic]


# --------------------------------------------------------------------------- network gateway
# Approved external destinations by purpose. Unknown hosts are blocked. The custom AI endpoint is added only when the owner
# configured one (providers.custom_provider).
ALLOWLIST: dict[str, set[str]] = {
    "ai": {"openrouter.ai", "api.groq.com", "generativelanguage.googleapis.com"},
    "search": {"duckduckgo.com", "html.duckduckgo.com", "lite.duckduckgo.com", "links.duckduckgo.com", "api.search.brave.com", "api.tavily.com"},
    "news": {"news.google.com"},
    "weather": {"api.open-meteo.com", "geocoding-api.open-meteo.com"},
    "fx": {"api.frankfurter.dev", "api.frankfurter.app"},
    "discovery": {"huggingface.co"},                     # 9.0 Model Hub: read-only model search (your search words only)
    "learning": {"api.learn.mit.edu", "openstax.org"},   # 10.4.0-dev.2 (H4): Study → Discover (the topic you type, checked first)
}


def lookup_destination(connector_id: str, settings: dict[str, Any]) -> tuple[str, str]:
    """(purpose, a URL on the destination host) for a live-information connector."""
    web = {"ddgs": "https://duckduckgo.com/", "brave": "https://api.search.brave.com/", "tavily": "https://api.tavily.com/"}
    pid = settings.get("web_provider", "ddgs")
    return {"web": ("search", web.get(pid, "https://unknown.invalid/")),
            "news": ("news", "https://news.google.com/rss"),
            "weather": ("weather", "https://api.open-meteo.com/v1/forecast"),
            "fx": ("fx", "https://api.frankfurter.dev/v1/latest")}.get(connector_id, ("unknown", "https://unknown.invalid/"))


class PrivacyBlocked(PermissionError):
    """Raised when the firewall keeps a request on this computer. The message is safe to show (no prompt text)."""

    def __init__(self, decision: Decision, purpose: str, host: str):
        self.decision, self.purpose, self.host = decision, purpose, host
        super().__init__(block_message(decision, purpose))


def block_message(decision: Decision, purpose: str = "ai") -> str:
    what = "Online search" if purpose in ("search", "news") else "Online processing"
    if "USAGE_LIMIT" in decision.reasons:
        return ("Today's limit of online AI requests is reached, so this was answered on this computer. "
                "Change the limit in Settings → AI providers → Hybrid router.")
    if any(r.startswith("DESTINATION") for r in decision.reasons):
        return f"{what} was blocked: the destination isn't on the approved list."
    if decision.classification == UNCERTAIN:
        return (f"{what} was blocked because this request may contain personal or private context. "
                "Abhi will continue using your local model.")
    return (f"{what} was blocked because this request contains personal or private context. "
            "Abhi will continue using your local model.")


@dataclass(frozen=True)
class Pass:
    purpose: str
    host: str
    digest: str


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().rstrip(".")


LOOPBACK = ("127.0.0.1", "localhost", "::1")


def _dest(url: str) -> str:
    """The destination a pass is bound to: the host name; for an address on THIS computer also its port (9.3 B.1: e.g. a custom
    AI endpoint on 127.0.0.1 is pinned to its exact port, so a pass for it can't reach another local service)."""
    try:
        p = urlsplit(url)
        h = (p.hostname or "").lower().rstrip(".")
        if h in LOOPBACK:
            return f"{h}:{p.port or (443 if p.scheme == 'https' else 80)}"
        return h
    except ValueError:
        return ""


# 9.3 B.1: the services the ddgs library ("DuckDuckGo" in Settings) contacts for a text search, by its backend setting.
# Observed on 2026-12-15 with ddgs 9.16.0 (docs/PRIVACY_FIREWALL_SEARCH_POLICY.md): backend "auto" sends the search words to
# Wikipedia and Grokipedia first, then to Google, Startpage, Yahoo, DuckDuckGo, Mojeek and Brave. Any other host is refused.
DDGS_HOSTS: dict[str, set[str]] = {
    "auto": {"grokipedia.com", "wikipedia.org", "www.google.com", "www.startpage.com", "search.yahoo.com",
             "html.duckduckgo.com", "www.mojeek.com", "search.brave.com"},
    "duckduckgo": {"html.duckduckgo.com"},
}


def ddgs_host_ok(host: str, backend: str) -> bool:
    allowed = DDGS_HOSTS.get(backend, set())
    host = (host or "").lower().rstrip(".")
    return bool(host) and (host in allowed or any(host.endswith("." + a) for a in allowed))


def destination_ok(purpose: str, url: str) -> bool:
    host = _dest(url)
    allowed = set(ALLOWLIST.get(purpose, set()))
    if purpose == "ai":
        try:
            import providers
            c = providers.custom_provider()
            if c:
                allowed.add(_dest(c.chat_url))
        except Exception:  # noqa: BLE001
            pass
        try:                                              # 10.4.0-dev.2 (H2): Ollama cloud / an Ollama on another computer
            import ollama_location
            allowed |= ollama_location.ai_destinations()
        except Exception:  # noqa: BLE001
            pass
    return bool(host) and (host in allowed or any(host.endswith("." + a) for a in allowed))


# --------------------------------------------------------------------------- 9.0 daily limit of online AI requests (local)
def _usage_path():
    import local_file_service as lfs
    return lfs.config_dir() / "online_usage.json"


def usage() -> dict[str, Any]:
    """{date, count, limit}: online AI requests sent today (counted only when allowed and sent)."""
    today = time.strftime("%Y-%m-%d")
    try:
        u = json.loads(_usage_path().read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        u = {}
    count = int(u.get("count", 0)) if u.get("date") == today else 0
    try:
        import providers
        limit = providers.router_settings()["daily_limit"]
    except Exception:  # noqa: BLE001
        limit = 0
    return {"date": today, "count": count, "limit": limit}


def _count_one() -> None:
    u = usage()
    try:
        p = _usage_path(); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"date": u["date"], "count": u["count"] + 1}), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def guard(purpose: str, url: str, items: list[ContextItem], consent_action: bool = False) -> Pass:
    """THE gateway check. Every outbound AI or search request calls this with the complete payload it is about to send. Returns
    a Pass bound to the exact text (adapters verify it), or raises PrivacyBlocked. Records one local activity entry."""
    host = _dest(url)
    if not destination_ok(purpose, url):
        d = Decision(False, UNCERTAIN, ["DESTINATION_NOT_ALLOWED"])
        record(purpose, host, d, consent_action)
        raise PrivacyBlocked(d, purpose, host)
    d = decide(items, private_terms())
    if d.allowed and purpose == "ai":                       # 9.0: the daily limit of online AI requests
        u = usage()
        if u["limit"] and u["count"] >= u["limit"]:
            d = Decision(False, PUBLIC, ["USAGE_LIMIT"])
    record(purpose, host, d, consent_action)
    if not d.allowed:
        raise PrivacyBlocked(d, purpose, host)
    if purpose == "ai":
        _count_one()
    return Pass(purpose, host, d.digest)


def verify(p: Pass | None, purpose: str, url: str, texts: Iterable[str]) -> None:
    """Adapters call this right before the network: the pass must exist, be for this purpose and host, and match the exact text."""
    if not isinstance(p, Pass) or p.purpose != purpose or p.host != _dest(url) or p.digest != payload_digest(texts):
        d = Decision(False, UNCERTAIN, ["NO_VALID_PASS"])
        record(purpose, _dest(url), d, False)
        raise PrivacyBlocked(d, purpose, _dest(url))


# --------------------------------------------------------------------------- local activity log (no content)
_LOG_LOCK = threading.Lock()
LOG_MAX = 500


def _log_path():
    import local_file_service as lfs
    return lfs.logs_dir() / "privacy_activity.jsonl"


def record(purpose: str, host: str, d: Decision, consent_action: bool) -> None:
    """Timestamp, platform, destination, decision, classification, reason codes, consent flag. Never text, keys or identifiers."""
    entry = {"ts": int(time.time()), "platform": "windows", "purpose": purpose, "destination": host or "?",
             "decision": "ALLOWED" if d.allowed else "BLOCKED", "classification": d.classification,
             "reasons": [r.split("@")[0] for r in d.reasons][:8], "consent": bool(consent_action)}
    try:
        p = _log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_LOCK:
            lines = p.read_text(encoding="utf-8").splitlines()[-(LOG_MAX - 1):] if p.exists() else []
            lines.append(json.dumps(entry))
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception as e:  # noqa: BLE001 - the decision stands even if the log can't be written
        log.info("privacy log not written (%s)", type(e).__name__)


def activity(limit: int = 50) -> list[dict[str, Any]]:
    try:
        p = _log_path()
        rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []
        return list(reversed(rows))[:limit]
    except Exception:  # noqa: BLE001
        return []


# --------------------------------------------------------------------------- 10.0 dev.1 (D9): content-free outbound requests
# Requests that carry none of your text (news feeds, article pages you open, updates, downloads) pass this gate instead of
# guard(): the host must be allowed for the purpose (connectors.json, plus the publishers in news_sources.json for feeds),
# every hop of a redirect is checked, and each request is recorded in its own local log (no URLs, only hosts).
EGRESS_PURPOSES = ("feeds", "articles", "updates", "downloads")
EGRESS_LOG_MAX = 500
_EGRESS_HOSTS: dict[str, set[str]] = {}


def connectors() -> list[dict[str, Any]]:
    from pathlib import Path
    try:
        return json.loads((Path(__file__).resolve().parent / "connectors.json").read_text(encoding="utf-8"))["connectors"]
    except (OSError, ValueError, KeyError):
        return []


def egress_hosts(purpose: str) -> set[str]:
    """The fixed hosts allowed for a content-free purpose (cached)."""
    if purpose not in _EGRESS_HOSTS:
        hosts = {h for c in connectors() if c.get("purpose") == purpose for h in c.get("hosts") or []}
        if purpose == "feeds":
            import re
            from pathlib import Path
            try:
                text = (Path(__file__).resolve().parent / "news_sources.json").read_text(encoding="utf-8")
                hosts |= {h.lower() for h in re.findall(r"https://([^/\"\s]+)", text)}
            except OSError:
                pass
        _EGRESS_HOSTS[purpose] = hosts
    return _EGRESS_HOSTS[purpose]


def _public_https(url: str) -> bool:
    try:
        import news_center
        return bool(news_center.safe_public_url(url))
    except Exception:  # noqa: BLE001
        return False


def egress_ok(purpose: str, url: str, first_hop: bool = True, extra: Iterable[str] = ()) -> bool:
    """articles: any public https page (you opened it). Others: the first hop must be an allowed host; a redirect hop must
    still be public https (publishers move feeds between their own hosts)."""
    if purpose not in EGRESS_PURPOSES or not str(url).startswith("https://"):
        return False
    if purpose == "articles" or not first_hop:
        return _public_https(url)
    host = _host(url)
    allowed = egress_hosts(purpose) | {h.lower() for h in extra if h}       # extra: hosts from your own settings (updates)
    return bool(host) and (host in allowed or any(host.endswith("." + a) for a in allowed))


def _egress_log_path():
    import local_file_service as lfs
    return lfs.logs_dir() / "egress_activity.jsonl"


def record_egress(purpose: str, host: str, allowed: bool) -> None:
    entry = {"ts": int(time.time()), "platform": "windows", "purpose": purpose, "destination": host or "?",
             "decision": "ALLOWED" if allowed else "BLOCKED", "reasons": ["NO_USER_CONTENT"] if allowed else ["DESTINATION_NOT_ALLOWED"]}
    try:
        p = _egress_log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_LOCK:
            lines = p.read_text(encoding="utf-8").splitlines()[-(EGRESS_LOG_MAX - 1):] if p.exists() else []
            lines.append(json.dumps(entry))
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        log.info("egress log not written (%s)", type(e).__name__)


def egress(purpose: str, url: str, first_hop: bool = True, extra: Iterable[str] = ()) -> None:
    """Check one content-free request (raises PrivacyBlocked) and record it."""
    ok = egress_ok(purpose, url, first_hop, extra)
    record_egress(purpose, _host(url), ok)
    if not ok:
        d = Decision(False, PUBLIC, ["DESTINATION_NOT_ALLOWED"])
        raise PrivacyBlocked(d, purpose, _host(url))


def egress_hook(purpose: str, extra: Iterable[str] = ()):
    """An httpx request hook: the first request of a client must pass egress(); every later hop (redirects) too."""
    state = {"first": True}
    extra = tuple(extra)

    async def hook(request) -> None:
        first, state["first"] = state["first"], False
        egress(purpose, str(request.url), first_hop=first, extra=extra)
    return hook


def egress_activity(limit: int = 50) -> list[dict[str, Any]]:
    try:
        p = _egress_log_path()
        rows = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []
        return list(reversed(rows))[:limit]
    except Exception:  # noqa: BLE001
        return []


# --------------------------------------------------------------------------- self-test (synthetic data only)
def self_test() -> dict[str, Any]:
    """Settings → AI Privacy Firewall → Test: runs the shared synthetic cases on this computer (no network, no real data)."""
    from pathlib import Path
    p = Path(__file__).parent / "privacy_cases.json"                       # shipped with the app (same as tests/data/firewall_cases.json)
    cases = json.loads(p.read_text(encoding="utf-8"))["cases"] if p.exists() else SELF_TEST_CASES
    passed, failed = 0, []
    for c in cases:
        items = [ContextItem(i["source"], i["text"], approved_external=i.get("approved", False)) for i in c["items"]]
        d = decide(items, c.get("terms", []))
        if d.allowed == c["allowed"] and d.classification == c["classification"]:
            passed += 1
        else:
            failed.append(c["name"])
    return {"passed": passed, "failed": failed, "total": len(cases)}


# a minimal built-in set when the shared cases file isn't shipped (the installer ships backend/tests only in dev builds)
SELF_TEST_CASES = [
    {"name": "public_question", "items": [{"source": "user_message", "text": "Explain how gradient descent works."}], "allowed": True, "classification": PUBLIC},
    {"name": "email", "items": [{"source": "user_message", "text": "Write to riya.test@example.com about the plan"}], "allowed": False, "classification": PRIVATE},
    {"name": "memory", "items": [{"source": "user_message", "text": "What is recursion?"}, {"source": "memory", "text": "likes chess"}], "allowed": False, "classification": PRIVATE},
    {"name": "uncertain", "items": [{"source": "user_message", "text": "What should I tell my boss?"}], "allowed": False, "classification": UNCERTAIN},
]
