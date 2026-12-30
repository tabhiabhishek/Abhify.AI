"""10.0 dev.4 (approved plan 2.5, D8): the Integrations page on Windows. Every outside connection from connectors.json with:
whether it is on, when it was last used (from the firewall's logs, hosts only), what leaves this computer, the Privacy
Center switches that gate it, and how to turn it off. Turning off always uses the feature's own existing route, so this
page adds no new way to change anything. The activity log merges the firewall's decisions, the content-free requests,
the tools answers used and Privacy Center changes; none of them holds text, addresses or keys.
"""
from __future__ import annotations

from typing import Any

PLATFORM = "windows"

# connector id → the Windows page that manages it (a destinations.json id) and how to turn it off with an existing route
MANAGE: dict[str, dict[str, Any]] = {
    "ai_providers": {"open": "settings", "off": {"method": "PUT", "path": "/privacy/consent", "body": {"cell": "providers.access.online", "value": False},
                                                "label": "Turn off online AI"}},
    "web_search": {"open": "settings", "off": {"method": "PUT", "path": "/realtime/settings", "body": {"enabled": False}, "label": "Turn off live information"}},
    "news_search": {"open": "settings", "off": {"method": "PUT", "path": "/realtime/settings", "body": {"news": False}, "label": "Turn off news search"}},
    "weather": {"open": "settings", "off": {"method": "PUT", "path": "/realtime/settings", "body": {"weather": False}, "label": "Turn off weather"}},
    "currency": {"open": "settings", "off": {"method": "PUT", "path": "/realtime/settings", "body": {"fx": False}, "label": "Turn off exchange rates"}},
    "news_feeds": {"open": "news", "off": None}, "articles": {"open": "news", "off": None},
    "model_discovery": {"open": "models", "off": None}, "model_downloads": {"open": "models", "off": None},
    "study_discover": {"open": "study", "off": None},                                         # 10.4.0-dev.2 (H4)
    "ollama_online": {"open": "models", "off": {"method": "PUT", "path": "/privacy/consent", "body": {"cell": "providers.access.online", "value": False},
                                               "label": "Turn off online AI"}},                 # 10.4.0-dev.2 (H2)
    "app_updates": {"open": "system", "off": None},
    "google_drive": {"open": "system", "off": {"method": "POST", "path": "/datasync/disconnect", "body": {"remove_remote": False, "confirm": True},
                                              "label": "Disconnect Google Drive (access is revoked at Google; your backups there stay)"}},
    "companion": {"open": "system", "off": {"method": "POST", "path": "/companion/disable", "body": None, "label": "Turn off phone companion"}},
}


def _state(cid: str) -> str:
    """on | off | when_used | not_set_up (best effort; a source that can't be read says not_set_up)."""
    try:
        if cid == "ollama_online":                                                              # 10.4.0-dev.2 (H2)
            import consent
            import ollama_location as ol
            known = ol.endpoint_is_local() is False or bool(ol._reported_cloud)
            return ("on" if consent.allows("providers.access.online") else "off") if known else "not_set_up"
        if cid == "ai_providers":
            import consent
            import providers
            keyed = any(p.get("state") not in ("not_configured", "off") for p in providers.all_status().get("providers") or [])
            return "on" if keyed and consent.allows("providers.access.online") else ("off" if keyed else "not_set_up")
        if cid in ("web_search", "news_search", "weather", "currency"):
            import realtime
            s = realtime.settings()
            if not s.get("enabled", True):
                return "off"
            return {"web_search": "on" if s.get("web_search_feature", True) else "off", "news_search": "on" if s.get("news") else "off",
                    "weather": "on" if s.get("weather") else "off", "currency": "on" if s.get("fx") else "off"}[cid]
        if cid == "google_drive":
            import datasync_service as dsync
            st = dsync.status()
            return "on" if st.get("connected") or st.get("account") else "not_set_up"
        if cid == "companion":
            import local_file_service as lfs
            return "on" if (lfs.load_settings().get("companion") or {}).get("enabled") else "off"
        if cid == "app_updates":
            import updates
            return "on" if updates.cfg().get("manifest_url") else "not_set_up"
    except Exception:  # noqa: BLE001
        return "not_set_up"
    return "when_used"


def _last_used() -> dict[str, int]:
    import privacy_firewall as pf
    import tool_log
    out: dict[str, int] = {}
    for row in pf.activity(500) + pf.egress_activity(500):
        if row.get("decision") == "ALLOWED":
            out[row["purpose"]] = max(out.get(row["purpose"], 0), int(row.get("ts") or 0))
    for row in tool_log.recent(500):
        if "web_search" in (row.get("tools") or []):
            out["search"] = max(out.get("search", 0), int(row.get("ts") or 0))
    return out


def status() -> dict[str, Any]:
    import privacy_firewall as pf
    last = _last_used()
    items = []
    for c in pf.connectors():
        if PLATFORM not in c.get("platforms", []):
            continue
        m = MANAGE.get(c["id"], {"open": None, "off": None})
        items.append({**{k: c[k] for k in ("id", "label", "purpose", "hosts", "dynamic", "cells", "risk", "data_out", "disconnect")},
                      "state": _state(c["id"]), "last_used": last.get(c["purpose"]), "open": m["open"], "off": m["off"]})
    return {"platform": PLATFORM, "items": items}


def activity(limit: int = 100) -> list[dict[str, Any]]:
    """Newest first: outbound decisions (AI, search, live information), content-free requests, tools answers used and
    Privacy Center changes. Time, kind and names only."""
    import consent
    import privacy_firewall as pf
    import tool_log
    rows: list[dict[str, Any]] = []
    rows += [{"ts": r.get("ts"), "kind": "outbound", "what": r.get("purpose"), "where": r.get("destination"), "result": r.get("decision")} for r in pf.activity(limit)]
    rows += [{"ts": r.get("ts"), "kind": "outbound", "what": r.get("purpose"), "where": r.get("destination"), "result": r.get("decision")} for r in pf.egress_activity(limit)]
    rows += [{"ts": r.get("ts"), "kind": "tools", "what": ", ".join(r.get("tools") or []), "where": "this computer", "result": "online" if r.get("online") else "local"}
             for r in tool_log.recent(limit)]
    for r in consent.audit_log(limit):
        ts = r.get("t") or r.get("ts")
        rows.append({"ts": int(ts / 1000) if isinstance(ts, (int, float)) and ts > 10**11 else ts, "kind": "privacy",
                     "what": r.get("cell") or r.get("action") or "", "where": "Privacy Center", "result": str(r.get("value", r.get("event", "")))})
    rows = [r for r in rows if isinstance(r.get("ts"), (int, float))]
    return sorted(rows, key=lambda r: r["ts"], reverse=True)[:limit]
