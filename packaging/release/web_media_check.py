"""9.9: the Multimodal 2.0 screens of a Web build in headless Chrome (read-only: the folder is served from a temporary
copy, with a throw-away browser profile; the transcript and table are synthetic and live only in that profile).
At a phone and a desktop width, without the AI (nothing is downloaded):
- Transcripts: the "Keep transcripts?" card while undecided; after Allow, an .srt file added through the file input is
  listed and opens with its sections, and search finds the line with its time;
- search (behind "Search my transcripts"): the search box's local results include that line, cited with its time;
- Chart this: a pasted table becomes a bar chart (SVG with a summary), then a pie with a legend;
- Settings → Voice: the "Language you speak" choice.
No horizontal overflow, no console errors, one host.

Usage: python web_media_check.py --web <web/standalone or frontend> --out build/release-checks/<version>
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
ap.add_argument("--port", type=int, default=9389)
o = ap.parse_args()
out = Path(o.out); out.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp(prefix="abhify-web-media-")) / "site"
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
SRT = "1\\n00:00:01,000 --> 00:00:04,000\\nRetrieval augmented generation finds passages\\n\\n2\\n00:00:50,000 --> 00:01:02,000\\nand ranks them by similarity\\n\\n3\\n00:01:30,000 --> 00:01:34,000\\nCooking pasta needs salted water\\n"
ADD = ("(() => { const i = document.querySelector('#trFile'); const dt = new DataTransfer(); dt.items.add(new File([\"" + SRT + "\"], 'talk.srt', { type: 'text/plain' }));"
       " i.files = dt.files; i.dispatchEvent(new Event('change', { bubbles: true })); return 1; })()")
try:
    for w, h, mobile in [(390, 844, True), (1366, 900, False)]:
        b.cdp("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)
        b.goto(U, wait=3)
        b.js("sessionStorage.setItem('abhify_intro','1'); localStorage.setItem('abhify_whatsnew_seen','9.0-r2'); localStorage.removeItem('abhify.transcripts.v1'); 1")
        b.goto(U, wait=3)
        b.js("import('./consent.js').then((m) => { m.reset(); return 1; })", wait=1)       # each width starts undecided (the last one allowed)
        row = {"overflow": {}}
        b.js("openTranscripts(); 1", wait=0)
        row["perm_card"] = bool(b.wait_for("document.querySelector('#trPerm [data-tr=allow]')", timeout=20))
        b.js("document.querySelector('#trPerm [data-tr=allow]').click(); 1", wait=1)
        b.js(ADD, wait=0)
        row["listed"] = bool(b.wait_for("document.querySelector('#trList [data-tid]')", timeout=15))
        row["opened"] = bool(b.wait_for("document.querySelector('#trView .tr-lines p')", timeout=15))
        row["sections"] = b.js("[...document.querySelectorAll('#trView [data-tr=jump]')].map((x) => x.textContent.trim())")
        b.js("const q = document.querySelector('#trQ'); q.value = 'salted water'; q.dispatchEvent(new Event('input', { bubbles: true })); 1", wait=1)
        row["search_hit"] = b.js("(document.querySelector('#trHits [data-tr=jump]')?.textContent || '').trim()")
        row["overflow"]["transcripts"] = b.js(OVER)
        b.shot(str(out / f"web_media_{w}_transcripts.png"))
        b.js("closeSheet('transcriptsSheet'); import('./consent.js').then((m) => { m.setGrant('search.semantic.local', true); m.setGrant('search.transcripts.local', true); }); 1", wait=1)
        b.js("window.__hits = null; localPersonalSearch('salted water').then((r) => { window.__hits = r; }); 1", wait=0)
        b.wait_for("window.__hits !== null", timeout=15)
        row["palette_hit"] = b.js("((window.__hits || []).find((x) => x.kind === 'transcript') || {}).title || null")
        b.js("openChart({ text: 'Region,Target,Actual\\nNorth,40,38\\nSouth,55,61\\nEast,30,12', name: 'Targets' }); 1", wait=0)
        row["bar"] = bool(b.wait_for("document.querySelectorAll('#chartOut svg rect.cbar').length === 6", timeout=15))
        row["bar_height"] = b.js("Math.max(...[...document.querySelectorAll('#chartOut svg rect.cbar')].map((r) => r.getBoundingClientRect().height))")
        row["summary"] = b.js("(document.querySelector('#chartOut svg')?.getAttribute('aria-label') || '')")
        row["overflow"]["chart_bar"] = b.js(OVER)
        b.shot(str(out / f"web_media_{w}_chart_bar.png"))
        b.js("document.querySelector('#chartPaste').value = 'Item,Amount\\nRent,12000\\nFood,6000\\nTravel,3000'; document.querySelector('#chartUse').click();"
             " document.querySelector('#chartKinds [data-kind=pie]').click(); 1", wait=1)
        row["pie"] = b.js("document.querySelectorAll('#chartOut svg path.slice').length")
        row["pie_legend"] = b.js("[...document.querySelectorAll('#chartOut .chart-legend li')].map((x) => x.textContent.trim())")
        row["overflow"]["chart_pie"] = b.js(OVER)
        b.shot(str(out / f"web_media_{w}_chart_pie.png"))
        b.js("closeSheet('chartSheet'); 1", wait=1)
        row["speech_lang"] = b.js("[...document.querySelectorAll('#setSpeechLang option')].map((x) => x.value)")
        res["widths"][str(w)] = row
    res["errors"] = b.errors[:20]
    res["hosts"] = sorted({r.split('/')[2] for r in b.requests if r.startswith("http")})
finally:
    b.close(); shutil.rmtree(prof, ignore_errors=True); httpd.shutdown(); httpd.server_close(); shutil.rmtree(tmp.parent, ignore_errors=True)
rows = res["widths"].values()
res["ok"] = bool(rows) and not res["errors"] and all(
    r["perm_card"] and r["listed"] and r["opened"] and len(r["sections"]) >= 2 and r["search_hit"].startswith("01:30")
    and r["palette_hit"] == "talk, 01:30" and r["bar"] and r["bar_height"] > 20 and r["summary"].startswith("Bar chart")
    and r["pie"] == 3 and len(r["pie_legend"]) == 3 and r["speech_lang"] == ["auto", "en", "hi", "hinglish"] and all(v == 0 for v in r["overflow"].values())
    for r in rows) and len(res["hosts"]) == 1
(out / "web_media_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
sys.exit(0 if res["ok"] else 1)
