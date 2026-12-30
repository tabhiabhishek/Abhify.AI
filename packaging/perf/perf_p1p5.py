"""10.2.0-dev.2 measurements for P1-P4 (and the Performance Center's own cost), on THROW-AWAY data only.

Runs the same scenarios against any source copy (--src), so before (10.2.0-dev.1) and after (dev.2) are comparable:

  Windows (backend from --src, temp data folder, 300 chats):
    startup        requests made while the app starts, and how many were repeats
    idle_home      IDLE seconds on Home: requests by path, Home nodes rebuilt, backend CPU seconds, page main-thread busy time
    wake_on        the same idle time with the page told the wake word is on (the page's copy of the status is changed in
                   the browser; the backend keeps it off, so no microphone is used): /voice/wake requests
    study_return   leave Study for Home and come back, 5 times: requests and placeholder flashes per return, time until done
    study_rapid    10 quick switches Study <-> Home: Study requests in all
    diag           /preferences response time while /system/diagnostics(?fresh=1) runs, and diagnostics durations
    perf_center    (after only) opening the Performance Center: time until drawn
  Web (temp copy of --src/frontend, platform web): startup requests, idle_home, study_return, perf_center.

  backend\\.venv\\Scripts\\python.exe packaging\\perf\\perf_p1p5.py --src <copy> --label <name> --out build\\perf
The real data folder is never opened.
"""
from __future__ import annotations

import argparse
import collections
import json
import shutil
import statistics
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import perf_navigation as pn  # noqa: E402

EXTRA = r"""
(() => {
  window.__added = {}; window.__skel = 0;
  const mo = new MutationObserver((ms) => {
    for (const m of ms) {
      const p = m.target.closest && m.target.closest('.panel'); const k = p ? p.id : 'other';
      let n = 0; m.addedNodes.forEach((x) => { n += 1 + (x.querySelectorAll ? x.querySelectorAll('*').length : 0);
        if (x.classList && x.classList.contains('skeleton')) window.__skel++; else if (x.querySelectorAll) window.__skel += x.querySelectorAll('.skeleton').length; });
      window.__added[k] = (window.__added[k] || 0) + n;
    }
  });
  const go = () => mo.observe(document.body, { subtree: true, childList: true });
  if (document.body) go(); else document.addEventListener('DOMContentLoaded', go);
  // wake_on: the page's copy of the wake status says "on" (the backend's stays off: no microphone)
  const f = window.fetch;
  window.fetch = (...a) => {
    const u = String(a[0] && a[0].url || a[0]);
    if (window.__fakeWakeOn && u.includes('/voice/wake?')) return f(...a).then((r) => r.clone().json().then((j) => {
      j.settings = { ...(j.settings || {}), enabled: true }; return new Response(JSON.stringify(j), { status: 200, headers: { 'Content-Type': 'application/json' } }); }));
    return f(...a);
  };
})();
"""


def norm(u: str) -> str:
    return u.split('?')[0]


class Run:
    def __init__(self, url, port):
        from cdplib import Browser
        self.prof = tempfile.mkdtemp(prefix="abhify-p1p5-")
        self.b = Browser(self.prof, port=port, size="1366,900")
        b = self.b
        b.cdp("Page.addScriptToEvaluateOnNewDocument", source=EXTRA)       # before the probe: the probe's counter wraps this fetch
        b.cdp("Page.addScriptToEvaluateOnNewDocument", source=pn.PROBE)
        b.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "no-preference"}])
        b.cdp("Performance.enable")
        b.goto(url, wait=1)
        b.wait_for("document.readyState === 'complete' && typeof WHATS_NEW === 'object' && typeof store === 'object'", timeout=60, every=0.2)
        b.js("sessionStorage.setItem('abhify_intro','1'); store.set(WHATS_NEW.key, WHATS_NEW.rev); 1")
        b.goto(url, wait=0.2)
        b.js("window.__quiet = 0; setInterval(() => { window.__quiet = window.__pending === 0 ? window.__quiet + 100 : 0; }, 100); 1", wait=0)
        b.wait_for("document.querySelector('.tab[data-tab=\"home\"]') && window.__started > 0 && window.__quiet >= 1500", timeout=90, every=0.1)

    def done(self):
        return json.loads(self.b.js("JSON.stringify(window.__done)", wait=0))

    def task_s(self):
        m = {x["name"]: x["value"] for x in self.b.cdp("Performance.getMetrics")["metrics"]}
        return m.get("TaskDuration", 0.0)

    def close(self):
        self.b.close(); shutil.rmtree(self.prof, ignore_errors=True)


