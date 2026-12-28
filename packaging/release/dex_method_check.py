"""Largest methods in an APK's dex files (read-only). Fails when any method is too large for ART's interpreter to run safely.

Why (9.3.0): in the debug APK, the chat answer coroutine had grown to 76,318 code units and 394 registers, above the
65,535-unit range ART's interpreter handles safely. Stopping an answer crashed or hung the app; the optimized APK
(R8) was never affected. After the fix the largest method was 14,486 units. This check keeps every method far
below the danger zone: 30,000 code units and 255 registers by default.

    py -3.11 packaging/release/dex_method_check.py build/release-checks/<v>/app-debug.apk [--max-units 30000] [--max-regs 255] [--json out.json]

Needs `dexdump` from the Android SDK build-tools (found under ANDROID_HOME / ANDROID_SDK_ROOT or D:/AndroidDev/sdk).
Exit code 0 = all methods within the limits, 1 = too large, 2 = could not check.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def find_dexdump() -> Path | None:
    roots = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"), "D:/AndroidDev/sdk"]
    for r in filter(None, roots):
        bt = Path(r) / "build-tools"
        if bt.is_dir():
            for v in sorted(bt.iterdir(), reverse=True):
                for name in ("dexdump.exe", "dexdump"):
                    if (v / name).exists():
                        return v / name
    return None


_CLASS = re.compile(r"Class descriptor\s*:\s*'([^']+)'")
_NAME = re.compile(r"^\s+name\s*:\s*'([^']+)'")
_REGS = re.compile(r"^\s+registers\s*:\s*(\d+)")
_INSNS = re.compile(r"^\s+insns size\s*:\s*(\d+) 16-bit code units")


def methods(dump: str) -> list[dict]:
    """(class, method, registers, code units) for every method with code in a `dexdump -d`-less dump (headers only)."""
    out, cls, name, regs = [], None, None, None
    for line in dump.splitlines():
        if m := _CLASS.search(line):
            cls = m.group(1)
        elif m := _NAME.match(line):
            name, regs = m.group(1), None
        elif m := _REGS.match(line):
            regs = int(m.group(1))
        elif (m := _INSNS.match(line)) and cls and name:
            out.append({"class": cls, "method": name, "registers": regs or 0, "units": int(m.group(1))})
    return out


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("apk")
    a.add_argument("--max-units", type=int, default=30_000)
    a.add_argument("--max-regs", type=int, default=255)
    a.add_argument("--json")
    o = a.parse_args()
    tool = find_dexdump()
    if not tool:
        print("dexdump not found (Android SDK build-tools)"); return 2
    found: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(o.apk) as z:
        for n in sorted(n for n in z.namelist() if re.fullmatch(r"classes\d*\.dex", n)):
            p = Path(tmp) / n
            p.write_bytes(z.read(n))
            dump = subprocess.run([str(tool), "-f", str(p)], capture_output=True, text=True, errors="replace").stdout
            if not dump:
                print(f"dexdump gave no output for {n}"); return 2
            found += [dict(m, dex=n) for m in methods(dump)]
    if not found:
        print("no methods found"); return 2
    found.sort(key=lambda m: -m["units"])
    bad = [m for m in found if m["units"] > o.max_units or m["registers"] > o.max_regs]
    top = found[:10]
    for m in top:
        print(f'{m["units"]:>7} units {m["registers"]:>4} regs  {m["class"]}->{m["method"]}')
    print(f"{len(found)} methods; largest {found[0]['units']} units; limits {o.max_units} units / {o.max_regs} registers: "
          + ("OK" if not bad else f"{len(bad)} TOO LARGE"))
    for m in bad:
        print(f'TOO LARGE: {m["class"]}->{m["method"]} ({m["units"]} units, {m["registers"]} registers)')
    if o.json:
        Path(o.json).write_text(json.dumps({"limits": {"units": o.max_units, "registers": o.max_regs}, "methods": len(found),
                                            "top": top, "too_large": bad, "ok": not bad}, indent=1), encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
