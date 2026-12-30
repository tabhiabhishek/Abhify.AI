"""10.4 UI/UX release check for a Web build (read-only: the folder is served from a temporary copy, no backend, no real data).
Headless Chrome at 360, 390, 430, 600, 768, 1024, 1280, 1440 and 1920 px, with the measurements of packaging/perf/ui_104.py:
  start-up layout shift (CLS) on a first start and a returning start, CLS after each tab switch, horizontal overflow,
  controls under 24x24 px, controls without a name, console errors, and nothing still moving with reduced motion.
  backend\\.venv\\Scripts\\python.exe packaging\\release\\web_ui_check.py --web release\\Abhify.AI-<v>\\web\\standalone --out build\\release-checks\\<v>
Exit code 1 when a limit is exceeded. Writes web_ui_check.json (all measurements, limits and problems) to --out.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "perf"))
sys.path.insert(0, str(HERE))
import perf_navigation as pn  # noqa: E402
import ui_104  # noqa: E402

# "Good" CLS is under 0.1 (web.dev): every returning start and every tab switch. The very first start (nothing saved yet,
# so Home's shape can't be reserved) is checked against a regression guard, not 0.1: with --baseline, the previous release's
# worst start at that width (10.3.0-dev.1 had no saved shape, so all its starts were first starts); without it, 0.4.
LIMITS = {"cls": 0.1, "cls_first_guard": 0.4, "overflow_tabs": 0, "small_targets": 0, "unnamed": 0, "errors": 0, "moving_reduced": 0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--web", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--baseline", help="ui_104.json of the previous release; the first-start guard per width is its worst start there")
    o = ap.parse_args()
    guard = {}
    if o.baseline:   # 10.3 had no saved shape, so every 10.3 start was a first start: its worst start per width is the guard
        bw = json.loads(Path(o.baseline).read_text(encoding="utf-8"))["web"]["widths"]
        guard = {w: max(r["first_start"]["cls"], r["returning_start"]["cls"], LIMITS["cls"]) for w, r in bw.items()}
    web, out = Path(o.web).resolve(), Path(o.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    src = Path(tempfile.mkdtemp(prefix="abhify-webui-"))
    try:
        shutil.copytree(web, src / "frontend")
        url, httpd, tmp = pn.start_static(src)
        shots = out / "web_ui_shots"; shots.mkdir(exist_ok=True)
        try:
            res = ui_104.run(url, shots, "web")
        finally:
            httpd.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
    finally:
        shutil.rmtree(src, ignore_errors=True)
    summ = ui_104.summary(res)
    problems = []
    for w, s in summ.items():
        for k in ("cls_returning", "cls_tab_max"):
            if s[k] >= LIMITS["cls"]:
                problems.append(f"{w}px {k} {s[k]} (limit < {LIMITS['cls']})")
        g = guard.get(w, LIMITS["cls_first_guard"])
        if s["cls_first"] > g:
            problems.append(f"{w}px cls_first {s['cls_first']} (regression guard <= {g})")
        for k in ("overflow_tabs", "small_targets", "unnamed"):
            if s[k] > LIMITS[k]:
                problems.append(f"{w}px {k} {s[k]}")
    if len(res.get("errors", [])) > LIMITS["errors"]:
        problems.append(f"console errors: {res['errors'][:3]}")
    for t, m in res.get("reduced_motion", {}).items():
        if m["moving"] > LIMITS["moving_reduced"]:
            problems.append(f"reduced motion: {m['moving']} elements still moving on {t} ({m['ex']})")
    report = {"web": str(web), "limits": LIMITS, "first_start_guard": guard or None, "baseline": o.baseline, "summary": summ, "problems": problems, "ok": not problems, "measurements": res}
    (out / "web_ui_check.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    for w, s in summ.items():
        print(w, s)
    print("problems:", len(problems)); [print(" ", p) for p in problems]
    print("OK" if not problems else "FAILED")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
