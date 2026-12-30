"""7.5: the Web app's Hub rules (frontend/hub-core.js) against the same cases as the Python reference, the Web app's local
goals/habits store and briefing, and the additive desktop/Web wiring (Today with Abhi above the existing Home cards, sidebar
after Focus, Ctrl+K, offline cache, the Web briefing)."""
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
    r = _node("hub_harness.js", str(DATA), str(ROOT / "frontend"), tz=tz)
    assert r["failed"] == [], r["failed"]
    c = json.loads((DATA / "hub_cases.json").read_text(encoding="utf-8"))
    assert r["passed"] == 1 + len(c["habits"]) + len(c["toggle"]) + len(c["goals"]) + 1 + len(c["sections"]) + 1


@pytest.mark.parametrize("tz", [None, "Pacific/Auckland"])
def test_web_local_store(tz):
    r = _node("hub_local_harness.js", str(ROOT / "frontend"), tz=tz)
    assert r["failed"] == [], r["failed"]
    assert r["passed"] == 28


def test_desktop_and_web_wiring_is_additive():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    side = html[html.index('aria-label="Workspace"><button'):]
    side = side[:side.index("</div>")]
    order = [side.index(f'data-go="{k}"') for k in ("tasks", "calendar", "focus", "goals", "projects", "documents", "models", "system")]
    assert order == sorted(order)                                           # after Focus; nothing removed or reordered
    home = html[html.index('id="tab-home"'):]
    assert home.index('id="homeHero"') < home.index('id="homeHub"') < home.index('id="homeDash"')   # above the existing cards
    for card in ("homeContinue", "homeToday", "homeProjects", "homeStatus", "homeNewsCard"):
        assert f'id="{card}"' in home                                       # existing Home cards kept
    assert 'id="hubSheet"' in html and 'id="hubBody"' in html and 'id="hubClose"' in html
    app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "goals: () => openGoals()" in app
    import json as _json   # 10.0 dev.2: the palette lists every page from destinations.json
    _pages = {d["id"]: d for d in _json.loads((ROOT / "frontend" / "destinations.json").read_text(encoding="utf-8"))["destinations"]}
    assert "...pageCommands()," in app
    assert _pages["goals"]["windows"] == "goals" and _pages["goals"]["label"] == "Goals & habits"
    assert "calendar: () => openCalendar(), focus: () => openFocus()" in app                         # 7.4 kept
    assert "if (PLATFORM === 'web') renderWebBriefing();" in app
    assert "else $('#briefingOut').innerHTML = stateHtml(kind, title, note, true);" in app   # desktop offline (10.4: offline / unavailable kinds)
    assert "title = state.engine === 'device' ? 'On your computer only' : 'Not available offline'" in app
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    for f in ("hub-ui.js", "hub-core.js", "productivity-ui.js", "ics-core.js", "focus-core.js"):
        assert f"'./{f}'" in sw
    assert "'/goals', '/habits', '/hub'" in sw and "'/calendar'" in sw and "'/briefing'" in sw


def test_web_hub_never_calls_the_network():
    src = (ROOT / "frontend" / "hub-core.js").read_text(encoding="utf-8")
    assert "fetch(" not in src and "XMLHttpRequest" not in src and "api(" not in src
    ui = (ROOT / "frontend" / "hub-ui.js").read_text(encoding="utf-8")
    assert "fetch(" not in ui                                              # Windows uses api() to its own local backend only
