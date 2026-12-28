"""Web update and offline check for a standalone Web build (read-only for the release folders: both are copied first).

An installed copy of the PREVIOUS build updates to the NEW build at the same address. Checks:
  - the old cache is dropped and only the new one (CACHE_VERSION + SHELL_REV from the new sw.js) is left;
  - the new index.html, app.js and styles.css are what the browser gets (byte-identical to the new folder);
  - the app opens OFFLINE from the cache (the test server's socket is closed, so a request fails at once instead of hanging);
  - no horizontal overflow at phone width (390 px), online and offline, on the Chat, News and More tabs;
  - the page contacts no other host (platform independence) and logs no errors.

  backend\\.venv\\Scripts\\python.exe packaging\\release\\web_update_check.py ^
      --old release\\Abhify.AI-9.2.0-dev.5\\web\\standalone --new release\\Abhify.AI-9.2.0-dev.6\\web\\standalone --out build\\release-checks\\9.2.0-dev.6

Needs Google Chrome (set CHROME= for another path) and the websocket-client package (already in backend\\.venv). Takes ~30 s.
Writes web_update_check.json and web_offline_390.png to --out. Exit code 1 when a check fails.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cdplib import Browser  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--old", required=True)
ap.add_argument("--new", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--port", type=int, default=9494, help="Chrome DevTools port")
o = ap.parse_args()
out = Path(o.out); out.mkdir(parents=True, exist_ok=True)

tmp = Path(tempfile.mkdtemp(prefix="abhify-webcheck-"))
old, new = tmp / "old", tmp / "new"
shutil.copytree(o.old, old); shutil.copytree(o.new, new)
for d in (old, new):                                   # the standalone build already says "web"; a desktop frontend copy is switched
    idx = (d / "index.html").read_text(encoding="utf-8")
    (d / "index.html").write_text(idx.replace('<meta name="abhify-platform" content="desktop">', '<meta name="abhify-platform" content="web">'), encoding="utf-8")
sw = (new / "sw.js").read_text(encoding="utf-8")
CACHE = re.search(r"const CACHE_VERSION = '([^']+)'", sw).group(1) + "+" + re.search(r"const SHELL_REV = '([^']+)'", sw).group(1)
digest = {f: hashlib.sha256((new / f).read_bytes()).hexdigest() for f in ("index.html", "app.js", "styles.css")}

SERVE = {"dir": str(old)}


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=SERVE["dir"], **k)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
port = httpd.server_address[1]
U = f"http://127.0.0.1:{port}/"
prof = tempfile.mkdtemp(prefix="abhify-chrome-")
b = Browser(prof, port=o.port, size="390,844")
res = {"expected_cache": CACHE}
CACHES = "caches.keys()"
SHA = "(t => crypto.subtle.digest('SHA-256', new TextEncoder().encode(t)).then(h => [...new Uint8Array(h)].map(x => x.toString(16).padStart(2, '0')).join('')))"
server_up = True
try:
    b.cdp("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
    b.goto(U, wait=4)
    b.js("sessionStorage.setItem('abhify_intro','1'); localStorage.setItem('abhify_whatsnew_seen','9.0-r2'); 1")
    b.wait_for("navigator.serviceWorker.ready.then(r => !!r.active)", 40)   # the first load is never controlled: wait for an active worker, then reload
    b.goto(U, wait=3)
    b.wait_for(f"{CACHES}.then(k => k.length > 0)", 30)
    res["installed_old_caches"] = b.js(CACHES)

    SERVE["dir"] = str(new)                                                   # the new build is published at the same address
    b.js("navigator.serviceWorker.getRegistration().then(r => r && r.update()).then(() => 1)", wait=2)
    b.wait_for(f"{CACHES}.then(k => k.includes('{CACHE}') && !k.some(x => x.startsWith('abhify-v') && x !== '{CACHE}'))", 60)
    b.goto(U, wait=4)
    res["after_update_caches"] = b.js(CACHES)
    for f in digest:
        res[f"served_new_{f}"] = b.js(f"fetch('{f}').then(r => r.text()).then({SHA})") == digest[f]
    res["overflow_online"] = b.js("document.documentElement.scrollWidth - innerWidth")

    b.cdp("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=-1, uploadThroughput=-1)
    httpd.shutdown(); httpd.server_close(); server_up = False                # the site is gone: refused at once (no 5-minute hang)
    b.goto(U, wait=5)
    res["offline_opens"] = b.js("!!document.getElementById('chatText') && !!document.querySelector('.tabs')")
    res["offline_platform"] = b.js("document.querySelector('meta[name=abhify-platform]').content")
    res["offline_overflow"] = b.js("document.documentElement.scrollWidth - innerWidth")
    for tab in ("chat", "news", "more"):
        b.js(f"document.querySelector('.tab[data-tab=\"{tab}\"]').click(); 1", wait=1)
        res[f"offline_{tab}_overflow"] = b.js("document.documentElement.scrollWidth - innerWidth")
    b.shot(str(out / "web_offline_390.png"))
    hosts = sorted({urlparse(u).netloc for u in b.requests if u.startswith("http")})
    res["hosts_contacted"] = hosts
    res["only_own_host"] = hosts == [f"127.0.0.1:{port}"]
    res["errors"] = [e for e in b.errors if "ERR_INTERNET_DISCONNECTED" not in e][:10]
finally:
    b.close(); shutil.rmtree(prof, ignore_errors=True)
    if server_up:
        httpd.shutdown(); httpd.server_close()
    shutil.rmtree(tmp, ignore_errors=True)

ok = (res.get("after_update_caches") is not None and CACHE in res["after_update_caches"]
      and not any(c.startswith("abhify-v") and c != CACHE for c in res["after_update_caches"])
      and all(res.get(f"served_new_{f}") for f in digest) and res.get("offline_opens") and res.get("offline_platform") == "web"
      and all(res.get(k) == 0 for k in ("overflow_online", "offline_overflow", "offline_chat_overflow", "offline_news_overflow", "offline_more_overflow"))
      and res.get("only_own_host") and not res.get("errors"))
res["ok"] = bool(ok)
(out / "web_update_check.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(res, indent=1, ensure_ascii=False))
sys.exit(0 if ok else 1)
