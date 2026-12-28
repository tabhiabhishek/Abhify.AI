"""10.0 dev.4 (approved plan 2.5, D8): Integrations on Windows (every connection, its state, what leaves the computer and the
existing route that turns it off; an activity log without content) and the Related panel's link list (Node)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app)


def test_every_windows_connection_is_listed_with_how_to_turn_it_off(migrated):
    import main
    import privacy_firewall as pf
    import tool_log
    c = _client()
    items = c.get("/integrations").json()["items"]
    ids = [i["id"] for i in items]
    want = [x["id"] for x in pf.connectors() if "windows" in x["platforms"]]
    assert ids == want and "abhify_server" not in ids                                       # Windows connections only
    paths = {getattr(r, "path", "") for r in main.app.routes}
    for i in items:
        assert i["state"] in ("on", "off", "when_used", "not_set_up") and i["data_out"] and i["disconnect"]
        if i["off"]:
            assert i["off"]["path"] in paths, i["id"]                                         # turning off uses an existing route
        if i["risk"] in ("online", "sync"):
            assert i["open"] or i["off"], i["id"]
    tool_log.record(["web_search"])
    pf.record_egress("feeds", "feeds.bbci.co.uk", True)
    rows = c.get("/integrations/activity").json()["items"]
    assert {r["kind"] for r in rows} >= {"tools", "outbound"} and all(set(r) == {"ts", "kind", "what", "where", "result"} for r in rows)


def test_turning_off_online_ai_from_integrations(migrated):
    c = _client()
    ai = next(i for i in c.get("/integrations").json()["items"] if i["id"] == "ai_providers")
    r = c.request(ai["off"]["method"], ai["off"]["path"], json=ai["off"]["body"])
    assert r.status_code == 200
    import consent
    assert consent.allows("providers.access.online") is False


def test_pages_render_in_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    mods = {k: (ROOT / "frontend" / f).resolve().as_uri() for k, f in (("i", "integrations-ui.js"), ("r", "related-ui.js"))}
    script = f"""globalThis.PLATFORM = 'desktop'; globalThis.esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}})[c]);
const i = await import({json.dumps(mods['i'])}); const r = await import({json.dumps(mods['r'])});
const card = i.cardHtml({{ id: 'google_drive', label: 'Google Drive', state: 'on', risk: 'sync', data_out: 'encrypted backups', hosts: ['www.googleapis.com'], dynamic: null,
  cells: ['backup.cloud.online'], disconnect: 'Disconnect', last_used: null, open: 'system', off: {{ label: 'Disconnect Google Drive' }} }});
const res = {{ links: [{{ a: 'project:p', b: 'conversation:1', kind: 'suggested', score: 0.4 }}, {{ a: 'document:d', b: 'project:p', kind: 'recorded', score: 1 }},
  {{ a: 'x', b: 'y', kind: 'recorded' }}], items: {{ 'conversation:1': {{ kind: 'conversation', title: 'RAG chat', ref: 1 }}, 'document:d': {{ kind: 'document', title: 'notes.pdf', ref: 'notes.pdf' }} }} }};
console.log(JSON.stringify({{ card, rel: r.relatedItems(res, 'project:p'), html: r.relatedHtml([]), act: i.activityHtml([]) }}));"""
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    o = json.loads(out.stdout)
    assert "Disconnect Google Drive" in o["card"] and "encrypted backups" in o["card"] and "Syncs your data" in o["card"]
    assert [x["id"] for x in o["rel"]] == ["document:d", "conversation:1"] and o["rel"][0]["why"] == "recorded link"   # recorded first
    assert "Nothing related" in o["html"] and "Nothing recorded" in o["act"]
