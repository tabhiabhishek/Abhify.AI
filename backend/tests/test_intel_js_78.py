"""7.6-7.8: the Web app's rules (skills-core.js, research-core.js, actions-core.js) against the same cases as the Python
reference, the Web app's local stores (jobs, notebooks, Abhi actions), and the additive desktop/Web wiring (sidebar after
Goals, pages, Ctrl+K, offline cache, the chat hook)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
DATA = HERE / "data"


def _node(script: str, *args: str, tz: str | None = None) -> dict:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    env = {**os.environ, **({"TZ": tz} if tz else {})}
    out = subprocess.run([node, str(HERE / "js" / script), *args], capture_output=True, text=True, encoding="utf-8", timeout=120, env=env)
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("tz", [None, "America/New_York", "Asia/Kolkata"])
def test_web_rules_match_the_shared_cases(tz):
    for script, name in (("skills_harness.js", "skills"), ("research_harness.js", "research"), ("actions_harness.js", "actions")):
        r = _node(script, str(DATA), str(ROOT / "frontend"), tz=tz)
        assert r["failed"] == [], (name, r["failed"])
        assert r["passed"] >= {"skills": 32, "research": 28, "actions": 52}[name], (name, r["passed"])


@pytest.mark.parametrize("tz", [None, "Pacific/Auckland"])
def test_web_local_stores(tz):
    r = _node("intel_local_harness.js", str(ROOT / "frontend"), tz=tz)
    assert r["failed"] == [], r["failed"]
    assert r["passed"] == 41          # + 5 job check (9.8)


def test_desktop_and_web_wiring_is_additive():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    side = html[html.index('aria-label="Workspace"><button'):]
    side = side[:side.index("</div>")]
    keys = ("tasks", "calendar", "focus", "goals", "skills", "research", "actions", "projects", "documents", "models", "system")
    order = [side.index(f'data-go="{k}"') for k in keys]
    assert order == sorted(order)                                                    # after Goals; nothing removed or reordered
    for sheet, body, close in (("skillsSheet", "skillsBody", "skillsClose"), ("researchSheet", "researchBody", "researchClose"), ("actionsSheet", "actionsBody", "actionsClose")):
        assert f'id="{sheet}"' in html and f'id="{body}"' in html and f'id="{close}"' in html
    assert 'id="hubSheet"' in html and 'id="homeHub"' in html                        # 7.5 kept
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "skills: () => openSkills(), research: () => openResearch(), actions: () => openActions()," in app
    assert "goals: () => openGoals()," in app and "calendar: () => openCalendar(), focus: () => openFocus()" in app
    import json as _json   # 10.0 dev.2: the palette lists every page from destinations.json
    _pages = {d["id"]: d for d in _json.loads((ROOT / "frontend" / "destinations.json").read_text(encoding="utf-8"))["destinations"]}
    assert "...pageCommands()," in app
    for k in ("skills", "research", "actions", "goals"):
        assert _pages[k]["windows"] == k and _pages[k]["web"] == k, k
    assert "skillsSheet: 'openSkills', researchSheet: 'openResearch', actionsSheet: 'openActions'" in app
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    for f in ("career-ui.js", "skills-core.js", "research-ui.js", "research-core.js", "actions-ui.js", "actions-core.js", "hub-ui.js", "hub-core.js"):
        assert f"'./{f}'" in sw
    assert "'/research', '/actions'" in sw and "'/career'" in sw and "'/goals', '/habits', '/hub'" in sw


def test_web_never_calls_out_for_the_new_features():
    for f in ("career-ui.js", "research-ui.js", "actions-ui.js", "skills-core.js", "research-core.js", "actions-core.js"):
        src = (ROOT / "frontend" / f).read_text(encoding="utf-8")
        assert "http://" not in src and "https://" not in src, f                     # no external URL anywhere
    assert "assistant.memories.local" in (ROOT / "frontend" / "research-ui.js").read_text(encoding="utf-8")   # memories behind their permission
