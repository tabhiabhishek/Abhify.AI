"""10.0 dev.6: set the version everywhere at once (the release step "set the version everywhere first").

  py -3.11 packaging/release/set_version.py 10.0.0 --code 10000099 [--whats-new 10.0] [--dry-run]

Changes, and prints, each place: backend/version.py, frontend/app.js (CACHE_HINT, What's new version), frontend/sw.js
(CACHE_VERSION), android/app/build.gradle.kts (versionCode, versionName), android WhatsNew.kt (VERSION), and the version pins
in backend/tests/test_web_desktop_61.py, test_web_desktop_70.py and test_ui_813.py. Fails (and writes nothing) when a place
is not found exactly once. The README's current-state paragraph and the What's new texts are written by hand.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def plan(version: str, code: int, whats_new: str) -> list[tuple[str, str, str]]:
    """(file, regex, replacement) for every place; each regex must match exactly once."""
    return [
        ("backend/version.py", r'__version__ = "[^"]+"', f'__version__ = "{version}"'),
        ("frontend/app.js", r"const CACHE_HINT = 'v[^']+';", f"const CACHE_HINT = 'v{version}';"),
        ("frontend/app.js", r"const WHATS_NEW = \{ version: '[^']+',", f"const WHATS_NEW = {{ version: '{whats_new}',"),
        ("frontend/sw.js", r"const CACHE_VERSION = 'abhify-v[^']+';", f"const CACHE_VERSION = 'abhify-v{version}';"),
        ("android/app/build.gradle.kts", r"versionCode = \d+", f"versionCode = {code}"),
        ("android/app/build.gradle.kts", r'versionName = "[^"]+"', f'versionName = "{version}"'),
        ("android/app/src/main/java/ai/abhify/android/ui/WhatsNew.kt", r'const val VERSION = "[^"]+"', f'const val VERSION = "{whats_new}"'),
        ("backend/tests/test_web_desktop_61.py", r"abhify-v\d+\.\d+\.\d+(?:-[a-z]+\.\d+)?'", f"abhify-v{version}'"),
        ("backend/tests/test_web_desktop_70.py", r'version\.__version__ == "[^"]+"', f'version.__version__ == "{version}"'),
        ("backend/tests/test_ui_813.py", r"const WHATS_NEW = \{ version: '[^']+',", f"const WHATS_NEW = {{ version: '{whats_new}',"),
        ("backend/tests/test_ui_813.py", r"'const val VERSION = \"[^\"]+\"'", f"'const val VERSION = \"{whats_new}\"'"),
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("version")
    ap.add_argument("--code", type=int, required=True, help="Android versionCode: major*1000000 + minor*10000 + patch*100 + stage (final = 99)")
    ap.add_argument("--whats-new", default=None, help="the What's new version (default: major.minor)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+(-(dev|rc)\.\d+)?", a.version):
        print("version must look like 10.0.0 or 10.0.0-dev.1"); return 2
    whats_new = a.whats_new or ".".join(a.version.split(".")[:2])
    texts: dict[str, str] = {}
    for f, rx, new in plan(a.version, a.code, whats_new):
        texts.setdefault(f, (ROOT / f).read_bytes().decode("utf-8"))
        n = len(re.findall(rx, texts[f]))
        if n != 1:
            print(f"{f}: expected one match for {rx!r}, found {n}; nothing written"); return 1
        old = re.search(rx, texts[f]).group(0)
        texts[f] = re.sub(rx, lambda _m: new, texts[f], count=1)
        print(f"{f}: {old} -> {new}")
    if a.dry_run:
        print("(dry run: nothing written)"); return 0
    for f, t in texts.items():
        (ROOT / f).write_bytes(t.encode("utf-8"))
    print(f"set {a.version} (versionCode {a.code}) in {len(texts)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
