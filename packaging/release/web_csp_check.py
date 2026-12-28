"""10.1 (D1/D2): Content-Security-Policy check in a real browser (headless Chrome), read-only.

1. The Windows app: starts this source tree's backend with THROW-AWAY data on a free port (never the real data folder),
   checks the security headers on the page, a static file and an API answer, then opens every main tab and the settings,
   renders a Mermaid diagram with the vendored library, and fails on any CSP violation or console error.
2. The standalone Web app (--web): served from a temporary copy; the same tabs, a Mermaid diagram, and its <meta> policy.

  backend\\.venv\\Scripts\\python.exe packaging\\release\\web_csp_check.py --web release\\Abhify.AI-<v>\\web\\standalone --out build\\release-checks\\<v>

Exit code 1 on any problem. Writes web_csp_check.json to --out.
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cdplib import Browser  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("--web", required=True, help="the standalone Web folder of a release")
ap.add_argument("--out", required=True)
ap.add_argument("--port", type=int, default=9497)
o = ap.parse_args()
out = Path(o.out); out.mkdir(parents=True, exist_ok=True)

MERMAID = """new Promise((ok) => { const s = document.createElement('script'); s.src = 'vendor/mermaid/mermaid-11.4.1.min.js';
  s.onload = async () => { try { window.mermaid.initialize({ startOnLoad: false, securityLevel: 'strict' });
    const r = await window.mermaid.render('cspcheck', 'graph TD; A[Start] --> B[Done]'); ok(r.svg.includes('<svg')); } catch (e) { ok('error: ' + e.message); } };
  s.onerror = () => ok('load failed'); document.head.appendChild(s); })"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


def walk(b, url):
    """Every main tab and the settings sheet, then a Mermaid diagram. Returns what was visited."""
    b.goto(url, wait=3)
    b.js("sessionStorage.setItem('abhify_intro','1'); localStorage.setItem('abhify_whatsnew_seen','9.0-r2'); 1")
    b.goto(url, wait=4)
    tabs = b.js("[...document.querySelectorAll('.tab[data-tab]')].map(t => t.dataset.tab)") or []
    for t in tabs:
        b.js(f"document.querySelector('.tab[data-tab=\"{t}\"]').click(); 1", wait=1.2)
    b.js("(document.querySelector('#openSettings, [data-open=settings], #settingsBtn') || {click(){}}).click(); 1", wait=1.2)
    mer = b.js(MERMAID, wait=1)
    return {"tabs": tabs, "mermaid": mer}


res = {"windows": {}, "standalone": {}}
prof = tempfile.mkdtemp(prefix="abhify-chrome-csp-")
data = Path(tempfile.mkdtemp(prefix="abhify-csp-data-"))
port = free_port()
env = {**os.environ, "ABHIFY_DATA_DIR": str(data / "AbhifyAI"), "ABHIFY_PORT": str(port), "ABHIFY_NO_BROWSER": "1",
       "PYTHONDONTWRITEBYTECODE": "1", "ABHIFY_DISABLE_WATCHER": "1"}
srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                       cwd=ROOT / "backend", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
tmp = Path(tempfile.mkdtemp(prefix="abhify-csp-web-")) / "web"
shutil.copytree(o.web, tmp)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
b = None
try:
    base = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(base + "/health", timeout=2); break
        except Exception:
            time.sleep(0.5)
    hdr = {}
    for path in ("/", "/app.js", "/health"):
        r = urllib.request.urlopen(base + path, timeout=10)
        hdr[path] = {k: r.headers.get(k) for k in ("Content-Security-Policy", "X-Content-Type-Options", "Referrer-Policy", "X-Frame-Options", "Permissions-Policy")}
    res["windows"]["headers"] = hdr
    res["windows"]["headers_ok"] = all(all(v) and "frame-ancestors 'none'" in v["Content-Security-Policy"] for v in hdr.values())
    b = Browser(prof, port=o.port, size="1366,900")
    res["windows"].update(walk(b, base + "/"))
    res["windows"]["errors"] = b.errors[:30]; b.errors.clear()
    # negative control: a script injected into the page must be refused AND reported, or this check proves nothing
    b.js("const s = document.createElement('script'); s.textContent = 'window.__cspInjected = 1'; document.head.appendChild(s); 1", wait=1.5)
    res["windows"]["detector_works"] = any(e.startswith("CSP") for e in b.errors) and not b.js("Boolean(window.__cspInjected)")
    b.errors.clear()
    idx = (tmp / "index.html").read_text(encoding="utf-8")
    res["standalone"]["meta_csp"] = 'http-equiv="Content-Security-Policy"' in idx and "'wasm-unsafe-eval'" in idx
    res["standalone"].update(walk(b, f"http://127.0.0.1:{httpd.server_address[1]}/"))
    res["standalone"]["platform"] = b.js("document.querySelector('meta[name=abhify-platform]').content")
    res["standalone"]["errors"] = b.errors[:30]
finally:
    if b:
        b.close()
    srv.terminate()
    try:
        srv.wait(15)
    except Exception:
        srv.kill()
    httpd.shutdown(); httpd.server_close()
    shutil.rmtree(prof, ignore_errors=True); shutil.rmtree(tmp.parent, ignore_errors=True); shutil.rmtree(data, ignore_errors=True)

w, s = res["windows"], res["standalone"]
res["ok"] = (w.get("headers_ok") and w.get("detector_works") and w.get("tabs") and w.get("mermaid") is True and not w.get("errors")
             and s.get("meta_csp") and s.get("tabs") and s.get("mermaid") is True and not s.get("errors") and s.get("platform") == "web")
(out / "web_csp_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
sys.exit(0 if res["ok"] else 1)