def startup(r: Run):
    d = r.done()
    c = collections.Counter(norm(p) for p, _, _ in d)
    return {"requests": len(d), "different": len(c), "repeats": sum(v - 1 for v in c.values()), "by_path": dict(c)}


def idle(r: Run, seconds: int, proc=None, fake_wake=False):
    b = r.b
    b.js("window.__switch('home')", wait=0.15)
    b.js(f"window.__fakeWakeOn = {str(fake_wake).lower()}; 1", wait=0)
    if fake_wake:                                                    # the page picks the "on" status up on its next tick
        b.js("typeof wakeLoop === 'function' && wakeLoop(); 1", wait=0); time.sleep(16)
    n0 = b.js("window.__done.length", wait=0); b.js("window.__added = {}; 1", wait=0)
    t0, cpu0 = r.task_s(), (cpu(proc) if proc else None)
    time.sleep(seconds)
    d = json.loads(b.js(f"JSON.stringify(window.__done.slice({n0}))", wait=0))
    out = {"seconds": seconds, "requests": len(d), "by_path": dict(collections.Counter(norm(p) for p, _, _ in d)),
           "home_nodes_rebuilt": json.loads(b.js("JSON.stringify(window.__added)", wait=0)).get("tab-home", 0),
           "page_busy_s": round(r.task_s() - t0, 3)}
    if proc:
        out["backend_cpu_s"] = round(cpu(proc) - cpu0, 3)
    b.js("window.__fakeWakeOn = false; 1", wait=0)
    return out


def cpu(proc) -> float:
    """CPU seconds of the server and its children (on Windows the venv's python.exe is a launcher; the server is its child)."""
    total = 0.0
    for p in [proc] + proc.children(recursive=True):
        try:
            c = p.cpu_times(); total += c.user + c.system
        except Exception:
            pass
    return total


def study_return(r: Run, times=5):
    b = r.b
    b.js("window.__switch('study')", wait=0.15); time.sleep(1)
    rows = []
    for _ in range(times):
        b.js("window.__switch('home')", wait=0.15)
        time.sleep(4)                                                 # past the 3 s minimum gap, inside the 60 s freshness
        n0 = b.js("window.__done.length", wait=0); b.js("window.__skel = 0; window.__added = {}; 1", wait=0)
        s = b.js("window.__switch('study')", wait=0.15)
        d = json.loads(b.js(f"JSON.stringify(window.__done.slice({n0}))", wait=0))
        rows.append({"requests": len(d), "paths": [norm(p) for p, _, _ in d], "placeholders": b.js("window.__skel", wait=0),
                     "nodes_added": json.loads(b.js("JSON.stringify(window.__added)", wait=0)).get("tab-study", 0),
                     "settle_ms": s.get("settle_ms"), "ready_ms": s.get("ready_ms")})
    med = lambda k: statistics.median(x[k] for x in rows)  # noqa: E731
    return {"returns": times, "requests_per_return": med("requests"), "placeholders_per_return": med("placeholders"),
            "nodes_added_per_return": med("nodes_added"), "settle_ms": med("settle_ms"), "ready_ms": med("ready_ms"), "rows": rows}


def study_rapid(r: Run, switches=10):
    b = r.b
    b.js("window.__switch('home')", wait=0.15); time.sleep(0.5)
    n0 = b.js("window.__done.length", wait=0)
    for i in range(switches):
        b.js(f"document.querySelector('.tab[data-tab=\"{'study' if i % 2 == 0 else 'home'}\"]').click(); 1", wait=0.2)
    time.sleep(2)
    d = json.loads(b.js(f"JSON.stringify(window.__done.slice({n0}))", wait=0))
    return {"switches": switches, "study_requests": sum(1 for p, _, _ in d if p.startswith('/learn')), "all_requests": len(d)}


