"""10.5: the Study Custom tab's "Make a course from my notes" form in a Web build, in headless Chrome (read-only: the
folder is served from a temporary copy, with a throw-away browser profile; no AI is used and nothing is downloaded).
At a phone and a desktop width it checks:
- the form is there (folded), with a text box, a file picker for .txt/.md and the "never sent online" note;
- reading a synthetic .txt file fills the box with its text (the text is shown before it is used);
- notes that are too short are refused before any AI is asked, and the typed text is kept;
- no horizontal overflow, no console errors, one host.

Usage: python web_study_notes_check.py --web <web/standalone> --out build/release-checks/<version>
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
ap.add_argument("--port", type=int, default=9393)
o = ap.parse_args()
out = Path(o.out); out.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp(prefix="abhify-web-notes-")) / "site"
shutil.copytree(o.web, tmp)
notes = tmp.parent / "kafka-notes.txt"
notes.write_text("Kafka basics: topics, partitions and offsets.\nConsumer groups and rebalancing.\nProducers, acks and retries.\n"
                 "Exactly-once delivery and transactions.\n", encoding="utf-8")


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
        b.js("sessionStorage.setItem('abhify_intro','1'); localStorage.setItem('abhify_whatsnew_seen','9.0-r2'); 1")
        b.goto(U, wait=3)
        row = {}
        b.js("switchTab('study'); 1", wait=1)
        b.js("document.querySelector('#tab-study [data-sv=custom]').click(); 1", wait=0)
        row["form"] = bool(b.wait_for("document.querySelector('#s-notes-form #s-notes-text') && document.querySelector('#s-notes-file')", timeout=20))
        row["folded"] = b.js("document.querySelector('details.s-notes')?.open === false")
        row["accept"] = b.js("document.querySelector('#s-notes-file')?.accept || ''")
        row["note"] = b.js("(document.querySelector('#s-notes-form p.muted')?.textContent || '').trim()")
        b.js("document.querySelector('details.s-notes').open = true; 1", wait=0.5)
        doc = b.cdp("DOM.getDocument")
        node = b.cdp("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#s-notes-file")["nodeId"]
        b.cdp("DOM.setFileInputFiles", nodeId=node, files=[str(notes)])
        row["file_read"] = bool(b.wait_for("document.querySelector('#s-notes-text').value.startsWith('Kafka basics')", timeout=10))
        row["overflow_form"] = b.js(OVER)
        b.shot(str(out / f"web_study_notes_{w}_form.png"))
        b.js("const t = document.querySelector('#s-notes-text'); t.value = 'Too short'; t.dispatchEvent(new Event('input', { bubbles: true })); "
             "document.querySelector('#s-notes-form').requestSubmit(); 1", wait=0)
        row["short_refused"] = bool(b.wait_for("[...document.querySelectorAll('.toast, #toast, [role=status]')].some((x) => /80 characters/.test(x.textContent))", timeout=10))
        row["text_kept"] = bool(b.wait_for("document.querySelector('#s-notes-text')?.value === 'Too short'", timeout=10))
        row["overflow_after"] = b.js(OVER)
        b.shot(str(out / f"web_study_notes_{w}_short.png"))
        res["widths"][str(w)] = row
    res["errors"] = b.errors[:20]
    res["hosts"] = sorted({r.split('/')[2] for r in b.requests if r.startswith("http")})
finally:
    b.close(); shutil.rmtree(prof, ignore_errors=True); httpd.shutdown(); httpd.server_close(); shutil.rmtree(tmp.parent, ignore_errors=True)
rows = res["widths"].values()
res["ok"] = bool(rows) and not res["errors"] and all(
    r["form"] and r["folded"] and r["accept"] == ".txt,.md,.markdown" and "never sent online" in r["note"] and r["file_read"]
    and r["short_refused"] and r["text_kept"] and r["overflow_form"] == 0 and r["overflow_after"] == 0 for r in rows) and len(res["hosts"]) == 1
(out / "web_study_notes_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
sys.exit(0 if res["ok"] else 1)
