"""10.0 dev.6: the release helpers. set_version.py finds every version place exactly once (dry run, nothing written), and
docs/ABHIFY_USER_GUIDE.md is the in-app guide as it is now (regenerate with packaging/release/make_user_guide.py)."""
import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "packaging" / "release" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_set_version_dry_run_finds_every_place_and_writes_nothing():
    before = {p: (ROOT / p).read_bytes() for p in ("backend/version.py", "frontend/sw.js", "android/app/build.gradle.kts")}
    r = subprocess.run([sys.executable, str(ROOT / "packaging" / "release" / "set_version.py"), "10.9.9", "--code", "10090999", "--dry-run"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count(" -> ") == 11 and "dry run" in r.stdout
    assert all((ROOT / p).read_bytes() == b for p, b in before.items())


def test_set_version_rejects_a_bad_version():
    r = subprocess.run([sys.executable, str(ROOT / "packaging" / "release" / "set_version.py"), "ten", "--code", "1", "--dry-run"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 2


def test_user_guide_matches_the_in_app_guide():
    mg = _load("make_user_guide")
    import re
    version = re.search(r'__version__ = "([^"]+)"', (ROOT / "backend" / "version.py").read_text(encoding="utf-8")).group(1)
    want = mg.render((ROOT / "frontend" / "app-guide.md").read_text(encoding="utf-8"), version)
    have = (ROOT / "docs" / "ABHIFY_USER_GUIDE.md").read_bytes().decode("utf-8")
    assert have == want, "run: py -3.11 packaging/release/make_user_guide.py"
    for section in ("## Transcripts", "## Chart this", "## Commands in chat", "## Running now", "## Integrations",
                    "## Accessibility and personalization", "## Backup of the Web app"):
        assert section in have