def diag(url):
    base = url.rstrip('/')

    def get(p):
        t = time.perf_counter(); urllib.request.urlopen(base + p, timeout=60).read(); return (time.perf_counter() - t) * 1000
    rows = []
    for i in range(5):
        res = {}
        th = threading.Thread(target=lambda: res.__setitem__("diag", get("/system/diagnostics?fresh=1" if i == 0 else "/system/diagnostics")))
        th.start(); time.sleep(0.01)
        pref = get("/preferences"); th.join()
        rows.append({"diag_ms": round(res["diag"]), "preferences_during_ms": round(pref)})
        time.sleep(0.3)
    alone = statistics.median([get("/preferences") for _ in range(5)])
    rec = [get("/setup/recommendation") for _ in range(3)]
    return {"rows": rows, "preferences_alone_ms": round(alone), "diag_first_ms": rows[0]["diag_ms"],
            "diag_repeat_ms": round(statistics.median(x["diag_ms"] for x in rows[1:])),
            "preferences_during_ms": round(statistics.median(x["preferences_during_ms"] for x in rows)),
            "recommendation_ms": [round(x) for x in rec]}


def perf_center(r: Run):
    b = r.b
    if not b.js("typeof openPerf === 'function' && Boolean(document.getElementById('perfApp'))", wait=0):
        return None
    t = b.js("(async () => { const t0 = performance.now(); await openPerf(); await new Promise((r) => setTimeout(r, 50)); "
             "return Math.round(performance.now() - t0); })()", wait=0.5)
    shown = b.js("[...document.querySelectorAll('#perfApp .perf-tile')].length", wait=0)
    b.js("document.getElementById('perfClose')?.click(); closeSheet?.('perfSheet'); 1", wait=0.2)
    return {"open_ms": t, "app_tiles": shown}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True); ap.add_argument("--label", required=True)
    ap.add_argument("--out", default=str(HERE.parents[1] / "build" / "perf")); ap.add_argument("--idle", type=int, default=75)
    ap.add_argument("--only", choices=["windows", "web"], default=None)
    ap.add_argument("--idle-only", action="store_true", help="Windows: start-up and idle Home only (repeat runs)")
    a = ap.parse_args()
    import psutil
    src, out = Path(a.src).resolve(), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    res = {"label": a.label, "src": str(src), "date": time.strftime("%Y-%m-%d %H:%M"), "idle_s": a.idle}
    if a.only in (None, "windows"):
        url, proc, tmp = pn.start_backend(src, 300)
        try:
            p = psutil.Process(proc.pid)
            r = Run(url, pn.free_port())
            try:
                w = {"startup": startup(r)}
                w["idle_home"] = idle(r, a.idle, p)
                if a.idle_only:
                    res["windows"] = w; raise StopIteration
                w["wake_on"] = idle(r, 30, p, fake_wake=True)
                w["study_return"] = study_return(r)
                w["study_rapid"] = study_rapid(r)
                w["perf_center"] = perf_center(r)
                w["errors"] = r.b.errors[:10]
            except StopIteration:
                pass
            finally:
                r.close()
            if not a.idle_only:
                w["diag"] = diag(url)
            res["windows"] = w
        finally:
            proc.kill(); proc.wait(); time.sleep(1); shutil.rmtree(tmp, ignore_errors=True)
    if a.only in (None, "web"):
        url, httpd, tmp = pn.start_static(src)
        try:
            r = Run(url, pn.free_port())
            try:
                res["web"] = {"startup": startup(r), "idle_home": idle(r, min(a.idle, 30)), "study_return": study_return(r),
                              "perf_center": perf_center(r), "errors": r.b.errors[:10]}
            finally:
                r.close()
        finally:
            httpd.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
    f = out / f"p1p5-{a.label}.json"
    f.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("wrote", f)


if __name__ == "__main__":
    main()
