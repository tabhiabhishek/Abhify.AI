"""7.4: the Web app's Calendar/Focus rules (frontend/ics-core.js, focus-core.js) against the same cases as the Python
reference, the Web app's local store, and the additive desktop/Web wiring (sidebar after Tasks, Ctrl+K, offline cache)."""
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
def test_web_rules_match_the_shared_cases_in_any_time_zone(tz):
    r = _node("productivity_harness.js", str(DATA), str(ROOT / "frontend"), tz=tz)
    assert r["failed"] == [], r["failed"]
    ics = json.loads((DATA / "ics_cases.json").read_text(encoding="utf-8"))
    focus = json.loads((DATA / "focus_cases.json").read_text(encoding="utf-8"))
    assert r["passed"] >= len(ics["parse"]) + len(ics["expand"]) + len(focus["flows"]) + len(focus["next"]) + 1


def test_web_local_store():
    r = _node("productivity_local_harness.js", str(ROOT / "frontend"))
    assert r["failed"] == [], r["failed"]
    assert r["passed"] == 20


def test_desktop_and_web_wiring_is_additive():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    side = html[html.index('aria-label="Workspace"><button'):]
    side = side[:side.index("</div>")]
    order = [side.index(f'data-go="{k}"') for k in ("tasks", "calendar", "focus", "projects", "documents", "models", "system")]
    assert order == sorted(order)                                           # after Tasks; nothing removed or reordered
    assert 'id="calendarSheet"' in html and 'id="focusSheet"' in html and 'id="calFile"' in html
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "calendar: () => openCalendar(), focus: () => openFocus()" in app
    # 10.0 dev.2: the palette lists every page from destinations.json (Calendar, Focus, AI tasks, Projects included)
    import json as _json
    pages = {d["id"]: d for d in _json.loads((ROOT / "frontend" / "destinations.json").read_text(encoding="utf-8"))["destinations"]}
    assert all(pages[k]["windows"] == k and pages[k]["web"] == k for k in ("calendar", "focus", "tasks", "projects"))
    assert "...pageCommands()," in app and "return [d.label, 'Open', () => LAUNCH[pageKey(d)]()]" in app
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    for f in ("productivity-ui.js", "ics-core.js", "focus-core.js", "memory-core.js", "consent.js"):
        assert f"'./{f}'" in sw
    assert "'/calendar'" in sw and "'/focus'" in sw
