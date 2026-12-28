"""Responsive layout and console check for a Web build (read-only: the folder is served from a temporary copy).

Opens every main tab at phone, tablet and desktop widths, records horizontal overflow and console errors, and saves one
screenshot per width and tab.

  backend\\.venv\\Scripts\\python.exe packaging\\release\\web_layout_check.py --web release\\Abhify.AI-9.2.0-dev.6\\web\\standalone --out build\\release-checks\\9.2.0-dev.6

Exit code 1 on any overflow or console error. Writes web_layout_check.json and web_<width>_<tab>.png to --out.
"""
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
ap.add_argument("--port", type=int, default=9495)
o = ap.parse_args()
out = Path(o.out); out.mkdir(parents=True, exist_ok=True)
tmp = Path(tempfile.mkdtemp(prefix="abhify-weblayout-")) / "web"
shutil.copytree(o.web, tmp)
idx = (tmp / "index.html").read_text(encoding="utf-8")
(tmp / "index.html").write_text(idx.replace('<meta name="abhify-platform" content="desktop">', '<meta name="abhify-platform" content="web">'), encoding="utf-8")


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{httpd.server_address[1]}/"
WIDTHS = [(360, 780, True), (390, 844, True), (768, 1024, True), (1024, 768, False), (1366, 900, False), (1920, 1080, False)]
prof = tempfile.mkdtemp(prefix="abhify-chrome-")
b = Browser(prof, port=o.port, size="1366,900")
res = {"widths": {}}
try:
    for w, h, mobile in WIDTHS:
        b.cdp("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)
        b.goto(U, wait=3)
        b.js("sessionStorage.setItem('abhify_intro','1'); localStorage.setItem('abhify_whatsnew_seen','9.0-r2'); 1")
        b.goto(U, wait=3)
        tabs = b.js("[...document.querySelectorAll('.tab[data-tab]')].map(t => t.dataset.tab)") or []
        row = {}
        for t in tabs:
            b.js(f"document.querySelector('.tab[data-tab=\"{t}\"]').click(); 1", wait=1)
            row[t] = b.js("document.documentElement.scrollWidth - innerWidth")
            b.shot(str(out / f"web_{w}_{t}.png"))
        res["widths"][str(w)] = row
    res["errors"] = b.errors[:20]
    res["console_warnings"] = [c for c in b.console if c.startswith("warn")][:20]
finally:
    b.close(); shutil.rmtree(prof, ignore_errors=True); httpd.shutdown(); httpd.server_close(); shutil.rmtree(tmp.parent, ignore_errors=True)
res["ok"] = bool(res["widths"]) and all(v == 0 for row in res["widths"].values() for v in row.values()) and all(res["widths"].values()) and not res["errors"]
(out / "web_layout_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
sys.exit(0 if res["ok"] else 1)
