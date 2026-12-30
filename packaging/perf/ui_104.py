"""10.4.0-dev.1 UI measurements (P1-P6), on THROW-AWAY data only, for any source copy (--src), so before (10.3.0-dev.1) and
after (10.4) are comparable. Headless Chrome at 360, 390, 430, 600, 768, 1024, 1280, 1440 and 1920 px:
  Windows: the backend from --src with a temp data folder (ABHIFY_DATA_DIR; 30 chats), the page it serves;
  Web:     a temp copy of --src/frontend with the platform set to web (no backend).
For each width: start-up layout shift (CLS: first start, then a second start, as a returning user), then every main tab:
horizontal overflow, CLS after switching, page-switch script time, controls smaller than 24x24 px (WCAG 2.2 2.5.8),
controls without an accessible name; JS heap and DOM nodes. Also: start-up time until Home is drawn (the app's own
'startup' mark when present), and reduced motion (computed animation/transition durations under prefers-reduced-motion).
  backend\\.venv\\Scripts\\python.exe packaging\\perf\\ui_104.py --src <copy> --label <name> --out build\\perf
The real data folder is never opened.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "release"))
import perf_navigation as pn  # noqa: E402
from cdplib import Browser  # noqa: E402

WIDTHS = [360, 390, 430, 600, 768, 1024, 1280, 1440, 1920]
CLS_INIT = ("window.__cls = 0; window.__shifts = []; new PerformanceObserver((l) => { for (const e of l.getEntries()) { if (!e.hadRecentInput) {"
            " window.__cls += e.value; window.__shifts.push({ v: +e.value.toFixed(4), src: (e.sources || []).map((s) => s.node ? (s.node.id || String(s.node.className || '').slice(0, 30) || s.node.nodeName) : '?').slice(0, 3) }); } } })"
            ".observe({ type: 'layout-shift', buffered: true }); 1")
AUDIT = r"""(() => {
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && r.bottom > 0 && r.top < innerHeight * 3; };
  const ctl = [...document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=tab]')].filter(vis);
  const small = ctl.filter((e) => { const r = e.getBoundingClientRect(); return (r.width < 24 || r.height < 24) && !e.closest('p, li, .md, .bubble'); });
  const name = (e) => (e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || e.title || e.textContent || e.value || e.placeholder || (e.id && document.querySelector(`label[for="${e.id}"]`)?.textContent) || (e.closest('label')?.textContent) || '').trim();
  const unnamed = ctl.filter((e) => !name(e));
  const ids = (l) => l.slice(0, 6).map((e) => e.id || (e.className && String(e.className).slice(0, 30)) || e.tagName);
  return { overflow: document.documentElement.scrollWidth - innerWidth, small: small.length, small_ex: ids(small), unnamed: unnamed.length, unnamed_ex: ids(unnamed) };
})()"""
MOTION = r"""(() => { let moving = 0; const ex = [];
  for (const e of document.querySelectorAll('body *')) { const s = getComputedStyle(e);
    const d = (v) => Math.max(...v.split(',').map((x) => parseFloat(x) * (x.includes('ms') ? 1 : 1000)));
    if ((s.animationName !== 'none' && d(s.animationDuration) > 1 && s.animationIterationCount !== '0') || d(s.transitionDuration) > 1) { moving++; if (ex.length < 8) ex.push(e.id || String(e.className).slice(0, 30)); } }
  return { moving, ex }; })()"""


def start(b: Browser, url: str, first: bool) -> dict:
    if first:
        b.goto(url, wait=1.5)
        b.js("localStorage.clear(); sessionStorage.clear(); sessionStorage.setItem('abhify_intro','1'); localStorage.setItem('abhify_whatsnew_seen', WHATS_NEW.rev); 1")
    b.cdp("Page.navigate", url=url); time.sleep(0.15); b.js(CLS_INIT); time.sleep(4.5)
    return {"cls": round(b.js("window.__cls"), 4), "shifts": b.js("window.__shifts.slice(0, 6)"),
            "startup_ms": b.js("(() => { perfFlush?.(); const h = JSON.parse(localStorage.getItem('abhify_perf_history') || '[]'); const s = h.filter((x) => x.k === 'startup').pop(); return s ? s.v : null; })()")}


def run(url: str, out: Path, tag: str) -> dict:
    prof = Path(out) / f"_chrome_{tag}"; shutil.rmtree(prof, ignore_errors=True)
    b = Browser(str(prof), port=pn.free_port(), size="1366,900")
    res = {"widths": {}}
    try:
        for w in WIDTHS:
            h = 844 if w < 600 else 1000
            b.cdp("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=w < 600)
            first = start(b, url, True)
            again = start(b, url, False)
            row = {"first_start": first, "returning_start": again, "tabs": {}}
            tabs = b.js("[...document.querySelectorAll('.tab[data-tab]')].map((t) => t.dataset.tab)") or []
            for t in dict.fromkeys(tabs):
                b.js("window.__cls = 0; window.__shifts = []; 1")
                ms = b.js(f"(() => {{ const t0 = performance.now(); switchTab('{t}'); return performance.now() - t0; }})()")
                time.sleep(1.2)
                a = b.js(AUDIT); a["switch_ms"] = round(ms, 1); a["cls"] = round(b.js("window.__cls"), 4); a["shifts"] = b.js("window.__shifts.slice(0, 3)")
                row["tabs"][t] = a
            b.js("switchTab('home'); 1", wait=0.5)
            row["heap_mb"] = round(b.js("performance.memory ? performance.memory.usedJSHeapSize / 1048576 : 0"), 1)
            row["dom_nodes"] = b.js("document.getElementsByTagName('*').length")
            if w in (390, 1440):
                b.shot(str(out / f"ui_{tag}_{w}_home.png"))
            res["widths"][str(w)] = row
        b.cdp("Emulation.setEmulatedMedia", features=[{"name": "prefers-reduced-motion", "value": "reduce"}])
        b.cdp("Emulation.setDeviceMetricsOverride", width=1280, height=900, deviceScaleFactor=1, mobile=False)
        b.goto(url, wait=3)
        res["reduced_motion"] = {}
        for t in ("home", "chat", "study"):
            b.js(f"switchTab('{t}'); 1", wait=0.05)
            res["reduced_motion"][t] = b.js(MOTION)
        res["errors"] = b.errors[:20]
    finally:
        b.close(); shutil.rmtree(prof, ignore_errors=True)
    return res


def summary(res: dict) -> dict:
    s = {}
    for w, r in res["widths"].items():
        tabs = r["tabs"].values()
        s[w] = {"cls_first": r["first_start"]["cls"], "cls_returning": r["returning_start"]["cls"],
                "cls_tab_max": max((t["cls"] for t in tabs), default=0), "overflow_tabs": sum(1 for t in tabs if t["overflow"] > 0),
                "small_targets": sum(t["small"] for t in tabs), "unnamed": sum(t["unnamed"] for t in tabs),
                "switch_ms_max": max((t["switch_ms"] for t in tabs), default=0), "heap_mb": r["heap_mb"], "dom_nodes": r["dom_nodes"]}
    return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", default="build/perf")
    ap.add_argument("--only", choices=["windows", "web"], default=None)
    o = ap.parse_args()
    src, out = Path(o.src).resolve(), Path(o.out) / o.label
    out.mkdir(parents=True, exist_ok=True)
    result = {"label": o.label, "src": str(src)}
    if o.only in (None, "windows"):
        url, proc, tmp = pn.start_backend(src, 30)
        try:
            result["windows"] = run(url, out, "windows")
        finally:
            proc.kill(); time.sleep(1); shutil.rmtree(tmp, ignore_errors=True)
    if o.only in (None, "web"):
        url, httpd, tmp = pn.start_static(src)
        try:
            result["web"] = run(url, out, "web")
        finally:
            httpd.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
    result["summary"] = {k: summary(result[k]) for k in ("windows", "web") if k in result}
    (out / "ui_104.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    for k, s in result["summary"].items():
        print(f"== {k}")
        for w, v in s.items():
            print(w, v)
        print("reduced motion (elements still moving):", {t: v["moving"] for t, v in result[k]["reduced_motion"].items()}, "errors:", len(result[k]["errors"]))


if __name__ == "__main__":
    main()
