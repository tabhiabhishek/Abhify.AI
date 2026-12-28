"""9.7: the Agents page of a Web build in headless Chrome (read-only: the folder is served from a temporary copy, with a
throw-away browser profile). At a phone and a desktop width it opens Agents, checks every view renders without overflow or
errors, that the Web lists its six agents (Documents marked as on the other apps), makes a plan WITHOUT the AI (the browser
has no model here; nothing runs, nothing is downloaded) and sees it under Active with Start, and checks that a chat message
asking for an agent shows the "Plan this with an agent?" card (its buttons are not pressed).

Usage: python web_agents_check.py --web <web/standalone> --out build/release-checks/<version>
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cdplib import Browser  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--web", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--port", type=int, default=9386)
o = ap.parse_args()
out = Path(o.out); out.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp(prefix="abhify-web-agents-")) / "site"
shutil.copytree(o.web, tmp)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{httpd.server_address[1]}/"
prof = tempfile.mkdtemp(prefix="abhify-chrome-")
b = Browser(prof, port=o.port, size="1366,900")
res = {"widths": {}}
OVER = "document.documentElement.scrollWidth - innerWidth"
try:
    for w, h, mobile in [(390, 844, True), (1366, 900, False)]:
        b.cdp("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)
        b.goto(U, wait=3)
        b.js("sessionStorage.setItem('abhify_intro','1'); localStorage.setItem('abhify_whatsnew_seen','9.0-r2'); localStorage.removeItem('abhify.workflows.v1'); 1")
        b.goto(U, wait=3)
        row = {}
        b.js("openWorkspace(); 1", wait=0)
        row["opened"] = bool(b.wait_for("document.querySelector('#wfNew')", timeout=20))
        row["agents"] = b.js("document.querySelectorAll('#workspaceBody .wf-agent').length")
        row["documents_elsewhere"] = b.js("document.querySelector('#workspaceBody').textContent.includes('Documents') && !!document.querySelector('#wfAgent option[value=documents]') === false")
        row["overflow"] = {"agents": b.js(OVER)}
        b.shot(str(out / f"web_agents_{w}_agents.png"))
        for t in ("active", "approvals", "history", "reports"):
            b.js(f"document.querySelector('#workspaceTabs [data-tab={t}]').click(); 1", wait=1)
            row["overflow"][t] = b.js(OVER)
            b.shot(str(out / f"web_agents_{w}_{t}.png"))
        b.js("document.querySelector('#workspaceTabs [data-tab=agents]').click(); 1", wait=1)
        b.js("document.querySelector('#wfReq').value = 'Explain what recursion is'; document.querySelector('#wfAgent').value = 'learning'; "
             "document.querySelector('#wfAi').checked = false; document.querySelector('#wfNew button[type=submit]').click(); 1", wait=0)
        row["planned"] = bool(b.wait_for("[...document.querySelectorAll('#workspaceBody button[data-act=start]')].length > 0", timeout=20))
        row["plan_steps"] = b.js("document.querySelectorAll('#workspaceBody .wf-step').length")
        row["overflow"]["plan"] = b.js(OVER)
        b.shot(str(out / f"web_agents_{w}_plan.png"))
        row["nothing_ran"] = b.js("JSON.parse(localStorage.getItem('abhify.workflows.v1')).workflows.every((x) => x.status === 'planned')")
        b.js("closeSheet('workspaceSheet'); switchTab('chat'); sendChat('Ask the research agent to compare local LLMs'); 1", wait=0)
        row["chat_offer"] = bool(b.wait_for("[...document.querySelectorAll('#chatLog .action-card')].some((c) => c.textContent.includes('Plan this with an agent?'))", timeout=20))
        b.shot(str(out / f"web_agents_{w}_chat_offer.png"))
        res["widths"][str(w)] = row
    res["errors"] = b.errors[:20]
    res["hosts"] = sorted({r.split('/')[2] for r in b.requests if r.startswith("http")})
finally:
    b.close(); shutil.rmtree(prof, ignore_errors=True); httpd.shutdown(); httpd.server_close(); shutil.rmtree(tmp.parent, ignore_errors=True)
rows = res["widths"].values()
res["ok"] = bool(rows) and not res["errors"] and all(
    r["opened"] and r["agents"] == 6 and r["documents_elsewhere"] and r["planned"] and r["plan_steps"] > 0 and r["nothing_ran"]
    and r["chat_offer"] and all(v == 0 for v in r["overflow"].values()) for r in rows) and len(res["hosts"]) == 1
(out / "web_agents_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
sys.exit(0 if res["ok"] else 1)
