"""10.2 page-switching measurement for the Windows app (served by the backend) and the standalone Web app.

Measures, in headless Chrome at 1366x900, every switch between the main tabs (Home, Chat, Study, News, More), first visit
and revisits:

  * ready_ms   : the later of settle_ms and anim_ms: when the page is complete and has stopped moving
  * settle_ms  : from the click to the last change of the page's content (DOM nodes or text), once no request is pending
                 and nothing has changed for 400 ms (so a refetch that redraws the page counts)
  * anim_ms    : the longest animation started by the switch (time the user waits for the page to finish moving)
  * requests   : fetch() calls started during the switch
  * shift      : layout shift during the switch (all shifts, including those within 500 ms of the click), and
    cls        : the Web Vitals CLS sum (only shifts not caused by the click itself)
  * long_ms    : main-thread long tasks (over 50 ms) during the switch

Data: THROW-AWAY only. The Windows run starts the backend from --src with ABHIFY_DATA_DIR and LOCALAPPDATA in a new temp
folder, seeded with --conversations chats (10 messages each), 25 projects, 150 memories and 3 study courses. The Web run
serves a temp copy of --src/frontend (platform "web"); its data lives in the temp Chrome profile. The real data folder
is never opened.

  backend\\.venv\\Scripts\\python.exe packaging\\perf\\perf_navigation.py --src . --label 10.1.0-dev.3 --out build\\perf

Writes nav-<label>.json (all samples and the medians) to --out. Compare two runs with --compare A.json B.json.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "release"))

TABS = ["home", "chat", "study", "news", "more"]

# Injected before the app's own scripts: counts fetches, and measures one switch on request.
PROBE = r"""
(() => {
  const of = window.fetch.bind(window);
  window.__pending = 0; window.__started = 0;
  window.__open = new Map(); window.__done = [];
  window.fetch = (...a) => {
    const u = String(a[0] && a[0].url || a[0]), k = Symbol(), t = performance.now();
    window.__pending++; window.__started++; window.__open.set(k, u);
    return of(...a).finally(() => { window.__pending--; window.__open.delete(k); window.__done.push([u.replace(location.origin, ''), Math.round(t), Math.round(performance.now() - t)]); });
  };
  window.__shift = 0; window.__cls = 0; window.__long = 0;
  try {
    new PerformanceObserver((l) => { for (const e of l.getEntries()) { window.__shift += e.value; if (!e.hadRecentInput) window.__cls += e.value; } })
      .observe({ type: 'layout-shift', buffered: false });
    new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__long += e.duration; }).observe({ type: 'longtask', buffered: false });
  } catch (e) { /* older engines: the numbers stay 0 */ }
  window.__switch = (tab) => new Promise((resolve) => {
    const el = document.querySelector(`.tab[data-tab="${tab}"]`);
    if (!el) { resolve({ error: 'no tab ' + tab }); return; }
    const s0 = window.__shift, c0 = window.__cls, l0 = window.__long, f0 = window.__started;
    const t0 = performance.now(); let last = t0, anim = 0;
    const mo = new MutationObserver(() => { last = performance.now(); });
    mo.observe(document.body, { subtree: true, childList: true, characterData: true });
    el.click();
    // getAnimations() flushes style, so the page's enter animations are already listed here (a frame callback may never
    // run in a headless window). Longest end time of an animation that has not finished = how long the page keeps moving.
    // only what moves inside the page being shown (or the page itself): the sidebar button's colour change doesn't hold it up
    const page = document.getElementById('tab-' + tab);
    for (const a of document.getAnimations()) {
      if (a.playState === 'finished') continue;
      const tg = a.effect && a.effect.target;
      if (!page || !tg || !(tg === page || page.contains(tg))) continue;
      const t = a.effect && a.effect.getComputedTiming ? a.effect.getComputedTiming() : null;
      if (t && isFinite(t.endTime)) anim = Math.max(anim, t.endTime - (Number(a.currentTime) || 0) + (performance.now() - t0));
    }
    const tick = () => {
      const now = performance.now();
      if ((now - last > 400 && window.__pending === 0) || now - t0 > 20000) {
        mo.disconnect();
        resolve({ settle_ms: Math.round(last - t0), anim_ms: Math.round(anim), ready_ms: Math.round(Math.max(last - t0, anim)), requests: window.__started - f0,
                  shift: +(window.__shift - s0).toFixed(4), cls: +(window.__cls - c0).toFixed(4), long_ms: Math.round(window.__long - l0),
                  timed_out: now - t0 > 20000 });
      } else setTimeout(tick, 50);
    };
    setTimeout(tick, 50);
  });
})();
"""


def free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def seed(backend: Path, conversations: int) -> None:
    """Runs inside a child process whose environment already points at the throw-away data folder."""
    sys.path.insert(0, str(backend)); os.chdir(backend)
    import local_file_service as lfs
    lfs.ensure_layout()                                  # the throw-away data folder (ABHIFY_DATA_DIR)
    lfs.update_settings(setup_completed=True)            # a returning user: the first-run setup wizard doesn't open
    import database
    database.migrate()                                   # the schema, as at app start
    import memory_service as ms
    import projects
    import study
    for i in range(conversations):
        cid = ms.ensure_conversation(None, f"Perf chat {i}: how do I scale Kubernetes pods #{i}")
        for j in range(5):
            ms.add_message(cid, "user", f"Question {j} in chat {i}: explain autoscaling, limits and requests in detail.")
            ms.add_message(cid, "assistant", ("Kubernetes scales pods with the Horizontal Pod Autoscaler. " * 12) + f"({i}.{j})")
    for i in range(25):
        projects.create(f"Perf project {i}", "Keep answers short.")
    for i in range(150):
        ms.add_memory(f"Perf memory {i}: I prefer concise answers about cloud topic {i}.", "preference" if i % 5 == 0 else "general")
    for t in ("swe", "genai", "agt-rag"):
        study.create_course(track=t)


def start_backend(src: Path, conversations: int, asyncio_debug: bool = False):
    tmp = Path(tempfile.mkdtemp(prefix="abhify-nav-"))
    env = dict(os.environ, ABHIFY_DATA_DIR=str(tmp / "AbhifyAI"), LOCALAPPDATA=str(tmp / "localappdata"), PYTHONDONTWRITEBYTECODE="1")
    env.pop("DATA_DIR", None)
    if asyncio_debug:                                    # the log names every step that holds the event loop > 100 ms
        env["PYTHONASYNCIODEBUG"] = "1"
    (tmp / "localappdata").mkdir(parents=True)
    backend = src / "backend"
    r = subprocess.run([sys.executable, __file__, "--seed-only", str(backend), "--conversations", str(conversations)], env=env,
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("seeding failed:\n" + r.stdout[-2000:] + r.stderr[-4000:])
    port = free_port()
    log = open(tmp / "backend.log", "w", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                            cwd=str(backend), env=env, stdout=log, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{port}/"
    for _ in range(240):
        try:
            urllib.request.urlopen(url + "health", timeout=2).read(); break
        except Exception:
            time.sleep(0.5)
    else:
        proc.kill(); raise SystemExit("the backend didn't start; see " + str(tmp / "backend.log"))
    return url, proc, tmp


def start_static(src: Path):
    tmp = Path(tempfile.mkdtemp(prefix="abhify-navweb-")) / "web"
    shutil.copytree(src / "frontend", tmp)
    idx = (tmp / "index.html").read_text(encoding="utf-8")
    (tmp / "index.html").write_text(idx.replace('<meta name="abhify-platform" content="desktop">', '<meta name="abhify-platform" content="web">'), encoding="utf-8")

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(tmp)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{httpd.server_address[1]}/", httpd, tmp.parent


def measure(url: str, rounds: int, port: int, shot_dir: Path | None, tag: str, reduced: bool = False, cpu: float = 1) -> dict:
    from cdplib import Browser
    prof = tempfile.mkdtemp(prefix="abhify-navchrome-")
    b = Browser(prof, port=port, size="1366,900")
    try:
        b.cdp("Page.addScriptToEvaluateOnNewDocument", source=PROBE)
        # This PC asks for reduced motion (Windows animations off), which turns the app's page animations off. Most people
        # have them on, so measure with "no preference" unless --reduced-motion is given.
        if cpu > 1:
            b.cdp("Emulation.setCPUThrottlingRate", rate=cpu)          # a slower PC: the main thread runs cpu times slower
        b.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce" if reduced else "no-preference"}])
        b.goto(url, wait=1)
        b.wait_for("document.readyState === 'complete' && typeof WHATS_NEW === 'object' && typeof store === 'object'", timeout=60, every=0.2)
        # a returning user: the launch reveal has played and this version's What's new has been seen (the app's own record)
        b.js("sessionStorage.setItem('abhify_intro','1'); store.set(WHATS_NEW.key, WHATS_NEW.rev); 1")
        t0 = time.time()
        b.goto(url, wait=0.2)
        # start-up is over when the app has made its first requests and none has been pending for 1.5 s
        b.js("window.__quiet = 0; setInterval(() => { window.__quiet = window.__pending === 0 ? window.__quiet + 100 : 0; }, 100); 1", wait=0)
        b.wait_for("document.querySelector('.tab[data-tab=\"home\"]') && window.__started > 0 && window.__quiet >= 1500", timeout=90, every=0.1)
        load_s = round(time.time() - t0 - 1.5, 2)
        # per request: [path, total ms, waiting before it was sent (browser connection queue), server time to first byte]
        startup = b.js("""JSON.stringify({open: [...window.__open.values()],
          slowest: performance.getEntriesByType('resource').filter((e) => e.initiatorType === 'fetch')
            .map((e) => [e.name.replace(location.origin, ''), Math.round(e.duration), Math.round(e.requestStart - e.startTime), Math.round(e.responseStart - e.requestStart)])
            .sort((a, b) => b[1] - a[1]).slice(0, 10)})""", wait=0)
        time.sleep(2)
        samples: dict[str, list] = {t: [] for t in TABS}
        order = TABS[1:] + TABS[:1]                      # chat, study, news, more, home: each round visits every tab once
        for r in range(rounds + 1):                      # round 0 = first visits
            for t in order:
                s = b.js(f"window.__switch('{t}')", wait=0.15)
                s["round"] = r
                samples[t].append(s)
                if shot_dir is not None and r == 0:
                    b.shot(str(shot_dir / f"nav-{tag}-{t}.png"))
        out = {"load_s": load_s, "startup": json.loads(startup), "reduced_motion": reduced, "samples": samples, "errors": b.errors[:10]}
    finally:
        b.close(); shutil.rmtree(prof, ignore_errors=True)
    return out


def summary(res: dict) -> dict:
    s = {}
    for t, xs in res["samples"].items():
        first = [x for x in xs if x.get("round") == 0]
        rev = [x for x in xs if x.get("round", 0) > 0]
        med = lambda k, L: round(statistics.median([x[k] for x in L]), 4 if k in ("shift", "cls") else 0) if L else None  # noqa: E731
        s[t] = {"first": {k: med(k, first) for k in ("ready_ms", "settle_ms", "anim_ms", "requests", "shift", "cls", "long_ms")},
                "revisit": {k: med(k, rev) for k in ("ready_ms", "settle_ms", "anim_ms", "requests", "shift", "cls", "long_ms")}}
    rv = [x for xs in res["samples"].values() for x in xs if x.get("round", 0) > 0]
    s["all_revisits"] = {"ready_ms_median": round(statistics.median(x["ready_ms"] for x in rv)),
                         "ready_ms_p90": round(sorted(x["ready_ms"] for x in rv)[int(0.9 * (len(rv) - 1))]),
                         "settle_ms_median": round(statistics.median(x["settle_ms"] for x in rv)),
                         "settle_ms_p90": round(sorted(x["settle_ms"] for x in rv)[int(0.9 * (len(rv) - 1))]),
                         "requests_total": sum(x["requests"] for x in rv), "shift_total": round(sum(x["shift"] for x in rv), 4)}
    return s


def compare(a: Path, b: Path) -> None:
    A, B = json.loads(a.read_text(encoding="utf-8")), json.loads(b.read_text(encoding="utf-8"))
    print(f"{'':10} {'':8} {A['label']:>22} -> {B['label']}")
    for mode in ("windows", "web"):
        if mode not in A or mode not in B:
            continue
        for t in TABS:
            for kind in ("first", "revisit"):
                x, y = A[mode]["summary"][t][kind], B[mode]["summary"][t][kind]
                print(f"{mode:10} {t + ' ' + kind:16} ready {x['ready_ms']:>5} -> {y['ready_ms']:<5} settle {x['settle_ms']:>5} -> {y['settle_ms']:<5} anim {x['anim_ms']:>4} -> {y['anim_ms']:<4} "
                      f"req {x['requests']:>3} -> {y['requests']:<3} shift {x['shift']:.3f} -> {y['shift']:.3f}")
        print(mode, "all revisits:", A[mode]["summary"]["all_revisits"], "->", B[mode]["summary"]["all_revisits"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(HERE.parents[1]))
    ap.add_argument("--label", default="")
    ap.add_argument("--out", default=str(HERE.parents[1] / "build" / "perf"))
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--conversations", type=int, default=300)
    ap.add_argument("--only", choices=["windows", "web"], default=None)
    ap.add_argument("--cpu-slowdown", type=float, default=1, help="run the browser's main thread N times slower (a slower PC)")
    ap.add_argument("--asyncio-debug", action="store_true", help="Windows run: log event-loop stalls to nav-<label>-backend.log")
    ap.add_argument("--reduced-motion", action="store_true", help="measure with reduced motion (page animations off)")
    ap.add_argument("--seed-only", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--compare", nargs=2, default=None)
    a = ap.parse_args()
    if a.seed_only:
        seed(Path(a.seed_only), a.conversations); return
    if a.compare:
        compare(Path(a.compare[0]), Path(a.compare[1])); return
    src, out = Path(a.src).resolve(), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    res = {"label": a.label, "reduced_motion": a.reduced_motion, "cpu_slowdown": a.cpu_slowdown, "date": time.strftime("%Y-%m-%d %H:%M"), "rounds": a.rounds, "conversations": a.conversations}
    if a.only in (None, "windows"):
        url, proc, tmp = start_backend(src, a.conversations, a.asyncio_debug)
        try:
            r = measure(url, a.rounds, free_port(), out, f"{a.label}-windows", a.reduced_motion, a.cpu_slowdown)
        finally:
            proc.kill(); proc.wait(); time.sleep(1)
            if a.asyncio_debug:
                shutil.copy(tmp / "backend.log", out / f"nav-{a.label}-backend.log")
            shutil.rmtree(tmp, ignore_errors=True)
        res["windows"] = {**r, "summary": summary(r)}
    if a.only in (None, "web"):
        url, httpd, tmp = start_static(src)
        try:
            r = measure(url, a.rounds, free_port(), out, f"{a.label}-web", a.reduced_motion, a.cpu_slowdown)
        finally:
            httpd.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
        res["web"] = {**r, "summary": summary(r)}
    p = out / f"nav-{a.label}.json"
    p.write_text(json.dumps(res, indent=1), encoding="utf-8")
    for mode in ("windows", "web"):
        if mode in res:
            print(mode, json.dumps({t: res[mode]["summary"][t] for t in TABS + ["all_revisits"]}, indent=None)[:3000])
            if res[mode]["errors"]:
                print(mode, "errors:", res[mode]["errors"][:3])
    print("wrote", p)


if __name__ == "__main__":
    main()
