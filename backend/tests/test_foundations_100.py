"""10.0 dev.1 foundations (approved plan 2.1, 2.2): the one list of pages (destinations.json, identical on all three
platforms, every key existing where it points) and the command center's intent rules (intent_core.py, the JS port in
Node; the Kotlin port runs the same cases in Foundations100Test)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import intent_core as ic

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CASES = json.loads((HERE / "data" / "intent_cases.json").read_text(encoding="utf-8"))
DEST = json.loads((ROOT / "backend" / "destinations.json").read_text(encoding="utf-8"))


def test_the_page_list_is_the_same_everywhere_and_every_key_exists():
    for copy in (ROOT / "frontend" / "destinations.json", ROOT / "android/app/src/main/assets/destinations.json"):
        assert json.loads(copy.read_text(encoding="utf-8")) == DEST, copy
    ids = [d["id"] for d in DEST["destinations"]]
    assert len(ids) == len(set(ids)) and {d["group"] for d in DEST["destinations"]} <= {g["id"] for g in DEST["groups"]}
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    launch = app[app.index("const LAUNCH = {"):app.index("};", app.index("const LAUNCH = {"))]
    keys = set(re.findall(r"\b([a-z]+): \(", launch))
    vm = (ROOT / "android/app/src/main/java/ai/abhify/android/ui/AppViewModel.kt").read_text(encoding="utf-8")
    routes = set(re.search(r"enum class Route \{([^}]+)\}", vm).group(1).replace(" ", "").replace("\n", "").split(","))
    body = vm[vm.index("enum class Tab"):]
    tabs = set(re.findall(r"\b([A-Z]+)\(\"", body[:body.index(";")]))
    for d in DEST["destinations"]:
        for plat in ("windows", "web"):
            assert d[plat] is None or d[plat] in keys, (d["id"], plat, d[plat])
        a = d["android"]
        if a:
            kind, name = a.split(":")
            assert name in (routes if kind == "route" else tabs), (d["id"], a)
        assert any(d[p] for p in ("windows", "web", "android")), d["id"]
        assert d["words"] and all(w == w.lower() for w in d["words"])


def test_python_reproduces_every_intent_case():
    for c in CASES["cases"]:
        assert ic.classify(c["text"], DEST["destinations"]) == c["intent"], c["text"]
    for c in CASES["guide"]:
        assert ic.guide_target(c["text"], DEST["destinations"]) == c["target"], c["text"]
    kinds = {c["intent"]["intent"] for c in CASES["cases"] if c["intent"]}
    assert kinds == {"open", "search", "task", "project", "study_plan"}
    assert sum(1 for c in CASES["cases"] if c["intent"] is None) >= 10          # what must never become a command


def test_the_cases_file_is_up_to_date():
    out = subprocess.run([shutil.which("python") or "python", str(HERE / "make_intent_cases.py")], capture_output=True, text=True, cwd=ROOT,
                         env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    assert out.returncode == 0, out.stderr
    assert json.loads((HERE / "data" / "intent_cases.json").read_text(encoding="utf-8")) == CASES


def test_js_reproduces_every_intent_case():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    mod = json.dumps((ROOT / "frontend" / "intent-core.js").resolve().as_uri())
    script = f"""const m = await import({mod});
const fs = await import('node:fs');
const C = JSON.parse(fs.readFileSync({json.dumps(str(HERE / "data" / "intent_cases.json"))}, 'utf8'));
const D = JSON.parse(fs.readFileSync({json.dumps(str(ROOT / "frontend" / "destinations.json"))}, 'utf8')).destinations;
const bad = C.cases.filter((c) => JSON.stringify(m.classify(c.text, D)) !== JSON.stringify(c.intent)).map((c) => [c.text, m.classify(c.text, D)])
  .concat(C.guide.filter((c) => m.guideTarget(c.text, D) !== c.target).map((c) => ['guide', c.text, m.guideTarget(c.text, D)]));
console.log(JSON.stringify({{ n: C.cases.length, bad }}));"""
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["bad"] == [] and r["n"] == len(CASES["cases"])


def test_the_launcher_and_sidebar_match_the_page_list():
    """10.0 dev.2: the Windows/Web launcher and sidebar keep the list's label for every page (the palette is built from it)."""
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    by_key: dict[str, set[str]] = {}
    for d in DEST["destinations"]:
        for k in {d["windows"], d["web"]} - {None}:
            by_key.setdefault(k, set()).add(d["label"])
    found = re.findall(r'<button type="button" class="(?:launch-item|side-btn side-go side-only)" data-go="([a-z]+)"[^>]*>(?:<svg.*?</svg>)?<span>([^<]+)</span>', html)
    assert len(found) >= 40
    wrong = sorted({(k, label.replace("&amp;", "&")) for k, label in found if label.replace("&amp;", "&") not in by_key.get(k, set())})
    assert wrong == [], wrong
