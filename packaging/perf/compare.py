"""9.6 dev.5: compares performance runs (perf_windows.py output) and flags regressions.

Usage: python compare.py "build/perf/windows-9.3.0*.json" "build/perf/windows-9.6.0*.json"
Each side may be several runs (a glob): every number is the MEDIAN over that side's runs, because first-token times on a
desktop GPU vary a lot from run to run (seen: 0.26 s to 1.46 s for the same prompt and build).
A regression (the 9.6 plan's limit): the context step or the first token more than 150 ms slower at any size, or the prompt more than
15 % longer (the one-budget rule). Percentages are always shown. Exit code 1 when there is a regression.
"""
from __future__ import annotations

import glob
import json
import statistics
import sys


def load(pattern: str) -> list[dict]:
    files = sorted(glob.glob(pattern))
    if not files:
        raise SystemExit(f"no runs match {pattern}")
    return [json.loads(open(f, encoding="utf-8").read()) for f in files]


def med(runs: list[dict], *path: str):
    vals = []
    for r in runs:
        v = r
        for p in path:
            v = (v or {}).get(p) if isinstance(v, dict) else None
        if isinstance(v, (int, float)):
            vals.append(v)
    return round(statistics.median(vals), 3) if vals else None


def main(a: str, b: str) -> int:
    x, y = load(a), load(b)
    bad = []
    print(f"runs: {len(x)} vs {len(y)}  (medians)")
    print(f"{'measure':28} {'before':>10} {'after':>10}  change")

    def row(name, va, vb, unit, limit_abs=None, limit_rel=None):
        if va is None or vb is None:
            print(f"{name:28} {str(va):>10} {str(vb):>10}  (not measured)"); return
        d = vb - va
        rel = (d / va * 100) if va else 0
        flag = (limit_abs is not None and d > limit_abs) or (limit_rel is not None and rel > limit_rel)
        print(f"{name:28} {va:>10} {vb:>10}  {d:+.3f}{unit} ({rel:+.0f}%){'  << REGRESSION' if flag else ''}")
        if flag:
            bad.append(name)
    row("start (s)", med(x, "start_s"), med(y, "start_s"), " s", limit_rel=25)
    for n in ("10", "50", "100"):
        row(f"context step @{n} msgs (ms)", med(x, "prepare_ms", n), med(y, "prepare_ms", n), " ms", limit_abs=150)
        row(f"prompt chars @{n} msgs", med(x, "prompt_chars", n), med(y, "prompt_chars", n), "", limit_rel=15)
        row(f"first token @{n} msgs (s)", med(x, "first_token_s", n), med(y, "first_token_s", n), " s", limit_abs=0.15)
    row("process memory (MB)", med(x, "rss_mb"), med(y, "rss_mb"), " MB", limit_rel=25)
    print("\nRegressions: " + (", ".join(bad) if bad else "none"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
